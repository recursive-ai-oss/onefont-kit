#!/usr/bin/env python3
"""Builds the kit's own variable fonts (`fonts/synthetic/`) with fontTools as a black box.

    synth.py            write the fonts
    synth.py --check    fail when a committed font differs from what the tools build now

The corpus's Noto subsets leave several variable-font tables unexercised, so these small fonts carry them:

* `OneFontKit-Glyf.ttf`: TrueType outlines with `gvar` (shared and private point sets, an intermediate
  region, a composite glyph, a glyph whose untouched points are inferred), an `HVAR`, an `MVAR` naming every
  metric the `parse` contract reports, a GDEF item variation store used by variation indices in `GPOS`
  value records and anchors, and `FeatureVariations` in `GSUB` (`rvrn`) and `GPOS` (`kern`).
* `OneFontKit-Glyf-NoHVAR.ttf`: the same font without `HVAR`, so advances come from `gvar`'s phantom points.
* `OneFontKit-Cff2.otf`: CFF2 outlines whose charstrings select item variation data other than 0 with
  `vsindex`, two font dicts chosen by an FDSelect of format 3, a private dict with a default `vsindex` and local
  subroutines, and an `HVAR`.
* `OneFontKit-Cff2-FDSelect4.otf`: the same font with an FDSelect of format 4.

Glyph shapes are made up here and dedicated to the public domain together with the cases (CC0).
Deterministic: fixed timestamps, no randomness. Needs the pinned `fonttools` (docs/recording.md).
"""

from __future__ import annotations

import io
import re
import sys
import tempfile
from pathlib import Path

from fontTools.designspaceLib import DesignSpaceDocument
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.t2CharStringPen import T2CharStringPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont, newTable
from fontTools.varLib import build as var_build
from fontTools.varLib import featureVars

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "fonts" / "synthetic"
PINNED_FONTTOOLS = "4.69.1"
TIMESTAMP = 3786825600  # 2024-01-01, seconds since 1904

UPEM = 1000

# glyph -> (codepoint or None, advance at the default, advance change per +100 wght, points)
# A point is (x, y, wght_dx, wght_dy): the point's place at the default and how far it moves per +100 wght.
# Each contour is a list of points; every master has the same points, as a variable font needs.
GLYPHS = {
    ".notdef": (None, 500, 0, [[(50, 0, 0, 0), (450, 0, 0, 0), (450, 700, 0, 0), (50, 700, 0, 0)]]),
    "space": (0x20, 300, 10, []),
    # A: a trapezoid with a bar-like notch, 8 points
    "A": (0x41, 640, 40, [[(20, 0, -6, 0), (180, 0, 4, 0), (230, 160, 8, 0), (410, 160, -2, 0),
                           (460, 0, 4, 0), (620, 0, 8, 0), (360, 700, 2, 12), (280, 700, -2, 12)]]),
    # I: a bar with a midpoint on every edge; only the corners move, the midpoints follow by interpolation
    "I": (0x49, 320, 36, [[(60, 0, -10, 0), (130, 0, 0, 0), (200, 0, 10, 0), (200, 350, 10, 0),
                           (200, 700, 10, 0), (130, 700, 0, 0), (60, 700, -10, 0), (60, 350, -10, 0)]]),
    "B": (0x42, 600, 30, [[(70, 0, -8, 0), (500, 0, 8, 0), (500, 700, 8, 0), (70, 700, -8, 0)]]),
    "T": (0x54, 560, 24, [[(20, 700, -6, 0), (540, 700, 6, 0), (540, 600, 6, -10), (330, 600, 12, -10),
                           (330, 0, 12, 0), (230, 0, -12, 0), (230, 600, -12, -10), (20, 600, -6, -10)]]),
    "V": (0x56, 620, 32, [[(10, 700, -4, 0), (120, 700, -2, 0), (310, 100, 0, 6), (500, 700, 2, 0),
                           (610, 700, 4, 0), (370, 0, 4, 0), (250, 0, -4, 0)]]),
    "A.alt": (None, 660, 40, [[(30, 0, -6, 0), (190, 0, 4, 0), (240, 140, 8, 0), (420, 140, -2, 0),
                               (470, 0, 4, 0), (630, 0, 8, 0), (330, 740, 2, 12)]]),
    "B.alt": (None, 560, 30, [[(70, 0, -8, 0), (480, 0, 8, 0), (480, 740, 8, 0), (70, 740, -8, 0)]]),
    "T.alt": (None, 580, 24, [[(20, 720, -6, 0), (560, 720, 6, 0), (560, 620, 6, -10), (330, 620, 12, -10),
                               (330, 0, 12, 0), (230, 0, -12, 0), (230, 620, -12, -10), (20, 620, -6, -10)]]),
    "acute": (0xB4, 300, 0, [[(60, 0, 0, 0), (160, 0, 6, 0), (240, 150, 6, 0), (150, 150, 0, 0)]]),
    "acutecomb": (0x301, 0, 0, [[(-240, 720, 0, 0), (-140, 720, 6, 0), (-60, 870, 6, 0), (-150, 870, 0, 0)]]),
}
# Aacute is a composite: A and acute, the accent placed at (dx, dy) in each master.
COMPOSITE = ("Aacute", 0xC1, "A", "acute", (180, 640, 14, 0))

