"""`bidi`: UAX #9 on one paragraph that is shown as one line (docs/ops-bidi.md).

The answer holds the resolved paragraph level, the level of every code point (`"x"` for a character
rule X9 removes) after rule L1, and the visual order (rule L2) of the characters that are shown. The
whole answer is compared. A case that does not state the paragraph level (BidiTest.txt) still needs the
answer to give a valid one.
"""

from . import is_int, not_ok

NAME = "bidi"
MAX_LEVEL = 126  # UAX #9, BD2: the greatest explicit level is 125; an implicit level may be one more


def _diff(what: str, want: list, got: list) -> str:
    if len(want) != len(got):
        return f"{what}: expected {len(want)} entries, got {len(got)}: expected {want}, got {got}"
    i = next(k for k in range(len(want)) if want[k] != got[k])
    return f"{what}[{i}]: expected {want[i]!r}, got {got[i]!r} (expected {want}, got {got})"


def judge(case, response, args):
    bad = not_ok(response)
    if bad:
        return bad
    para, levels, order = response.get("paragraph_level"), response.get("levels"), response.get("order")
    if not is_int(para) or not 0 <= para <= MAX_LEVEL:
        return f"paragraph_level is not a level: {para!r}"
    if not isinstance(levels, list) or not all(v == "x" or (is_int(v) and 0 <= v <= MAX_LEVEL) for v in levels):
        return f"levels is not a list of levels and \"x\": {str(levels)[:120]}"
    if not isinstance(order, list) or not all(is_int(v) for v in order):
        return f"order is not a list of indices: {str(order)[:120]}"
    want = case.expect
    if "paragraph_level" in want and para != want["paragraph_level"]:
        return f"paragraph_level: expected {want['paragraph_level']}, got {para}"
    if levels != want["levels"]:
        return _diff("levels", want["levels"], levels)
    if order != want["order"]:
        return _diff("order", want["order"], order)
    return None
