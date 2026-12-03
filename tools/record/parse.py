#!/usr/bin/env python3
"""Records the `parse` suite's expectations from the font bytes.

    record/parse.py            write suites/parse/own/ and fonts/hostile/
    record/parse.py --check    fail when a committed file differs from what the tools produce now

Run it with the interpreter of a venv holding `uharfbuzz` and `fonttools` (versions in docs/recording.md).
Two black boxes answer, and neither is read as source:

* `ttx` (fontTools' command line) dumps the tables the OpenType specification defines, which gives the
  table directory, metrics, names, cmap and hmtx exactly as the bytes state them.
* `uharfbuzz` gives the nominal glyph for a code point, the advance, and the outline as draw callbacks.
  The recorder checks that the two agree on every cmap lookup and advance it records.

The runner never calls this; its output is committed data.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import uharfbuzz as hb

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from onefont_kit.ops import parse as judge  # noqa: E402
from record import geometry, hostile, identity, variable  # noqa: E402

SUITE = ROOT / "suites" / "parse" / "own"
FONTS = ROOT / "fonts"
SKIP_DIRS = {"hostile", "robust", "derived", "lookups", "colour"}  # lookups: synthetic fonts for the shape suite; colour: a bitmap-only font for the fallback suite; neither is a parse subject
ABSENT_TABLES = ["COLR", "vhea", "ZZZZ"]
CMAP_SAMPLE = 36
GLYPH_SAMPLE = 24
OUTLINE_SAMPLE = 18
OS2_REQUIRED = True

REFS = {
    "tables": ["https://learn.microsoft.com/typography/opentype/spec/otff#table-directory"],
    "metrics-core": ["https://learn.microsoft.com/typography/opentype/spec/head",
                     "https://learn.microsoft.com/typography/opentype/spec/maxp"],
    "metrics-line": ["https://learn.microsoft.com/typography/opentype/spec/hhea"],
    "metrics-os2-post": ["https://learn.microsoft.com/typography/opentype/spec/os2",
                         "https://learn.microsoft.com/typography/opentype/spec/post"],
    "names": ["https://learn.microsoft.com/typography/opentype/spec/name"],
    "cmap": ["https://learn.microsoft.com/typography/opentype/spec/cmap"],
    "glyphs": ["https://learn.microsoft.com/typography/opentype/spec/hmtx"],
    "outlines": ["https://learn.microsoft.com/typography/opentype/spec/glyf",
                 "https://learn.microsoft.com/typography/opentype/spec/cff"],
}
ORIGIN = {"cmap": "harfbuzz", "outlines": "harfbuzz"}
METRIC_GROUPS = {
    "metrics-core": ["units_per_em", "glyph_count", "outline_format"],
    "metrics-line": ["ascender", "descender", "line_gap"],
    "metrics-os2-post": ["weight", "underline_position", "underline_thickness", "strikeout_position",
                         "strikeout_size", "x_height", "cap_height", "subscript_y_offset",
                         "superscript_y_offset"],
}


def versions() -> dict:
    import fontTools
    import importlib.metadata as md
    return {"harfbuzz": hb.version_string(), "uharfbuzz": md.version("uharfbuzz"), "fonttools": fontTools.version}


def ttx(path: Path, face: int, *tables: str) -> ET.Element:
    """One face's tables as fontTools writes them. `-l` lists; named tables come back as XML."""
    with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as d:
        out = Path(d) / "o.ttx"
        cmd = [str(Path(sys.executable).parent / "ttx"), "-q", "-y", str(face), "-o", str(out)]
        for t in tables:
            cmd += ["-t", t]
        r = subprocess.run(cmd + [str(path)], capture_output=True, text=True)
        if r.returncode or not out.exists():
            raise SystemExit(f"ttx failed on {path} face {face}: {r.stderr[-300:]}")
        return ET.parse(out).getroot()


def ttx_tags(path: Path, face: int) -> list:
    r = subprocess.run([str(Path(sys.executable).parent / "ttx"), "-l", "-y", str(face), str(path)],
                       capture_output=True, text=True, check=True)
    tags = []
    for line in r.stdout.splitlines():
        m = re.match(r"^\s{2,}(.{4})\s+0x[0-9A-F]{8}\s+\d+\s+\d+\s*$", line)
        if m:
            tags.append(m.group(1))
    return tags


