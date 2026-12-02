"""Identity, raw-table and variation-query cases for `parse` (docs/ops-parse.md), recorded from the font bytes.

Called by `record/parse.py`; it has no entry point of its own. Black boxes, as there:

* fontTools reads the tables the specification defines (`OS/2`, `head`, `name`, `fvar`, `avar`) from the bytes;
* the table directory is parsed here from the file bytes with `struct` and checked against HarfBuzz's
  `reference_table` for every table it hashes;
* HarfBuzz gives the face count of a collection and the normalised coordinates of an instance, and the
  fontTools instancer gives a second route to an instance's left side bearings.

It also builds the fonts of `fonts/derived/`: copies of `NotoSans-Subset-Regular.ttf` with one fact changed
(a style bit, the names, an empty table, the `OS/2` table removed), and a WOFF2 copy. Each edit is a few
lines of fontTools, so the files are the same wherever the tool runs; WOFF2 needs `brotli` to be written and
is otherwise kept as it is.
"""

from __future__ import annotations

import hashlib
import io
import struct
import sys
from pathlib import Path

import uharfbuzz as hb
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables.DefaultTable import DefaultTable

try:
    import brotli  # noqa: F401
except ImportError:
    brotli = None

SOURCE = "NotoSans-Subset-Regular.ttf"
WOFF2 = "derived/NotoSans-Subset-Regular.woff2"
OS2 = "https://learn.microsoft.com/typography/opentype/spec/os2"
HEAD = "https://learn.microsoft.com/typography/opentype/spec/head"
NAME = "https://learn.microsoft.com/typography/opentype/spec/name"
OTFF = "https://learn.microsoft.com/typography/opentype/spec/otff"
FVAR = "https://learn.microsoft.com/typography/opentype/spec/fvar"
AVAR = "https://learn.microsoft.com/typography/opentype/spec/avar"
HVAR = "https://learn.microsoft.com/typography/opentype/spec/hvar"
WOFF2_SPEC = "https://www.w3.org/TR/WOFF2/"
EMPTY_TAG = "EMPT"
# Named instances asked by name, in another case than the font writes them.
BY_NAME = {"NotoSans-Variable-Subset.ttf": ["BOLD", "extralight"], "NotoSansCJK-Variable-Subset.otf": ["demilight"]}


# ---------------------------------------------------------------------------------------------- derived fonts

def _font(data: bytes) -> TTFont:
    return TTFont(io.BytesIO(data), lazy=True, recalcTimestamp=False)


def _save(font: TTFont) -> bytes:
    buf = io.BytesIO()
    font.save(buf)
    return buf.getvalue()


def _os2(**kw):
    def edit(f):
        for k, v in kw.items():
            setattr(f["OS/2"], k, v(getattr(f["OS/2"], k)) if callable(v) else v)
    return edit


def _mac(v):
    def edit(f):
        f["head"].macStyle = v
    return edit


def _both(*edits):
    def edit(f):
        for e in edits:
            e(f)
    return edit


def _no_os2(f):
    del f["OS/2"]
    f["head"].macStyle = 1


def _names(records):
    """Replace the `name` table by `records`: (name id, platform, language id, string)."""
    def edit(f):
        t = f["name"]
        t.names = []
        for nid, platform, lang, text in records:
            t.setName(text, nid, platform, 1 if platform == 3 else 0, lang)
    return edit


def _no_name(f):
    del f["name"]


def _empty_table(f):
    t = DefaultTable(EMPTY_TAG)
    t.data = b""
    f[EMPTY_TAG] = t


