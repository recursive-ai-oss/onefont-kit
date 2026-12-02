import tempfile
import unittest
from pathlib import Path

import support  # noqa: F401
from onefont_kit import cases, ops
from onefont_kit.cases import Case, CaseError
from onefont_kit.sources import property_file

JUDGE = ops.handlers()["property"]

DERIVED = """# comment
0640          ; C # Lm       ARABIC TATWEEL
0628..062A    ; D # Lo   [3] ARABIC LETTER BEH..ARABIC LETTER THEH
"""


def read(name, text, **meta):
    with tempfile.TemporaryDirectory() as d:
        base = Path(d)
        (base / name).write_bytes(text.encode("utf-8"))
        m = {"suite": "property", "prefix": "unicode", "origin": "unicode", "files": name, "refs": ["r"]}
        m.update(meta)
        return property_file.read(m, base)


J = {k: k for k in "UCDLRT"}


class ReaderTests(unittest.TestCase):
    def test_a_range_asks_its_ends_its_middle_and_its_neighbours(self):
        cs = read("D.txt", DERIVED, kind="joining-type", style="ranges", default="U", values=J)
        self.assertEqual([c.id for c in cs], ["unicode:D.txt#2", "unicode:D.txt#3"])
        self.assertEqual(cs[0].text, "\u063f\u0640\u0641")
        self.assertEqual(cs[0].expect["values"], ["U", "C", "U"])
        self.assertEqual(cs[1].text, "\u0627\u0628\u0629\u062a\u062b")  # one before, first, middle, last, one after
        self.assertEqual(cs[1].expect["values"], ["U", "D", "D", "D", "U"])

    def test_neighbours_are_asked_only_where_the_file_says_what_they_are(self):
        eaw = "0020 ; Na # x\n0021..0022 ; W # y\n"
        cs = read("E.txt", eaw, kind="east-asian-wide", style="ranges", values={"Na": False, "W": True})
        self.assertEqual(cs[1].text, " !\"")
        self.assertEqual(cs[1].expect["values"], [False, True, True])

    def test_arabic_shaping_lines_are_one_code_point_each(self):
        cs = read("A.txt", "0600; ARABIC NUMBER SIGN; U; No_Joining_Group\n0622; ARABIC LETTER ALEF WITH MADDA ABOVE; R; ALEF\n",
                  kind="joining-type", style="arabic-shaping", values=J)
        self.assertEqual([c.expect["values"] for c in cs], [["U"], ["R"]])

    def test_scripts_only_the_listed_ones_are_asked(self):
        cs = read("S.txt", "0041..005A ; Latin # L\n0900..0903 ; Devanagari # Mn\n0E01..0E3A ; Thai # Lo\n0000..001F ; Common # Cc\n",
                  kind="syllable-script", style="ranges", yes=["Devanagari"], no=["Latin", "Thai"])
        self.assertEqual([c.expect["values"] for c in cs], [[False] * 3, [True] * 3, [False] * 3])

    def test_an_unknown_value_is_an_error(self):
        with self.assertRaises(CaseError):
            read("D.txt", "0640 ; Q # x\n", kind="joining-type", style="ranges", values=J)

    def test_the_vendored_files_load(self):
        by = {}
        for c in cases.load_suite("property"):
            by.setdefault(c.id.split("#")[0], []).append(c)
        self.assertEqual(sorted(by), ["unicode:ArabicShaping.txt", "unicode:DerivedJoiningType.txt",
                                      "unicode:EastAsianWidth.txt", "unicode:Scripts.txt"])
        self.assertGreater(len(by["unicode:EastAsianWidth.txt"]), 2000)
        self.assertGreater(len(by["unicode:DerivedJoiningType.txt"]), 400)
        # Known facts the expectations must agree with: ZWJ joins, a Latin letter does not.
        zwj = next(c for c in by["unicode:DerivedJoiningType.txt"] if c.text.count("\u200d"))
        self.assertEqual(zwj.expect["values"][zwj.text.index("\u200d")], "C")
        deva = [c for c in by["unicode:Scripts.txt"] if "\u0915" in c.text or "\u0904" <= c.text[0] <= "\u0939"]
        self.assertTrue(deva and all(all(c.expect["values"]) for c in deva))


class JudgeTests(unittest.TestCase):
    def case(self, kind, text, values):
        return Case(id="x", suite="property", origin="own", op="property", variants=[{"kind": kind}],
                    expect={"values": values}, text=text), {"kind": kind}

    def test_every_value_is_compared_with_its_type(self):
        c, a = self.case("joining-type", "\u0628\u0640", ["D", "C"])
        self.assertIsNone(JUDGE.judge(c, {"status": "ok", "values": ["D", "C"]}, a))
        self.assertIn("U+0640", JUDGE.judge(c, {"status": "ok", "values": ["D", "D"]}, a))
        self.assertTrue(JUDGE.judge(c, {"status": "ok", "values": ["D"]}, a))
        self.assertTrue(JUDGE.judge(c, {"status": "ok", "values": ["D", "Dual"]}, a))
        self.assertTrue(JUDGE.judge(c, {"status": "ok", "values": ["D", True]}, a))
        b, a = self.case("east-asian-wide", "a\u3042", [False, True])
        self.assertIsNone(JUDGE.judge(b, {"status": "ok", "values": [False, True]}, a))
        self.assertTrue(JUDGE.judge(b, {"status": "ok", "values": [0, 1]}, a))
        self.assertTrue(JUDGE.judge(b, {"status": "ok", "values": [True, True]}, a))


if __name__ == "__main__":
    unittest.main()
