import os
import subprocess
import unittest

import support  # noqa: F401
from onefont_kit import cases, ops
from onefont_kit.cases import ROOT, Case

JUDGE = ops.handlers()["shape"]


def g(gid, cluster, ax, dx=0, dy=0, ay=0):
    return {"gid": gid, "cluster": cluster, "ax": ax, "ay": ay, "dx": dx, "dy": dy}


def case(glyphs):
    return Case(id="t", suite="shape", origin="harfbuzz", op="shape", variants=[{}], expect={"glyphs": glyphs})


def ok(glyphs):
    return {"status": "ok", "glyphs": glyphs}


class ShapeJudgeTests(unittest.TestCase):
    want = [g(5, 0, 600), g(6, 1, 500, dx=10, dy=-3)]

    def judge(self, response):
        return JUDGE.judge(case(self.want), response, {})

    def test_the_expected_answer_passes(self):
        self.assertIsNone(self.judge(ok([dict(x) for x in self.want])))

    def test_every_field_of_every_glyph_is_compared(self):
        for i in (0, 1):
            for field in ("gid", "cluster", "ax", "ay", "dx", "dy"):
                bad = [dict(x) for x in self.want]
                bad[i][field] += 1
                self.assertIn(f"glyph {i} differs", self.judge(ok(bad)) or "", f"{field} of glyph {i}")

    def test_count_order_and_status_matter(self):
        self.assertIn("expected 2 glyphs", self.judge(ok(self.want[:1])))
        self.assertIn("expected 2 glyphs", self.judge(ok(self.want + [g(1, 2, 3)])))
        self.assertIsNotNone(self.judge(ok(self.want[::-1])))
        self.assertIsNotNone(self.judge({"status": "error", "error": {"category": "font", "message": "bad"}}))
        self.assertIsNotNone(self.judge({"status": "unsupported"}))

    def test_malformed_glyphs_are_rejected(self):
        self.assertIn("integer", self.judge(ok([g(5, 0, 600.0), g(6, 1, 500)])) or "")
        self.assertIn("integer", self.judge(ok([g(5, True, 600), g(6, 1, 500)])) or "")
        self.assertIn("exactly", self.judge(ok([{"gid": 5}, g(6, 1, 500)])) or "")

    def test_the_glyph_string_is_hb_shapes_form(self):
        self.assertEqual(JUDGE.glyph_string(self.want), "[5=0+600|6=1@10,-3+500]")


def origin_glyph(*a, codepoint=65, order=0, **kw):
    return dict(g(*a, **kw), codepoint=codepoint, order=order)


class OptionalAdditionTests(unittest.TestCase):
    def judge_origins(self, want, got):
        c = Case(id="t", suite="shape", origin="harfbuzz", op="shape", variants=[{}], expect={"glyphs": want})
        return JUDGE.judge(c, {"status": "ok", "glyphs": got}, {"origins": True})

    def test_origins_are_compared_and_required_when_asked_for(self):
        want = [origin_glyph(5, 0, 600, codepoint=0x93f, order=0), origin_glyph(6, 0, 500, codepoint=0x915, order=1)]
        self.assertIsNone(self.judge_origins(want, [dict(x) for x in want]))
        for field in ("codepoint", "order"):
            bad = [dict(x) for x in want]
            bad[1][field] += 1
            self.assertIn("glyph 1 differs", self.judge_origins(want, bad) or "", field)
        plain = [g(5, 0, 600), g(6, 0, 500)]
        self.assertIn("exactly", self.judge_origins(want, plain) or "")
        c = case([g(5, 0, 600)])
        self.assertIn("exactly", JUDGE.judge(c, ok([origin_glyph(5, 0, 600)]), {}) or "")

    def judge_runs(self, want, got):
        c = Case(id="t", suite="shape", origin="harfbuzz", op="shape", variants=[{}], expect={"runs": want})
        return JUDGE.judge(c, {"status": "ok", "runs": got}, {"runs": []})

    def test_every_run_is_compared_with_its_script_and_glyphs(self):
        want = [{"script": "Arab", "glyphs": [g(5, 0, 600)]}, {"script": "Arab", "glyphs": [g(6, 1, 500)]}]
        copy = lambda: [{"script": r["script"], "glyphs": [dict(x) for x in r["glyphs"]]} for r in want]  # noqa: E731
        self.assertIsNone(self.judge_runs(want, copy()))
        late = copy()
        late[1]["script"] = "Latn"
        self.assertIn("run 1: shaped as script 'Latn'", self.judge_runs(want, late))
        none = copy()
        none[1]["script"] = None
        self.assertIn("expected 'Arab'", self.judge_runs(want, none))
        moved = copy()
        moved[1]["glyphs"][0]["cluster"] = 0
        self.assertIn("run 1: glyph 0 differs", self.judge_runs(want, moved))
        self.assertIn("expected 2 runs", self.judge_runs(want, copy()[:1]))
        self.assertIn("runs is not", self.judge_runs(want, [{"glyphs": []}]))
        self.assertIn("runs is not", self.judge_runs(want, None) or "")


class ShapeCasesTests(unittest.TestCase):
    def test_every_case_loads_and_its_text_is_kept_byte_for_byte(self):
        cs = cases.load_suite("shape")
        self.assertGreater(len(cs), 200)
        for c in cs:
            self.assertEqual(c.op, "shape")
            if "robust" in c.expect:   # judged on survival alone (tests/test_robust.py)
                continue
            self.assertEqual(c.origin, "harfbuzz")
            self.assertEqual(len(c.fonts), 1, c.id)
            self.assertEqual(c.provenance["harfbuzz"], "15.0.0", c.id)
            raw = (ROOT / c.where / "text.txt").read_bytes()
            self.assertEqual(raw, c.text.encode("utf-8"), c.id)
            lists = [r["glyphs"] for r in c.expect["runs"]] if "runs" in c.expect else [c.expect["glyphs"]]
            fields = set(JUDGE.FIELDS) | (set(JUDGE.ORIGIN_FIELDS) if c.variants[0].get("origins") else set())
            for glyphs in lists:
                for glyph in glyphs:
                    self.assertEqual(set(glyph), fields, c.id)
                    # clusters are code point indices into the whole text
                    self.assertTrue(0 <= glyph["cluster"] < max(1, len(c.text)), c.id)

    @unittest.skipUnless(os.environ.get("KIT_RECORD_PYTHON"),
                         "KIT_RECORD_PYTHON is not set: point it at a Python with uharfbuzz to check the recorded cases")
    def test_the_recorded_expectations_can_be_derived_again(self):
        r = subprocess.run([os.environ["KIT_RECORD_PYTHON"], str(ROOT / "tools" / "record" / "shape.py"), "--check"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
