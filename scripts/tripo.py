"""Optional Tripo V3 adapter. Plan offline, submit once with consent, resume by task ID."""
import argparse
from contextlib import closing
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import struct
import tempfile
import time
from urllib.parse import urlsplit

from sheet import require_approval


API = "openapi.tripo3d.ai"
MODEL = "v3.1-20260211"
MAX_IMAGE = 20_000_000
MAX_GLB = 1024**3
MAX_REPLY = 1024**2


class TripoError(Exception):
    """Messages safe to print without echoing credentials or signed URLs."""


def _key():
    key = os.environ.get("TRIPO_API_KEY", "").strip()
    if not key or not key.isascii() or not key.isprintable():
        raise TripoError("Set TRIPO_API_KEY privately in the local environment.")
    return key


def _request(path, payload=None, content_type="application/json", timeout=60):
    headers = {"Authorization": "Bearer " + _key()}
    if payload is not None:
        headers["Content-Type"] = content_type
    # No redirects or transport-level POST retries. Never log the response body.
    with closing(http.client.HTTPSConnection(API, timeout=timeout)) as conn:
        conn.request("POST" if payload is not None else "GET", "/v3/" + path, payload, headers)
        response = conn.getresponse()
        if not 200 <= response.status < 300:
            raise TripoError(f"Tripo request failed (HTTP {response.status}).")
        reply = json.loads(response.read(MAX_REPLY + 1))
    if not isinstance(reply, dict) or reply.get("code") != 0 or not isinstance(reply.get("data"), dict):
        raise TripoError("Tripo did not return a successful API response.")
    return reply["data"]


def _approved(job):
    try:
        path = require_approval(job)
    except ValueError as exc:
        raise TripoError("Missing or stale approval. Review the current three expressions first.") from exc
    if path.stat().st_size > MAX_IMAGE:
        raise TripoError("Default PNG exceeds 20 MB. Prepare a smaller version and request review.")
    data = path.read_bytes()
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise TripoError("Expected a PNG from the sheet workflow.")
    return path.name, data, hashlib.sha256(data).hexdigest()


def _task_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value):
        raise TripoError("Missing or invalid Tripo task ID.")
    return value


def _save(path, record):
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        staged = Path(tmp) / "state.json"
        staged.write_text(json.dumps(record) + "\n", encoding="utf-8")
        staged.replace(path)


def submit(job, consent):
    name, png, digest = _approved(job)
    if consent != digest:
        raise TripoError("Consent does not match the current default image. Review plan again.")
    if (job / "initial.glb").exists():
        raise TripoError("A local initial.glb already exists.")
    _key()
    state = job / "tripo.json"
    record = {"image": name, "sha256": digest, "model": MODEL, "phase": "uploading"}
    # Reserve before either request, including across parallel invocations.
    try:
        with state.open("x", encoding="utf-8") as stream:
            json.dump(record, stream)
    except FileExistsError:
        raise TripoError("This job already has a Tripo attempt. Use fetch or check Tripo history.") from None

    boundary = secrets.token_hex(24)
    payload = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
               'filename="head.png"\r\nContent-Type: image/png\r\n\r\n').encode()
    payload += png + f"\r\n--{boundary}--\r\n".encode()
    uploaded = _request("files", payload, "multipart/form-data; boundary=" + boundary)
    token = uploaded.get("file_token")
    if not isinstance(token, str) or not token:
        raise TripoError("Upload returned no file token. Generation was not requested.")
    options = {"input": token, "model": MODEL, "texture": True, "pbr": True,
               "orientation": "align_image", "texture_alignment": "original_image",
               "enable_image_autofix": False}
    # If the connection drops after the server accepted our POST, never resubmit.
    record["phase"] = "submitting"
    _save(state, record)
    created = _request("generation/image-to-model", json.dumps(options).encode())
    record.update(phase="submitted", task_id=_task_id(created.get("task_id")))
    _save(state, record)
    return record["task_id"]


def _validate_glb(path):
    """Reject truncated responses, HTML and models with external file references."""
    size = path.stat().st_size
    with path.open("rb") as stream:
        if size < 28 or stream.read(12) != struct.pack("<4sII", b"glTF", 2, size):
            raise TripoError("Expected a complete GLB 2.0 file.")
        count, kind = struct.unpack("<I4s", stream.read(8))
        if kind != b"JSON" or count % 4 or count > min(size - 28, 32 * 1024**2):
            raise TripoError("Invalid GLB JSON chunk.")
        doc = json.loads(stream.read(count))
        if not isinstance(doc, dict) or not doc.get("meshes") or not doc.get("buffers"):
            raise TripoError("GLB has no mesh or buffers.")
        for key in ("buffers", "images"):
            for item in doc.get(key, []):
                if not isinstance(item, dict) or "uri" in item:
                    raise TripoError("Expected a self-contained GLB with embedded buffers and textures.")
        length, kind = struct.unpack("<I4s", stream.read(8))
        if kind != b"BIN\0" or length % 4 or not length or stream.tell() + length != size:
            raise TripoError("Invalid GLB binary chunk.")