# Each master's place in (wght, wdth) and a bump that makes it deviate from the linear model, which gives the
# intermediate master at wght 650 a region of its own.
MASTERS = [
    ("default", 400, 100), ("wght-min", 100, 100), ("wght-max", 900, 100),
    ("wdth-min", 400, 75), ("wdth-max", 400, 125), ("wght-650", 650, 100),
]

# Metrics per master. Each reported metric moves differently with each axis so a library that reads the wrong
# table or tag gives the wrong number.
def master_metrics(wght: int, wdth: int) -> dict:
    w = (wght - 400) / 100.0
    d = (wdth - 100) / 25.0
    return {
        # `MVAR` names these through hasc, hdsc and hlgp, which the specification ties to the OS/2 typographic
        # values; the contract reports them from hhea, so the two tables carry the same numbers in every master.
        "typo_asc": round(780 + 6 * w + 10 * d), "typo_desc": round(-220 - 4 * w + 6 * d),
        "typo_gap": round(70 + 5 * w - 4 * d),
        "win_asc": round(900 + 8 * w + 12 * d), "win_desc": round(250 + 5 * w + 3 * d),
        "xheight": round(500 + 7 * w + 5 * d), "capheight": round(700 + 9 * w - 3 * d),
        "strike_pos": round(280 + 4 * w + 6 * d), "strike_size": round(50 + 3 * w - 1 * d),
        "ul_pos": round(-100 - 5 * w + 2 * d), "ul_thick": round(50 + 4 * w + 2 * d),
        "sub_y": round(140 + 6 * w - 2 * d), "sup_y": round(480 + 4 * w + 5 * d),
        "sub_x": round(0 + 3 * w + 1 * d), "sup_x": round(20 + 2 * w - 3 * d),
        "sub_xsize": round(650 + 5 * w + 4 * d), "sup_xsize": round(650 - 5 * w + 6 * d),
    }


def master_points(points, wght, wdth, bump):
    w = (wght - 400) / 100.0
    out = []
    for contour in points:
        c = []
        for i, (x, y, kx, ky) in enumerate(contour):
            px = (x + kx * w + (bump if i == 2 else 0)) * wdth / 100.0
            py = y + ky * w
            c.append((round(px), round(py)))
        out.append(c)
    return out


