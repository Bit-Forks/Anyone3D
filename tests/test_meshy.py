"""Offline checks for consent, submission, polling and GLB intake."""
import base64
from contextlib import redirect_stderr, redirect_stdout
import hashlib
from io import BytesIO, StringIO
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).absolute().parents[1] / "scripts"))
import meshy
import sheet
import tripo
from test_tripo import glb


def reply(data, status=200, retry=None):
    stream = BytesIO(data if isinstance(data, bytes) else json.dumps(data).encode())
    stream.status = status
    stream.getheader = {"Retry-After": retry}.get
    return stream


class MeshyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        folder = Path(self.temp.name)
        self.job = folder / "case"
        image = folder / "portrait.png"
        Image.new("RGB", (32, 32), "white").save(image)
        sheet.init(self.job, image)
        strip = Image.new("RGB", (96, 32), "white")
        strip.paste("red", (32, 0, 64, 32))
        strip.paste("blue", (64, 0, 96, 32))
        candidate = self.job / "candidate.png"
        strip.save(candidate)
        revision = sheet.split(self.job, sheet=candidate)
        self.png = sheet.approve(self.job, "closed", revision).read_bytes()
        self.digest = hashlib.sha256(self.png).hexdigest()
        self.consent = "meshy:" + self.digest
        self.key = "not-a-real-meshy-key"
        env = patch.dict(meshy.os.environ, MESHY_API_KEY=self.key, TRIPO_API_KEY="not-a-real-tripo-key")
        env.start()
        self.addCleanup(env.stop)
        web = patch.object(meshy.http.client, "HTTPSConnection")
        self.web = web.start()
        self.addCleanup(web.stop)
        self.conn = self.web.return_value
        self.state = self.job / "meshy.json"
        self.model = self.job / "initial.glb"
        self.task = {"id": "123-abc", "type": "image-to-3d", "status": "PENDING"}
        self.result = dict(self.task, status="SUCCEEDED", output={
            "model_urls": {"glb": "https://assets.meshy.ai/file.glb?private=signature"}})

    def submit(self):
        self.conn.getresponse.side_effect = [reply(self.task, 202)]
        self.assertEqual(meshy.submit(self.job, self.consent), "123-abc")

    def test_plan_and_provider_or_image_mismatch_stay_offline(self):
        logs = StringIO()
        with patch.dict(meshy.os.environ, MESHY_API_KEY=""), redirect_stdout(logs):
            meshy.main(["plan", str(self.job)])
            with self.assertRaisesRegex(meshy.MeshError, "MESHY_API_KEY"):
                meshy.submit(self.job, self.consent)
        self.assertIn(self.consent, logs.getvalue())
        self.assertNotIn(self.key, logs.getvalue())
        for token in (self.digest, "tripo:" + self.digest, "meshy:" + "0" * 64):
            with self.assertRaisesRegex(meshy.MeshError, "Consent"):
                meshy.submit(self.job, token)
        with self.assertRaisesRegex(tripo.TripoError, "Consent"):
            tripo.submit(self.job, self.consent)
        (self.job / "references" / "smile.png").write_bytes(b"changed")
        with self.assertRaisesRegex(meshy.MeshError, "approval"):
            meshy.submit(self.job, self.consent)
        self.assertFalse(self.state.exists())
        self.web.assert_not_called()

    def test_submit_once_then_poll_and_download(self):
        self.submit()
        method, path, body, headers = self.conn.request.call_args.args
        self.assertEqual((method, path), ("POST", "/openapi/v2/image-to-3d"))
        self.assertEqual(json.loads(body), {
            "image_url": "data:image/png;base64," + base64.b64encode(self.png).decode("ascii"),
            "ai_model": "latest", "texture_model": "meshy-7", "should_texture": True,
            "target_formats": ["glb"]})
        self.assertEqual(headers["Authorization"], "Bearer " + self.key)
        self.assertEqual(headers["User-Agent"], "Anyone3D/1.0")
        with self.assertRaisesRegex(meshy.MeshError, "cloud attempt"):
            meshy.submit(self.job, self.consent)
        with self.assertRaisesRegex(tripo.TripoError, "cloud attempt"):
            tripo.submit(self.job, self.digest)
        self.assertEqual(self.conn.request.call_count, 1)
        self.conn.getresponse.side_effect = [
            reply(self.task, retry="2"), reply(dict(self.task, status="IN_PROGRESS")),
            reply(self.result), reply(glb())]
        with patch.object(meshy.time, "sleep") as wait:
            self.assertEqual(meshy.fetch(self.job).read_bytes(), glb())
        self.assertEqual([call.args for call in wait.call_args_list], [(2,), (5,)])
        self.assertTrue(all(call.args[:2] == ("GET", "/openapi/v2/tasks/123-abc")
                            for call in self.conn.request.call_args_list[1:-1]))
        self.assertEqual(self.web.call_args.args[0], "assets.meshy.ai")
        self.conn.request.assert_called_with("GET", "/file.glb?private=signature",
                                             headers={"User-Agent": "Anyone3D/1.0"})
        for secret in (self.key, "signature", "data:image"):
            self.assertNotIn(secret, self.state.read_text())
        with self.assertRaisesRegex(meshy.MeshError, "will not be overwritten"):
            meshy.fetch(self.job)

    def test_existing_tripo_record_or_local_glb_blocks_meshy(self):
        self.model.write_bytes(glb())
        with self.assertRaisesRegex(meshy.MeshError, "already exists"):
            meshy.submit(self.job, self.consent)
        self.model.unlink()
        (self.job / "tripo.json").write_text("{}")
        with self.assertRaisesRegex(meshy.MeshError, "cloud attempt"):
            meshy.submit(self.job, self.consent)
        self.web.assert_not_called()

    def test_lost_response_stops_reposts_and_recovers_with_get(self):
        self.conn.getresponse.side_effect = TimeoutError(self.key)
        logs = StringIO()
        with redirect_stderr(logs), self.assertRaises(SystemExit):
            meshy.main(["submit", str(self.job), "--consent-upload-and-charge", self.consent])
        self.assertNotIn(self.key, logs.getvalue())
        with self.assertRaisesRegex(meshy.MeshError, "cloud attempt"):
            meshy.submit(self.job, self.consent)
        self.conn.request.reset_mock()
        self.conn.getresponse.side_effect = [reply(dict(self.task, type="text-to-3d"))]
        with self.assertRaisesRegex(meshy.MeshError, "Mismatched"):
            meshy.fetch(self.job, task_id=self.task["id"])
        self.assertNotIn("task_id", json.loads(self.state.read_text()))
        self.conn.getresponse.side_effect = [reply(self.result), reply(glb())]
        meshy.fetch(self.job, task_id=self.task["id"])
        self.assertEqual(json.loads(self.state.read_text())["task_id"], self.task["id"])
        self.assertTrue(all(call.args[0] == "GET" for call in self.conn.request.call_args_list))

    def test_timeout_resumes_and_bad_results_leave_no_glb(self):
        self.submit()
        self.conn.getresponse.side_effect = [reply(self.task)]
        with patch.object(meshy.time, "monotonic", side_effect=[0, 0, 0, 2, 2]):
            with self.assertRaisesRegex(meshy.MeshError, "Polling timed out"):
                meshy.fetch(self.job, timeout=1)
        for status in ("FAILED", "CANCELED", "UNKNOWN"):
            self.conn.getresponse.side_effect = [reply(dict(self.task, status=status,
                                                            task_error={"message": self.key}))]
            with self.assertRaises(meshy.MeshError) as error:
                meshy.fetch(self.job)
            self.assertNotIn(self.key, str(error.exception))
        for result in (dict(self.result, expires_at=1), dict(self.result, output={}),
                       dict(self.result, output={"model_urls": {"glb": "https://assets.meshy.ai.invalid/a"}})):
            self.conn.getresponse.side_effect = [reply(result)]
            with self.assertRaises(meshy.MeshError):
                meshy.fetch(self.job)
        for bad in (reply(b"redirect", 302), reply(b"not glb"), reply(glb()[:-4]), reply(glb(True))):
            self.conn.getresponse.side_effect = [reply(self.result), bad]
            with self.assertRaises(meshy.MeshError):
                meshy.fetch(self.job)
        self.assertFalse(self.model.exists())
        self.conn.getresponse.side_effect = [reply(self.result), reply(glb())]
        self.assertTrue(meshy.fetch(self.job).is_file())


if __name__ == "__main__":
    unittest.main()