def _download(url, job):
    if not isinstance(url, str):
        raise TripoError("The completed task returned no model URL.")
    link = urlsplit(url)
    host = link.hostname or ""
    if (link.scheme != "https" or link.username is not None or link.port not in (None, 443)
            or not re.fullmatch(r"[A-Za-z0-9.-]+", host)
            or not host.endswith((".tripo3d.ai", ".amazonaws.com", ".cloudfront.net", ".aliyuncs.com"))):
        raise TripoError("Unrecognized download host. Check the task and download manually.")
    dest = job / "initial.glb"
    with tempfile.TemporaryDirectory(dir=job) as tmp:
        staged = Path(tmp) / "download.glb"
        # A presigned download never receives the API credential, even on the same domain.
        with closing(http.client.HTTPSConnection(host, timeout=90)) as conn:
            conn.request("GET", link.path + ("?" + link.query if link.query else ""))
            response = conn.getresponse()
            if response.status != 200:
                raise TripoError(f"Download failed (HTTP {response.status}). Use fetch for a fresh URL.")
            with staged.open("xb") as out:
                while chunk := response.read(1024**2):
                    if out.tell() + len(chunk) > MAX_GLB:
                        raise TripoError("Download exceeds the 1 GiB local safety limit.")
                    out.write(chunk)
        _validate_glb(staged)
        # Both operations are atomic and refuse to overwrite a concurrent result.
        # Windows rename already has that behavior and works without hard-link rights.
        if os.name == "nt":
            staged.rename(dest)
        else:
            os.link(staged, dest)
    return dest


def fetch(job, timeout=900, task_id=None):
    name, _, digest = _approved(job)
    state = job / "tripo.json"
    if not state.is_file():
        raise TripoError("No Tripo submission record for this job.")
    record = json.loads(state.read_bytes())
    if record.get("image") != name or record.get("sha256") != digest:
        raise TripoError("The approved default differs from the submitted image.")
    if (job / "initial.glb").exists():
        raise TripoError("The existing initial.glb will not be overwritten.")
    if task_id and (record.get("phase") != "submitting" or record.get("task_id")):
        raise TripoError("Manual task ID recovery is only for a lost submit response.")
    current = _task_id(task_id or record.get("task_id"))
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        info = _request("tasks/" + current, timeout=min(30, max(1, end - time.monotonic())))
        if info.get("task_id") != current or info.get("type") != "image_to_model":
            raise TripoError("Mismatched task ID or type.")
        if task_id:
            record.update(task_id=current, phase="submitted")
            _save(state, record)
            task_id = None
        status = info.get("status")
        if info.get("files_expired") or status in ("failed", "cancelled", "expired", "banned"):
            raise TripoError("Tripo task failed, was cancelled or expired. Check the existing task.")
        if status == "success":
            output = info.get("output") or {}
            return _download(output.get("model_url"), job)
        time.sleep(max(0, min(5, end - time.monotonic())))
    raise TripoError("Polling timed out. Run fetch again to resume the same task.")


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="action", required=True)
    for name in ("plan", "submit", "fetch"):
        sub = commands.add_parser(name)
        sub.add_argument("job", type=Path)
        if name == "submit":
            sub.add_argument("--consent-upload-and-charge", required=True, metavar="IMAGE_SHA256")
        if name == "fetch":
            sub.add_argument("--timeout", default=900, type=int, help="Polling time in seconds")
            sub.add_argument("--task-id", help="Recover a lost submit response from verified task history")
    args = cli.parse_args(argv)
    try:
        if args.action == "plan":
            name, png, digest = _approved(args.job)
            print(f"Tripo {MODEL} | {name} | {len(png)} bytes | SHA-256 {digest}")
            print("Offline plan only. Uploading this face to Tripo and creating a model may incur fees.")
        elif args.action == "submit":
            print("Task", submit(args.job, args.consent_upload_and_charge))
        else:
            if not 1 <= args.timeout <= 3600:
                raise TripoError("Choose a polling timeout between 1 and 3600 seconds.")
            print(fetch(args.job, args.timeout, args.task_id))
    except TripoError as error:
        cli.error(str(error))
    except (OSError, ValueError, TypeError, AttributeError, http.client.HTTPException):
        # Do not expose provider responses, signed URLs or request headers.
        cli.error("Check the approved image, job files and network. If a submit was interrupted, "
                  "consult Tripo history before doing anything else.")


if __name__ == "__main__":
    main()