def val(root, table, field):
    e = root.find(f"./{table}/{field}")
    return None if e is None else e.get("value")


def face_count(data: bytes) -> int:
    return struct.unpack(">I", data[8:12])[0] if data[:4] == b"ttcf" else 1


def spread(items: list, n: int) -> list:
    if len(items) <= n:
        return list(items)
    return [items[round(i * (len(items) - 1) / (n - 1))] for i in range(n)]


class Face:
    def __init__(self, path: Path, index: int):
        self.path, self.index = path, index
        self.data = path.read_bytes()
        self.hbface = hb.Face(hb.Blob(self.data), index)
        self.font = hb.Font(self.hbface)
        self.tags = ttx_tags(path, index)
        self.tt = ttx(path, index, "head", "hhea", "maxp", "post", "name", "hmtx", "GlyphOrder", "cmap",
                      *(["OS/2"] if "OS/2" in self.tags else []))
        self.glyph_count = int(val(self.tt, "maxp", "numGlyphs"))
        order = {e.get("name"): int(e.get("id")) for e in self.tt.findall("./GlyphOrder/GlyphID")}
        self.gid_of = order
        assert self.glyph_count == self.hbface.glyph_count == len(order), (path, index)

    def cmap(self) -> dict:
        """code point -> glyph id from the best Unicode subtable, in the order of preference the OpenType
        specification's cmap notes give (full repertoire first)."""
        want = [("3", "10"), ("0", "4"), ("0", "6"), ("3", "1"), ("0", "3"), ("0", "2"), ("0", "1"), ("0", "0")]
        subs = {}
        for e in self.tt.findall("./cmap/*"):
            if e.get("platformID") is not None:
                subs[(e.get("platformID"), e.get("platEncID"))] = e
        for key in want:
            if key in subs:
                return {int(m.get("code"), 16): self.gid_of[m.get("name")] for m in subs[key].findall("map")}
        raise SystemExit(f"{self.path}: no Unicode cmap")

    def os2(self, field, default=0):
        v = val(self.tt, "OS_2", field)
        return default if v is None else int(v)

    def metrics(self) -> dict:
        has_os2 = "OS/2" in self.tags
        v2 = has_os2 and self.os2("version") >= 2
        return {
            "units_per_em": int(val(self.tt, "head", "unitsPerEm")),
            "glyph_count": self.glyph_count,
            "outline_format": "truetype" if "glyf" in self.tags else "cff2" if "CFF2" in self.tags else "cff",
            "ascender": int(val(self.tt, "hhea", "ascent")),
            "descender": int(val(self.tt, "hhea", "descent")),
            "line_gap": int(val(self.tt, "hhea", "lineGap")),
            "weight": self.os2("usWeightClass"),
            "underline_position": int(val(self.tt, "post", "underlinePosition")),
            "underline_thickness": int(val(self.tt, "post", "underlineThickness")),
            "strikeout_position": self.os2("yStrikeoutPosition"),
            "strikeout_size": self.os2("yStrikeoutSize"),
            "x_height": self.os2("sxHeight") if v2 else 0,
            "cap_height": self.os2("sCapHeight") if v2 else 0,
            "subscript_y_offset": self.os2("ySubscriptYOffset"),
            "superscript_y_offset": self.os2("ySuperscriptYOffset"),
        }

    def names(self) -> dict:
        """Role -> string. A role's name ID, then the English (United States) Windows record, else the
        English Macintosh one; absent when the font has none."""
        recs = {}
        for e in self.tt.findall("./name/namerecord"):
            key = (int(e.get("nameID")), e.get("platformID"), e.get("langID"))
            recs.setdefault(key, (e.text or "").strip())

        def get(i):
            return recs.get((i, "3", "0x409")) or recs.get((i, "1", "0x0"))
        out = {}
        for role, ids in (("family", (16, 1)), ("subfamily", (17, 2)), ("full", (4,)), ("postscript", (6,))):
            for i in ids:
                s = get(i)
                if s:
                    out[role] = s
                    break
        return out

    def hmtx(self) -> list:
        by_gid = {self.gid_of[e.get("name")]: (int(e.get("width")), int(e.get("lsb"))) for e in self.tt.findall("./hmtx/mtx")}
        return [by_gid[g] for g in range(self.glyph_count)]

    def outline(self, gid: int) -> list:
        cmds = []

        class S:
            pass
        df = hb.DrawFuncs()
        df.set_move_to_func(lambda x, y, st: cmds.append(["M", x, y]))
        df.set_line_to_func(lambda x, y, st: cmds.append(["L", x, y]))
        df.set_quadratic_to_func(lambda cx, cy, x, y, st: cmds.append(["Q", cx, cy, x, y]))
        df.set_cubic_to_func(lambda a, b, c, d, x, y, st: cmds.append(["C", a, b, c, d, x, y]))
        df.set_close_path_func(lambda st: cmds.append(["Z"]))
        self.font.draw_glyph(gid, df, None)
        return judge.outline_commands(judge.canonical_outline(cmds))

    def composites(self) -> list:
        if "glyf" not in self.tags:
            return []
        root = ttx(self.path, self.index, "glyf")
        return [self.gid_of[g.get("name")] for g in root.findall("./glyf/TTGlyph") if g.find("component") is not None]


