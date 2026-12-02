import os
import subprocess
import unittest

import support  # noqa: F401
from onefont_kit import cases
from onefont_kit.cases import ROOT
from onefont_kit.ops import parse

SQUARE = [["M", 0, 0], ["L", 10, 0], ["L", 10, 10], ["L", 0, 10], ["Z"]]


class Case:
    def __init__(self, expect):
        self.expect = expect


def judge(expect, response, queries):
    return parse.judge(Case(expect), response, {"queries": queries})


class OutlineFormTests(unittest.TestCase):
    def canon(self, cmds):
        return parse.canonical_outline(cmds)

    def test_start_point_and_explicit_closing_line_do_not_matter(self):
        rotated = [["M", 10, 10], ["L", 0, 10], ["L", 0, 0], ["L", 10, 0], ["L", 10, 10], ["Z"]]
        self.assertEqual(self.canon(SQUARE), self.canon(rotated))

    def test_a_different_winding_or_point_is_a_different_outline(self):
        reversed_ = [["M", 0, 0], ["L", 0, 10], ["L", 10, 10], ["L", 10, 0], ["Z"]]
        self.assertNotEqual(self.canon(SQUARE), self.canon(reversed_))
        moved = [["M", 0, 0], ["L", 10, 0], ["L", 10, 11], ["L", 0, 10], ["Z"]]
        self.assertNotEqual(self.canon(SQUARE), self.canon(moved))

    def test_curves_rotate_with_their_contour_and_keep_their_kind(self):
        a = [["M", 0, 0], ["Q", 5, 9, 10, 0], ["C", 10, 5, 2, 5, 0, 0], ["Z"]]
        b = [["M", 10, 0], ["C", 10, 5, 2, 5, 0, 0], ["Q", 5, 9, 10, 0], ["Z"]]
        self.assertEqual(self.canon(a), self.canon(b))
        as_lines = [["M", 0, 0], ["L", 10, 0], ["C", 10, 5, 2, 5, 0, 0], ["Z"]]
        self.assertNotEqual(self.canon(a), self.canon(as_lines))

    def test_halves_survive_and_a_contour_that_draws_nothing_is_dropped(self):
        self.assertEqual(parse.outline_commands(self.canon([["M", 0.5, 0], ["L", 1, 0], ["L", 1, 1], ["Z"], ["M", 3, 3], ["Z"]])),
                         [["M", 0.5, 0], ["L", 1, 0], ["L", 1, 1], ["Z"]])

    def test_contour_order_matters(self):
        two = SQUARE + [["M", 20, 20], ["L", 30, 20], ["L", 30, 30], ["Z"]]
        swapped = two[5:] + two[:5]
        self.assertNotEqual(self.canon(two), self.canon(swapped))

    def test_a_malformed_command_list_is_rejected(self):
        for bad in ([["L", 1, 1]], [["M", 0, 0], ["L", 1, 1]], [["M", 0, 0], ["Q", 1, 1], ["Z"]],
                    [["M", 0, 0], ["M", 1, 1], ["Z"]], [["X", 1, 1]], [["M", True, 0], ["Z"]], "x"):
            with self.assertRaises(parse.OutlineError, msg=str(bad)):
                self.canon(bad)


