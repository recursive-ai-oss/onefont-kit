import tempfile
import unittest
from pathlib import Path

import support  # noqa: F401
from onefont_kit import cases, ops
from onefont_kit.cases import Case
from onefont_kit.sources import bidi_character_test, bidi_test

JUDGE = ops.handlers()["bidi"]

BIDI_TEST = """# comment
@Levels:\tx
@Reorder:\t
LRE; 7
@Levels:\t1 0
@Reorder:\t1 0
R L; 3
@Levels:\t0
@Reorder:\t0
L; 6
"""
BIDI_CHARACTER_TEST = """# comment

05D0 0061;1;1;1 2;1 0
0061 2067;2;0;0 x;0
"""


def read(module, name, text):
    with tempfile.TemporaryDirectory() as d:
        base = Path(d)
        (base / name).write_bytes(text.encode("utf-8"))
        meta = {"suite": "bidi", "prefix": "unicode", "origin": "unicode", "files": name, "refs": ["r"]}
        return module.read(meta, base)


def answer(**kw):
    return dict({"status": "ok", "paragraph_level": 1, "levels": [1, 2], "order": [1, 0]}, **kw)


class ReaderTests(unittest.TestCase):
    def test_bidi_test_lines_become_cases_with_one_request_per_direction(self):
        cs = read(bidi_test, "BidiTest.txt", BIDI_TEST)
        self.assertEqual([c.id for c in cs], ["unicode:BidiTest.txt#4", "unicode:BidiTest.txt#7", "unicode:BidiTest.txt#10"])
        # bitset 7 is all three directions, 3 is auto and left to right, 6 left to right and right to left
        self.assertEqual([[v["direction"] for v in c.variants] for c in cs],
                         [["auto", "ltr", "rtl"], ["auto", "ltr"], ["ltr", "rtl"]])
        self.assertEqual(cs[0].text, "\u202a")
        self.assertEqual(cs[1].text, "\u05d0A")
        self.assertEqual(cs[1].expect, {"levels": [1, 0], "order": [1, 0]})
        self.assertEqual(cs[0].expect["levels"], ["x"])
        self.assertNotIn("paragraph_level", cs[1].expect)

    def test_bidi_character_test_lines(self):
        cs = read(bidi_character_test, "BidiCharacterTest.txt", BIDI_CHARACTER_TEST)
        self.assertEqual([c.id for c in cs], ["unicode:BidiCharacterTest.txt#3", "unicode:BidiCharacterTest.txt#4"])
        self.assertEqual([c.variants[0]["direction"] for c in cs], ["rtl", "auto"])
        self.assertEqual(cs[0].expect, {"paragraph_level": 1, "levels": [1, 2], "order": [1, 0]})
        self.assertEqual(cs[1].expect["levels"], [0, "x"])
        self.assertEqual(cs[1].text, "a\u2067")

    def test_a_line_whose_levels_do_not_match_its_text_is_an_error(self):
        with self.assertRaises(cases.CaseError):
            read(bidi_test, "BidiTest.txt", "@Levels:\t0 0\n@Reorder:\t0 1\nL; 7\n")

    def test_the_vendored_files_load(self):
        cs = cases.load_suite("bidi")
        by_file = {}
        for c in cs:
            by_file.setdefault(c.id.split("#")[0], []).append(c)
        self.assertGreater(len(by_file["unicode:BidiTest.txt"]), 400000)
        self.assertGreater(len(by_file["unicode:BidiCharacterTest.txt"]), 90000)


class JudgeTests(unittest.TestCase):
    CASE = Case(id="x", suite="bidi", origin="own", op="bidi", variants=[{"direction": "rtl"}],
                expect={"paragraph_level": 1, "levels": [1, 2], "order": [1, 0]}, text="\u05d0 1")

    def judge(self, resp):
        return JUDGE.judge(self.CASE, resp, {"direction": "rtl"})

    def test_the_expected_answer_passes_and_every_part_is_compared(self):
        self.assertIsNone(self.judge(answer()))
        self.assertIn("paragraph_level", self.judge(answer(paragraph_level=0)))
        self.assertIn("levels[1]", self.judge(answer(levels=[1, 1])))
        self.assertIn("levels", self.judge(answer(levels=[1])))
        self.assertIn("order[0]", self.judge(answer(order=[0, 1])))

    def test_x_is_not_a_level_and_levels_are_integers(self):
        case = Case(id="x", suite="bidi", origin="own", op="bidi", variants=[{}], text="ab",
                    expect={"levels": ["x", 0], "order": [1]})
        self.assertIsNone(JUDGE.judge(case, answer(levels=["x", 0], order=[1]), {}))
        self.assertTrue(JUDGE.judge(case, answer(levels=[0, 0], order=[1]), {}))
        self.assertTrue(JUDGE.judge(case, answer(levels=["x", 0.0], order=[1]), {}))
        self.assertTrue(JUDGE.judge(case, answer(levels=["x", False], order=[1]), {}))
        self.assertTrue(JUDGE.judge(case, answer(levels=["x", 0], order=[True]), {}))

    def test_a_case_without_a_paragraph_level_still_needs_a_valid_one(self):
        case = Case(id="x", suite="bidi", origin="own", op="bidi", variants=[{}], text="a",
                    expect={"levels": [0], "order": [0]})
        self.assertIsNone(JUDGE.judge(case, answer(paragraph_level=0, levels=[0], order=[0]), {}))
        self.assertTrue(JUDGE.judge(case, {"status": "ok", "levels": [0], "order": [0]}, {}))

    def test_a_status_other_than_ok_fails(self):
        self.assertIn("error: boom", self.judge({"status": "error", "error": {"category": "other", "message": "boom"}}))
        self.assertIn("crash", self.judge({"status": "crash", "detail": "x"}))


if __name__ == "__main__":
    unittest.main()
