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
            for glyph in c.expect["glyphs"]:
                self.assertEqual(set(glyph), set(JUDGE.FIELDS), c.id)
            # clusters are code point indices into the text
            self.assertTrue(all(0 <= x["cluster"] < max(1, len(c.text)) for x in c.expect["glyphs"]), c.id)

    @unittest.skipUnless(os.environ.get("KIT_RECORD_PYTHON"),
                         "KIT_RECORD_PYTHON is not set: point it at a Python with uharfbuzz to check the recorded cases")
    def test_the_recorded_expectations_can_be_derived_again(self):
        r = subprocess.run([os.environ["KIT_RECORD_PYTHON"], str(ROOT / "tools" / "record" / "shape.py"), "--check"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