W, M = 3, 1  # name platforms: Windows (language 0x409), Macintosh (language 0)
STYLE_FONTS = {
    # name: (edit, what it exercises)
    "style-bold-fsselection": (_os2(fsSelection=lambda v: v | 0x20), "bold only by fsSelection bit 5 (BOLD)"),
    "style-bold-macstyle": (_mac(1), "bold only by head.macStyle bit 0"),
    "style-weight-600": (_os2(usWeightClass=600), "bold only by usWeightClass 600"),
    "style-weight-599": (_os2(usWeightClass=599), "usWeightClass 599 is not bold"),
    "style-italic-fsselection": (_os2(fsSelection=lambda v: v | 0x01), "italic by fsSelection bit 0 (ITALIC)"),
    "style-oblique-fsselection": (_os2(fsSelection=lambda v: v | 0x200), "italic by fsSelection bit 9 (OBLIQUE)"),
    "style-italic-macstyle": (_mac(2), "italic only by head.macStyle bit 1"),
    "style-bold-italic": (_both(_os2(fsSelection=lambda v: v | 0x21, usWeightClass=700), _mac(3)), "bold and italic by every field"),
    "style-no-os2-bold-macstyle": (_no_os2, "no OS/2 table; bold from head.macStyle alone"),
}
NAME_FONTS = {
    "names-none": (_no_name, "no name table: every role is absent"),
    "names-legacy-and-typographic": (_names([
        (1, W, 0x409, "Legacy Family"), (2, W, 0x409, "Legacy Sub"), (4, W, 0x409, "Full Name Test"),
        (6, W, 0x409, "PostScript-Test"), (16, W, 0x409, "Typographic Family"), (17, W, 0x409, "Typographic Sub")]),
        "IDs 1 and 2 differ from 16 and 17: the typographic IDs win"),
    "names-16-without-17": (_names([
        (1, W, 0x409, "Legacy Family"), (2, W, 0x409, "Legacy Sub"), (16, W, 0x409, "Typographic Family"),
        (4, W, 0x409, "Full Name Test"), (6, W, 0x409, "PostScript-Test")]),
        "ID 16 without 17: the family is ID 16, the subfamily falls back to ID 2"),
    "names-mac-only": (_names([
        (1, M, 0, "Mac Family"), (2, M, 0, "Mac Sub"), (4, M, 0, "Mac Full Name"), (6, M, 0, "Mac-PostScript")]),
        "only Macintosh English records"),
    "names-windows-over-mac": (_names([
        (1, M, 0, "Mac Family"), (2, M, 0, "Mac Sub"), (4, M, 0, "Mac Full Name"), (6, M, 0, "Mac-PostScript"),
        (1, W, 0x409, "Windows Family"), (2, W, 0x409, "Windows Sub"), (4, W, 0x409, "Windows Full Name"),
        (6, W, 0x409, "Windows-PostScript")]),
        "both platforms with different strings: the Windows record wins"),
    "names-mac-fills-gaps": (_names([
        (1, W, 0x409, "Windows Family"), (2, W, 0x409, "Windows Sub"), (4, M, 0, "Mac Full Name"), (6, M, 0, "Mac-PostScript")]),
        "the Windows record where there is one, the Macintosh record for the IDs it lacks"),
}
OTHER_FONTS = {
    "empty-table": (_empty_table, "a table of length zero is still in the directory"),
}


def derived_fonts(source: bytes) -> dict:
    out = {}
    for group in (STYLE_FONTS, NAME_FONTS, OTHER_FONTS):
        for name, (edit, _) in group.items():
            f = _font(source)
            edit(f)
            out[f"derived/{name}.ttf"] = _save(f)
    return out


def woff2_bytes(source: bytes, existing: Path) -> bytes:
    """Written when `brotli` is installed and the tool is writing; otherwise the committed file stays as it is."""
    if brotli is not None and "--check" not in sys.argv:
        f = TTFont(io.BytesIO(source), recalcTimestamp=False)
        f.flavor = "woff2"
        return _save(f)
    if not existing.is_file():
        raise SystemExit(f"{existing} is missing and `brotli` is not installed to write it")
    return existing.read_bytes()


def check_woff2(source: bytes, data: bytes) -> None:
    """With `brotli`: the WOFF2 file holds the source font (glyph order, cmap, metrics)."""
    if brotli is None:
        return
    a, b = TTFont(io.BytesIO(source)), TTFont(io.BytesIO(data))
    assert a.getGlyphOrder() == b.getGlyphOrder()
    assert a["cmap"].getBestCmap() == b["cmap"].getBestCmap()
    assert a["hmtx"].metrics == b["hmtx"].metrics and a["head"].unitsPerEm == b["head"].unitsPerEm


