import json
from pathlib import Path
import sys
import tempfile
import unittest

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
        with self.assertRaises(ValueError):
            sheet.init(self.job, self.strip)

    def test_pixel_preserving_split_and_individual_import(self):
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
                sheet.split(self.job, **files)
                with Image.open(self.job / "sheet.png") as rebuilt:
                    self.assertEqual(rebuilt.tobytes(), original.tobytes())
        page = (self.job / "review.html").read_text(encoding="utf-8")
        self.assertNotIn("https://", page)
        self.assertNotIn(self.source.name, page)
        for name in sheet.IMAGES:
            self.assertIn(name, page)

    def test_review_staleness_and_resubmission(self):
        for file in (*sheet.IMAGES, "review.html", "review.json"):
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
        sheet.split(self.job, sheet=self.strip)
        with self.assertRaises(ValueError):
            sheet.require_approval(self.job)
        sheet.split(self.job, sheet=self.strip, cuts=(2, 7))
        with self.assertRaises(ValueError):
            sheet.approve(self.job, "smile", revision)
        self.assertEqual(sheet.approve(self.job, "open").name, "open.png")
        record = self.job / "approval.json"
        modified = json.loads(record.read_bytes())
        modified["default"] = "../input"
        record.write_text(json.dumps(modified))
        with self.assertRaises(ValueError):
            sheet.require_approval(self.job)

    def test_invalid_revision_preserves_current_set(self):
        sheet.split(self.job, sheet=self.strip)
        approved = sheet.approve(self.job, "smile")
        for args in ({"sheet": self.strip, "cuts": (4, 4)}, {"smile": self.source},
                     {"sheet": self.strip, "open": self.source}):
            with self.assertRaises(ValueError):
                sheet.split(self.job, **args)
            self.assertEqual(sheet.require_approval(self.job), approved)


if __name__ == "__main__":
    unittest.main()