def master_font(name: str, wght: int, wdth: int) -> TTFont:
    bump = 30 if wght == 650 else 0
    order = list(GLYPHS) + [COMPOSITE[0]]
    fb = FontBuilder(UPEM, isTTF=True)
    fb.font.recalcTimestamp = False
    fb.setupGlyphOrder(order)
    cmap = {cp: g for g, (cp, *_r) in GLYPHS.items() if cp is not None}
    cmap[COMPOSITE[1]] = COMPOSITE[0]
    fb.setupCharacterMap(cmap)
    glyphs, metrics = {}, {}
    w = (wght - 400) / 100.0
    for g, (cp, adv, akw, pts) in GLYPHS.items():
        pen = TTGlyphPen(None)
        for c in master_points(pts, wght, wdth, bump if g == "A" else 0):
            pen.moveTo(c[0])
            for p in c[1:]:
                pen.lineTo(p)
            pen.closePath()
        glyphs[g] = pen.glyph()
        a = round((adv + akw * w) * wdth / 100.0)
        # the bump also changes A's advance, so the intermediate region moves a phantom point
        a += (14 if (g == "A" and bump) else 0)
        left = min((p[0] for c in master_points(pts, wght, wdth, bump if g == "A" else 0) for p in c), default=0)
        metrics[g] = (a, left)
    pen = TTGlyphPen(glyphs)
    ax, ay = COMPOSITE[4][0] * wdth / 100.0, COMPOSITE[4][1] + COMPOSITE[4][2] * w
    pen.addComponent("A", (1, 0, 0, 1, 0, 0))
    pen.addComponent("acute", (1, 0, 0, 1, round(ax), round(ay)))
    glyphs[COMPOSITE[0]] = pen.glyph()
    metrics[COMPOSITE[0]] = metrics["A"]
    fb.setupGlyf(glyphs)
    fb.setupHorizontalMetrics(metrics)
    m = master_metrics(wght, wdth)
    fb.setupHorizontalHeader(ascent=m["typo_asc"], descent=m["typo_desc"], lineGap=m["typo_gap"])
    fb.setupNameTable({"familyName": "OneFont Kit Var", "styleName": name})
    fb.setupOS2(
        version=4, usWeightClass=wght, usWidthClass=5, fsType=0, fsSelection=0xC0,
        sTypoAscender=m["typo_asc"], sTypoDescender=m["typo_desc"], sTypoLineGap=m["typo_gap"],
        usWinAscent=m["win_asc"], usWinDescent=m["win_desc"], sxHeight=m["xheight"], sCapHeight=m["capheight"],
        yStrikeoutPosition=m["strike_pos"], yStrikeoutSize=m["strike_size"],
        ySubscriptYOffset=m["sub_y"], ySuperscriptYOffset=m["sup_y"],
        ySubscriptXOffset=m["sub_x"], ySuperscriptXOffset=m["sup_x"],
        ySubscriptXSize=m["sub_xsize"], ySuperscriptXSize=m["sup_xsize"],
        ySubscriptYSize=650, ySuperscriptYSize=650, achVendID="NONE")
    fb.setupPost(underlinePosition=m["ul_pos"], underlineThickness=m["ul_thick"])
    head = fb.font["head"]
    head.created = head.modified = TIMESTAMP
    # GPOS, GDEF and the lookups FeatureVariations will point at. Values change per master.
    k = {"AV": -60 - 8 * w - 0.4 * (wdth - 100), "TA": -30 + 6 * w}
    if wght == 650:
        k["AV"] -= 24
    av = round(k["AV"])
    ta = round(k["TA"])
    ax_ = round((300 + 20 * w) * wdth / 100.0)
    ay_ = round(700 + 10 * w + (12 if wght == 650 else 0))
    fea = f"""
markClass acutecomb <anchor {round(-150 + 0 * w)} {round(720)}> @TOP;
@MARKS = [acutecomb];
table GDEF {{ GlyphClassDef [A B T V I A.alt B.alt T.alt Aacute], , [acutecomb], ; }} GDEF;
lookup kernMain {{ pos A V {av}; pos A.alt V {av}; pos T A {ta}; pos T A.alt {ta}; }} kernMain;
lookup kernNarrow {{ pos A V -150; pos A.alt V -150; }} kernNarrow;
lookup kernBoldNarrow {{ pos A V -150; pos A.alt V -150; pos T A -80; pos T A.alt -80; }} kernBoldNarrow;
lookup markTop {{ pos base [B I] <anchor {ax_} {ay_}> mark @TOP; }} markTop;
feature kern {{ lookup kernMain; }} kern;
feature mark {{ lookup markTop; }} mark;
"""
    # the mark anchor's own x moves with the axes as well
    fea = fea.replace(f"markClass acutecomb <anchor {round(-150 + 0 * w)} {round(720)}> @TOP;",
                      f"markClass acutecomb <anchor {round(-150 + 5 * w)} {round(720 + 4 * w)}> @TOP;")
    addOpenTypeFeaturesFromString(fb.font, fea)
    return fb.font