def font_files() -> list:
    return sorted(p for p in FONTS.rglob("*") if p.suffix.lower() in (".ttf", ".otf", ".ttc")
                  and not SKIP_DIRS & set(p.relative_to(FONTS).parts))


def dump(obj, depth=0, limit=3) -> str:
    """JSON that keeps the top of a case file readable and each outline on one line."""
    if isinstance(obj, dict) and depth < limit:
        if not obj:
            return "{}"
        pad = " " * (depth + 1)
        items = [f"{pad}{json.dumps(k)}: {dump(v, depth + 1, limit)}" for k, v in obj.items()]
        return "{\n" + ",\n".join(items) + "\n" + " " * depth + "}"
    return json.dumps(obj, separators=(", ", ": "))


def case_json(cid, origin, refs, op, expect, prov, tags=(), requires=()) -> bytes:
    meta = {"id": cid, "suite": "parse", "origin": origin, "refs": refs, "tags": list(tags),
            "provenance": prov, "operation": op, "expect": expect}
    if requires:  # only a case that needs more than the operation names it, so older cases stay as they were
        meta = {**{k: meta[k] for k in ("id", "suite", "origin", "refs", "tags")}, "requires": list(requires),
                **{k: meta[k] for k in ("provenance", "operation", "expect")}}
    return (dump(meta, 0, 4) + "\n").encode("ascii")


