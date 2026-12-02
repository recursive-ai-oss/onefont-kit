"""Variable-font instances for the `parse` suite (docs/variations.md, docs/ops-parse.md).

For each variable font in the corpus and each instance listed below the recorder answers the three questions
`metrics`, `advances` and `outlines` from HarfBuzz at those coordinates, and checks them against a second,
independent route before writing anything: fontTools' instancer bakes the same coordinates into a static
font, which HarfBuzz then reads with no variations. Advances must agree exactly, metrics within one unit and
outline coordinates within one unit (the instancer rounds points to whole units, HarfBuzz does not). A value
beyond an axis's range is also checked against the clamped value it must equal. If any check fails the
recorder stops, so a committed expectation has two witnesses.

HarfBuzz is used through its Python bindings and fontTools through its public API, both as black boxes.
"""

from __future__ import annotations

import io
import json

import uharfbuzz as hb
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

TOLERANCE = 1  # font units, for outline coordinates (see docs/ops-parse.md)

# Metrics asked of an instance and the HarfBuzz tag that answers each.
METRIC_TAGS = {
    "ascender": "HORIZONTAL_ASCENDER", "descender": "HORIZONTAL_DESCENDER", "line_gap": "HORIZONTAL_LINE_GAP",
    "underline_position": "UNDERLINE_OFFSET", "underline_thickness": "UNDERLINE_SIZE",
    "strikeout_position": "STRIKEOUT_OFFSET", "strikeout_size": "STRIKEOUT_SIZE",
    "x_height": "X_HEIGHT", "cap_height": "CAP_HEIGHT",
    "subscript_y_offset": "SUBSCRIPT_EM_Y_OFFSET", "superscript_y_offset": "SUPERSCRIPT_EM_Y_OFFSET",
}
TYPO_FIELDS = {"ascender": "sTypoAscender", "descender": "sTypoDescender", "line_gap": "sTypoLineGap"}
STATIC_METRICS = ["units_per_em", "glyph_count", "outline_format"]

SPEC = {
    "gvar": "https://learn.microsoft.com/typography/opentype/spec/gvar",
    "cff2": "https://learn.microsoft.com/typography/opentype/spec/cff2",
    "fvar": "https://learn.microsoft.com/typography/opentype/spec/fvar",
    "avar": "https://learn.microsoft.com/typography/opentype/spec/avar",
    "hvar": "https://learn.microsoft.com/typography/opentype/spec/hvar",
    "mvar": "https://learn.microsoft.com/typography/opentype/spec/mvar",
}

