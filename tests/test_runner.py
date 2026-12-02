import json
import tempfile
import unittest
from pathlib import Path

import support  # noqa: F401
from onefont_kit import deviations, protocol, report, runner
from onefont_kit.cases import Case

HERE = Path(__file__).resolve().parent
ANSWER = {"paragraph_level": 0, "levels": [0, 1], "order": [0, 1]}


def case(cid, args=None, expect=None, requires=(), variants=None, text="a\u05d0", fonts=None, op="bidi"):
    return Case(id=cid, suite="bidi", origin="own", op=op,
                variants=variants or [dict({"fake": "answer", "answer": ANSWER}, **(args or {}))],
                expect=expect or {"paragraph_level": 0, "levels": [0, 1], "order": [0, 1]},
                text=text, requires=list(requires), fonts=fonts or [])


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        (self.dir / "fake_adapter.py").write_text((HERE / "fake_adapter.py").read_text())
        self.manifest = {"format": "onefont-kit-adapter/1", "name": "fake", "language": "python",
                         "command": ["python3", "fake_adapter.py"], "timeout_seconds": 1,
                         "deviations": "deviations.json"}
        self.set_deviations([])

    def tearDown(self):
        self.tmp.cleanup()

    def set_deviations(self, entries):
        (self.dir / "adapter.json").write_text(json.dumps(self.manifest))
        (self.dir / "deviations.json").write_text(deviations.render(entries))

    def run_cases(self, cases, full=True):
        return runner.run(self.dir, cases, ["bidi"], full)

    @staticmethod
    def statuses(res):
        """Status per case id, passes and unsupported ones included (the results file lists only the rest)."""
        return {c["id"]: c["status"] for c in res["cases"]}

    def test_every_status_a_timeout_and_a_crash_fail_only_their_case(self):
        res = self.run_cases([
            case("a"),
            case("b-wrong-levels", expect={"levels": [0, 0], "order": [0, 1]}),
            case("c-unsupported", {"fake": "unsupported"}),
            case("d-crash", {"fake": "crash"}),
            case("e-error", {"fake": "error"}),
            case("f-sleep", {"fake": "sleep"}),
            case("g-exit", {"fake": "exit"}),
            case("h-garbage", {"fake": "garbage"}),
            case("i-wrong-id", {"fake": "wrong-id"}),
            case("j-after"),
            case("k-needs", requires=["lone-surrogate-input"]),
        ])
        self.assertEqual(res["counts"]["bidi"], {"pass": 2, "fail": 7, "unsupported": 2})
        listed = self.statuses(res)
        self.assertEqual(set(listed), {"b-wrong-levels", "d-crash", "e-error", "f-sleep", "g-exit", "h-garbage",
                                       "i-wrong-id"})
        detail = {c["id"]: c.get("detail", "") for c in res["cases"]}
        self.assertIn("no answer within", detail["f-sleep"])
        self.assertIn("levels[1]", detail["b-wrong-levels"])
        self.assertEqual({u["reason"] for u in res["unsupported"]}, {"fake declines", "adapter lacks lone-surrogate-input"})
        self.assertFalse(runner.ok(res))
        self.assertIn("## Failures (7)", report.render(res))

    def test_a_case_with_two_variants_passes_only_if_both_do(self):
        both = case("two", variants=[{"fake": "answer", "answer": ANSWER},
                                     {"fake": "answer", "answer": dict(ANSWER, order=[1, 0])}])
        res = self.run_cases([both, case("ok")])
        self.assertEqual(res["counts"]["bidi"], {"pass": 1, "fail": 1})

    def test_a_listed_deviation_is_accepted_and_a_stale_one_fails_the_run(self):
        entry = lambda cid: {"case": cid, "suite": "bidi", "category": "library-bug", "reason": "why"}  # noqa: E731
        self.set_deviations([entry("bad"), entry("good"), entry("gone")])
        bad = case("bad", expect={"levels": [9, 9], "order": []})
        res = self.run_cases([bad, case("good")])
        s = self.statuses(res)
        self.assertEqual((s["bad"], s["good"], s["gone"]), ("deviation", "stale", "stale"))
        self.assertFalse(runner.ok(res))
        self.assertIn("library-bug: 1", report.render(res))
        # A partial run does not call an entry stale only because its case was not selected.
        res = self.run_cases([bad], full=False)
        self.assertEqual(self.statuses(res), {"bad": "deviation"})
        self.assertTrue(runner.ok(res))

    def test_text_travels_as_a_string_and_surrogates_as_code_points(self):
        sent = {}
        for name, text in (("plain", "a\u05d0\U0001f600\ufeff"), ("lone", "a\ud800b"), ("pair", "\ud83d\ude00")):
            sent[name] = runner.request_payload(case(name, text=text))
        self.assertEqual(sent["plain"]["text"], "a\u05d0\U0001f600\ufeff")
        self.assertNotIn("codepoints", sent["plain"])
        # A lone surrogate, and a pair written as two surrogates, cannot be a JSON string without
        # becoming a different text, so both go as code points.
        self.assertEqual(sent["lone"], {"input": "", "codepoints": [0x61, 0xD800, 0x62]})
        self.assertEqual(sent["pair"]["codepoints"], [0xD83D, 0xDE00])
        self.assertEqual(json.loads(json.dumps(sent["lone"]))["codepoints"], [0x61, 0xD800, 0x62])

    def test_fonts_go_by_path_face_and_bytes(self):
        from onefont_kit import cases
        old = cases.FONTS
        cases.FONTS = self.dir
        try:
            (self.dir / "f.ttf").write_bytes(b"\x00\x01font")
            c = case("x", fonts=[{"path": "f.ttf", "face": 3}])
            self.assertEqual(runner.request_payload(c)["fonts"],
                             [{"path": "f.ttf", "face": 3, "base64": "AAFmb250"}])
        finally:
            cases.FONTS = old

    def test_missing_env_makes_an_adapter_unavailable(self):
        self.assertEqual(protocol.missing_env({"requires_env": ["NOPE_X"]}, {}), ["NOPE_X"])
        self.assertEqual(protocol.missing_env({"requires_env": ["A"]}, {"A": "1"}), [])


if __name__ == "__main__":
    unittest.main()
