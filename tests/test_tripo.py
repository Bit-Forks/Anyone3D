"""Offline contract checks. Never send requests, even if a local API key exists."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
from io import BytesIO, StringIO
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).absolute().parents[1] / "scripts"))
import sheet
import tripo


def glb(external=False):
    doc = {"asset": {"version": "2.0"}, "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}],
           "buffers": [{"byteLength": 36}], "bufferViews": [{"buffer": 0, "byteLength": 36}],
           "accessors": [{"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3"}]}
    if external:
        doc["images"] = [{"uri": "local.png"}]
    body = json.dumps(doc).encode()
    body += b" " * (-len(body) % 4)
    return (struct.pack("<4sIII4s", b"glTF", 2, 64 + len(body), len(body), b"JSON") + body +
            struct.pack("<I4s9f", 36, b"BIN\0", 0, 0, 0, 1, 0, 0, 0, 1, 0))


def reply(data, status=200):
    if not isinstance(data, bytes):
        data = json.dumps({"code": 0, "data": data}).encode()
    stream = BytesIO(data)
    stream.status = status
    return stream


class TripoTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.job = Path(self.temp.name) / "case"
        image = self.job.parent / "private.png"
        panel = Image.new("RGB", (3, 3), "red")
        panel.putpixel((1, 1), (24, 136, 206))
        panel.putpixel((2, 1), (52, 72, 82))
        panel.save(image)
        sheet.init(self.job, image)
        strip = Image.new("RGB", (9, 3), "white")
        strip.paste(panel, (3, 0))
        strip.paste("blue", (6, 0, 9, 3))
        candidate = self.job / "candidate.png"
        strip.save(candidate)
        revision = sheet.split(self.job, sheet=candidate)
        self.path = sheet.approve(self.job, "closed", revision)
        self.assertEqual(self.path, self.job / "references" / "closed.png")
        self.digest = hashlib.sha256(self.path.read_bytes()).hexdigest()
        self.key = "not-a-real-key"
        env = patch.dict(tripo.os.environ, TRIPO_API_KEY=self.key)
        env.start()
        self.addCleanup(env.stop)
        web = patch.object(tripo.http.client, "HTTPSConnection")
        self.web = web.start()
        self.addCleanup(web.stop)
        self.conn = self.web.return_value
        self.jobfile = self.job / "tripo.json"
        self.model = self.job / "initial.glb"
        self.task = {"task_id": "123-abc", "type": "image_to_model", "status": "success",
                     "output": {"model_url": "https://cdn.tripo3d.ai/file.glb?hidden=secret"}}

    def submit(self):
        self.conn.getresponse.side_effect = [
            reply({"file_token": "file_token_private"}), reply({"task_id": "123-abc"})]
        tripo.submit(self.job, self.digest)

    def test_plan_and_missing_or_stale_consent_never_connect(self):
        logs = StringIO()
        with redirect_stdout(logs):
            tripo.main(["plan", str(self.job)])
        self.assertIn(self.digest, logs.getvalue())
        self.assertNotIn(self.key, logs.getvalue())
        with self.assertRaises(tripo.TripoError):
            tripo.submit(self.job, "wrong-hash")
        with patch.dict(tripo.os.environ, TRIPO_API_KEY=""), self.assertRaises(tripo.TripoError):
            tripo.submit(self.job, self.digest)
        (self.job / "references" / "open.png").write_bytes(b"changed")
        with self.assertRaisesRegex(tripo.TripoError, "approval"):
            tripo.submit(self.job, self.digest)
        self.web.assert_not_called()
        self.assertFalse(self.jobfile.exists())

    def test_altered_default_rejected_even_with_matching_image_hash(self):
        approval = self.job / "approval.json"
        decision = json.loads(approval.read_bytes())
        other = self.job / "references" / "open.png"
        digest = hashlib.sha256(other.read_bytes()).hexdigest()
        decision.update(default="open", image_sha256=digest)
        approval.write_text(json.dumps(decision))
        with self.assertRaisesRegex(tripo.TripoError, "approval"):
            tripo.submit(self.job, digest)
        self.web.assert_not_called()
        self.assertFalse(self.jobfile.exists())

    def test_only_default_sent_no_key_or_signed_url_in_state_no_repeated_submission(self):
        self.submit()
        first, second = self.conn.request.call_args_list
        method, url, payload, headers = first.args
        self.assertEqual((method, url), ("POST", "/v3/files"))
        self.assertEqual(headers["Authorization"], "Bearer " + self.key)
        boundary = headers["Content-Type"].split("boundary=")[1].encode()
        self.assertEqual(payload.split(b"\r\n\r\n", 1)[1],
                         self.path.read_bytes() + b"\r\n--" + boundary + b"--\r\n")
        self.assertEqual(second.args[:2], ("POST", "/v3/generation/image-to-model"))
        self.assertEqual(json.loads(second.args[2])["input"], "file_token_private")
        with self.assertRaises(tripo.TripoError):
            tripo.submit(self.job, self.digest)
        self.assertEqual(self.conn.request.call_count, 2)
        self.conn.getresponse.side_effect = [reply(self.task), reply(glb())]
        self.assertEqual(tripo.fetch(self.job).read_bytes(), glb())
        self.assertEqual(self.conn.request.call_args.args, ("GET", "/file.glb?hidden=secret"))
        self.assertEqual(self.web.call_args.args[0], "cdn.tripo3d.ai")
        for secret in ("secret", self.key, "file_token_private"):
            self.assertNotIn(secret, self.jobfile.read_text())
        with self.assertRaises(tripo.TripoError):
            tripo.fetch(self.job)
        self.assertEqual(self.conn.request.call_count, 4)

    def test_lost_submit_response_locks_attempt_recovers_by_get_only(self):
        self.conn.getresponse.side_effect = [reply({"file_token": "token"}), TimeoutError(self.key)]
        logs = StringIO()
        with redirect_stderr(logs), self.assertRaises(SystemExit):
            tripo.main(["submit", str(self.job), "--consent-upload-and-charge", self.digest])
        self.assertNotIn(self.key, logs.getvalue())
        with self.assertRaises(tripo.TripoError):
            tripo.submit(self.job, self.digest)
        self.conn.request.reset_mock()
        self.conn.getresponse.side_effect = [reply(self.task), reply(glb())]
        tripo.fetch(self.job, task_id=self.task["task_id"])
        self.assertTrue(all(call.args[0] == "GET" for call in self.conn.request.call_args_list))
        self.assertEqual(json.loads(self.jobfile.read_text())["task_id"], self.task["task_id"])

    def test_timeout_resumes_and_rejects_invalid_outputs(self):
        self.submit()
        self.conn.request.reset_mock()
        self.conn.getresponse.side_effect = [reply(dict(self.task, status="running"))]
        with patch.object(tripo.time, "monotonic", side_effect=[0, 0, 0, 2, 2]):
            with self.assertRaisesRegex(tripo.TripoError, "Polling timed out"):
                tripo.fetch(self.job, timeout=1)
        for invalid in (dict(self.task, files_expired=True), dict(self.task, status="failed"),
                        dict(self.task, task_id="other"), dict(self.task, type="other"),
                        dict(self.task, output={"model_url": "https://cdn.tripo3d.ai.bad.test/file"})):
            self.conn.getresponse.side_effect = [reply(invalid)]
            with self.assertRaises(tripo.TripoError):
                tripo.fetch(self.job)
        for invalid in (reply(b"redirect", 301), reply(b"not glb"), reply(glb()[:-4]), reply(glb(True))):
            self.conn.getresponse.side_effect = [reply(self.task), invalid]
            with self.assertRaises(tripo.TripoError):
                tripo.fetch(self.job)
            self.assertFalse(self.model.exists())
        self.conn.getresponse.side_effect = [reply(self.task), reply(glb())]
        self.assertEqual(tripo.fetch(self.job).read_bytes(), glb())
        self.assertTrue(all(call.args[0] == "GET" for call in self.conn.request.call_args_list))


if __name__ == "__main__":
    unittest.main()
