import os
import subprocess
import sys
import unittest

import support  # noqa: F401
from onefont_kit import cases, ops
from onefont_kit.cases import ROOT, Case

JUDGE = ops.handlers()["fallback"]
THREE = [{"path": "a", "face": 0}] * 3


def case(runs, text="abcde", fonts=THREE):
    return Case(id="x", suite="fallback", origin="own", op="fallback", variants=[{}], expect={"runs": runs},
                text=text, fonts=fonts)


def answer(runs):
    return {"status": "ok", "runs": runs}


class JudgeTests(unittest.TestCase):
    WANT = [[0, 2, 0], [2, 5, 1]]

    def judge(self, runs):
        return JUDGE.judge(case(self.WANT), answer(runs), {})

    def test_the_expected_runs_pass_and_every_triple_is_compared(self):
        self.assertIsNone(self.judge(self.WANT))
        self.assertIn("runs[0]", self.judge([[0, 2, 1], [2, 5, 0]]))
        self.assertIn("runs[1]", self.judge([[0, 2, 0], [2, 5, 2]]))
        self.assertIn("runs[0]", self.judge([[0, 3, 0], [3, 5, 1]]))
        self.assertIn("runs[1]", self.judge([[0, 2, 0], [2, 4, 1], [4, 5, 2]]))

    def test_runs_must_tile_the_text_with_distinct_neighbours_and_known_fonts(self):
        for bad in ([[0, 2, 0], [3, 5, 1]], [[0, 2, 0], [1, 5, 1]], [[0, 4, 0]], [[0, 2, 0], [2, 6, 1]],
                    [[0, 0, 0], [0, 5, 1]], [[0, 2, 0], [2, 3, 1], [3, 5, 1]], [[0, 5, 3]], [[0, 5, -1]],
                    [[0, 5.0, 1]], [[0, 5, True]], [[0, 5]], "runs", None):
            self.assertTrue(JUDGE.judge(case([[0, 5, 0]]), answer(bad), {}), bad)
        self.assertTrue(JUDGE.judge(case([[0, 5, 0]]), {"status": "ok"}, {}))

    def test_empty_text_has_no_runs(self):
        self.assertIsNone(JUDGE.judge(case([], text=""), answer([]), {}))
        self.assertTrue(JUDGE.judge(case([], text=""), answer([[0, 0, 0]]), {}))

    def test_a_status_other_than_ok_fails(self):
        self.assertIn("crash", self.judge_status({"status": "crash", "detail": "x"}))

    def judge_status(self, r):
        return JUDGE.judge(case(self.WANT), r, {})


class SuiteTests(unittest.TestCase):
    def test_the_committed_cases_are_well_formed(self):
        cs = cases.load_suite("fallback")
        self.assertGreaterEqual(len(cs), 20)
        for c in cs:
            if "robust" in c.expect:
                continue
            full = dict(answer(c.expect["runs"]))
            if "run_glyphs" in c.expect:
                full["run_glyphs"] = c.expect["run_glyphs"]
                self.assertIn("fallback-shape", c.requires, c.id)
            self.assertEqual(JUDGE.judge(c, full, {}), None, c.id)
            self.assertEqual(c.provenance["harfbuzz"][:2], "15", c.id)
        shaped = [c for c in cs if "run_glyphs" in c.expect]
        self.assertGreaterEqual(len(shaped), 10)
        c = shaped[0]
        wrong = dict(answer(c.expect["runs"]), run_glyphs=[[dict(g, ax=g["ax"] + 1) for g in r] for r in c.expect["run_glyphs"]])
        self.assertIn("differs", JUDGE.judge(c, wrong, {}) or "")
        self.assertIn("run_glyphs", JUDGE.judge(c, answer(c.expect["runs"]), {}) or "")
        # A collection face and an astral character are in the suite.
        self.assertTrue(any(f["face"] == 1 for c in cs for f in c.fonts))
        self.assertTrue(any(ord(ch) > 0xFFFF for c in cs for ch in c.text))

    @unittest.skipUnless(os.environ.get("KIT_RECORD_PYTHON"),
                         "KIT_RECORD_PYTHON is not set: point it at a Python with uharfbuzz to check the recorded cases")
    def test_the_cases_are_what_the_recorder_makes(self):
        r = subprocess.run([os.environ["KIT_RECORD_PYTHON"], str(ROOT / "tools" / "record" / "fallback.py"), "--check"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
