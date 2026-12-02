import unittest

import support  # noqa: F401
from onefont_kit import cases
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


class SuiteTests(unittest.TestCase):
    def test_the_suite_loads_and_every_case_asks_for_what_it_expects(self):
        loaded = cases.load_suite("parse")
        self.assertGreater(len(loaded), 200)
        for c in loaded:
            self.assertEqual(c.op, "parse")
            self.assertEqual(len(c.fonts), 1)
            queries = c.variants[0]["queries"]
            if "error" not in c.expect and "robust" not in c.expect:
                self.assertEqual(set(queries), set(c.expect), c.id)
                for kind, asked in queries.items():
                    self.assertEqual(len(asked), len(c.expect[kind]), c.id)
            else:
                self.assertIn("hostile", c.id)

    def test_every_face_of_every_font_is_covered(self):
        ids = {c.id for c in cases.load_suite("parse")}
        for stem in ("notosans-subset-face0", "notosans-subset-face1", "notosanscjk-subset", "notosanshebrew-subset-regular"):
            for kind in ("tables", "metrics-core", "metrics-line", "names", "cmap", "glyphs", "outlines"):
                self.assertIn(f"own:parse/{stem}/{kind}", ids)


if __name__ == "__main__":
    unittest.main()
