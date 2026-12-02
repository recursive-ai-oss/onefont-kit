import tempfile
import unittest
from pathlib import Path

import support  # noqa: F401
from onefont_kit import cases, ops
from onefont_kit.cases import Case
from onefont_kit.sources import break_test

JUDGE = ops.handlers()["segment"]

FILE = """# header

\u00f7 0041 \u00d7 0308 \u00f7 0042 \u00f7\t# \u00f7 [0.2] LATIN CAPITAL LETTER A (ALetter) \u00d7 [4.0] ...
\u00d7 1F1E6 \u00f7 1F1E7 \u00d7
"""


def read(kind, name, text):
    with tempfile.TemporaryDirectory() as d:
        base = Path(d)
        (base / name).write_bytes(text.encode("utf-8"))
        meta = {"suite": "segment", "prefix": "unicode", "origin": "unicode", "kind": kind, "files": name, "refs": ["r"]}
        return break_test.read(meta, base)


class ReaderTests(unittest.TestCase):
    def test_a_line_gives_its_text_and_the_positions_of_its_division_marks(self):
        cs = read("word", "WordBreakTest.txt", FILE)
        self.assertEqual([c.id for c in cs], ["unicode:WordBreakTest.txt#3", "unicode:WordBreakTest.txt#4"])
        self.assertEqual(cs[0].text, "A\u0308B")
        self.assertEqual(cs[0].expect, {"breaks": [0, 2, 3]})
        self.assertEqual(cs[0].variants, [{"kind": "word"}])
        # Positions count code points: U+1F1E7 is one, not two UTF-16 units.
        self.assertEqual(cs[1].text, "\U0001F1E6\U0001F1E7")
        self.assertEqual(cs[1].expect, {"breaks": [1]})

    def test_marks_must_alternate_with_code_points(self):
        for bad in ("\u00f7 0041 \u00f7 0042\n", "0041 \u00f7\n", "\u00f7 0041 x\n", "\u00f7 41 \u00f7\n", "\u00f7 00zz \u00f7\n"):
            with self.assertRaises(cases.CaseError, msg=bad):
                read("line", "LineBreakTest.txt", bad)

    def test_an_unknown_kind_is_an_error(self):
        with self.assertRaises(cases.CaseError):
            read("paragraph", "X.txt", FILE)

    def test_the_vendored_files_load_in_full(self):
        by_file = {}
        for c in cases.load_suite("segment"):
            by_file.setdefault(c.id.split("#")[0], []).append(c)
        self.assertEqual({k: len(v) for k, v in by_file.items() if k.startswith("unicode:")}, {
            "unicode:LineBreakTest.txt": 19338, "unicode:GraphemeBreakTest.txt": 766,
            "unicode:WordBreakTest.txt": 1944, "unicode:SentenceBreakTest.txt": 512})
        for c in by_file["unicode:LineBreakTest.txt"]:
            self.assertNotIn(0, c.expect["breaks"])  # LB2: never a break at the start
            self.assertEqual(c.expect["breaks"][-1], len(c.text))  # LB3: always a break at the end
        for name in ("Grapheme", "Word", "Sentence"):
            for c in by_file[f"unicode:{name}BreakTest.txt"]:
                self.assertEqual(c.expect["breaks"][0], 0)  # the start and the end are boundaries
                self.assertEqual(c.expect["breaks"][-1], len(c.text))