# name -> (coordinates, note). A name that is a named instance of the font is checked against its `fvar`.
INSTANCES = {
    "NotoSans-Variable-Subset.ttf": {
        "chars": "AHOgeEfa\u00e9\u00c1\u00df\u0131\ufb01\u0416\u03b1\u2019 .",
        "cases": [
            ("wght-100", {"wght": 100}, "the weight axis's minimum"),
            ("wght-900", {"wght": 900}, "the weight axis's maximum"),
            ("wght-700", {"wght": 700}, "the named instance Bold"),
            ("wght-500", {"wght": 500}, "avar moves the normalised 0.2 to 0.18"),
            ("wght-650", {"wght": 650}, "an intermediate weight between two avar points"),
            ("wdth-62.5", {"wdth": 62.5}, "the width axis's minimum"),
            ("wght-700-wdth-80", {"wght": 700, "wdth": 80}, "two axes at once, both through avar"),
            ("wght-1500-clamped", {"wght": 1500}, "beyond the maximum: the instance at 900"),
            ("wght-50-clamped", {"wght": 50}, "below the minimum: the instance at 100"),
            ("wdth-30-clamped", {"wdth": 30}, "below the minimum width: the instance at 62.5"),
            ("wght-700-opsz-14", {"wght": 700, "opsz": 14}, "an axis the font does not have is ignored"),
            ("default-explicit", {"wght": 400, "wdth": 100}, "every axis named, at its default"),
        ],
    },
    "OneFontKit-Glyf.ttf": {
        "chars": "ABITV\u00b4\u00c1\u0301",
        "all_outlines": True,
        "typo_witness": True,
        "cases": [
            ("wght-100", {"wght": 100}, "the weight axis's minimum"),
            ("wght-900", {"wght": 900}, "the weight axis's maximum"),
            ("wght-525", {"wght": 525}, "between the default and the intermediate master: the intermediate gvar region (0, 0.5, 1) scales the tuple"),
            ("wght-650", {"wght": 650}, "exactly the intermediate master's peak"),
            ("wght-775", {"wght": 775}, "between the intermediate peak and the maximum"),
            ("wdth-75", {"wdth": 75}, "the width axis's minimum"),
            ("wdth-125", {"wdth": 125}, "the width axis's maximum"),
            ("wdth-90", {"wdth": 90}, "an intermediate width: MVAR, gvar and phantom points move together"),
            ("wght-900-wdth-125", {"wght": 900, "wdth": 125}, "both axes at their maximum: tuples of both axes add"),
            ("wght-250-wdth-80", {"wght": 250, "wdth": 80}, "both axes below the default"),
            ("wght-1500-clamped", {"wght": 1500}, "beyond the maximum: the instance at 900"),
            ("default-explicit", {"wght": 400, "wdth": 100}, "every axis named, at its default"),
        ],
    },
    "OneFontKit-Glyf-NoHVAR.ttf": {
        "chars": "ABITV\u00b4\u00c1\u0301",
        "all_outlines": True,
        "typo_witness": True,
        "cases": [
            ("wght-100", {"wght": 100}, "the weight axis's minimum"),
            ("wght-900", {"wght": 900}, "the weight axis's maximum"),
            ("wght-525", {"wght": 525}, "between the default and the intermediate master: the intermediate gvar region (0, 0.5, 1) scales the tuple"),
            ("wght-650", {"wght": 650}, "exactly the intermediate master's peak"),
            ("wght-775", {"wght": 775}, "between the intermediate peak and the maximum"),
            ("wdth-75", {"wdth": 75}, "the width axis's minimum"),
            ("wdth-125", {"wdth": 125}, "the width axis's maximum"),
            ("wdth-90", {"wdth": 90}, "an intermediate width: MVAR, gvar and phantom points move together; there is no HVAR, so the advances are gvar's phantom-point deltas"),
            ("wght-900-wdth-125", {"wght": 900, "wdth": 125}, "both axes at their maximum: tuples of both axes add"),
            ("wght-250-wdth-80", {"wght": 250, "wdth": 80}, "both axes below the default"),
            ("wght-1500-clamped", {"wght": 1500}, "beyond the maximum: the instance at 900"),
            ("default-explicit", {"wght": 400, "wdth": 100}, "every axis named, at its default"),
        ],
    },
    "OneFontKit-Cff2.otf": {
        "chars": "XYZWV",
        "all_outlines": True,
        "cases": [
            ("wght-100", {"wght": 100}, "vsindex 0 data at the weight minimum"),
            ("wght-900", {"wght": 900}, "vsindex 0 data at the weight maximum"),
            ("wght-250", {"wght": 250}, "an intermediate weight"),
            ("wdth-75", {"wdth": 75}, "vsindex 1 data at the width minimum"),
            ("wdth-125", {"wdth": 125}, "vsindex 1 data at the width maximum"),
            ("wdth-90", {"wdth": 90}, "an intermediate width"),
            ("wght-900-wdth-125", {"wght": 900, "wdth": 125}, "the corner region of the vsindex 2 data"),
            ("wght-300-wdth-110", {"wght": 300, "wdth": 110}, "both axes, off the corners"),
            ("wght-700-wdth-80", {"wght": 700, "wdth": 80}, "wider weight, narrower width"),
            ("default-explicit", {"wght": 400, "wdth": 100}, "every axis named, at its default"),
        ],
    },
    "OneFontKit-Cff2-FDSelect4.otf": {
        "chars": "XYZWV",
        "all_outlines": True,
        "cases": [
            ("wght-900", {"wght": 900}, "vsindex 0 data at the weight maximum"),
            ("wdth-125", {"wdth": 125}, "vsindex 1 data at the width maximum"),
            ("wght-900-wdth-125", {"wght": 900, "wdth": 125}, "the corner region of the vsindex 2 data"),
            ("default-explicit", {"wght": 400, "wdth": 100}, "every axis named, at its default"),
        ],
    },
    "NotoSansCJK-Variable-Subset.otf": {
        "chars": "A1\u3042\u30a2\u65e5\u672c\u8a9e\u6c38\u3001\uff21 ",
        "cases": [
            ("wght-900", {"wght": 900}, "the weight axis's maximum (CFF2 blend)"),
            ("wght-700", {"wght": 700}, "the named instance Bold"),
            ("wght-350", {"wght": 350}, "the named instance DemiLight"),
            ("wght-250", {"wght": 250}, "avar moves the normalised 0.1875 to its map"),
            ("wght-100-explicit", {"wght": 100}, "the axis's default, which is also its minimum"),
            ("wght-2000-clamped", {"wght": 2000}, "beyond the maximum: the instance at 900"),
            ("wght-0-clamped", {"wght": 0}, "below the minimum: the default instance"),
            ("wght-900-wdth-50", {"wght": 900, "wdth": 50}, "an axis the font does not have is ignored"),
        ],
    },
}


