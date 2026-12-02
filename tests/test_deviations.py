import json
import unittest

import support  # noqa: F401
from onefont_kit import deviations
from onefont_kit.cases import ROOT


def entry(case, suite="bidi", category="library-bug", reason="what the library does"):
    return {"case": case, "suite": suite, "category": category, "reason": reason}


class DeviationTests(unittest.TestCase):
    def test_the_layout_is_sorted_one_entry_per_line_and_independent_of_input_order(self):
        a, b, c = entry("unicode:B#2"), entry("unicode:A#10"), entry("x", suite="segment")
        text = deviations.render([c, a, b])
        self.assertEqual(text, deviations.render([b, c, a]))
        lines = text.splitlines()
        self.assertEqual(len(lines), 5)
        self.assertEqual([json.loads(l.lstrip(" ,"))["case"] for l in lines[1:4]], ["unicode:A#10", "unicode:B#2", "x"])
        # A new entry adds a line and changes none of the others.
        more = deviations.render([a, b, c, entry("unicode:A#5")]).splitlines()
        self.assertEqual(set(lines) - set(more), set())
        self.assertEqual(len(more), 6)
        self.assertEqual(deviations.load_text(text), sorted([a, b, c], key=lambda e: (e["suite"], e["case"])))
        self.assertEqual(deviations.render([]), '{"format": "onefont-kit-deviations/1", "entries": []}\n')

    def test_unknown_categories_duplicates_and_missing_fields_are_errors(self):
        for bad in ([entry("a", category="flaky")], [entry("a"), entry("a")], [entry("a", reason="")],
                    [{"case": "a", "suite": "bidi", "category": "intended"}]):
            with self.assertRaises(deviations.DeviationsError):
                deviations.render(bad)

    def test_every_adapter_keeps_its_list_in_the_canonical_layout(self):
        for path in sorted((ROOT / "adapters").glob("*/deviations.json")):
            text = path.read_text("utf-8")
            self.assertEqual(deviations.render(deviations.load_text(text)), text, str(path))


if __name__ == "__main__":
    unittest.main()
