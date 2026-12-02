import hashlib
import re
import unittest

import support  # noqa: F401
from onefont_kit.cases import ROOT


class VendoredDataTests(unittest.TestCase):
    def test_every_vendored_file_has_its_sha256_in_the_source_note_beside_it(self):
        notes = sorted((ROOT / "suites").rglob("SOURCE.md"))
        self.assertTrue(notes)
        for note in notes:
            text = note.read_text("utf-8")
            data = [p for p in note.parent.iterdir()
                    if p.is_file() and p.suffix == ".txt"]
            self.assertTrue(data, f"{note} describes no .txt data file")
            for p in data:
                digest = hashlib.sha256(p.read_bytes()).hexdigest()
                self.assertRegex(text, re.escape(p.name) + r".*" + digest, f"{p}")

    def test_every_font_has_its_sha256_in_fonts_source_and_a_licence_text_beside_it(self):
        fonts = ROOT / "fonts"
        files = [p for p in fonts.rglob("*") if p.suffix.lower() in (".ttf", ".otf", ".ttc", ".woff", ".woff2")]
        note = (fonts / "SOURCE.md").read_text("utf-8")
        for p in files:
            digest = hashlib.sha256(p.read_bytes()).hexdigest()
            self.assertIn(digest, note, f"{p} has no entry in fonts/SOURCE.md")
        if files:
            texts = [q.name for q in fonts.iterdir() if q.name.startswith(("OFL", "LICENSE", "LICENCE"))]
            self.assertTrue(texts, "fonts/ holds no licence text")
            self.assertRegex(note, r"OFL-1\.1|Apache-2\.0")
            for name in re.findall(r"`(synthetic/[^`]+\.(?:ttf|otf))`", note):
                self.assertTrue((fonts / name).is_file(), f"{name} is listed but missing")
            if "CC0-1.0" in note:
                self.assertTrue((fonts / "synthetic" / "LICENSE-CC0.txt").is_file())


if __name__ == "__main__":
    unittest.main()