class JudgeTests(unittest.TestCase):
    def test_equal_answers_pass_and_a_wrong_value_fails(self):
        want = {"metrics": {"ascender": 1068, "outline_format": "cff"}}
        q = {"metrics": ["ascender", "outline_format"]}
        self.assertIsNone(judge(want, {"status": "ok", "metrics": {"ascender": 1068, "outline_format": "cff"}}, q))
        self.assertIn("ascender", judge(want, {"status": "ok", "metrics": {"ascender": 1067, "outline_format": "cff"}}, q))
        self.assertIn("not an integer", judge(want, {"status": "ok", "metrics": {"ascender": 1068.5, "outline_format": "cff"}}, q))
        self.assertIn("keys", judge(want, {"status": "ok", "metrics": {"ascender": 1068}}, q))

    def test_a_boolean_is_not_an_integer_and_a_missing_answer_fails(self):
        self.assertIn("not an integer", judge({"cmap": {"65": 1}}, {"status": "ok", "cmap": {"65": True}}, {"cmap": [65]}))
        self.assertIn("no answer", judge({"cmap": {"65": 1}}, {"status": "ok"}, {"cmap": [65]}))
        self.assertIn("error", judge({"cmap": {"65": 1}}, {"status": "error", "error": {"category": "invalid-font", "message": ""}}, {"cmap": [65]}))

    def test_outlines_compare_in_canonical_form_and_a_changed_point_fails(self):
        want = {"outlines": {"3": SQUARE, "4": []}}
        q = {"outlines": [3, 4]}
        same = {"status": "ok", "outlines": {"3": [["M", 10, 0], ["L", 10, 10], ["L", 0, 10], ["L", 0, 0], ["L", 10, 0], ["Z"]],
                                              "4": []}}
        self.assertIsNone(judge(want, same, q))
        bad = {"status": "ok", "outlines": {"3": [["M", 0, 0], ["L", 10, 0], ["L", 10, 9], ["L", 0, 10], ["Z"]], "4": []}}
        self.assertIn("outlines[3]", judge(want, bad, q))
        self.assertIn("outlines[4]", judge(want, {"status": "ok", "outlines": {"3": SQUARE, "4": SQUARE}}, q))

    def test_an_expected_error_needs_that_class(self):
        want = {"error": "invalid-font"}
        err = lambda c: {"status": "error", "error": {"category": c, "message": "m"}}  # noqa: E731
        self.assertIsNone(judge(want, err("invalid-font"), {}))
        self.assertIn("expected error", judge(want, err("unsupported-format"), {}))
        self.assertIn("expected error", judge(want, {"status": "ok"}, {}))
        self.assertIn("expected error", judge(want, {"status": "crash", "detail": "x"}, {}))

    def test_a_robust_case_takes_an_answer_or_a_clean_error_and_nothing_else(self):
        want = {"robust": True}
        err = lambda c: {"status": "error", "error": {"category": c, "message": "m"}}  # noqa: E731
        self.assertIsNone(judge(want, {"status": "ok"}, {}))
        self.assertIsNone(judge(want, err("face-index-out-of-range"), {}))
        self.assertIsNotNone(judge(want, err("other"), {}))
        self.assertIsNotNone(judge(want, {"status": "crash", "detail": "x"}, {}))


class InstanceTests(unittest.TestCase):
    def judge_outline(self, want, got, tol):
        return judge({"outlines": {"1": want}, "outline_tolerance": tol}, {"status": "ok", "outlines": {"1": got}},
                     {"outlines": [1]})

    def test_a_tolerance_accepts_small_differences_from_any_start_point_and_nothing_else(self):
        near = [["M", 10.4, 10.4], ["L", 0.4, 10], ["L", 0, 0.5], ["L", 10, 0], ["Z"]]
        self.assertIsNone(self.judge_outline(SQUARE, near, 1))
        self.assertIsNotNone(self.judge_outline(SQUARE, near, 0))
        self.assertIsNotNone(self.judge_outline(SQUARE, [["M", 0, 0], ["L", 10, 0], ["L", 10, 12], ["L", 0, 10], ["Z"]], 1))
        # a curve is not a line, and a different contour count is a different outline
        curve = [["M", 0, 0], ["L", 10, 0], ["Q", 10, 10, 0, 10], ["Z"]]
        self.assertIsNotNone(self.judge_outline(SQUARE[:3] + [["L", 0, 10], ["Z"]], curve, 1))
        self.assertIsNotNone(self.judge_outline(SQUARE, SQUARE + SQUARE, 1))
        self.assertIsNotNone(self.judge_outline(SQUARE, [], 1))

    def test_advances_and_axes_are_compared_in_full(self):
        q = {"advances": [1, 2]}
        want = {"advances": {"1": 500, "2": 600}}
        self.assertIsNone(judge(want, {"status": "ok", "advances": {"1": 500, "2": 600}}, q))
        self.assertIn("advances[2]", judge(want, {"status": "ok", "advances": {"1": 500, "2": 601}}, q))
        self.assertIn("integer", judge(want, {"status": "ok", "advances": {"1": 500, "2": 600.5}}, q))
        axes = {"axes": [{"tag": "wght", "name": "Weight", "min": 100, "default": 400, "max": 900, "hidden": False}],
                "instances": []}
        qa = {"axes": True}
        self.assertIsNone(judge({"axes": axes}, {"status": "ok", "axes": axes}, qa))
        other = {"axes": [dict(axes["axes"][0], max=800)], "instances": []}
        self.assertIn("axes[axes]", judge({"axes": axes}, {"status": "ok", "axes": other}, qa))
        self.assertIn("unsupported-variations", judge({"axes": axes}, {"status": "error", "error": {"category": "unsupported-variations", "message": "m"}}, qa))

    def test_the_instance_cases_exist_and_ask_for_a_different_design_than_the_default(self):
        by_id = {c.id: c for c in cases.load_suite("parse")}
        for font in ("notosans-variable-subset", "notosanscjk-variable-subset"):
            self.assertIn(f"own:parse/{font}/axes", by_id)
            for kind in ("tables", "metrics-core", "cmap", "glyphs", "outlines"):
                self.assertIn(f"own:parse/{font}/{kind}", by_id)
        lo, hi = by_id["own:parse/notosans-variable-subset/wght-100"], by_id["own:parse/notosans-variable-subset/wght-900"]
        self.assertEqual(lo.variants[0]["variations"], {"wght": 100})
        self.assertNotEqual(lo.expect["advances"], hi.expect["advances"])
        self.assertNotEqual(lo.expect["outlines"], hi.expect["outlines"])
        self.assertNotEqual(lo.expect["metrics"]["x_height"], hi.expect["metrics"]["x_height"])
        # clamping and ignored axes: the same answer as the instance they stand for
        clamped = by_id["own:parse/notosans-variable-subset/wght-1500-clamped"].expect
        self.assertEqual(clamped["advances"], hi.expect["advances"])
        ignored = by_id["own:parse/notosans-variable-subset/wght-700-opsz-14"].expect
        self.assertEqual(ignored["outlines"], by_id["own:parse/notosans-variable-subset/wght-700"].expect["outlines"])