# ---------------------------------------------------------------------------------------------- facts from bytes

def directory(data: bytes, index: int) -> dict:
    """tag -> (offset, length) of one face's table directory, read with struct."""
    base = struct.unpack_from(">I", data, 12 + 4 * index)[0] if data[:4] == b"ttcf" else 0
    n = struct.unpack_from(">H", data, base + 4)[0]
    out = {}
    for i in range(n):
        tag, _, off, ln = struct.unpack_from(">4sIII", data, base + 12 + 16 * i)
        out[tag.decode("latin-1")] = (off, ln)
    return out


def face_count(data: bytes) -> int:
    return struct.unpack_from(">I", data, 8)[0] if data[:4] == b"ttcf" else 1


def style_of(tt: TTFont) -> dict:
    """The family's rule (docs/ops-parse.md, `style`) applied to the table fields."""
    has = "OS/2" in tt
    fs = tt["OS/2"].fsSelection if has else 0
    weight = tt["OS/2"].usWeightClass if has else 0
    mac = tt["head"].macStyle
    return {"is_bold": bool(fs & 0x20 or mac & 1 or weight >= 600), "is_italic": bool(fs & 0x01 or fs & 0x200 or mac & 2)}


def names_of(tt: TTFont) -> dict:
    """Role -> string or None: the role's ID, the Windows English record, else the Macintosh English one."""
    recs = {}
    if "name" in tt:
        for r in tt["name"].names:
            if (r.platformID, r.langID) in ((3, 0x409), (1, 0)):
                recs.setdefault((r.nameID, r.platformID), r.toUnicode().strip())

    def get(i):
        return recs.get((i, 3)) or recs.get((i, 1)) or None
    out = {}
    for role, ids in (("family", (16, 1)), ("subfamily", (17, 2)), ("full", (4,)), ("postscript", (6,))):
        out[role] = next((s for s in (get(i) for i in ids) if s), None)
    return out


# ---------------------------------------------------------------------------------------------- cases

def _fmt(v: float):
    return int(v) if v == int(v) else v


