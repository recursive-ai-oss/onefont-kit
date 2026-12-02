"""`kerning`, `bounds` and `transform` cases for the `parse` suite (docs/ops-parse.md).

All three are recorded from black boxes, never from a library under test:

* `bounds`: the outline HarfBuzz draws (the same commands the `outlines` cases hold) is fed to fontTools'
  `BoundsPen` (the curves' exact extents) and `ControlBoundsPen` (every point). The control box is also
  checked against the glyph extents HarfBuzz itself reports (whole units, so to within one unit).
* `kerning`: the pair adjustment the font defines. For a font with a GPOS `kern` feature, HarfBuzz shapes the two
  characters of a pair with `kern` on and with `kern` off, and the left glyph's advance differs by the pair value
  (the recorder checks that shaping gave exactly the two glyphs asked). For a font whose only kerning is the legacy
  `kern` table, the value is read from that table with fontTools, because shaping splits a legacy value between
  the two glyphs; HarfBuzz's on-minus-off figure is then checked to be a share of it (the left half, rounded down).
* `transform`: arithmetic over the recorded outline: `(x, y)` goes to `(a*x + c*y + e, b*x + d*y + f)`. The
  transforms use factors that are exact in binary floating point, so a library holding 32-bit floats agrees to
  the thousandth the judge compares.
"""

from __future__ import annotations

import hashlib
import io

import uharfbuzz as hb
from fontTools.pens.boundsPen import BoundsPen, ControlBoundsPen
from fontTools.ttLib import TTFont

from record.variable import draw

SPEC = {
    "glyf": "https://learn.microsoft.com/typography/opentype/spec/glyf",
    "cff": "https://learn.microsoft.com/typography/opentype/spec/cff",
    "gpos": "https://learn.microsoft.com/typography/opentype/spec/gpos#pair-adjustment-positioning-subtable",
    "kern": "https://learn.microsoft.com/typography/opentype/spec/kern",
}

# Fonts whose `kern` feature adjusts Latin pairs, with the instance (None: the default) each is asked at.
KERN_FONTS = {
    "NotoSans-Subset-Regular.ttf": [None],
    "NotoSans-Shaping-Subset.ttf": [None],
    "NotoSans-Subset-Bold-kern.ttf": [None],
    "NotoSans-Subset.ttc": [None],
    "NotoSans-Variable-Subset.ttf": [None, {"wght": 900}, {"wght": 100, "wdth": 70}],
}
PAIRS = ["AV", "AW", "AT", "AY", "LT", "LV", "LY", "PA", "TA", "To", "Te", "Tr", "Ty", "VA", "Va", "Vo", "WA", "Wa",
         "YA", "Yo", "ry", "r.", "AA", "HH", "ab", "xy", "Ke", "Fo", "P,", "Y."]

# name -> (matrix, note)
TRANSFORMS = {
    "scale-half-flip": ([0.5, 0, 0, -0.5, 10, 20], "half size, y flipped, moved: the matrix of the library's own example"),
    "slant": ([1, 0, 0.25, 1, 0, 0], "a shear: x grows with y by a quarter"),
    "rotate-90": ([0, 1, -1, 0, 0, 0], "a quarter turn counter-clockwise"),
    "scale-2-move": ([2, 0, 0, 2, -100, 50], "doubled and moved"),
}
TRANSFORM_FONTS = ["NotoSans-Subset-Regular.ttf", "NotoSansCJK-Subset.otf"]
BOUNDS_GLYPHS = 14
TRANSFORM_GLYPHS = 8


def _pen_run(pen, commands):
    for c in commands:
        v, n = c[0], c[1:]
        if v == "M":
            pen.moveTo((n[0], n[1]))
        elif v == "L":
            pen.lineTo((n[0], n[1]))
        elif v == "Q":
            pen.qCurveTo((n[0], n[1]), (n[2], n[3]))
        elif v == "C":
            pen.curveTo((n[0], n[1]), (n[2], n[3]), (n[4], n[5]))
        else:
            pen.closePath()


def boxes(commands) -> dict:
    """tight and control boxes of an outline, `[0, 0, 0, 0]` when it draws nothing."""
    out = {}
    for name, pen_class in (("tight", BoundsPen), ("control", ControlBoundsPen)):
        pen = pen_class({})
        _pen_run(pen, commands)
        b = pen.bounds
        out[name] = [0, 0, 0, 0] if b is None else [_num(v) for v in b]
    return out


def _num(v: float):
    v = round(v, 3)
    return int(v) if v == int(v) else v


def apply(matrix, commands) -> list:
    a, b, c, d, e, f = matrix
    out = []
    for cmd in commands:
        nums = cmd[1:]
        pts = [(a * nums[i] + c * nums[i + 1] + e, b * nums[i] + d * nums[i + 1] + f) for i in range(0, len(nums), 2)]
        out.append([cmd[0]] + [x for p in pts for x in p])
    return out