class JudgeTests(unittest.TestCase):
    CASE = Case(id="x", suite="segment", origin="own", op="segment", variants=[{"kind": "line"}],
                expect={"breaks": [2, 3]}, text="ab\n")
    MAND = Case(id="y", suite="segment", origin="own", op="segment", variants=[{"kind": "line", "mandatory": True}],
                expect={"breaks": [2, 3], "mandatory": [3]}, text="ab\n")

    def judge(self, case, **kw):
        return JUDGE.judge(case, dict({"status": "ok", "breaks": [2, 3]}, **kw), {})

    def test_the_expected_answer_passes_and_every_position_is_compared(self):
        self.assertIsNone(self.judge(self.CASE))
        self.assertIn("unexpected [1]", self.judge(self.CASE, breaks=[1, 2, 3]))
        self.assertIn("missing [2]", self.judge(self.CASE, breaks=[3]))
        self.assertTrue(self.judge(self.CASE, breaks=[2, 4]))  # beyond the end
        self.assertTrue(self.judge(self.CASE, breaks=[3, 2]))  # not increasing
        self.assertTrue(self.judge(self.CASE, breaks=[2.0, 3]))
        self.assertTrue(self.judge(self.CASE, breaks=[True, 3]))
        self.assertTrue(JUDGE.judge(self.CASE, {"status": "ok"}, {}))

    def test_mandatory_is_compared_when_the_case_states_it(self):
        self.assertIsNone(self.judge(self.MAND, mandatory=[3]))
        self.assertIn("mandatory: expected [3]", self.judge(self.MAND, mandatory=[2, 3]))
        self.assertIn("does not say", self.judge(self.MAND))
        self.assertTrue(self.judge(self.MAND, mandatory=[3, 3]))
        # A case that does not state it ignores a list the answer volunteers.
        self.assertIsNone(self.judge(self.CASE, mandatory=[3]))

    def test_a_status_other_than_ok_fails(self):
        self.assertIn("unsupported", JUDGE.judge(self.CASE, {"status": "unsupported", "detail": "d"}, {}))


class NextTests(unittest.TestCase):
    def test_a_walk_over_a_line_asks_every_break_and_expects_the_next_one(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            (base / "WordBreakTest.txt").write_bytes(FILE.encode("utf-8"))
            meta = {"suite": "segment", "prefix": "unicode-next", "origin": "unicode", "kind": "word", "after": "boundaries",
                    "files": "WordBreakTest.txt", "refs": ["r"]}
            cs = break_test.read(meta, base)
        # ÄB has breaks 0, 2, 3 (code point positions).
        self.assertEqual(cs[0].id, "unicode-next:WordBreakTest.txt#3")
        self.assertEqual([v["after"] for v in cs[0].variants], [0, 2, 3])
        self.assertEqual(cs[0].expect, {"next": {"0": 2, "2": 3, "3": 3}})

    def test_the_judge_compares_the_next_break_for_the_index_asked(self):
        c = Case(id="x", suite="segment", origin="own", op="segment", variants=[{"kind": "word", "after": 0}],
                 expect={"next": {"0": 2, "2": 3}}, text="abc")
        ok = {"status": "ok", "next": 2}
        self.assertIsNone(JUDGE.judge(c, ok, {"kind": "word", "after": 0}))
        self.assertIn("expected 2, got 3", JUDGE.judge(c, {"status": "ok", "next": 3}, {"kind": "word", "after": 0}))
        self.assertTrue(JUDGE.judge(c, {"status": "ok", "next": None}, {"kind": "word", "after": 0}))
        self.assertTrue(JUDGE.judge(c, {"status": "ok", "breaks": [2]}, {"kind": "word", "after": 0}))

    def test_the_vendored_word_and_sentence_files_load_as_walks(self):
        cs = [c for c in cases.load_suite("segment") if c.id.startswith("unicode-next:")]
        self.assertEqual(len(cs), 1944 + 512)
        for c in cs:
            self.assertEqual(max(c.expect["next"].values()), len(c.text))

    def test_own_mandatory_cases_agree_with_the_rules(self):
        for c in cases.load_suite("segment"):
            if c.id.startswith("own:segment/line/mandatory/"):
                hard = [i + 1 for i, ch in enumerate(c.text) if ch in "\n\x0b\x0c\x85\u2028\u2029"
                        or (ch == "\r" and c.text[i + 1:i + 2] != "\n")]
                self.assertEqual(c.expect["mandatory"], hard, c.id)


if __name__ == "__main__":
    unittest.main()