def build(font_files, FONTS: Path, tool_versions: dict, case_json, spread, ttx, Face, variable, ROOT: Path) -> dict:
    """Every file this module writes, by path relative to the repository."""
    files = {}
    SUITE = "suites/parse/own"

    def add(key, kind, cid, origin, refs, fonts, args, expect, prov, tags=()):
        op = {"type": "parse", "fonts": fonts, "args": args}
        files[f"{SUITE}/{key}/{kind}/case.json"] = case_json(cid, origin, refs, op, expect, prov, tags)

    def prov_of(rel, index, data, **extra):
        return {"font": rel, "face": index, "font_sha256": hashlib.sha256(data).hexdigest(), **tool_versions, **extra}

    def digests(key, rel, index, data, tags, extra_absent=("ZZZZ",)):
        d = directory(data, index)
        assert set(d) == set(tags), (rel, index, sorted(set(d) ^ set(tags)))
        hbface = hb.Face(hb.Blob(data), index)
        asked = sorted(tags) + [t for t in extra_absent if t not in d]
        want = {}
        for t in asked:
            if t in d:
                off, ln = d[t]
                body = data[off:off + ln]
                assert bytes(hbface.reference_table(t).data) == body, (rel, index, t)
                want[t] = {"length": ln, "sha256": hashlib.sha256(body).hexdigest()}
            else:
                want[t] = None
        add(key, "table-digests", f"own:parse/{key}/table-digests", "spec", [OTFF],
            [{"path": rel, "face": index}], {"queries": {"table_digests": asked}}, {"table_digests": want},
            prov_of(rel, index, data, note="length and SHA-256 of each table as the directory states it, from the file bytes; HarfBuzz returns the same bytes"))

    # --- every font of the corpus: face count, style, table digests, and axes of a static font
    for path in font_files:
        data = path.read_bytes()
        rel = path.relative_to(FONTS).as_posix()
        count = face_count(data)
        assert count == hb.Face(hb.Blob(data), 0).count, rel
        for index in range(count):
            key = path.stem.lower() + (f"-face{index}" if count > 1 else "")
            tags = Face(path, index).tags
            fonts = [{"path": rel, "face": index}]
            prov = prov_of(rel, index, data)
            add(key, "faces", f"own:parse/{key}/faces", "spec", [OTFF], fonts, {"queries": {"faces": True}}, {"faces": count}, prov)
            tt = TTFont(path, fontNumber=index, lazy=True)
            add(key, "style", f"own:parse/{key}/style", "spec", [OS2, HEAD], fonts, {"queries": {"style": True}},
                {"style": style_of(tt)}, dict(prov, fields=_fields(tt)))
            digests(key, rel, index, data, tags)
            if "fvar" not in tags:
                add(key, "axes-static", f"own:parse/{key}/axes", "spec", [FVAR], fonts,
                    {"queries": {"axes": True, "instance_names": True}},
                    {"axes": {"axes": [], "instances": []}, "instance_names": []}, prov)

    # --- the derived fonts
    source = (FONTS / SOURCE).read_bytes()
    derived = derived_fonts(source)
    woff2 = woff2_bytes(source, FONTS / WOFF2)
    check_woff2(source, woff2)
    for rel, data in derived.items():
        files[f"fonts/{rel}"] = data
    files[f"fonts/{WOFF2}"] = woff2

    for group in (STYLE_FONTS, NAME_FONTS, OTHER_FONTS):
        for name, (_, why) in group.items():
            rel = f"derived/{name}.ttf"
            data = derived[rel]
            key = f"derived-{name}"
            fonts = [{"path": rel, "face": 0}]
            tt = TTFont(io.BytesIO(data), lazy=True)
            prov = prov_of(rel, 0, data, recipe=f"{SOURCE} with one change (tools/record/identity.py): {why}")
            tags = sorted(directory(data, 0))
            digests(key, rel, 0, data, tags)
            if name in STYLE_FONTS:
                add(key, "style", f"own:parse/{key}/style", "spec", [OS2, HEAD], fonts, {"queries": {"style": True}},
                    {"style": style_of(tt)}, dict(prov, fields=_fields(tt)))
                if "OS/2" in tags:
                    add(key, "weight", f"own:parse/{key}/weight", "spec", [OS2], fonts,
                        {"queries": {"metrics": ["weight"]}}, {"metrics": {"weight": tt["OS/2"].usWeightClass}}, prov)
                    assert tt["OS/2"].usWeightClass in (400, 599, 600, 700)
            if name in NAME_FONTS:
                roles = ["family", "subfamily", "full", "postscript"]
                add(key, "names", f"own:parse/{key}/names", "spec", [NAME], fonts, {"queries": {"names": roles}},
                    {"names": names_of(tt)}, prov)
                add(key, "tables", f"own:parse/{key}/tables", "spec", [OTFF], fonts, {"queries": {"tables": ["name", "head"]}},
                    {"tables": {"name": "name" in tags, "head": True}}, prov)
            if name == "empty-table":
                add(key, "tables", f"own:parse/{key}/tables", "spec", [OTFF], fonts, {"queries": {"tables": [EMPTY_TAG, "ZZZZ"]}},
                    {"tables": {EMPTY_TAG: True, "ZZZZ": False}}, prov)

    # --- WOFF2: the decoded font answers as the source font does
    src_path = FONTS / SOURCE
    f = Face(src_path, 0)
    cm = f.cmap()
    sample = spread(sorted(cm), 12)
    hm = f.hmtx()
    gids = sorted({0, 1, f.glyph_count - 1} | {cm[c] for c in sample})
    names = f.names()
    wprov = {"font": WOFF2, "face": 0, "font_sha256": hashlib.sha256(woff2).hexdigest(), **tool_versions,
             "note": f"the WOFF2 packaging of {SOURCE} (fontTools, brotli); a library that reads WOFF2 answers what the source font does"}
    fonts = [{"path": WOFF2, "face": 0}]
    wk = "woff2-notosans-subset-regular"
    m = f.metrics()
    add(wk, "metrics", f"own:parse/{wk}/metrics", "spec", [WOFF2_SPEC, HEAD], fonts,
        {"queries": {"metrics": ["units_per_em", "glyph_count", "outline_format", "ascender", "descender", "line_gap"]}},
        {"metrics": {k: m[k] for k in ("units_per_em", "glyph_count", "outline_format", "ascender", "descender", "line_gap")}}, wprov)
    add(wk, "names", f"own:parse/{wk}/names", "spec", [WOFF2_SPEC, NAME], fonts, {"queries": {"names": list(names)}}, {"names": names}, wprov)
    add(wk, "cmap", f"own:parse/{wk}/cmap", "spec", [WOFF2_SPEC], fonts, {"queries": {"cmap": sample}},
        {"cmap": {str(c): cm[c] for c in sample}}, wprov)
    add(wk, "glyphs", f"own:parse/{wk}/glyphs", "spec", [WOFF2_SPEC], fonts, {"queries": {"glyphs": gids}},
        {"glyphs": {str(g): {"advance": hm[g][0], "lsb": hm[g][1]} for g in gids}}, wprov)
    add(wk, "faces", f"own:parse/{wk}/faces", "spec", [WOFF2_SPEC], fonts, {"queries": {"faces": True}}, {"faces": 1}, wprov)

    # --- variable fonts: coordinates, normalised coordinates, names, bearings, style and weight at an instance
    for path in font_files:
        spec = variable.INSTANCES.get(path.name)
        if spec is None:
            continue
        data = path.read_bytes()
        rel = path.relative_to(FONTS).as_posix()
        key = path.stem.lower()
        face = hb.Face(data)
        axes = face.axis_infos
        info = Face(path, 0)
        tt = TTFont(path, lazy=True)
        fonts = [{"path": rel, "face": 0}]
        prov = prov_of(rel, 0, data)
        axes_ans = variable.axes_answer(face, path, 0, ttx)
        ps_ids = {i.subfamilyNameID: i.postscriptNameID for i in tt["fvar"].instances}
        names_by_id = {r.nameID: r.toUnicode().strip() for r in tt["name"].names if (r.platformID, r.langID) in ((3, 0x409), (1, 0))}
        inst_names = []
        for inst, a in zip(tt["fvar"].instances, axes_ans["instances"]):
            pid = inst.postscriptNameID
            inst_names.append({"name": a["name"], "postscript_name": names_by_id.get(pid) if pid != 0xFFFF else None})
        add(key, "instance-names", f"own:parse/{key}/instance-names", "spec", [FVAR, NAME], fonts,
            {"queries": {"instance_names": True}}, {"instance_names": inst_names}, prov)

        def expect_for(full):
            hbf = variable.hb_font(data, full)
            raw = hbf.get_var_coords_normalized()
            ints = [round(v * 16384) for v in raw]
            mine = normalised(tt, full)
            # HarfBuzz works in 16.16 and rounds once at the end, the restatement in floating point: one unit apart at most.
            assert len(mine) == len(ints) and all(abs(a - b) <= 1 for a, b in zip(ints, mine)), (path.name, full, ints, mine)
            return {"variations": {a.tag: _fmt(full[a.tag]) for a in axes}, "normalized": ints if any(ints) else [], "normalized_tolerance": 1}

        gids_all = sorted({info.cmap()[ord(c)] for c in spec["chars"] if ord(c) in info.cmap()} | {0})
        weight = info.os2("usWeightClass")
        for name, loc, note in spec["cases"]:
            full = variable.clamp(loc, axes)
            want = expect_for(full)
            add(key, f"instance-{name}", f"own:parse/{key}/instance-{name}", "harfbuzz", [FVAR, AVAR], fonts,
                {"variations": {t: _fmt(v) for t, v in loc.items()},
                 "queries": {"variations": True, "normalized": True, "metrics": ["weight"]}},
                {**want, "metrics": {"weight": weight}}, dict(prov, note=note + "; the weight is the font's OS/2 field at every instance"))
            if name in ("wght-900",):
                add(key, f"style-{name}", f"own:parse/{key}/style-{name}", "spec", [OS2, HEAD], fonts,
                    {"variations": {t: _fmt(v) for t, v in loc.items()}, "queries": {"style": True}},
                    {"style": style_of(tt)}, dict(prov, note="the style is the font's fields at every instance, not the axis value"))
        # instances asked by name: the first fvar instance with that name, ignoring case
        by_name = {}
        for inst in axes_ans["instances"]:
            by_name.setdefault(inst["name"].lower(), inst)
        for asked in BY_NAME.get(path.name, []):
            inst = by_name[asked.lower()]
            full = variable.clamp({t: v for t, v in inst["coordinates"].items()}, axes)
            want = expect_for(full)
            hbf = variable.hb_font(data, full)
            advs = {str(g): hbf.get_glyph_h_advance(g) for g in gids_all[:10]}
            add(key, f"instance-name-{asked.lower()}", f"own:parse/{key}/instance-name-{asked.lower()}", "harfbuzz", [FVAR],
                fonts, {"instance": asked, "queries": {"variations": True, "normalized": True, "advances": [int(g) for g in advs]}},
                {**want, "advances": advs}, dict(prov, note=f"the named instance {inst['name']}, asked as {asked!r} (compared ignoring case)"))
        # left side bearings of an instance (TrueType outlines only: HarfBuzz and the instancer must agree)
        if "glyf" in info.tags:
            for name in ("wght-700", "wdth-62.5", "wght-700-wdth-80"):
                if not any(c[0] == name for c in spec["cases"]):
                    continue
                loc = dict(next(c for c in spec["cases"] if c[0] == name)[1])
                full = variable.clamp(loc, axes)
                hbf = variable.hb_font(data, full)
                order = TTFont(io.BytesIO(variable.baked(data, full))).getGlyphOrder()
                baked = TTFont(io.BytesIO(variable.baked(data, full)))
                glyphs = {}
                for g in gids_all + info.composites()[:3]:
                    ext = hbf.get_glyph_extents(g)
                    lsb = baked["hmtx"][order[g]][1]
                    if ext is not None and ext.x_bearing == lsb:
                        glyphs[str(g)] = {"advance": hbf.get_glyph_h_advance(g), "lsb": lsb}
                assert len(glyphs) >= 8, (path.name, name, len(glyphs))
                add(key, f"bearings-{name}", f"own:parse/{key}/bearings-{name}", "harfbuzz", [HVAR], fonts,
                    {"variations": {t: _fmt(v) for t, v in loc.items()}, "queries": {"glyphs": [int(g) for g in glyphs]}},
                    {"glyphs": glyphs}, dict(prov, note="advance from HarfBuzz; left side bearing is the glyph's xMin at the instance, asked only where HarfBuzz's extents and the instancer's hmtx agree to the unit"))
    return files


def _fields(tt: TTFont) -> dict:
    has = "OS/2" in tt
    return {"fsSelection": tt["OS/2"].fsSelection if has else None, "usWeightClass": tt["OS/2"].usWeightClass if has else None,
            "macStyle": tt["head"].macStyle}


def normalised(tt: TTFont, full: dict) -> list:
    """docs/variations.md steps 2 and 3 and 4 from the `fvar` and `avar` tables: the 2.14 integers."""
    out = []
    for a in tt["fvar"].axes:
        v = min(max(full[a.axisTag], a.minValue), a.maxValue)
        d = a.defaultValue
        n = 0.0 if v == d else (v - d) / (d - a.minValue) if v < d else (v - d) / (a.maxValue - d)
        seg = tt["avar"].segments.get(a.axisTag) if "avar" in tt else None
        if seg:
            pts = sorted(seg.items())
            for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
                if x0 <= n <= x1:
                    n = y0 if x1 == x0 else y0 + (y1 - y0) * (n - x0) / (x1 - x0)
                    break
        out.append(round(n * 16384))
    return out