def build_ttf() -> TTFont:
    with tempfile.TemporaryDirectory() as td:
        tdp = Path(td)
        doc = DesignSpaceDocument()
        doc.addAxisDescriptor(name="wght", tag="wght", minimum=100, default=400, maximum=900)
        doc.addAxisDescriptor(name="wdth", tag="wdth", minimum=75, default=100, maximum=125)
        for name, wght, wdth in MASTERS:
            f = master_font(name, wght, wdth)
            p = tdp / f"master-{name}.ttf"
            f.save(p)
            doc.addSourceDescriptor(path=str(p), location={"wght": wght, "wdth": wdth}, name=name,
                                    familyName="OneFont Kit Var", styleName=name)
        for sname, wght in (("Thin", 100), ("Regular", 400), ("Bold", 700), ("Black", 900)):
            doc.addInstanceDescriptor(familyName="OneFont Kit Var", styleName=sname,
                                      location={"wght": wght, "wdth": 100})
        dsp = tdp / "kit.designspace"
        doc.write(dsp)
        vf, _, _ = var_build(str(dsp))
    add_feature_variations(vf)
    return vf


def add_feature_variations(vf: TTFont) -> None:
    """`rvrn` records in GSUB, `kern` records in GPOS. Conditions are in normalised coordinates (wght is axis 0,
    wdth axis 1); a record matches when every condition holds and the first matching record wins."""
    # Overlapping boxes: where both axes are high, A and T change together.
    featureVars.addFeatureVariations(vf, [
        ([{"wght": (0.5, 1.0)}], {"A": "A.alt"}),
        ([{"wdth": (-1.0, -0.5)}], {"B": "B.alt"}),
        ([{"wght": (0.5, 1.0), "wdth": (0.5, 1.0)}], {"T": "T.alt"}),
    ])
    gpos = vf["GPOS"].table
    kern = [i for i, r in enumerate(gpos.FeatureList.FeatureRecord) if r.FeatureTag == "kern"][0]
    lookups = {l.LookupType: i for i, l in enumerate(gpos.LookupList.Lookup)}  # only to fail loudly on a layout change
    assert len(gpos.LookupList.Lookup) == 4, lookups
    gpos.FeatureVariations = featureVars.buildFeatureVariations([
        featureVars.buildFeatureVariationRecord(
            [featureVars.buildConditionTable(0, 0.5, 1.0), featureVars.buildConditionTable(1, -1.0, -0.5)],
            [featureVars.buildFeatureTableSubstitutionRecord(kern, [2])]),
        featureVars.buildFeatureVariationRecord(
            [featureVars.buildConditionTable(1, -1.0, -0.5)],
            [featureVars.buildFeatureTableSubstitutionRecord(kern, [1])]),
    ])
    gpos.Version = 0x00010001


# ---- CFF2 -------------------------------------------------------------------------------------------------------
#
# Glyph points are functions of the normalised coordinates (w for wght, d for wdth, each -1..1). The masters
# below are static CFF fonts that give the font its fvar, HVAR and names through the designer-facing varLib
# route; the CFF2 table itself is then written out by hand so that charstrings pick item variation data with
# `vsindex`, a private dict names a default `vsindex`, and two font dicts select glyphs through an FDSelect.


def pt(x, y, kx=(0, 0, 0), ky=(0, 0, 0)):
    return (lambda w, d: x + kx[0] * w + kx[1] * d + kx[2] * w * d,
            lambda w, d: y + ky[0] * w + ky[1] * d + ky[2] * w * d)


