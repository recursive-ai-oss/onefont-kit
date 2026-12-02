"""`shape`: the glyph run for one text, font and settings (docs/ops-shape.md)."""

from . import is_int, not_ok, refusal_failure

NAME = "shape"

# What a library may refuse with in `robust` mode (docs/ops-shape.md).
REFUSALS = ("invalid-font", "limit", "unsupported-format", "unsupported-variations")

FIELDS = ("gid", "cluster", "ax", "ay", "dx", "dy")


def glyph_string(glyphs) -> str:
    """The run in hb-shape's `--no-glyph-names` form: `[gid=cluster@dx,dy+ax|...]`, offsets only when nonzero,
    a y advance only when nonzero."""
    parts = []
    for g in glyphs:
        s = f"{g['gid']}={g['cluster']}"
        if g["dx"] or g["dy"]:
            s += f"@{g['dx']},{g['dy']}"
        s += f"+{g['ax']}" + (f",{g['ay']}" if g["ay"] else "")
        parts.append(s)
    return "[" + "|".join(parts) + "]"


ORIGIN_FIELDS = ("codepoint", "order")


def _bad_glyph(g, fields=FIELDS) -> str | None:
    if not isinstance(g, dict) or set(g) != set(fields):
        return f"a glyph is an object with exactly {', '.join(fields)}: {str(g)[:100]}"
    for f in fields:
        if not is_int(g[f]):
            return f"glyph field {f} is not an integer: {g[f]!r}"
    if g["gid"] < 0 or g["cluster"] < 0 or ("codepoint" in g and not 0 <= g["codepoint"] <= 0x10FFFF):
        return f"glyph id, cluster and code point are not negative or beyond Unicode: {g}"
    return None


def _compare(want, got, fields, label=""):
    """None when the two glyph lists are equal, else the first difference with both runs in glyph-string form."""
    if got == want:
        return None
    for i, (w, g) in enumerate(zip(want, got)):
        if w != g:
            diff = ", ".join(f"{f} {w[f]} != {g[f]}" for f in fields if w[f] != g[f])
            return (f"{label}glyph {i} differs ({diff}); expected {len(want)} glyphs "
                    f"{glyph_string(want)[:400]}, got {len(got)} {glyph_string(got)[:400]}")
    return f"{label}expected {len(want)} glyphs {glyph_string(want)[:400]}, got {len(got)} {glyph_string(got)[:400]}"


def _runs(case, response, args):
    got, want = response.get("runs"), case.expect["runs"]
    if not isinstance(got, list) or not all(isinstance(r, dict) and set(r) == {"script", "glyphs"} for r in got):
        return f"runs is not a list of {{script, glyphs}}: {str(got)[:120]}"
    for r in got:
        if not (r["script"] is None or isinstance(r["script"], str)) or not isinstance(r["glyphs"], list):
            return f"a run's script is a string or null and its glyphs a list: {str(r)[:120]}"
        for g in r["glyphs"]:
            bad = _bad_glyph(g)
            if bad:
                return bad
    if len(got) != len(want):
        return f"expected {len(want)} runs, got {len(got)}"
    for i, (w, g) in enumerate(zip(want, got)):
        if w["script"] != g["script"]:
            return f"run {i}: shaped as script {g['script']!r}, expected {w['script']!r}"
        diff = _compare(w["glyphs"], g["glyphs"], FIELDS, f"run {i}: ")
        if diff:
            return diff
    return None


def judge(case, response, args):
    robust = case.expect.get("robust")
    if robust and response.get("status") != "ok":
        # The font or the run is hostile: refusing cleanly is as right as answering.
        return refusal_failure(response, REFUSALS)
    bad = not_ok(response)
    if bad:
        return bad
    if "runs" in case.expect:
        return _runs(case, response, args)
    fields = FIELDS + ORIGIN_FIELDS if args.get("origins") else FIELDS
    got = response.get("glyphs")
    if not isinstance(got, list):
        return f"glyphs is not a list: {str(got)[:100]}"
    for g in got:
        bad = _bad_glyph(g, fields)
        if bad:
            return bad
    if robust:
        return None
    return _compare(case.expect["glyphs"], got, fields)