def face_cases(path: Path, index: int, tool_versions: dict) -> dict:
    rel = path.relative_to(FONTS).as_posix()
    f = Face(path, index)
    key = path.stem.lower() + (f"-face{index}" if face_count(f.data) > 1 else "")
    prov = {"font": rel, "face": index, "font_sha256": hashlib.sha256(f.data).hexdigest(), **tool_versions}
    fonts = [{"path": rel, "face": index}]
    files = {}

    def add(kind, queries, expect):
        cid = f"own:parse/{key}/{kind}"
        op = {"type": "parse", "fonts": fonts, "args": {"queries": queries}}
        files[f"{key}/{kind}/case.json"] = case_json(
            cid, ORIGIN.get(kind.split("-")[0], "spec"), REFS[kind], op, expect, prov)

    tags = [t for t in f.tags]
    probe = tags + [t for t in ABSENT_TABLES if t not in tags]
    add("tables", {"tables": probe}, {"tables": {t: t in tags for t in probe}})

    m = f.metrics()
    for group, names in METRIC_GROUPS.items():
        if group == "metrics-os2-post" and "OS/2" not in tags:
            continue
        add(group, {"metrics": names}, {"metrics": {n: m[n] for n in names}})

    names = f.names()
    add("names", {"names": list(names)}, {"names": names})

    cm = f.cmap()
    cps = sorted(cm)
    sample = spread(cps, CMAP_SAMPLE)
    unmapped = [c for c in (0x0, 0xFFFF, 0x10FFFF, cps[0] - 1, cps[-1] + 1) if 0 <= c <= 0x10FFFF and c not in cm]
    asked = sorted(set(sample) | set(unmapped))
    expect_cmap = {}
    for c in asked:
        g = f.font.get_nominal_glyph(c) or 0
        assert g == cm.get(c, 0), (path, index, hex(c), g, cm.get(c, 0))
        expect_cmap[str(c)] = g
    add("cmap", {"cmap": asked}, {"cmap": expect_cmap})

    hm = f.hmtx()
    n_long = int(val(f.tt, "hhea", "numberOfHMetrics"))
    gids = {0, 1, f.glyph_count - 1, n_long - 1, min(n_long, f.glyph_count - 1)}
    gids |= {cm[c] for c in spread(cps, GLYPH_SAMPLE // 2)}
    gids |= set(spread(list(range(f.glyph_count)), GLYPH_SAMPLE // 2))
    gids = sorted(g for g in gids if 0 <= g < f.glyph_count)[: GLYPH_SAMPLE + 8]
    glyphs = {}
    for g in gids:
        adv, lsb = hm[g]
        assert adv == f.font.get_glyph_h_advance(g), (path, index, g)
        glyphs[str(g)] = {"advance": adv, "lsb": lsb}
    add("glyphs", {"glyphs": gids}, {"glyphs": glyphs})

    og = {0, f.glyph_count - 1} | {cm[c] for c in spread(cps, OUTLINE_SAMPLE // 2)}
    og |= set(f.composites()[:6])
    ids = sorted(g for g in og if g < f.glyph_count)
    ids = sorted(set(spread(ids, OUTLINE_SAMPLE)) | set(f.composites()[:3]))
    add("outlines", {"outlines": ids}, {"outlines": {str(g): f.outline(g) for g in ids}})
    return files


def build(tool_versions: dict) -> dict:
    """Every file this tool writes, by path relative to the repository."""
    files = {}
    for path in font_files():
        data = path.read_bytes()
        for index in range(face_count(data)):
            for rel, content in face_cases(path, index, tool_versions).items():
                files[f"suites/parse/own/{rel}"] = content
    files.update({f"suites/parse/own/{rel}": c for rel, c in variable.build(
        font_files(), FONTS, tool_versions, case_json, spread, ttx, Face, judge.outline_commands,
        judge.canonical_outline, judge.outlines_close).items()})
    files.update(identity.build(font_files(), FONTS, tool_versions, case_json, spread, ttx, Face, variable, ROOT))
    files.update({f"suites/parse/own/{rel}": c for rel, c in geometry.build(
        font_files(), FONTS, tool_versions, case_json, spread, Face, judge.outline_commands,
        judge.canonical_outline).items()})
    files.update(hostile.build(FONTS / "NotoSansHebrew-Subset-Regular.ttf", FONTS / "NotoSansCJK-Subset.otf",
                               FONTS / "NotoSans-Subset.ttc", tool_versions, case_json, dump, FONTS / "NotoSans-Variable-Subset.ttf"))
    return files


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    files = build(versions())
    if not args.check:
        for d in (SUITE, FONTS / "hostile", FONTS / "derived"):
            if d.exists():
                for p in sorted(d.rglob("*"), reverse=True):
                    p.unlink() if p.is_file() else p.rmdir()
        for rel, content in sorted(files.items()):
            p = ROOT / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(content)
        print(f"wrote {len(files)} files")
        return 0
    drift = []
    have = {p.relative_to(ROOT).as_posix() for d in (SUITE, FONTS / "hostile", FONTS / "derived") if d.exists() for p in d.rglob("*") if p.is_file()}
    for rel in sorted(set(files) | have):
        if rel not in files:
            drift.append(f"extra: {rel}")
        elif not (ROOT / rel).is_file():
            drift.append(f"missing: {rel}")
        elif (ROOT / rel).read_bytes() != files[rel]:
            drift.append(f"differs: {rel}")
    for d in drift:
        print(d, file=sys.stderr)
    print(f"{len(files)} files checked, {len(drift)} differ")
    return 1 if drift else 0


if __name__ == "__main__":
    sys.exit(main())