CFF_GLYPHS = {
    "X": [[pt(0, 0), pt(300, 0, (45, 0, 0)), pt(300, 700, (45, 0, 0)), pt(0, 700)]],  # wght only
    "Y": [[pt(0, 0), pt(300, 0, (0, 40, 0)), pt(300, 700, (0, 40, 0), (0, 30, 0)), pt(0, 700, (0, 0, 0), (0, 30, 0))]],
    "Z": [[pt(0, 0), pt(300, 0, (30, 20, 10)), pt(340, 700, (30, 20, 15), (0, 0, 20)), pt(0, 700, (0, 0, 0), (0, 0, 20))]],
    "W": [[pt(50, 0), pt(250, 0, (0, 30, 0)), pt(250, 500, (0, 30, 0)), pt(50, 500)]],
    "V": [[pt(0, 0), pt(280, 0, (20, 0, 0)), pt(280, 600, (20, 0, 5), (0, 10, 0)), pt(0, 600, (0, 0, 0), (0, 10, 0))]],
}
CFF_ORDER = [".notdef"] + list(CFF_GLYPHS)
CFF_FD1 = {"W", "V"}
# Variation regions, (wght axis, wdth axis) as (start, peak, end); the last is the corner where both are high.
REGIONS = [((-1, -1, 0), (0, 0, 0)), ((0, 1, 1), (0, 0, 0)), ((0, 0, 0), (-1, -1, 0)), ((0, 0, 0), (0, 1, 1)),
           ((0, 1, 1), (0, 1, 1))]
VARDATA = [[0, 1], [2, 3], [0, 1, 2, 3, 4]]  # item variation data 0: wght; 1: wdth; 2: everything


def region_delta(fn, r):
    """How much the coordinate moves in region `r`, on top of the other regions (additive decomposition)."""
    if r == 0:
        return fn(-1, 0) - fn(0, 0)
    if r == 1:
        return fn(1, 0) - fn(0, 0)
    if r == 2:
        return fn(0, -1) - fn(0, 0)
    if r == 3:
        return fn(0, 1) - fn(0, 0)
    return fn(1, 1) - fn(1, 0) - fn(0, 1) + fn(0, 0)


def cff_master(name: str, w: int, d: int) -> TTFont:
    def at(g):
        return [[(round(fx(w, d)), round(fy(w, d))) for fx, fy in c] for c in CFF_GLYPHS[g]]

    fb = FontBuilder(UPEM, isTTF=False)
    fb.font.recalcTimestamp = False
    fb.setupGlyphOrder(CFF_ORDER)
    fb.setupCharacterMap({ord(g): g for g in CFF_GLYPHS})
    cs = {}

    def poly(contours):
        pen = T2CharStringPen(500, None)
        for c in contours:
            pen.moveTo(c[0])
            for q in c[1:]:
                pen.lineTo(q)
            pen.closePath()
        return pen.getCharString()

    cs[".notdef"] = poly([[(50, 0), (450, 0), (450, 700), (50, 700)]])
    for g in CFF_GLYPHS:
        cs[g] = poly(at(g))
    fb.setupCFF("OneFontKitCff2", {"FullName": "OneFont Kit Cff2"}, cs, {})
    fb.setupHorizontalMetrics({g: (500 if g == ".notdef" else max(p[0] for c in at(g) for p in c) + 60, 0)
                               for g in CFF_ORDER})
    fb.setupHorizontalHeader(ascent=800, descent=-200)
    fb.setupNameTable({"familyName": "OneFont Kit Cff2", "styleName": name})
    fb.setupOS2(version=4, usWeightClass=400, fsSelection=0x40, sxHeight=500, sCapHeight=700,
                sTypoAscender=800, sTypoDescender=-200, usWinAscent=800, usWinDescent=200, achVendID="NONE")
    fb.setupPost()
    head = fb.font["head"]
    head.created = head.modified = TIMESTAMP
    return fb.font


