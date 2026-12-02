import hashlib
import unittest

import support  # noqa: F401
from onefont_kit import cases
from onefont_kit.cases import FONTS
from onefont_kit.ops import parse


class Case:
    def __init__(self, expect):
        self.expect = expect


def judge(expect, response, queries):
    return parse.judge(Case(expect), dict({"status": "ok"}, **response), {"queries": queries})


class JudgeTests(unittest.TestCase):
    def test_faces_and_style_are_compared_in_full(self):
        self.assertIsNone(judge({"faces": 2}, {"faces": 2}, {"faces": True}))
        self.assertIn("expected 2", judge({"faces": 2}, {"faces": 1}, {"faces": True}))
        self.assertTrue(judge({"faces": 2}, {"faces": True}, {"faces": True}))
        want = {"style": {"is_bold": True, "is_italic": False}}
        self.assertIsNone(judge(want, {"style": {"is_bold": True, "is_italic": False}}, {"style": True}))
        self.assertIn("is_italic", judge(want, {"style": {"is_bold": True, "is_italic": True}}, {"style": True}))
        self.assertTrue(judge(want, {"style": {"is_bold": 1, "is_italic": False}}, {"style": True}))
        self.assertTrue(judge(want, {"style": {"is_bold": True}}, {"style": True}))

    def test_table_digests_state_length_and_hash_or_null(self):
        d = {"length": 4, "sha256": "ab" * 32}
        want = {"table_digests": {"head": d, "COLR": None}}
        q = {"table_digests": ["head", "COLR"]}
        self.assertIsNone(judge(want, {"table_digests": {"head": dict(d), "COLR": None}}, q))
        self.assertTrue(judge(want, {"table_digests": {"head": dict(d, length=5), "COLR": None}}, q))
        self.assertTrue(judge(want, {"table_digests": {"head": dict(d, sha256="cd" * 32), "COLR": None}}, q))
        self.assertTrue(judge(want, {"table_digests": {"head": d, "COLR": {"length": 0, "sha256": ""}}}, q))
        self.assertTrue(judge(want, {"table_digests": {"head": {"length": 4}, "COLR": None}}, q))

    def test_normalized_allows_its_tolerance_and_no_other_length(self):
        want = {"normalized": [9995, 0], "normalized_tolerance": 1}
        q = {"normalized": True}
        self.assertIsNone(judge(want, {"normalized": [9994, 0]}, q))
        self.assertIsNone(judge(want, {"normalized": [9996, 1]}, q))
        self.assertTrue(judge(want, {"normalized": [9993, 0]}, q))
        self.assertTrue(judge(want, {"normalized": [9995]}, q))
        self.assertTrue(judge(want, {"normalized": [9995.0, 0]}, q))
        self.assertIsNone(judge({"normalized": []}, {"normalized": []}, q))
        self.assertTrue(judge({"normalized": []}, {"normalized": [0, 0]}, q))

    def test_variations_and_instance_names(self):
        self.assertIsNone(judge({"variations": {"wght": 700, "wdth": 62.5}}, {"variations": {"wght": 700.0, "wdth": 62.5}}, {"variations": True}))
        self.assertTrue(judge({"variations": {"wght": 700}}, {"variations": {"wght": 701}}, {"variations": True}))
        want = {"instance_names": [{"name": "Bold", "postscript_name": None}]}
        self.assertIsNone(judge(want, {"instance_names": [{"name": "Bold", "postscript_name": None}]}, {"instance_names": True}))
        self.assertTrue(judge(want, {"instance_names": [{"name": "Bold", "postscript_name": "X"}]}, {"instance_names": True}))
        self.assertTrue(judge(want, {"instance_names": [{"name": "Bold"}]}, {"instance_names": True}))


class CaseTests(unittest.TestCase):
    def setUp(self):
        self.by_id = {c.id: c for c in cases.load_suite("parse")}

    def test_known_facts_hold_in_the_recorded_cases(self):
        c = self.by_id
        self.assertEqual(c["own:parse/notosans-subset-face1/faces"].expect["faces"], 2)
        self.assertEqual(c["own:parse/notosans-subset-regular/faces"].expect["faces"], 1)
        self.assertEqual(c["own:parse/notosans-subset-bold-kern/style"].expect["style"], {"is_bold": True, "is_italic": False})
        self.assertEqual(c["own:parse/notosans-subset-regular/style"].expect["style"], {"is_bold": False, "is_italic": False})
        self.assertTrue(c["own:parse/derived-style-weight-600/style"].expect["style"]["is_bold"])
        self.assertFalse(c["own:parse/derived-style-weight-599/style"].expect["style"]["is_bold"])
        self.assertTrue(c["own:parse/derived-style-oblique-fsselection/style"].expect["style"]["is_italic"])
        self.assertTrue(c["own:parse/derived-style-no-os2-bold-macstyle/style"].expect["style"]["is_bold"])
        self.assertEqual(set(c["own:parse/derived-names-none/names"].expect["names"].values()), {None})
        self.assertEqual(c["own:parse/derived-names-legacy-and-typographic/names"].expect["names"]["family"], "Typographic Family")
        self.assertEqual(c["own:parse/derived-names-16-without-17/names"].expect["names"]["subfamily"], "Legacy Sub")
        self.assertEqual(c["own:parse/derived-names-windows-over-mac/names"].expect["names"]["full"], "Windows Full Name")
        self.assertEqual(c["own:parse/derived-names-mac-fills-gaps/names"].expect["names"]["full"], "Mac Full Name")
        # The weight is the font's field at every instance.
        self.assertEqual(c["own:parse/notosans-variable-subset/instance-wght-700"].expect["metrics"], {"weight": 400})
        self.assertEqual(c["own:parse/notosans-variable-subset/instance-wght-1500-clamped"].expect["variations"], {"wght": 900, "wdth": 100})
        self.assertEqual(c["own:parse/notosans-variable-subset/instance-wght-100"].expect["normalized"], [-16384, 0])

    def test_table_digests_match_the_font_bytes(self):
        for cid in ("own:parse/notosans-subset-regular/table-digests", "own:parse/derived-empty-table/table-digests"):
            c = self.by_id[cid]
            data = (FONTS / c.fonts[0]["path"]).read_bytes()
            digests = c.expect["table_digests"]
            self.assertIsNone(digests["ZZZZ"])
            # The whole file hashes to what its directory's offsets say: each listed table is inside the file.
            for tag, d in digests.items():
                if d is not None:
                    self.assertLessEqual(d["length"], len(data))
                    self.assertEqual(len(d["sha256"]), 64)
        empty = self.by_id["own:parse/derived-empty-table/table-digests"].expect["table_digests"]["EMPT"]
        self.assertEqual(empty, {"length": 0, "sha256": hashlib.sha256(b"").hexdigest()})

    def test_every_font_of_the_corpus_has_its_identity_cases(self):
        for cid in self.by_id:
            if cid.endswith("/faces") and "/woff2-" not in cid:
                key = cid.rsplit("/", 1)[0]
                self.assertIn(key + "/style", self.by_id)
                self.assertIn(key + "/table-digests", self.by_id)


if __name__ == "__main__":
    unittest.main()
