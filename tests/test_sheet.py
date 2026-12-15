from contextlib import redirect_stderr
from io import StringIO
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image


sys.path.insert(0, str(Path(__file__).absolute().parents[1] / "scripts"))
import sheet


class SheetTests(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.source = Path(home.name) / "private name.png"
        self.job = Path(home.name) / "case with spaces"
        photo = Image.new("RGBA", (4, 2), (0, 0, 0, 0))
        photo.putpixel((0, 0), (32, 64, 96, 255))
        exif = Image.Exif()
        exif[274] = 6  # rotate 90 degrees clockwise
        exif[315] = "private author"
        photo.save(self.source, exif=exif)
        sheet.init(self.job, self.source)
        self.strip = Path(home.name) / "test.png"
        pixels = Image.new("RGB", (11, 3))
        for x in range(11):
            for y in range(3):
                pixels.putpixel((x, y), (x, y, 20))
        pixels.save(self.strip)

    def test_exif_alpha_and_privacy(self):
        with Image.open(self.job / "input.png") as image:
            self.assertEqual(image.size, (2, 4))
            self.assertEqual(image.getpixel((1, 0)), (32, 64, 96))
            self.assertEqual(image.getpixel((1, 1)), (255, 255, 255))
            self.assertEqual(image.info, {})
        prompt = (self.job / "prompt.txt").read_text(encoding="utf-8")
        self.assertIn("input.png", prompt)
        self.assertNotIn(self.source.name, prompt)
        self.assertNotIn("{{String1}}", prompt)
        self.assertLess(prompt.index("1. Smile"), prompt.index("2. Close"))
        self.assertLess(prompt.index("2. Close"), prompt.index("3. Open"))
        with self.assertRaises(ValueError):
            sheet.init(self.job, self.strip)

    def test_pixel_preserving_split_and_review_order(self):
        for cuts, widths in ((None, [4, 3, 4]), ((2, 6), [2, 4, 5])):
            sheet.split(self.job, sheet=self.strip, cuts=cuts)
            files = {key: self.job / "references" / f"{key}.png" for key in sheet.POSES}
            x = 0
            with Image.open(self.strip) as original:
                for file, width in zip(files.values(), widths):
                    with Image.open(file) as part:
                        self.assertEqual(part.size, (width, 3))
                        self.assertEqual(part.tobytes(), original.crop((x, 0, x+width, 3)).tobytes())
                    x += width
                with Image.open(self.job / "sheet.png") as saved:
                    self.assertEqual(saved.tobytes(), original.tobytes())
        page = (self.job / "review.html").read_text(encoding="utf-8")
        self.assertNotIn("https://", page)
        self.assertNotIn(self.source.name, page)
        for name in sheet.IMAGES:
            self.assertIn(name, page)
        self.assertIn('lang="en"', page)
        self.assertLess(page.index("smile.png"), page.index("closed.png"))
        self.assertLess(page.index("closed.png"), page.index("open.png"))

    def test_init_and_generated_sheet_required(self):
        other = self.job.parent / "landscape"
        with self.assertRaisesRegex(ValueError, "init"):
            sheet.split(other, sheet=self.strip)
        sheet.init(other, self.strip)
        with self.assertRaisesRegex(ValueError, "portrait"):
            sheet.split(other, sheet=self.strip)
        (other / "prompt.txt").unlink()
        with self.assertRaisesRegex(ValueError, "init"):
            sheet.split(other, sheet=self.strip)
        with self.assertRaisesRegex(ValueError, "horizontal"):
            sheet.split(self.job, sheet=self.source)
        repeated = self.job.parent / "same.png"
        Image.new("RGB", (9, 3), "red").save(repeated)
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            sheet.split(self.job, sheet=repeated)
        with self.assertRaises(TypeError):
            sheet.split(self.job, smile=self.strip, closed=self.strip, open=self.strip)
        self.assertFalse((self.job / "review.json").exists())

    def test_cli_rejects_skipping_sheet_or_revision(self):
        revision = sheet.split(self.job, sheet=self.strip)
        for args in (["split", self.job, "--smile", self.strip, "--closed", self.strip, "--open", self.strip],
                     ["approve", self.job, "--default", "closed"],
                     ["approve", self.job, "--default", "open", "--revision", revision]):
            with self.subTest(args=args), redirect_stderr(StringIO()), \
                    patch.object(sys, "argv", ["sheet.py", *map(str, args)]), self.assertRaises(SystemExit) as error:
                sheet.main()
            self.assertEqual(error.exception.code, 2)
            with self.assertRaises(ValueError):
                sheet.require_approval(self.job)

    def test_only_closed_can_be_approved(self):
        revision = sheet.split(self.job, sheet=self.strip)
        for pose in ("smile", "open"):
            with self.assertRaisesRegex(ValueError, "closed"):
                sheet.approve(self.job, pose, revision)
        with self.assertRaises(TypeError):
            sheet.approve(self.job, "closed")
        with self.assertRaises(ValueError):
            sheet.approve(self.job, "closed", None)
        self.assertFalse((self.job / "approval.json").exists())

    def test_review_staleness_and_resubmission(self):
        for file in (*sheet.IMAGES, "prompt.txt", "review.html", "review.json"):
            revision = sheet.split(self.job, sheet=self.strip)
            with self.assertRaises(ValueError):
                sheet.require_approval(self.job)
            selected = sheet.approve(self.job, "closed", revision)
            self.assertEqual(selected, self.job.absolute() / "references" / "closed.png")
            target = self.job / file
            original = target.read_bytes()
            target.write_bytes(original + b" ")
            with self.assertRaises(ValueError):
                sheet.require_approval(self.job)
            target.write_bytes(original)
        # A repeat split always needs a new decision, including an identical image.
        repeated = sheet.split(self.job, sheet=self.strip)
        self.assertNotEqual(revision, repeated)
        with self.assertRaises(ValueError):
            sheet.require_approval(self.job)
        with self.assertRaises(ValueError):
            sheet.approve(self.job, "closed", revision)
        updated = sheet.split(self.job, sheet=self.strip, cuts=(2, 7))
        with self.assertRaises(ValueError):
            sheet.approve(self.job, "closed", repeated)
        self.assertEqual(sheet.approve(self.job, "closed", updated).name, "closed.png")
        record = self.job / "approval.json"
        modified = json.loads(record.read_bytes())
        modified["default"] = "../input"
        record.write_text(json.dumps(modified))
        with self.assertRaises(ValueError):
            sheet.require_approval(self.job)

    def test_invalid_revision_preserves_current_set(self):
        revision = sheet.split(self.job, sheet=self.strip)
        approved = sheet.approve(self.job, "closed", revision)
        for args in ({"sheet": self.strip, "cuts": (4, 4)}, {"sheet": self.source}):
            with self.assertRaises(ValueError):
                sheet.split(self.job, **args)
            self.assertEqual(sheet.require_approval(self.job), approved)


if __name__ == "__main__":
    unittest.main()