def blend(args):
    """Operands for `blend`: the n default values, then each value's deltas (value-major), then n."""
    toks = [a for a, _ in args]
    for _, ds in args:
        toks += ds
    return toks + [len(args), "blend"]


def charstring(glyph: str, vd: int, vsindex, subr: bool = False):
    regs = VARDATA[vd]
    pts = []
    for fx, fy in CFF_GLYPHS[glyph][0]:
        pts.append(((round(fx(0, 0)), [round(region_delta(fx, r)) for r in regs]),
                    (round(fy(0, 0)), [round(region_delta(fy, r)) for r in regs])))

    def sub(a, b):
        return (a[0] - b[0], [x - y for x, y in zip(a[1], b[1])])

    t = [vsindex, "vsindex"] if vsindex is not None else []
    t += blend([pts[0][0], pts[0][1]]) + ["rmoveto"]
    segs = []
    for a, b in zip(pts, pts[1:]):
        segs += [sub(b[0], a[0]), sub(b[1], a[1])]
    if subr:  # the last segment is drawn by local subroutine 0 (bias 107 for fewer than 1240 subroutines)
        return (t + blend(segs[:4]) + ["rlineto", -107, "callsubr"], blend(segs[4:]) + ["rlineto", "return"])
    return t + blend(segs) + ["rlineto"], None


def cff2_xml() -> str:
    def text(t):
        return " ".join(str(x) for x in t)

    chars = {".notdef": "50 0 rmoveto 400 0 0 700 -400 0 rlineto"}
    chars["X"] = text(charstring("X", 0, None)[0])      # item variation data 0 by default
    chars["Y"] = text(charstring("Y", 1, 1)[0])         # vsindex 1
    chars["Z"] = text(charstring("Z", 2, 2)[0])         # vsindex 2, five regions
    chars["W"] = text(charstring("W", 1, None)[0])      # no operator: the font dict's private vsindex 1
    main, subr = charstring("V", 2, 2, subr=True)       # overrides the private vsindex, calls a local subr
    chars["V"] = text(main)

    def region(i, r):
        axes = "".join(f'<VarRegionAxis index="{a}"><StartCoord value="{s}"/><PeakCoord value="{p}"/>'
                       f'<EndCoord value="{e}"/></VarRegionAxis>' for a, (s, p, e) in enumerate(r))
        return f'<Region index="{i}">{axes}</Region>'

    store = ('<VarStore Format="1"><Format value="1"/><VarRegionList><!-- RegionAxisCount=2 -->'
             f'<!-- RegionCount={len(REGIONS)} -->' + "".join(region(i, r) for i, r in enumerate(REGIONS))
             + f'</VarRegionList><!-- VarDataCount={len(VARDATA)} -->'
             + "".join(f'<VarData index="{i}"><!-- ItemCount=0 --><NumShorts value="0"/>'
                       f'<!-- VarRegionCount={len(v)} -->'
                       + "".join(f'<VarRegionIndex index="{j}" value="{x}"/>' for j, x in enumerate(v))
                       + "</VarData>" for i, v in enumerate(VARDATA)) + "</VarStore>")
    base = ('<BlueScale value="0.039625"/><BlueShift value="7"/><BlueFuzz value="1"/><LanguageGroup value="0"/>'
            '<ExpansionFactor value="0.06"/>')
    fd0 = f"<Private>{base}</Private>"
    fd1 = (f'<Private>{base}<vsindex value="1"/><Subrs><CharString index="0">{text(subr)}</CharString></Subrs>'
           "</Private>")
    return ('<CFF2><major value="2"/><minor value="0"/><CFFFont name="CFF2Font">'
            '<FontMatrix value="0.001 0 0 0.001 0 0"/>'
            f'<FDArray><FontDict index="0">{fd0}</FontDict><FontDict index="1">{fd1}</FontDict></FDArray>'
            '<FDSelect format="3"></FDSelect><CharStrings>' + "".join(f'<CharString name="{g}">{chars[g]}</CharString>' for g in CFF_ORDER)
            + f"</CharStrings>{store}</CFFFont><GlobalSubrs></GlobalSubrs></CFF2>")


