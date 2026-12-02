"""`segment`: where a text breaks, as code point indices (docs/ops-segment.md).

The answer lists every break position in increasing order. The whole list is compared. A case that also
states `mandatory` (line breaks only) compares the answer's `mandatory` list, which names the break
positions where the line must end; an answer to a case that does not state it may leave it out.
"""

from . import is_int, not_ok

NAME = "segment"


def _positions(name: str, v, limit: int):
    if not isinstance(v, list) or not all(is_int(x) for x in v):
        return f"{name} is not a list of integers: {str(v)[:120]}"
    if any(not 0 <= x <= limit for x in v) or any(a >= b for a, b in zip(v, v[1:])):
        return f"{name} is not increasing positions within 0..{limit}: {str(v)[:120]}"
    return None


def _diff(name: str, want: list, got: list) -> str:
    missing = [x for x in want if x not in got]
    extra = [x for x in got if x not in want]
    return f"{name}: expected {want}, got {got} (missing {missing}, unexpected {extra})"


def judge(case, response, args):
    bad = not_ok(response)
    if bad:
        return bad
    n = len(case.text)
    for name in ("breaks", "mandatory"):
        if name in response or name == "breaks":
            bad = _positions(name, response.get(name), n)
            if bad:
                return bad
    want = case.expect
    if response["breaks"] != want["breaks"]:
        return _diff("breaks", want["breaks"], response["breaks"])
    if "mandatory" in want:
        if "mandatory" not in response:
            return "mandatory: the answer does not say which breaks are mandatory"
        if response["mandatory"] != want["mandatory"]:
            return _diff("mandatory", want["mandatory"], response["mandatory"])
    return None
