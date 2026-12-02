"""`fallback`: the font chosen for each part of a text from an ordered font set (docs/ops-fallback.md).

The answer is the list of runs, each `[start, end, font]` in code point indices, that tile the text with
adjacent runs on different fonts. The whole list is compared.
"""

from . import is_int, not_ok, refusal_failure

NAME = "fallback"

# What a library may refuse with in `robust` mode (docs/ops-fallback.md).
REFUSALS = ("invalid-font", "limit", "unsupported-format", "unsupported-variations")


def _check_shape(runs, n: int, fonts: int):
    if not isinstance(runs, list) or not all(
            isinstance(r, list) and len(r) == 3 and all(is_int(v) for v in r) for r in runs):
        return f"runs is not a list of [start, end, font] integer triples: {str(runs)[:120]}"
    at = 0
    for i, (start, end, font) in enumerate(runs):
        if start != at:
            return f"runs[{i}] starts at {start}, but the runs so far end at {at}: the runs must tile the text"
        if end <= start:
            return f"runs[{i}] is empty or backwards: {runs[i]}"
        if not 0 <= font < fonts:
            return f"runs[{i}] names font {font}, but the set has {fonts}"
        if i and runs[i - 1][2] == font:
            return f"runs[{i - 1}] and runs[{i}] are adjacent and use font {font}: they must be one run"
        at = end
    if at != n:
        return f"the runs end at {at}, but the text has {n} code points"
    return None


def judge(case, response, args):
    robust = case.expect.get("robust")
    if robust and response.get("status") != "ok":
        return refusal_failure(response, REFUSALS)
    bad = not_ok(response)
    if bad:
        return bad
    got = response.get("runs")
    bad = _check_shape(got, len(case.text), len(case.fonts))
    if bad:
        return bad
    if robust:
        return None
    want = case.expect["runs"]
    if got != want:
        n = min(len(got), len(want))
        i = next((k for k in range(n) if got[k] != want[k]), n)
        return (f"runs[{i}]: expected {want[i] if i < len(want) else 'no run'}, "
                f"got {got[i] if i < len(got) else 'no run'} (expected {want}, got {got})")
    return None