def build_cff2(fdselect_format: int) -> TTFont:
    with tempfile.TemporaryDirectory() as td:
        tdp = Path(td)
        doc = DesignSpaceDocument()
        doc.addAxisDescriptor(name="wght", tag="wght", minimum=100, default=400, maximum=900)
        doc.addAxisDescriptor(name="wdth", tag="wdth", minimum=75, default=100, maximum=125)
        for n, w, d, wg, wd in [("default", 0, 0, 400, 100), ("wght-min", -1, 0, 100, 100),
                                ("wght-max", 1, 0, 900, 100), ("wdth-min", 0, -1, 400, 75),
                                ("wdth-max", 0, 1, 400, 125)]:
            p = tdp / f"master-{n}.otf"
            cff_master(n, w, d).save(p)
            doc.addSourceDescriptor(path=str(p), location={"wght": wg, "wdth": wd}, name=n,
                                    familyName="OneFont Kit Cff2", styleName=n)
        for sname, wg in (("Thin", 100), ("Regular", 400), ("Black", 900)):
            doc.addInstanceDescriptor(familyName="OneFont Kit Cff2", styleName=sname,
                                      location={"wght": wg, "wdth": 100})
        dsp = tdp / "kit.designspace"
        doc.write(dsp)
        vf, _, _ = var_build(str(dsp))
        xml = tdp / "scaffold.ttx"
        vf.saveXML(xml)
        text = re.sub(r"<CFF2>.*?</CFF2>", lambda m: cff2_xml(), xml.read_text("utf-8"), flags=re.S)
        xml.write_text(text, "utf-8")
        out = TTFont(recalcBBoxes=False)  # the head box comes from the default master, which is the same outline
        out.importXML(xml)
    # The XML route leaves the font-dict selection to be set. Format 3 has 16-bit range starts; format 4, which only
    # CFF2 has, 32-bit ones. Same glyph-to-dict mapping either way.
    sel = out["CFF2"].cff.topDictIndex[0].FDSelect
    sel.format = fdselect_format
    sel.gidArray = [1 if g in CFF_FD1 else 0 for g in CFF_ORDER]
    return out


def font_bytes(f: TTFont) -> bytes:
    f.recalcTimestamp = False  # the builder would stamp the current time into `head`
    f["head"].created = f["head"].modified = TIMESTAMP
    buf = io.BytesIO()
    f.save(buf)
    return buf.getvalue()


def build_all() -> dict[str, bytes]:
    glyf = build_ttf()
    with_hvar = font_bytes(glyf)
    del glyf["HVAR"]  # advances then come from gvar's phantom points
    return {
        "OneFontKit-Glyf.ttf": with_hvar,
        "OneFontKit-Glyf-NoHVAR.ttf": font_bytes(glyf),
        "OneFontKit-Cff2.otf": font_bytes(build_cff2(3)),
        "OneFontKit-Cff2-FDSelect4.otf": font_bytes(build_cff2(4)),
    }


def main(argv: list[str]) -> int:
    import fontTools

    if fontTools.version != PINNED_FONTTOOLS:
        raise SystemExit(f"fonttools {fontTools.version} is installed, {PINNED_FONTTOOLS} is pinned")
    check = argv == ["--check"]
    if argv and not check:
        print(__doc__)
        return 2
    want = build_all()
    problems = []
    for name, data in want.items():
        path = OUT / name
        if check:
            if not path.is_file() or path.read_bytes() != data:
                problems.append(f"differs: {path.relative_to(ROOT)}")
        else:
            OUT.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
    for p in sorted(OUT.glob("*")) if OUT.exists() else []:
        if p.suffix in (".ttf", ".otf") and p.name not in want:
            problems.append(f"extra: {p.relative_to(ROOT)}")
    for line in problems:
        print(line, file=sys.stderr)
    print(f"{len(want)} fonts {'checked' if check else 'written'}, {len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