def _fmt(v: float):
    return int(v) if v == int(v) else v


def clamp(loc: dict, axes) -> dict:
    """The restatement of docs/variations.md step 1 the recorder checks HarfBuzz against."""
    full = {}
    for a in axes:
        v = loc.get(a.tag, a.default_value)
        full[a.tag] = min(max(v, a.min_value), a.max_value)
    return full


def draw(font, gid: int) -> list:
    out = []
    df = hb.DrawFuncs()
    df.set_move_to_func(lambda x, y, st: out.append(["M", x, y]))
    df.set_line_to_func(lambda x, y, st: out.append(["L", x, y]))
    df.set_quadratic_to_func(lambda cx, cy, x, y, st: out.append(["Q", cx, cy, x, y]))
    df.set_cubic_to_func(lambda a, b, c, d, x, y, st: out.append(["C", a, b, c, d, x, y]))
    df.set_close_path_func(lambda st: out.append(["Z"]))
    font.draw_glyph(gid, df, None)
    return out


def hb_font(data: bytes, loc: dict | None):
    face = hb.Face(data)
    font = hb.Font(face)
    font.scale = (face.upem, face.upem)
    if loc:
        font.set_variations(loc)
    return font


def baked(data: bytes, full: dict) -> bytes:
    """The font with every axis pinned to `full` by the instancer: a static font."""
    out = instancer.instantiateVariableFont(TTFont(io.BytesIO(data)), full, inplace=False)
    buf = io.BytesIO()
    out.save(buf)
    return buf.getvalue()


def metric(font, name: str) -> int:
    return round(font.get_metric_position(getattr(hb.OTMetricsTag, METRIC_TAGS[name])))


def axes_answer(face, path, index, ttx) -> dict:
    tt = ttx(path, index, "fvar", "name")
    names = {}
    for e in tt.findall("./name/namerecord"):
        names.setdefault((int(e.get("nameID")), e.get("platformID"), e.get("langID")), (e.text or "").strip())

    def name(i):
        return names.get((i, "3", "0x409")) or names.get((i, "1", "0x0")) or None
    axes, tags = [], []
    for e in tt.findall("./fvar/Axis"):
        tag = e.find("AxisTag").text
        tags.append(tag)
        axes.append({"tag": tag, "name": name(int(e.find("AxisNameID").text)),
                     "min": _fmt(float(e.find("MinValue").text)), "default": _fmt(float(e.find("DefaultValue").text)),
                     "max": _fmt(float(e.find("MaxValue").text)), "hidden": bool(int(e.find("Flags").text, 0) & 1)})
    insts = []
    for e in tt.findall("./fvar/NamedInstance"):
        coords = {c.get("axis"): _fmt(float(c.get("value"))) for c in e.findall("coord")}
        insts.append({"name": name(int(e.get("subfamilyNameID"))), "coordinates": {t: coords[t] for t in tags}})
    # HarfBuzz must read the same ranges.
    got = [(a.tag, a.min_value, a.default_value, a.max_value) for a in face.axis_infos]
    assert got == [(a["tag"], a["min"], a["default"], a["max"]) for a in axes], (path, got, axes)
    return {"axes": axes, "instances": insts}


