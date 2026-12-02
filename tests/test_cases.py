import json
import tempfile
import unittest
from pathlib import Path

import support  # noqa: F401
from onefont_kit import cases


def write_case(root: Path, operation: dict, name="c1"):
    d = root / name
    d.mkdir()
    (d / "case.json").write_text(json.dumps({
        "id": f"own:bidi/{name}", "suite": "bidi", "origin": "own", "refs": ["r"],
        "operation": dict({"type": "bidi", "args": {"direction": "auto"}}, **operation),
        "expect": {"levels": [0], "order": [0]}}))
    return d


class CaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.fonts = self.root / "fonts"
        self.fonts.mkdir()
        (self.fonts / "a.ttf").write_bytes(b"x")
        self.old = cases.FONTS
        cases.FONTS = self.fonts

    def tearDown(self):
        cases.FONTS = self.old
        self.tmp.cleanup()

    def case(self, operation):
        d = write_case(self.root, operation, name=f"c{len(list(self.root.iterdir()))}")
        old_root, cases.ROOT = cases.ROOT, self.root
        try:
            return cases.load_case_dir(d)
        finally:
            cases.ROOT = old_root

    def test_a_text_file_keeps_its_bom_joiners_and_trailing_space(self):
        d = write_case(self.root, {"text": {"file": "t.txt"}}, "bom")
        raw = "\ufeffa\u200d\u05d0 \r\n".encode("utf-8")
        (d / "t.txt").write_bytes(raw)
        old_root, cases.ROOT = cases.ROOT, self.root
        try:
            c = cases.load_case_dir(d)
        finally:
            cases.ROOT = old_root
        self.assertEqual(c.text.encode("utf-8"), raw)

    def test_codepoints_allow_a_lone_surrogate_and_are_range_checked(self):
        self.assertEqual(self.case({"codepoints": [0x61, 0xD800]}).text, "a\ud800")
        with self.assertRaises(cases.CaseError):
            self.case({"codepoints": [0x110000]})
        with self.assertRaises(cases.CaseError):
            self.case({"text": "a", "codepoints": [0x61]})

    def test_a_font_is_a_path_under_fonts_and_a_face_index(self):
        self.assertEqual(self.case({"fonts": [{"path": "a.ttf", "face": 1}]}).fonts, [{"path": "a.ttf", "face": 1}])
        self.assertEqual(self.case({"fonts": [{"path": "a.ttf"}]}).fonts, [{"path": "a.ttf", "face": 0}])
        for bad in ({"path": "missing.ttf"}, {"path": "../a.ttf"}, {"path": "/etc/passwd"},
                    {"path": "a.ttf", "face": -1}, {"path": "a.ttf", "face": True}, {"path": "a.ttf", "x": 1}):
            with self.assertRaises(cases.CaseError, msg=str(bad)):
                self.case({"fonts": [bad]})


if __name__ == "__main__":
    unittest.main()
