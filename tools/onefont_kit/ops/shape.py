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


def _bad_glyph(g) -> str | None:
    if not isinstance(g, dict) or set(g) != set(FIELDS):
        return f"a glyph is an object with exactly {', '.join(FIELDS)}: {str(g)[:100]}"
    for f in FIELDS:
        if not is_int(g[f]):
            return f"glyph field {f} is not an integer: {g[f]!r}"
    if g["gid"] < 0 or g["cluster"] < 0:
        return f"glyph id and cluster are not negative: {g}"
    return None


def judge(case, response, args):
    robust = case.expect.get("robust")
    if robust and response.get("status") != "ok":
        # The font or the run is hostile: refusing cleanly is as right as answering.
        return refusal_failure(response, REFUSALS)
    bad = not_ok(response)
    if bad:
        return bad
    got = response.get("glyphs")
    if not isinstance(got, list):
        return f"glyphs is not a list: {str(got)[:100]}"
    for g in got:
        bad = _bad_glyph(g)
        if bad:
            return bad
    if robust:
        return None
    want = case.expect["glyphs"]
    if got == want:
        return None
    for i, (w, g) in enumerate(zip(want, got)):
        if w != g:
            diff = ", ".join(f"{f} {w[f]} != {g[f]}" for f in FIELDS if w[f] != g[f])
            return (f"glyph {i} differs ({diff}); expected {len(want)} glyphs "
                    f"{glyph_string(want)[:400]}, got {len(got)} {glyph_string(got)[:400]}")
    return (f"expected {len(want)} glyphs {glyph_string(want)[:400]}, got {len(got)} {glyph_string(got)[:400]}")
