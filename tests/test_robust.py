import os
import subprocess
import sys
import unittest

import support  # noqa: F401
from onefont_kit import cases, ops
from onefont_kit.cases import ROOT, Case

HANDLERS = ops.handlers()
GLYPH = {"gid": 1, "cluster": 0, "ax": 600, "ay": 0, "dx": 0, "dy": 0}


def case(op, **kw):
    return Case(id="t", suite=op, origin="own", op=op, variants=[{}], expect={"robust": True}, **kw)


def err(category):
    return {"status": "error", "error": {"category": category, "message": "m"}}


class RobustJudgeTests(unittest.TestCase):
    def shape(self, response):
        return HANDLERS["shape"].judge(case("shape"), response, {})

    def fallback(self, response):
        return HANDLERS["fallback"].judge(case("fallback", text="ab", fonts=[{"path": "a", "face": 0}]), response, {})

    def test_shape_takes_any_well_formed_answer_or_a_clean_refusal(self):
        self.assertIsNone(self.shape({"status": "ok", "glyphs": []}))
        self.assertIsNone(self.shape({"status": "ok", "glyphs": [GLYPH]}))
        for category in ("invalid-font", "limit", "unsupported-format", "unsupported-variations"):
            self.assertIsNone(self.shape(err(category)), category)

    def test_shape_fails_a_crash_a_decline_a_stray_category_and_a_malformed_answer(self):
        self.assertIn("crash", self.shape({"status": "crash", "detail": "StackOverflow"}))
        self.assertTrue(self.shape({"status": "unsupported", "reason": "x"}))
        self.assertTrue(self.shape(err("other")))
        self.assertTrue(self.shape(err("face-index-out-of-range")))
        self.assertTrue(self.shape({"status": "error"}))
        self.assertTrue(self.shape({"status": "ok"}))
        self.assertTrue(self.shape({"status": "ok", "glyphs": [dict(GLYPH, gid=1.5)]}))
        self.assertTrue(self.shape({"status": "ok", "glyphs": [{"gid": 1}]}))

    def test_a_case_with_glyphs_still_gets_the_full_comparison_and_no_refusal_passes_it(self):
        c = Case(id="t", suite="shape", origin="own", op="shape", variants=[{}], expect={"glyphs": [GLYPH]})
        judge = HANDLERS["shape"].judge
        self.assertIsNone(judge(c, {"status": "ok", "glyphs": [GLYPH]}, {}))
        self.assertTrue(judge(c, {"status": "ok", "glyphs": []}, {}))
        self.assertTrue(judge(c, err("limit"), {}))

    def test_fallback_takes_runs_that_tile_the_text_or_a_refusal(self):
        self.assertIsNone(self.fallback({"status": "ok", "runs": [[0, 2, 0]]}))
        self.assertIsNone(self.fallback(err("limit")))
        self.assertIsNone(self.fallback(err("invalid-font")))
        self.assertTrue(self.fallback({"status": "ok", "runs": [[0, 1, 0]]}))
        self.assertTrue(self.fallback({"status": "crash", "detail": "x"}))
        self.assertTrue(self.fallback(err("other")))

    def test_parse_accepts_limit_as_a_refusal(self):
        judge = HANDLERS["parse"].judge
        self.assertIsNone(judge(case("parse"), err("limit"), {"queries": {}}))
        self.assertTrue(judge(case("parse"), err("other"), {"queries": {}}))


class SuiteTests(unittest.TestCase):
    def test_every_robust_case_loads_and_asks_only_for_survival(self):
        found = 0
        for suite in ("shape", "parse", "fallback"):
            for c in cases.load_suite(suite):
                if "/robust/" not in c.id:
                    continue
                found += 1
                self.assertEqual(c.expect, {"robust": True}, c.id)
                self.assertTrue(c.fonts, c.id)
        self.assertGreater(found, 300)

    def test_the_cases_and_fonts_are_what_the_recorder_makes(self):
        r = subprocess.run([sys.executable, str(ROOT / "tools" / "record" / "robust.py"), "--check"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_the_layout_fonts_have_the_tables_the_cases_name(self):
        sys.path.insert(0, str(ROOT / "tools" / "record"))
        import sfnt
        tables = sfnt.read_tables((ROOT / "fonts" / "robust" / "layout-undamaged-control.ttf").read_bytes())
        self.assertTrue({"GSUB", "GPOS", "GDEF", "cmap", "glyf", "head"} <= set(tables))
        cff = sfnt.read_tables((ROOT / "fonts" / "robust" / "cff-limits.otf").read_bytes())
        self.assertIn("CFF ", cff)


if __name__ == "__main__":
    unittest.main()