def build(font_files, FONTS, tool_versions, case_json, spread, ttx, Face, outline_commands, canonical_outline,
          outlines_close) -> dict:
    files = {}
    for path in font_files:
        spec = INSTANCES.get(path.name)
        if spec is None:
            continue
        data = path.read_bytes()
        face = hb.Face(data)
        axes = face.axis_infos
        rel = path.relative_to(FONTS).as_posix()
        key = path.stem.lower()
        prov = {"font": rel, "face": 0, "font_sha256": __import__("hashlib").sha256(data).hexdigest(), **tool_versions}
        fonts = [{"path": rel, "face": 0}]
        info = Face(path, 0)
        cm = info.cmap()
        refs = [SPEC["fvar"], SPEC["avar"], SPEC["cff2"] if "CFF2" in info.tags else SPEC["gvar"], SPEC["hvar"]]
        if "MVAR" in info.tags:
            refs.append(SPEC["mvar"])

        axes_ans = axes_answer(face, path, 0, ttx)
        files[f"{key}/axes/case.json"] = case_json(
            f"own:parse/{key}/axes", "spec", [SPEC["fvar"]],
            {"type": "parse", "fonts": fonts, "args": {"queries": {"axes": True}}}, {"axes": axes_ans}, prov)

        gids = sorted({cm[ord(c)] for c in spec["chars"] if ord(c) in cm} | {0} | set(info.composites()[:2]))
        if spec.get("all_outlines"):  # a small synthetic font: every glyph, including those no code point reaches
            gids = list(range(info.glyph_count))
        adv_gids = sorted(set(gids) | set(spread(list(range(info.glyph_count)), 16)))
        base_adv = {g: hb_font(data, None).get_glyph_h_advance(g) for g in adv_gids}
        named = {tuple(sorted((t, float(v)) for t, v in i["coordinates"].items())) for i in axes_ans["instances"]}
        default_font, default_metrics = hb_font(data, None), info.metrics()
        for m in METRIC_TAGS:  # the HarfBuzz tags mean the table fields the contract names
            assert metric(default_font, m) == default_metrics[m], (path.name, m, metric(default_font, m), default_metrics[m])
        seen_differs = 0
        for name, loc, note in spec["cases"]:
            full = clamp(loc, axes)
            font = hb_font(data, loc)
            ref = hb_font(baked(data, full), None)
            same = hb_font(data, full)  # the clamped coordinates, set directly
            if "named instance" in note:
                assert tuple(sorted(full.items())) in named, (name, full)

            adv = {}
            for g in adv_gids:
                a = font.get_glyph_h_advance(g)
                assert a == same.get_glyph_h_advance(g) == ref.get_glyph_h_advance(g), (path.name, name, g, a, ref.get_glyph_h_advance(g))
                adv[str(g)] = a
                seen_differs += a != base_adv[g]
            outs = {}
            for g in gids:
                o = draw(font, g)
                assert canonical_outline(o) == canonical_outline(draw(same, g)), (name, g, "clamping")
                assert outlines_close(o, draw(ref, g), TOLERANCE), (path.name, name, g)
                outs[str(g)] = outline_commands(canonical_outline(o))
            mets = {k: default_metrics[k] for k in STATIC_METRICS}
            for m in METRIC_TAGS:
                v = metric(font, m)
                refv = metric(ref, m)
                if spec.get("typo_witness") and m in TYPO_FIELDS:
                    # The instancer moves OS/2's typographic values by hasc, hdsc and hlgp and leaves hhea alone;
                    # these fonts keep the two tables equal, so its answer is read from OS/2.
                    refv = getattr(TTFont(io.BytesIO(baked(data, full)))["OS/2"], TYPO_FIELDS[m])
                assert abs(v - refv) <= 1 and v == metric(same, m), (path.name, name, m, v, refv)
                mets[m] = v
            op = {"type": "parse", "fonts": fonts, "args": {
                "variations": {t: _fmt(v) for t, v in loc.items()},
                "queries": {"metrics": list(mets), "advances": [int(g) for g in adv], "outlines": [int(g) for g in outs]}}}
            exp = {"metrics": mets, "advances": adv, "outlines": outs, "outline_tolerance": TOLERANCE}
            files[f"{key}/{name}/case.json"] = case_json(
                f"own:parse/{key}/{name}", "harfbuzz", refs, op, exp, dict(prov, note=note))
        assert seen_differs, f"{path.name}: no instance changes an advance"
    return files
