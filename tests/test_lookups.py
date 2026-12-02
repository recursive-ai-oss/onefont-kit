import json
import os
import subprocess
import unittest

import support  # noqa: F401
from onefont_kit.cases import ROOT

GROUP = ROOT / "suites" / "shape" / "lookups"


class LookupFontTests(unittest.TestCase):
    def test_every_case_of_the_group_uses_one_of_the_synthetic_fonts_and_names_a_feature_or_none(self):
        spec = json.loads((GROUP / "inputs.json").read_text("utf-8"))
        for c in spec["cases"]:
            path = c["font"]["path"]
            self.assertTrue(path.startswith("lookups/") and (ROOT / "fonts" / path).is_file(), c["name"])
            for f in c["features"]:
                self.assertRegex(f, r"^[+-]?[A-Za-z0-9 ]{4}(=\d+)?$", c["name"])

    @unittest.skipUnless(os.environ.get("KIT_RECORD_PYTHON"),
                         "KIT_RECORD_PYTHON is not set: point it at a Python with fontTools to rebuild the lookup fonts")
    def test_the_fonts_can_be_rebuilt_byte_for_byte(self):
        r = subprocess.run([os.environ["KIT_RECORD_PYTHON"], str(ROOT / "tools" / "fonts" / "make-lookup-fonts.py"), "--check"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