def _sample(info, cm, spread, n):
    cps = sorted(cm)
    gids = {0, info.glyph_count - 1} | {cm[c] for c in spread(cps, n // 2)} | set(info.composites()[:3])
    return sorted(g for g in gids if g < info.glyph_count)[:n + 4]


def build(font_files, FONTS, tool_versions, case_json, spread, Face, outline_commands, canonical_outline) -> dict:
    files = {}

    def commands(font, gid):
        return outline_commands(canonical_outline(draw(font, gid)))

    for path in font_files:
        info = Face(path, 0)
        rel = path.relative_to(FONTS).as_posix()
        data = path.read_bytes()
        n_faces = 2 if path.suffix == ".ttc" else 1
        for index in range(n_faces):
            info = Face(path, index)
            font = hb.Font(info.hbface)
            font.scale = (info.hbface.upem, info.hbface.upem)
            key = path.stem.lower() + (f"-face{index}" if path.suffix == ".ttc" else "")
            prov = {"font": rel, "face": index, "font_sha256": hashlib.sha256(data).hexdigest(), **tool_versions}
            fonts = [{"path": rel, "face": index}]
            cm = info.cmap()
            gids = _sample(info, cm, spread, BOUNDS_GLYPHS)
            outline_ref = SPEC["glyf"] if "glyf" in info.tags else SPEC["cff"]

            # bounds
            expect = {}
            for g in gids:
                cmds = commands(font, g)
                b = boxes(cmds)
                ext = font.get_glyph_extents(g)
                if ext is not None and "glyf" in info.tags:
                    hbox = [ext.x_bearing, ext.y_bearing + ext.height, ext.x_bearing + ext.width, ext.y_bearing]
                    assert all(abs(x - y) <= 1 for x, y in zip(hbox, b["control"])), (path.name, g, hbox, b)
                t, c = b["tight"], b["control"]
                assert c[0] <= t[0] + 1e-6 and c[1] <= t[1] + 1e-6 and t[2] <= c[2] + 1e-6 and t[3] <= c[3] + 1e-6
                expect[str(g)] = b
            files[f"{key}/bounds/case.json"] = case_json(
                f"own:parse/{key}/bounds", "harfbuzz", [outline_ref], {
                    "type": "parse", "fonts": fonts, "args": {"queries": {"bounds": gids}}},
                {"bounds": expect}, prov, tags=[], requires=["parse-bounds"])

            # transforms
            if path.name in TRANSFORM_FONTS:
                tg = gids[:TRANSFORM_GLYPHS] if path.suffix != ".otf" else [g for g in gids if g][:TRANSFORM_GLYPHS]
                for name, (matrix, note) in TRANSFORMS.items():
                    exp = {str(g): outline_commands(canonical_outline(apply(matrix, commands(font, g)))) for g in tg}
                    files[f"{key}/transform-{name}/case.json"] = case_json(
                        f"own:parse/{key}/transform-{name}", "harfbuzz", [outline_ref], {
                            "type": "parse", "fonts": fonts, "args": {"transform": matrix, "queries": {"outlines": tg}}},
                        {"outlines": exp}, dict(prov, note=note), requires=["parse-transform"])

            # kerning
            if path.name in KERN_FONTS:
                for loc in KERN_FONTS[path.name]:
                    f = hb.Font(info.hbface)
                    f.scale = (info.hbface.upem, info.hbface.upem)
                    if loc:
                        f.set_variations(loc)
                    pairs, exp, nonzero = [], {}, 0
                    tt = TTFont(io.BytesIO(data), fontNumber=index)
                    legacy_only = "kern" in tt and not _gpos_has_kern(tt)
                    names = tt.getGlyphOrder()
                    for p in PAIRS:
                        if ord(p[0]) not in cm or ord(p[1]) not in cm:
                            continue
                        gl, gr = cm[ord(p[0])], cm[ord(p[1])]
                        on = _adv0(f, p, None)
                        off = _adv0(f, p, {"kern": 0})
                        if on is None or on[0] != (gl, gr) or off[0] != (gl, gr):
                            continue  # the pair substitutes (ligature, contextual form): not a kerning question
                        k = on[1] - off[1]
                        if legacy_only:
                            # The font's own pair value; shaping gave a share of it.
                            v = sum(t.kernTable.get((names[gl], names[gr]), 0) for t in tt["kern"].kernTables
                                    if getattr(t, "coverage", 0) & 1 and hasattr(t, "kernTable"))
                            assert k == v // 2 or k == 0 and v == 0, (path.name, p, k, v)
                            k = v
                        pairs.append([gl, gr])
                        exp[f"{gl},{gr}"] = k
                        nonzero += k != 0
                    assert nonzero, f"{path.name} {loc}: no pair kerns"
                    suffix = "" if not loc else "-" + "-".join(f"{t}{v:g}" for t, v in loc.items())
                    args = {"queries": {"kerning": pairs}}
                    if loc:
                        args = {"variations": loc, **args}
                    files[f"{key}/kerning{suffix}/case.json"] = case_json(
                        f"own:parse/{key}/kerning{suffix}", "harfbuzz", [SPEC["gpos"], SPEC["kern"]], {
                            "type": "parse", "fonts": fonts, "args": args},
                        {"kerning": exp}, dict(prov, note="the font's pair value: GPOS kern x-advance of the first glyph (kern on minus kern off), or the legacy kern table value"),
                        requires=["parse-kerning"])
    return files


def _gpos_has_kern(tt) -> bool:
    if "GPOS" not in tt or tt["GPOS"].table.FeatureList is None:
        return False
    return any(r.FeatureTag == "kern" for r in tt["GPOS"].table.FeatureList.FeatureRecord)


def _adv0(font, pair, features):
    buf = hb.Buffer()
    buf.add_codepoints([ord(c) for c in pair])
    buf.direction, buf.script, buf.language = "ltr", "Latn", "en"
    hb.shape(font, buf, features or {})
    infos, pos = buf.glyph_infos, buf.glyph_positions
    if len(infos) != 2:
        return None
    return (infos[0].codepoint, infos[1].codepoint), pos[0].x_advance