class GeometryJudgeTests(unittest.TestCase):
    def test_bounds_are_compared_to_a_hundredth_and_kerning_exactly(self):
        want = {"bounds": {"1": {"tight": [0, 0, 10.5, 5], "control": [0, 0, 11, 7]}}}
        q = {"bounds": [1]}
        ok = {"status": "ok", "bounds": {"1": {"tight": [0, 0, 10.504, 5], "control": [0, 0, 11, 7]}}}
        self.assertIsNone(judge(want, ok, q))
        bad = {"status": "ok", "bounds": {"1": {"tight": [0, 0, 10.6, 5], "control": [0, 0, 11, 7]}}}
        self.assertIn("tight", judge(want, bad, q))
        self.assertIn("four finite", judge(want, {"status": "ok", "bounds": {"1": {"tight": [0, 0, 1], "control": [0, 0, 1, 1]}}}, q))
        k = {"kerning": {"3,4": -60}}
        self.assertIsNone(judge(k, {"status": "ok", "kerning": {"3,4": -60}}, {"kerning": [[3, 4]]}))
        self.assertIn("kerning[3,4]", judge(k, {"status": "ok", "kerning": {"3,4": -120}}, {"kerning": [[3, 4]]}))
        self.assertIn("integer", judge(k, {"status": "ok", "kerning": {"3,4": -60.5}}, {"kerning": [[3, 4]]}))


class SuiteTests(unittest.TestCase):
    def test_the_suite_loads_and_every_case_asks_for_what_it_expects(self):
        loaded = cases.load_suite("parse")
        self.assertGreater(len(loaded), 200)
        for c in loaded:
            self.assertEqual(c.op, "parse")
            self.assertEqual(len(c.fonts), 1)
            queries = c.variants[0]["queries"]
            if "error" not in c.expect and "robust" not in c.expect:
                self.assertEqual(set(queries), set(c.expect) - {"outline_tolerance", "normalized_tolerance"}, c.id)
                for kind, asked in queries.items():
                    if asked is not True:
                        self.assertEqual(len(asked), len(c.expect[kind]), c.id)
            else:
                self.assertTrue("hostile" in c.id or "/robust/" in c.id, c.id)

    def test_every_face_of_every_font_is_covered(self):
        ids = {c.id for c in cases.load_suite("parse")}
        for stem in ("notosans-subset-face0", "notosans-subset-face1", "notosanscjk-subset", "notosanshebrew-subset-regular"):
            for kind in ("tables", "metrics-core", "metrics-line", "names", "cmap", "glyphs", "outlines"):
                self.assertIn(f"own:parse/{stem}/{kind}", ids)

    @unittest.skipUnless(os.environ.get("KIT_RECORD_PYTHON"),
                         "KIT_RECORD_PYTHON is not set: point it at a Python with uharfbuzz and fonttools to check the recorded cases")
    def test_the_recorded_expectations_can_be_derived_again(self):
        r = subprocess.run([os.environ["KIT_RECORD_PYTHON"], str(ROOT / "tools" / "record" / "parse.py"), "--check"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-2000:])

    @unittest.skipUnless(os.environ.get("KIT_RECORD_PYTHON"),
                         "KIT_RECORD_PYTHON is not set: point it at a Python with fonttools to check the synthetic fonts")
    def test_the_synthetic_fonts_can_be_built_again(self):
        r = subprocess.run([os.environ["KIT_RECORD_PYTHON"], str(ROOT / "tools" / "record" / "synth.py"), "--check"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-2000:])


if __name__ == "__main__":
    unittest.main()
