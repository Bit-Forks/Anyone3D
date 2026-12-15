"""Prepare, review and approve a local three-expression reference set.

Image creation belongs to the agent. This script never contacts a service.
Only preparation needs Pillow. Blender may import require_approval directly.
"""

import argparse
import hashlib
import json
from pathlib import Path
import tempfile


POSES = ("smile", "closed", "open")
LABELS = ("微笑", "闭嘴", "张口")
IMAGES = ("input.png", "sheet.png", *(f"references/{key}.png" for key in POSES))
PROMPT = Path(__file__).absolute().parents[1] / "references" / "prompt.md"


def _rgb(source):
    from PIL import Image, ImageOps

    with Image.open(source) as original:
        image = ImageOps.exif_transpose(original).convert("RGBA")
    # Paste onto a fresh canvas to discard EXIF, comments and embedded metadata.
    canvas = Image.new("RGB", image.size, "white")
    canvas.paste(image, mask=image.getchannel("A"))
    return canvas


def _hash(path):
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def _write(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
        file.write((json.dumps(data, indent=2) + "\n").encode())
    Path(file.name).replace(path)


def init(job, image):
    """Start one identity per directory. Revisions use split on that same job."""
    job = Path(job).absolute()
    if any((job / name).exists() for name in (*IMAGES, "prompt.txt", "review.json", "approval.json")):
        raise ValueError("Job already exists. Use split for revisions or choose a new directory.")
    portrait = _rgb(image)
    prompt = PROMPT.read_text(encoding="utf-8").replace("{{String1}}", " input.png ")
    job.mkdir(parents=True, exist_ok=True)
    portrait.save(job / "input.png")
    (job / "prompt.txt").write_text(prompt, encoding="utf-8")
    return job / "prompt.txt"


def _prepare(sheet, cuts, individual):
    from PIL import Image

    if sheet:
        if any(individual):
            raise ValueError("Use --sheet or three individual images, not both.")
        strip = _rgb(sheet)
        width, height = strip.size
        left, right = cuts or (round(width / 3), round(2 * width / 3))
        if not (0 < left < right < width):
            raise ValueError(f"Invalid cuts. Require 0 < X1 < X2 < {width}.")
        edges = (0, left, right, width)
        return strip, [strip.crop((a, 0, b, height)) for a, b in zip(edges, edges[1:])]
    if cuts or not all(individual):
        raise ValueError("Use --sheet FILE [--cuts X1 X2] or supply --smile, --closed and --open.")
    panels = [_rgb(path) for path in individual]
    height = max(part.height for part in panels)
    strip = Image.new("RGB", (sum(part.width for part in panels), height), "white")
    x = 0
    for part in panels:
        strip.paste(part, (x, (height - part.height) // 2))
        x += part.width
    return strip, panels


def _page(hashes, panels):
    def preview(name, label):
        url = f"{name}?v={hashes[name][:12]}"
        return f'<a href="{url}"><img src="{url}" alt="{label}"></a>'

    cards = "".join(
        f'<figure>{preview(name, label)}<figcaption>{label}<span>{image.width} × {image.height}</span></figcaption></figure>'
        for name, label, image in zip(IMAGES[2:], LABELS, panels)
    )
    return f"""<!doctype html>
<html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>头模参考图审核</title>
<style>
body{{font:16px/1.6 system-ui,sans-serif;color:#172b31;background:#edf2f2;
      max-width:1280px;margin:auto;padding:3vw}}
header{{display:flex;align-items:center;gap:24px}}
header img{{width:120px;max-height:160px;object-fit:contain}}
h1,p,figure{{margin:0}}
h1{{font-size:clamp(21px,3vw,34px)}}
main{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin:24px 0}}
figure{{background:#fff;border-radius:12px;overflow:hidden}}
main img{{aspect-ratio:1;object-fit:contain}}
main img,details img{{display:block;width:100%}}
figcaption{{font-weight:650;padding:10px 16px}}
span{{float:right;font-size:14px;font-weight:400;color:#485d61}}
summary{{cursor:pointer;margin:18px 0;color:#12645e}}
@media(max-width:700px){{main{{grid-template-columns:1fr}}header{{gap:10px}}header img{{width:72px}}}}
</style>
<header>{preview("input.png", "输入原图")}<div>
<h1>头模参考图审核</h1>
<p>请与原图核对脸型、五官、发型和配饰。检查三张图是否都为正面，眼位和头部尺寸是否一致。</p>
</div></header>
<main>{cards}</main>
<p>点击图片可查看原尺寸。请在对话里确认是否通过，并选出用于初始头模的一张。建议选自然闭嘴。若有问题，请指出表情和需要调整的细节。</p>
<p>审核只确认这组参考图。上传到 Tripo 需单独确认。</p>
<details><summary>查看完整三联图</summary>{preview("sheet.png", "完整表情三联图")}</details>
</html>"""


def split(job, *, sheet=None, cuts=None, smile=None, closed=None, open=None):
    job = Path(job).absolute()
    if not (job / "input.png").is_file():
        raise ValueError("Run init first.")
    strip, panels = _prepare(sheet, cuts, (smile, closed, open))
    # Decode and stage the entire set before invalidating a previous approval.
    with tempfile.TemporaryDirectory(dir=job) as tmp:
        temp = Path(tmp)
        (temp / "references").mkdir()
        for name, image in zip(IMAGES[1:], (strip, *panels)):
            image.save(temp / name)
        hashes = {name: _hash((job if name == "input.png" else temp) / name) for name in IMAGES}
        (temp / "review.html").write_text(_page(hashes, panels), encoding="utf-8")
        hashes["review.html"] = _hash(temp / "review.html")
        _write(temp / "review.json", hashes)
        (job / "references").mkdir(exist_ok=True)
        (job / "approval.json").unlink(missing_ok=True)
        for name in (*IMAGES[1:], "review.html", "review.json"):
            (temp / name).replace(job / name)
    return _hash(job / "review.json")


def _revision(job):
    try:
        expected = (job / "review.json").read_bytes()
        actual = {name: _hash(job / name) for name in (*IMAGES, "review.html")}
        if actual == json.loads(expected):
            return hashlib.sha256(expected).hexdigest()
    except (OSError, ValueError):
        pass
    raise ValueError("Missing or edited references. Run split again and review the new images.")


def approve(job, default, revision=None):
    """Record an explicit user decision after showing all three images."""
    job = Path(job).absolute()
    current = _revision(job)
    if default not in POSES or (revision is not None and current != revision):
        raise ValueError("Unknown default or stale review. Confirm the current set with the user.")
    _write(job / "approval.json", {"default": default, "review_sha256": current,
                                  "image_sha256": _hash(job / "references" / f"{default}.png")})
    return require_approval(job)


def require_approval(job):
    """Return the absolute approved reference path, or raise ValueError."""
    job = Path(job).absolute()
    try:
        decision = json.loads((job / "approval.json").read_bytes())
        default = decision["default"]
        if default in POSES and decision["review_sha256"] == _revision(job):
            path = job / "references" / f"{default}.png"
            if decision["image_sha256"] == _hash(path):
                return path
    except (OSError, KeyError, TypeError, ValueError):
        pass
    raise ValueError("No current user approval. Show review.html and confirm all three references.")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="action", required=True)
    for name in ("init", "split", "revision", "approve", "verify"):
        parser = commands.add_parser(name)
        parser.add_argument("job", type=Path)
        if name == "init":
            parser.add_argument("--image", required=True, type=Path)
        elif name == "split":
            parser.add_argument("--sheet", type=Path)
            parser.add_argument("--cuts", type=int, nargs=2, metavar=("X1", "X2"))
            for pose in POSES:
                parser.add_argument("--" + pose, type=Path)
        elif name == "approve":
            parser.add_argument("--default", required=True, choices=POSES)
            parser.add_argument("--revision", required=True, help="SHA-256 from split for the reviewed set")
    args = cli.parse_args()
    try:
        if args.action == "init":
            print(init(args.job, args.image))
        elif args.action == "split":
            revision = split(args.job, sheet=args.sheet, cuts=args.cuts,
                             smile=args.smile, closed=args.closed, open=args.open)
            print((args.job / "review.html").absolute())
            print(f"Awaiting user review  {revision}")
        elif args.action == "revision":
            print(_revision(args.job))
        elif args.action == "approve":
            print(approve(args.job, args.default, args.revision))
        else:
            print(require_approval(args.job))
    except (OSError, ValueError, ImportError) as error:
        cli.error(str(error))


if __name__ == "__main__":
    main()
