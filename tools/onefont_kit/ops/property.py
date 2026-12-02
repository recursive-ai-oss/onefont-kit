"""`property`: a Unicode property of each code point of a text (docs/ops-property.md).

The answer has one value per code point, in order; every value is compared.
"""

from . import not_ok

NAME = "property"
JOINING = {"U", "C", "D", "L", "R", "T"}


def judge(case, response, args):
    bad = not_ok(response)
    if bad:
        return bad
    got, want = response.get("values"), case.expect["values"]
    if not isinstance(got, list) or len(got) != len(want):
        return f"values is not a list of {len(want)} entries: {str(got)[:120]}"
    kind = args["kind"]
    for i, (g, w) in enumerate(zip(got, want)):
        if kind in ("east-asian-wide", "syllable-script"):
            ok = isinstance(g, bool)
        else:
            ok = isinstance(g, str) and g in JOINING
        if not ok:
            return f"values[{i}] is not a {kind} value: {g!r}"
        if g != w:
            return f"values[{i}] (U+{ord(case.text[i]):04X}): expected {w!r}, got {g!r}"
    return None
