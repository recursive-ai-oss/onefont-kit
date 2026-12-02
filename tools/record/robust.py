"""Robustness cases: hostile fonts and limits for `shape`, `parse` and `fallback` (docs/ops-shape.md, Robust).

    python tools/record/robust.py             write fonts/robust/ and suites/{shape,parse,fallback}/robust/
    python tools/record/robust.py --check     fail when a committed file differs, is missing or is extra
    python tools/record/robust.py --source-rows   print the rows fonts/SOURCE.md needs

The cases carry no expected values: they are `{"robust": true}`, which asks only that a library answers `ok`
or refuses with one of the operation's error categories, within the adapter's time limit. So nothing here
needs a reference engine: the fonts are built from byte arithmetic (tools/record/sfnt.py) or are byte edits
of an existing corpus font, like `hostile.py`. Plain Python, no third-party package.
"""

from __future__ import annotations

import hashlib
import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sfnt as S  # noqa: E402
from sfnt import build, u16, u32, i16  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
FONTS = ROOT / "fonts"
OWNED = ("fonts/robust", "suites/shape/robust", "suites/parse/robust", "suites/fallback/robust")
RECIPE = "tools/record/robust.py"
REFS_LAYOUT = ["https://learn.microsoft.com/typography/opentype/spec/gsub",
               "https://learn.microsoft.com/typography/opentype/spec/gpos",
               "https://learn.microsoft.com/typography/opentype/spec/gdef"]
REFS_VARIABLE = ["https://learn.microsoft.com/typography/opentype/spec/otvarcommonformats",
                 "https://learn.microsoft.com/typography/opentype/spec/fvar",
                 "https://learn.microsoft.com/typography/opentype/spec/gvar"]
REFS_OUTLINE = ["https://learn.microsoft.com/typography/opentype/spec/glyf",
                "https://learn.microsoft.com/typography/opentype/spec/cff",
                "https://adobe-type-tools.github.io/font-tech-notes/pdfs/5177.Type2.pdf"]

CORE_QUERIES = {"metrics": ["units_per_em", "glyph_count", "outline_format"], "cmap": [65]}
SHAPE_ARGS = {"direction": "ltr", "script": "Latn", "language": None, "features": []}


class Lcg:
    """A fixed generator, so a seed always gives the same damage."""
    def __init__(self, seed):
        self.s = seed & 0xFFFFFFFF

    def next(self, n):
        self.s = (self.s * 1664525 + 1013904223) & 0xFFFFFFFF
        return (self.s >> 8) % n


# ---- the layout test fonts -------------------------------------------------------------------------------

# Glyphs of every synthetic layout font: 0 .notdef, 1-8 the letters A-H, 9 and 10 combining marks
# (U+0301, U+0302), 11 the space.
LETTERS = list(range(1, 9))
MARKS = [9, 10]
SPACE = 11
MAPPING = {0x41 + i: 1 + i for i in range(8)} | {0x301: 9, 0x302: 10, 0x20: 11}


def layout_font(gsub=None, gpos=None, gdef=None, extra=None) -> bytes:
    glyphs = [S.square()] * 11 + [b""]
    adv = [600] * 9 + [0, 0] + [300]
    assert len(adv) == len(glyphs) == 12
    tables = {}
    if gsub is not None:
        tables["GSUB"] = gsub
    if gpos is not None:
        tables["GPOS"] = gpos
    if gdef is not None:
        tables["GDEF"] = gdef
    tables.update(extra or {})
    return S.glyf_font(glyphs, adv, MAPPING, tables)


def all_features(tags, n):
    return [(t, list(range(n))) for t in tags]


GSUB_TAGS = ("ccmp", "liga", "calt")
GPOS_TAGS = ("curs", "kern", "mark", "mkmk")
GDEF_CLASSES = [(1, 8, 1), (9, 10, 3)]
A, B, C, D, E, F, G, H = LETTERS


def gsub_of(lookups, order=None, tags=GSUB_TAGS):
    n = len(order) if order is not None else len(lookups)
    return S.layout(lookups, all_features(tags, n), order)


def gpos_of(lookups, order=None, tags=GPOS_TAGS):
    n = len(order) if order is not None else len(lookups)
    return S.layout(lookups, all_features(tags, n), order)


def rich_layout_tables() -> dict:
    """A GSUB, GPOS and GDEF that between them use every table kind the truncation and byte-flip cases damage."""
    gsub = gsub_of([
        S.lookup(1, [S.single_delta([A, B], 1)]),
        S.lookup(2, [S.multiple([C], [[C, D]])]),
        S.lookup(4, [S.ligature([A], [[(E, [B])]])]),
        S.lookup(5, [S.context1([A], [[([B], [(0, 0)])]])]),
        S.lookup(6, [S.chain3([[G]], [[A]], [[B]], [(0, 0)])]),
        S.lookup(7, [S.ext(1, S.single_list([H], [A]))]),
        S.lookup(8, [S.reverse_chain([A], [], [[B]], [C])]),
        S.lookup(5, [S.context2([A], S.classdef2([(1, 4, 1), (5, 8, 2)]), [None, [([1], [(0, 0)])], None])]),
    ])
    c1 = S.classdef2([(A, B, 1)])
    c2 = S.classdef2([(A, D, 1)])
    gpos = gpos_of([
        S.lookup(1, [S.pos_single([A, B], 10)]),
        S.lookup(2, [S.pair_classes([A, B], c1, c2, 2, 2, [0, 0, 0, -20])]),
        S.lookup(3, [S.cursive([A], (0, 300), (600, 300))]),
        S.lookup(4, [S.mark_attach(MARKS, LETTERS, MARKS, LETTERS, (300, 700), (0, 0))]),
        S.lookup(6, [S.mark_attach(MARKS, MARKS, MARKS, MARKS, (0, 200), (0, 0))]),
        S.lookup(9, [S.ext(1, S.pos_single([C], 5))]),
    ])
    gd = S.gdef(GDEF_CLASSES, mark_sets=[[9]], attach=[(A, [0, 1])], lig_carets=[(E, [300])],
                mark_attach_classes=[(9, 10, 1)])
    return {"GSUB": gsub, "GPOS": gpos, "GDEF": gd}


def multiple_bomb(copies, lookups):
    """Each lookup turns every A into `copies` glyphs A; run `lookups` of them one after another."""
    return gsub_of([S.lookup(2, [S.multiple([A], [[A] * copies])]) for _ in range(lookups)])


def self_recursive_context():
    return gsub_of([S.lookup(5, [S.context1([A], [[([], [(0, 0)])]])])])


def layout_fonts() -> dict:
    """name -> (font bytes, text, note, tags) for the hostile layout fonts."""
    out = {}

    def add(name, font, note, text="ABCDEFGH" * 8, tags=("layout",)):
        out[name] = (font, text, note, list(tags))

    # Lookups that call themselves or each other: the nesting limit has to stop them.
    add("gsub-context-calls-itself", layout_font(gsub=self_recursive_context()),
        "a context lookup whose only action is to apply the same lookup at the same position")
    add("gsub-chain-context-calls-itself", layout_font(gsub=gsub_of(
        [S.lookup(6, [S.chain3([], [[A]], [], [(0, 0)])])])),
        "a chained context (format 3) lookup that applies itself to the glyph it just matched")
    add("gsub-contexts-call-each-other", layout_font(gsub=gsub_of([
        S.lookup(5, [S.context1([A], [[([], [(0, 1)])]])]), S.lookup(5, [S.context1([A], [[([], [(0, 0)])]])])])),
        "two context lookups, each applying the other at the matched glyph")
    add("gsub-context-doubles-each-time", layout_font(gsub=gsub_of([
        S.lookup(2, [S.multiple([A], [[A, A]])]),
        S.lookup(5, [S.context1([A], [[([], [(0, 0), (0, 1)])]])])])),
        "a context lookup applies a lookup that turns A into two A and then itself, so the work doubles at each level",
        text="A" * 40)
    add("gsub-context-with-64-actions", layout_font(gsub=gsub_of([
        S.lookup(2, [S.multiple([A], [[A, A]])]),
        S.lookup(5, [S.context1([A], [[([], [(0, 0)] * 64 + [(0, 1)])]])])])),
        "one context rule with 64 lookup records that each apply a glyph-doubling lookup at the same position",
        text="A" * 40)
    add("gsub-context-with-3000-actions", layout_font(gsub=gsub_of([
        S.lookup(2, [S.multiple([A], [[A, A]])]),
        S.lookup(5, [S.context1([A], [[([], [(0, 0)] * 3000)]])])])),
        "one context rule with 3000 lookup records, each doubling the glyph under the cursor")
    # Lookups that multiply the glyph count: the growth limit has to stop them.
    add("gsub-multiple-8-copies-5-lookups", layout_font(gsub=multiple_bomb(8, 5)),
        "five lookups in a row turn each A into 8 glyphs: 32768 glyphs per character, unbounded")
    add("gsub-multiple-255-copies", layout_font(gsub=multiple_bomb(255, 2)),
        "two lookups turn each A into 255 glyphs: 65025 per character", text="A" * 60)
    add("gsub-multiple-sequence-30000", layout_font(gsub=gsub_of(
        [S.lookup(2, [S.multiple([A], [[A] * 30000])])])), "one multiple substitution whose sequence is 30000 glyphs",
        text="A" * 200)
    add("gsub-multiple-8-copies-3-lookups-2000-characters", layout_font(gsub=multiple_bomb(8, 3)),
        "three lookups of 8 copies over a run of 2000 characters", text="AB" * 1000)
    # Deep and looping extension subtables.
    chain = S.single_delta([A], 1)
    for _ in range(1000):
        chain = S.ext(7, chain)
    add("gsub-extension-chain-1000", layout_font(gsub=gsub_of([S.lookup(7, [chain])])),
        "an extension subtable that points to an extension subtable, 1000 deep, ending in a single substitution")
    add("gsub-extension-points-to-itself", layout_font(gsub=gsub_of([S.lookup(7, [u16(1, 7) + u32(0)])])),
        "an extension subtable whose offset is 0, so it points at itself")
    add("gsub-extension-of-unknown-type", layout_font(gsub=gsub_of([S.lookup(7, [u16(1, 65535) + u32(8) + b"\0" * 16])])),
        "an extension subtable naming lookup type 65535")
    gchain = S.pos_single([A], 5)
    for _ in range(1000):
        gchain = S.ext(9, gchain)
    add("gpos-extension-chain-1000", layout_font(gpos=gpos_of([S.lookup(9, [gchain])])),
        "an extension subtable that points to an extension subtable, 1000 deep, ending in a single adjustment")
    add("gpos-extension-points-to-itself", layout_font(gpos=gpos_of([S.lookup(9, [u16(1, 9) + u32(0)])])),
        "a GPOS extension subtable whose offset is 0, so it points at itself")
    # Very long lookup and subtable lists, with every entry sharing one body so the font stays small.
    one = S.lookup(1, [S.single_delta([H], 1)])
    add("gsub-20000-lookups", layout_font(gsub=gsub_of([one], order=[0] * 20000, tags=("liga",))),
        "a lookup list of 20000 entries, every entry the same lookup, all enabled by three features")
    add("gsub-20000-subtables", layout_font(gsub=gsub_of([S.lookup(1, [S.single_delta([H], 1)], order=[0] * 20000)], tags=("liga",))),
        "one lookup of 20000 subtables that are one subtable, none of which matches the text")
    add("gpos-20000-lookups", layout_font(gpos=gpos_of([S.lookup(1, [S.pos_single([A], 1)])], order=[0] * 20000, tags=("kern",))),
        "a GPOS lookup list of 20000 entries, every entry the same single adjustment")
    # Huge coverage and class tables.
    add("gsub-coverage-20000-glyphs", layout_font(gsub=gsub_of([S.lookup(1, [build(
        lambda o: u16(1, o[0], 1), S.coverage1(list(range(20000))))])])),
        "a coverage table (format 1) of 20000 glyph ids in a font of 12 glyphs")
    add("gsub-coverage-ranges-8000", layout_font(gsub=gsub_of([S.lookup(1, [build(
        lambda o: u16(1, o[0], 1), S.coverage2([(8 * i, 8 * i + 7, 8 * i) for i in range(8000)]))])])),
        "a coverage table (format 2) of 8000 ranges covering ids up to 63999")
    add("gsub-coverage-one-range-all-glyphs", layout_font(gsub=gsub_of([S.lookup(1, [build(
        lambda o: u16(1, o[0], 1), S.coverage2([(0, 65535, 0)]))])])),
        "a coverage table with a single range from glyph 0 to 65535")
    add("gsub-coverage-range-backwards", layout_font(gsub=gsub_of([S.lookup(1, [build(
        lambda o: u16(1, o[0], 1), S.coverage2([(65535, 0, 0), (9, 3, 0)]))])])),
        "a coverage table whose ranges end before they start")
    ranges = [(i * 12, i * 12 + 11, i % 5000) for i in range(5000)]
    add("gsub-classdef-5000-ranges-3000-classes", layout_font(gsub=gsub_of([S.lookup(5, [S.context2(
        [A], S.classdef2(ranges), [None] * 3000)])])),
        "a chained-class lookup with 3000 class slots and a class definition of 5000 ranges")
    n = 150
    add("gpos-pair-class-matrix-150x150", layout_font(gpos=gpos_of([S.lookup(2, [S.pair_classes(
        [A, B], S.classdef2([(A, B, 1)]), S.classdef2([(A, H, 1)]), n, n, [(i % 7) - 3 for i in range(n * n)])])])),
        "a pair-position class matrix of 150 by 150 values")
    add("gpos-pair-class-counts-larger-than-data", layout_font(gpos=gpos_of([S.lookup(2, [S.pair_classes(
        [A, B], S.classdef2([(A, B, 1)]), S.classdef2([(A, H, 1)]), 65535, 65535, [0, 0, 0, -20])])])),
        "a pair-position class matrix that declares 65535 by 65535 classes and holds four values")
    # Cyclic and very long attachment chains.
    mark_font = dict(gdef=S.gdef(GDEF_CLASSES))
    add("gpos-cursive-chains-in-both-directions", layout_font(gpos=gpos_of([
        S.lookup(3, [S.cursive([A], (0, 300), (600, 300))]),
        S.lookup(3, [S.cursive([A], (0, 300), (600, 300))], flag=1)]), **mark_font),
        "two cursive lookups on the same glyph, one left to right and one right to left, so each glyph is attached "
        "to the next and the next to it", text="A" * 200)
    add("gpos-cursive-20000-glyphs", layout_font(gpos=gpos_of([S.lookup(3, [S.cursive([A], (0, 300), (600, 300))])]), **mark_font),
        "a cursive chain 20000 glyphs long", text="A" * 20000)
    add("gpos-cursive-20000-glyphs-both-directions", layout_font(gpos=gpos_of([
        S.lookup(3, [S.cursive([A], (0, 300), (600, 300))]),
        S.lookup(3, [S.cursive([A], (0, 300), (600, 300))], flag=1)]), **mark_font),
        "two cursive lookups of opposite directions over 20000 glyphs", text="A" * 20000)
    marks_chain = gpos_of([S.lookup(4, [S.mark_attach(MARKS, LETTERS, MARKS, LETTERS, (300, 700), (0, 0))]),
                           S.lookup(6, [S.mark_attach(MARKS, MARKS, MARKS, MARKS, (0, 200), (0, 0))])])
    add("gpos-mark-to-mark-chain-5000", layout_font(gpos=marks_chain, **mark_font),
        "a base letter followed by 5000 marks, each attached to the mark before it", text="A" + "\u0301\u0302" * 2500)
    add("gpos-mark-to-base-where-marks-are-bases", layout_font(gpos=gpos_of([
        S.lookup(4, [S.mark_attach(MARKS, MARKS + LETTERS, MARKS, MARKS + LETTERS, (0, 200), (0, 0))])])),
        "a mark-to-base lookup whose base coverage includes the marks and a font with no GDEF, so every mark "
        "attaches to the mark before it, and the first to a letter", text="A" + "\u0301\u0302" * 2500)
    add("gpos-marks-attached-to-themselves", layout_font(gpos=gpos_of([
        S.lookup(6, [S.mark_attach([9], [9], [9], [9], (0, 200), (0, 0))], flag=0),
        S.lookup(4, [S.mark_attach([9], [9], [9], [9], (0, 200), (0, 0))], flag=0)]),
        gdef=S.gdef([(9, 9, 3), (1, 8, 1)])),
        "mark-to-mark and mark-to-base lookups whose mark and base coverage is the same single mark",
        text="\u0301" * 300)
    # Damaged layout tables, on a font that uses every table kind.
    rich = rich_layout_tables()
    good = layout_font(**{k.lower(): v for k, v in rich.items()})
    add("layout-undamaged-control", good, "the font the damage cases start from, with nothing wrong with it",
        tags=("layout", "control"))
    return out


def damaged_layout_fonts() -> dict:
    out = {}
    rich = rich_layout_tables()
    base = layout_font(**{k.lower(): v for k, v in rich.items()})
    t = S.read_tables(base)

    def with_table(tag, table):
        tt = dict(t)
        if table is None:
            del tt[tag]
        else:
            tt[tag] = table
        return S.sfnt(tt)

    def add(name, data, note):
        out[name] = (data, "ABCDEFGH" * 4 + "A\u0301\u0302", note, ["layout", "damaged"])

    for tag in ("GSUB", "GPOS", "GDEF"):
        full = t[tag]
        for cut in (0, 2, 5, 10, 12, 14, len(full) // 3, len(full) // 2, len(full) - 1):
            add(f"{tag.lower()}-cut-to-{cut}-bytes", with_table(tag, full[:cut]),
                f"the {tag} table is only its first {cut} of {len(full)} bytes")
        # Header fields that point nowhere or everywhere.
        for at, label in ((4, "first"), (6, "second"), (8, "third")):
            if tag != "GDEF":
                add(f"{tag.lower()}-{label}-header-offset-max", with_table(tag, full[:at] + u16(0xFFFF) + full[at + 2:]),
                    f"{tag}'s {label} header offset (script, feature, lookup list) is 65535")
                add(f"{tag.lower()}-{label}-header-offset-zero", with_table(tag, full[:at] + u16(0) + full[at + 2:]),
                    f"{tag}'s {label} header offset (script, feature, lookup list) is 0, the table's own start")
        add(f"{tag.lower()}-version-ffff", with_table(tag, u16(0xFFFF, 0xFFFF) + full[4:]), f"{tag} version 65535.65535")
        for seed in range(1, 7 if tag != "GDEF" else 4):
            data = bytearray(full)
            rng = Lcg(seed * 7 + len(tag))
            for _ in range(8):
                data[rng.next(len(data))] = rng.next(256)
            add(f"{tag.lower()}-flipped-bytes-{seed}", with_table(tag, bytes(data)),
                f"eight bytes of the {tag} table replaced (seed {seed * 7 + len(tag)})")
    # The lookup list's and a feature's counts claim more than the table holds.
    gsub = t["GSUB"]
    llist = struct.unpack_from(">H", gsub, 8)[0]
    flist = struct.unpack_from(">H", gsub, 6)[0]
    add("gsub-lookup-count-65535", with_table("GSUB", gsub[:llist] + u16(0xFFFF) + gsub[llist + 2:]),
        "the lookup list says it holds 65535 lookups")
    add("gsub-feature-count-65535", with_table("GSUB", gsub[:flist] + u16(0xFFFF) + gsub[flist + 2:]),
        "the feature list says it holds 65535 features")
    add("gsub-lookup-offsets-all-zero", with_table("GSUB", gsub[:llist + 2] + b"\0" * 2 * 8 + gsub[llist + 18:]),
        "every lookup offset in the lookup list is 0, so each lookup starts at the list's own header")
    add("gsub-without-gdef-with-gpos", with_table("GDEF", None), "no GDEF, though GPOS has mark lookups")
    # Table directory damage that leaves the core tables alone.
    directory = {tag: 12 + 16 * i for i, tag in enumerate(sorted(t))}
    for tag in ("GSUB", "GPOS", "GDEF"):
        e = directory[tag]
        add(f"{tag.lower()}-directory-offset-past-end", base[:e + 8] + u32(len(base) + 16) + base[e + 12:],
            f"the {tag} directory entry's offset is past the end of the file")
        add(f"{tag.lower()}-directory-length-huge", base[:e + 12] + u32(0xFFFFFFF0) + base[e + 16:],
            f"the {tag} directory entry's length runs far past the end of the file")
    return out


def long_run_text():
    return "ABCDEFGH" * 25000   # 200,000 characters


# ---- hostile variable fonts ------------------------------------------------------------------------------

def fixed(x):
    return struct.pack(">i", int(round(x * 65536)))


def f2dot14(x):
    return struct.pack(">h", int(round(x * 16384)))


def make_fvar(axes, instances, extra_len=0):
    """axes: [(tag, min, default, max)]; instances: [(nameID, [coords])]."""
    n = len(axes)
    head = u16(1, 0, 16, 2, n, 20, len(instances), 4 + 4 * n)
    body = b"".join(tag.encode() + fixed(lo) + fixed(df) + fixed(hi) + u16(0, 256 + i) for i, (tag, lo, df, hi) in enumerate(axes))
    body += b"".join(u16(nid, 0) + b"".join(fixed(c) for c in coords) for nid, coords in instances)
    return head + body


def variable_fonts(base: bytes) -> dict:
    """name -> (font, note) for the derived variable fonts."""
    t = S.read_tables(base)
    out = {}

    def add(name, note, **changed):
        tt = dict(t)
        tt.update(changed)
        out[name] = (S.sfnt(tt), note)

    fvar = t["fvar"]
    axes = [(fvar[16 + 20 * i:20 + 20 * i].decode("latin-1"),) + tuple(
        struct.unpack_from(">i", fvar, 20 + 20 * i + 4 * k)[0] / 65536 for k in range(3)) for i in range(2)]

    def more_axes(n):
        return axes + [(f"Z{i:03d}", 0, 0, 1) for i in range(n - 2)]
    for n in (65, 200, 1000):
        add(f"fvar-{n}-axes", f"fvar declares {n} axes (the first two are the font's own); gvar, avar and HVAR still describe two",
            fvar=make_fvar(more_axes(n), []))
    add("fvar-5000-instances", "fvar lists 5000 named instances",
        fvar=make_fvar(axes, [(256, [axes[0][2] + i % 100, axes[1][2]]) for i in range(5000)]))
    bad = bytearray(fvar)
    bad[12:14] = u16(65535)
    add("fvar-instance-count-65535", "fvar says it holds 65535 named instances and holds none", fvar=bytes(bad))
    bad = bytearray(fvar)
    bad[2 * 7:2 * 7 + 2] = u16(0)
    add("fvar-instance-size-zero", "fvar's instance size is 0", fvar=bytes(bad))
    for label, (lo, df, hi) in {"axis-range-zero": (400, 400, 400), "default-below-minimum": (400, 100, 900),
                                "minimum-above-maximum": (900, 400, 100),
                                "extreme-values": (-32768, 0, 32767)}.items():
        bad = bytearray(fvar)
        bad[20:32] = fixed(lo) + fixed(df) + fixed(hi)
        add(f"fvar-{label}", f"the first axis has minimum {lo}, default {df}, maximum {hi}", fvar=bytes(bad))
    # avar: segment maps that cannot be inverted or are huge
    seg = lambda pairs: u16(len(pairs)) + b"".join(f2dot14(a) + f2dot14(b) for a, b in pairs)
    avar = lambda *maps: u16(1, 0, 0, len(maps)) + b"".join(maps)
    add("avar-same-input-three-times", "avar maps the input 0 to 0, 0.5 and 1: the segment cannot be interpolated",
        avar=avar(*[seg([(-1, -1), (0, 0), (0, 0.5), (0, 1), (1, 1)])] * 2))
    add("avar-decreasing-map", "avar maps -1 to 1 and 1 to -1", avar=avar(*[seg([(-1, 1), (0, 0), (1, -1)])] * 2))
    rng = Lcg(5)
    pairs = [(-16384 / 16384 + (i * 32768 // 30000) / 16384, (rng.next(32768) - 16384) / 16384) for i in range(30000)]
    add("avar-30000-pairs-per-axis", "avar with 30000 map pairs for each axis, random outputs", avar=avar(*[seg(pairs)] * 2))
    add("avar-pair-count-65535", "avar says the first axis has 65535 map pairs and holds three",
        avar=avar(u16(65535) + (f2dot14(-1) + f2dot14(-1) + f2dot14(0) * 2 + f2dot14(1) * 2), seg([(-1, -1), (0, 0), (1, 1)])))
    add("avar-axis-count-100", "avar says it holds 100 axes and holds two",
        avar=u16(1, 0, 0, 100) + seg([(-1, -1), (0, 0), (1, 1)]) * 2)
    add("avar-version-2", "avar version 2.0 with a version 1 body", avar=u16(2, 0) + t["avar"][4:])
    # gvar
    gv = t["gvar"]
    axis_count, shared_count, shared_off, glyph_count, flags, data_off = struct.unpack_from(">HHIHHI", gv, 4)
    long_offsets = flags & 1
    offs = [struct.unpack_from(">I" if long_offsets else ">H", gv, 20 + (4 if long_offsets else 2) * i)[0] * (1 if long_offsets else 2)
            for i in range(glyph_count + 1)]

    def glyph_edits(fn):
        g = bytearray(gv)
        for i in range(glyph_count):
            if offs[i + 1] > offs[i]:
                at = data_off + offs[i]
                g[at:at + 2] = fn(struct.unpack_from(">H", g, at)[0])
        return bytes(g)
    add("gvar-every-glyph-4095-tuples", "every glyph's variation data claims 4095 tuples (the format's largest count)",
        gvar=glyph_edits(lambda c: u16(0x8FFF)))
    add("gvar-every-glyph-reserved-tuple-bits", "every glyph's tuple count has the reserved bits set",
        gvar=glyph_edits(lambda c: u16(c | 0x7000)))
    add("gvar-axis-count-100", "gvar says it has 100 axes", gvar=gv[:4] + u16(100) + gv[6:])
    add("gvar-glyph-count-65535", "gvar says it has 65535 glyphs", gvar=gv[:12] + u16(65535) + gv[14:])
    add("gvar-shared-tuple-count-65535", "gvar says it has 65535 shared tuples", gvar=gv[:6] + u16(65535) + gv[8:])
    # HVAR and MVAR
    hv = t["HVAR"]
    store = struct.unpack_from(">I", hv, 4)[0]
    region_list = store + struct.unpack_from(">I", hv, store + 2)[0]
    ivd = store + struct.unpack_from(">I", hv, store + 8)[0]

    def put(table, at, raw):
        return table[:at] + raw + table[at + len(raw):]
    add("hvar-region-count-65535", "HVAR's variation region list says it has 65535 regions", HVAR=put(hv, region_list + 2, u16(65535)))
    add("hvar-region-axis-count-65535", "HVAR's variation region list says each region has 65535 axes", HVAR=put(hv, region_list, u16(65535)))
    add("hvar-data-count-65535", "HVAR's variation store says it holds 65535 item data tables", HVAR=put(hv, store + 6, u16(65535)))
    add("hvar-item-count-65535", "HVAR's first item data says it holds 65535 rows", HVAR=put(hv, ivd, u16(65535)))
    add("hvar-region-index-count-65535", "HVAR's first item data names 65535 regions", HVAR=put(hv, ivd + 4, u16(65535)))
    adv_map = struct.unpack_from(">I", hv, 8)[0]
    if adv_map:
        add("hvar-advance-map-count-65535", "HVAR's advance width mapping says it holds 65535 entries", HVAR=put(hv, adv_map + 2, u16(65535)))
    mv = t["MVAR"]
    mstore = struct.unpack_from(">H", mv, 10)[0]
    add("mvar-record-count-65535", "MVAR says it holds 65535 value records", MVAR=put(mv, 8, u16(65535)))
    add("mvar-record-size-zero", "MVAR's value record size is 0", MVAR=put(mv, 6, u16(0)))
    add("mvar-record-size-65535", "MVAR's value record size is 65535", MVAR=put(mv, 6, u16(65535)))
    add("mvar-region-count-65535", "MVAR's region list says it has 65535 regions",
        MVAR=put(mv, mstore + struct.unpack_from(">I", mv, mstore + 2)[0] + 2, u16(65535)))
    return out


# ---- outline limit fonts -------------------------------------------------------------------------------------

def composite(parts, flags_more=0x0023):
    """A composite glyph from [(glyph, dx, dy)], moving each component by (dx, dy)."""
    body = i16(-1, 0, 0, 500, 700)
    for k, (g, dx, dy) in enumerate(parts):
        body += u16(flags_more if k < len(parts) - 1 else 0x0003, g) + i16(dx, dy)
    return body


def long_contour(points):
    """One contour of `points` on-curve points at one place, flags run-length coded, so the glyph stays tiny."""
    flags = b""
    left = points
    while left:
        run = min(left, 256)
        flags += bytes([0x39, run - 1])
        left -= run
    return i16(1, 0, 0, 0, 0) + u16(points - 1, 0) + flags


def glyf_limit_font() -> tuple:
    """Glyph ids and what each is, for the outline limit cases."""
    glyphs, names = [S.square()], {}
    glyphs.append(S.square())     # 1: the leaf
    names["points-60000"] = len(glyphs); glyphs.append(long_contour(60000))
    names["contours-32767"] = len(glyphs)
    flags = b"".join(bytes([0x39, 255]) for _ in range(127)) + bytes([0x39, 254])
    glyphs.append(i16(32767, 0, 0, 0, 0) + u16(*range(32767)) + u16(0) + flags)
    names["composite-of-five-60000-point-glyphs"] = len(glyphs)
    glyphs.append(composite([(2, 0, 0)] * 5))
    names["composite-depth-200"] = len(glyphs)
    first = len(glyphs)
    for i in range(200):
        glyphs.append(composite([(first + i + 1 if i < 199 else 1, 1, 0)]))
    names["composite-doubling-40-levels"] = len(glyphs)
    first = len(glyphs)
    for i in range(40):
        nxt = first + i + 1 if i < 39 else 1
        glyphs.append(composite([(nxt, 1, 0), (nxt, 0, 1)]))
    names["composite-20000-components"] = len(glyphs)
    glyphs.append(composite([(1, i % 100, i // 100) for i in range(20000)]))
    names["composite-30-wide-6-deep"] = len(glyphs)
    first = len(glyphs)
    for i in range(6):
        nxt = first + i + 1 if i < 5 else 1
        glyphs.append(composite([(nxt, k, 0) for k in range(30)]))
    names["composite-two-glyph-cycle"] = len(glyphs)
    a = len(glyphs)
    glyphs.append(composite([(a + 1, 1, 0)]))
    glyphs.append(composite([(a, 1, 0)]))
    names["composite-component-65535"] = len(glyphs)
    glyphs.append(composite([(65535, 0, 0)]))
    names["composite-more-components-then-nothing"] = len(glyphs)
    glyphs.append(i16(-1, 0, 0, 500, 700) + u16(0x0023, 1) + i16(0, 0))
    n = len(glyphs)
    font = S.glyf_font(glyphs, [600] * n, MAPPING | {0x4B: 1}, max_points=60000, max_contours=32767,
                       max_components=20000, max_depth=200)
    return font, names


# CFF1 charstring helpers (Type 2 charstrings, Adobe Technical Note 5177)

def num(v):
    if -107 <= v <= 107:
        return bytes([v + 139])
    if 108 <= v <= 1131:
        v -= 108
        return bytes([247 + (v >> 8), v & 255])
    if -1131 <= v <= -108:
        v = -v - 108
        return bytes([251 + (v >> 8), v & 255])
    return b"\x1c" + struct.pack(">h", v)


RLINETO, RMOVETO, ENDCHAR, CALLSUBR, RETURN, CALLGSUBR = 5, 21, 14, 10, 11, 29
BIAS = 107   # a subroutine index list shorter than 1240 entries


def call(i, g=False):
    return num(i - BIAS) + bytes([CALLGSUBR if g else CALLSUBR])


def op(*codes):
    return bytes(codes)


def index(items):
    if not items:
        return u16(0)
    off, o = [1], 1
    for it in items:
        o += len(it)
        off.append(o)
    size = 1 if o < 256 else 2 if o < 65536 else 3 if o < 1 << 24 else 4
    return u16(len(items)) + bytes([size]) + b"".join(v.to_bytes(size, "big") for v in off) + b"".join(items)


def dict_int(v):
    return b"\x1d" + struct.pack(">i", v)


def cff_limit_font() -> tuple:
    leaf = num(10) * 2 + bytes([RLINETO, RETURN])
    sub = []
    for i in range(40):
        sub.append(call(i + 1) + call(i + 1) + bytes([RETURN]))           # 0..39: each calls the next twice
    sub.append(leaf)                                                       # 40
    sub.append(call(41) + bytes([RETURN]))                                 # 41: calls itself
    sub.append(call(43) + bytes([RETURN]))                                 # 42: calls 43
    sub.append(call(42) + bytes([RETURN]))                                 # 43: calls 42
    for j in range(1000):                                                  # 44..1043: a straight chain
        sub.append(call(44 + j + 1) + bytes([RETURN]) if j < 999 else leaf)
    assert len(sub) == 1044
    sub.append(num(1) * 48 + bytes([RLINETO, RETURN]))                     # 1044: 24 segments
    gsub = [call(i + 1, True) + call(i + 1, True) + bytes([RETURN]) for i in range(40)] + [leaf]
    start = num(0) * 2 + bytes([RMOVETO])
    names, chars = {}, [bytes([ENDCHAR])]

    def glyph(name, body):
        names[name] = len(chars)
        chars.append(start + body + bytes([ENDCHAR]))
    glyph("subroutine-doubling-40-levels", call(0))
    glyph("subroutine-calls-itself", call(41))
    glyph("subroutines-call-each-other", call(42))
    glyph("subroutine-nesting-1000-deep", call(44))
    glyph("270000-segments-by-repeated-calls", call(1044) * 11250)
    glyph("200-operands-on-the-stack", num(1) * 200 + bytes([RLINETO]))
    glyph("subroutine-index-5000", num(5000) + bytes([CALLSUBR]))
    glyph("subroutine-index-minus-5000", num(-5000) + bytes([CALLSUBR]))
    glyph("global-subroutine-doubling-40-levels", call(0, True))
    names["no-endchar"] = len(chars)
    chars.append(start + num(5) * 2 + bytes([RLINETO]))
    names["cut-inside-a-number"] = len(chars)
    chars.append(start + b"\x1c\x01")
    n = len(chars)
    private = b"" + dict_int(0) + bytes([20])    # defaultWidthX 0
    private += dict_int(len(private) + 6) + bytes([19])   # Subrs, right after this dictionary
    assert len(private) == len(dict_int(0)) + 1 + 6
    header = bytes([1, 0, 4, 4])
    name_idx = index([b"RobustCff"])
    string_idx = index([])
    gsub_idx = index(gsub)
    chars_idx = index(chars)
    top_len = 6 + 11
    top_idx_len = 2 + 1 + 2 + top_len
    at = len(header) + len(name_idx) + top_idx_len + len(string_idx) + len(gsub_idx)
    top = dict_int(at) + bytes([17]) + dict_int(len(private)) + dict_int(at + len(chars_idx)) + bytes([18])
    assert len(top) == top_len
    cff = header + name_idx + index([top]) + string_idx + gsub_idx + chars_idx + private + index(sub)
    tables = {
        "CFF ": cff, "head": S.head(loca_long=0), "hhea": S.hhea(n), "maxp": u32(0x00005000) + u16(n),
        "hmtx": b"".join(u16(600, 0) for _ in range(n)), "cmap": S.cmap({0x41 + i: i for i in range(1, n)}),
        "post": S.post(), "OS/2": S.os2(), "name": S.name_table("Robust Cff"),
    }
    return S.sfnt(tables, b"OTTO"), names


# ---- case files ---------------------------------------------------------------------------------------------

def case_file(cid, suite, refs, tags, prov, op, expect=None) -> bytes:
    meta = {"id": cid, "suite": suite, "origin": "own", "refs": refs, "tags": tags, "provenance": prov,
            "operation": op, "expect": expect or {"robust": True}}
    return (json.dumps(meta, indent=1, ensure_ascii=True) + "\n").encode("ascii")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def derive() -> dict:
    files: dict[str, bytes] = {}
    font_sha: dict[str, str] = {}

    def font(rel, data):
        files[f"fonts/robust/{rel}"] = data
        font_sha[f"robust/{rel}"] = sha(data)
        return f"robust/{rel}"

    def digest_of(rel):
        return sha(files[f"fonts/{rel}"] if f"fonts/{rel}" in files else (FONTS / rel).read_bytes())

    def shape_case(name, font_rel, face, text, note, tags, refs, args=None, font_digest=None):
        d = f"suites/shape/robust/{name}"
        a = dict(SHAPE_ARGS, **(args or {}))
        if len(text) > 300:
            files[f"{d}/text.txt"] = text.encode("utf-8")
            t = {"file": "text.txt"}
        else:
            t = text
        prov = {"font": font_rel, "face": face, "font_sha256": font_digest or digest_of(font_rel),
                "note": note, "recipe": RECIPE}
        files[f"{d}/case.json"] = case_file(f"own:shape/robust/{name}", "shape", refs, ["robust"] + tags, prov,
                                           {"type": "shape", "text": t, "fonts": [{"path": font_rel, "face": face}], "args": a})

    def parse_case(name, font_rel, note, tags, refs, queries=None, variations=None):
        d = f"suites/parse/robust/{name}"
        args = {"queries": queries or dict(CORE_QUERIES, glyphs=[0, 1, 2], outlines=list(range(0, 12)))}
        if variations:
            args["variations"] = variations
        digest = digest_of(font_rel)
        prov = {"font": font_rel, "face": 0, "font_sha256": digest, "note": note, "recipe": RECIPE}
        files[f"{d}/case.json"] = case_file(f"own:parse/robust/{name}", "parse", refs, ["robust"] + tags, prov,
                                           {"type": "parse", "fonts": [{"path": font_rel, "face": 0}], "args": args})

    def fallback_case(name, fonts, text, note, tags, refs):
        d = f"suites/fallback/robust/{name}"
        prov = {"fonts": sorted({f['path'] for f in fonts}), "note": note, "recipe": RECIPE}
        files[f"{d}/case.json"] = case_file(f"own:fallback/robust/{name}", "fallback", refs, ["robust"] + tags, prov,
                                           {"type": "fallback", "text": text, "fonts": fonts, "args": {}})

    # layout fonts: shaped
    layout = layout_fonts()
    layout.update(damaged_layout_fonts())
    for name, (data, text, note, tags) in sorted(layout.items()):
        rel = font(f"{name}.ttf", data)
        shape_case(name, rel, 0, text, note, tags, REFS_LAYOUT)
    # the same fonts the hostile layout fonts use, in a right-to-left run
    rel = "robust/gsub-multiple-8-copies-5-lookups.ttf"
    shape_case("gsub-multiple-8-copies-right-to-left", rel, 0, "ABAB" * 25,
               "the 8-copies-in-5-lookups font over a right-to-left run", ["layout"], REFS_LAYOUT, {"direction": "rtl"})
    # long runs
    shape_case("run-of-200000-characters", "NotoSans-Subset-Regular.ttf", 0, long_run_text(),
               "a run of 200,000 characters in one font: long enough that a library with a cap on run length may refuse it",
               ["limit"], REFS_LAYOUT)
    shape_case("run-of-100000-characters-in-the-doubling-font", "robust/gsub-context-doubles-each-time.ttf", 0, "A" * 100000,
               "a context lookup that doubles the glyph under the cursor, over 100,000 characters", ["limit", "layout"], REFS_LAYOUT)
    # existing hostile variable fonts and the wide derived ones, shaped
    hostile_vars = sorted(p.name for p in (FONTS / "hostile").glob("variable-*.ttf"))
    wide = variable_fonts((FONTS / "NotoSans-Variable-Subset.ttf").read_bytes())
    for suffix, variations in (("", None), ("-wght-700", {"wght": 700})):
        args = {"variations": variations} if variations else None
        for fname in hostile_vars:
            stem = fname[:-4]
            note = f"{stem}.ttf from the hostile corpus, shaped" + (" at wght 700" if variations else "")
            shape_case(f"{stem}{suffix}", f"hostile/{fname}", 0, "AVAToWaffle fi", note, ["variations"], REFS_VARIABLE, args)
        for name, (data, wnote) in sorted(wide.items()):
            rel = font(f"variable-{name}.ttf", data)
            shape_case(f"variable-{name}{suffix}", rel, 0, "AVAToWaffle fi", wnote + (", at wght 700" if variations else ""),
                       ["variations"], REFS_VARIABLE, args, font_digest=sha(data))
            parse_case(f"variable-{name}{suffix}", rel, wnote + (", at wght 700" if variations else ""), ["variations"],
                       REFS_VARIABLE, dict(CORE_QUERIES, axes=True, advances=list(range(0, 12)), outlines=list(range(0, 12))), variations)
    # wild values in the request itself
    vbase = "NotoSans-Variable-Subset.ttf"
    cjkv = "NotoSansCJK-Variable-Subset.otf"
    wild = {"largest-finite-float": {"wght": 3.4e38, "wdth": -3.4e38},
            "smallest-float": {"wght": 1e-45, "wdth": -1e-45},
            "two-hundred-unknown-tags": {f"A{i:03d}": float(i) for i in range(200)} | {"wght": 700},
            "values-far-outside-the-axes": {"wght": 1e12, "wdth": -1e12}}
    for name, v in wild.items():
        shape_case(f"variations-{name}", vbase, 0, "AVAToWaffle fi", f"variations {name}", ["variations"], REFS_VARIABLE, {"variations": v})
        shape_case(f"variations-{name}-cff2", cjkv, 0, "日本語のテキスト", f"variations {name}, CFF2 font", ["variations"],
                   REFS_VARIABLE, {"variations": v, "script": "Hani"})
        parse_case(f"variations-{name}", vbase, f"variations {name}", ["variations"], REFS_VARIABLE,
                   dict(CORE_QUERIES, axes=True, advances=list(range(0, 12)), outlines=list(range(0, 12))), v)
        parse_case(f"variations-{name}-cff2", cjkv, f"variations {name}, CFF2 font", ["variations"], REFS_VARIABLE,
                   dict(CORE_QUERIES, axes=True, advances=list(range(0, 12)), outlines=list(range(0, 12))), v)
    a100 = "robust/variable-fvar-200-axes.ttf"
    every = {f"Z{i:03d}": 1.0 for i in range(198)} | {"wght": 700, "wdth": 75}
    shape_case("variations-every-axis-of-200", a100, 0, "AVAToWaffle fi", "a request that sets every axis of the 200-axis font",
               ["variations"], REFS_VARIABLE, {"variations": every})
    parse_case("variations-every-axis-of-200", a100, "a request that sets every axis of the 200-axis font", ["variations"],
               REFS_VARIABLE, dict(CORE_QUERIES, axes=True, advances=list(range(0, 12))), every)

    # outline limits
    gl, gnames = glyf_limit_font()
    grel = font("glyf-limits.ttf", gl)
    cf, cnames = cff_limit_font()
    crel = font("cff-limits.otf", cf)
    for name, gid in gnames.items():
        parse_case(f"outline-{name}", grel, f"glyph {gid} of the synthetic TrueType font: {name.replace('-', ' ')}; the outline is asked for",
                   ["outline", "limit"], REFS_OUTLINE, {"metrics": ["units_per_em", "glyph_count", "outline_format"],
                                                        "advances": [gid], "outlines": [gid]})
    for name, gid in cnames.items():
        parse_case(f"outline-cff-{name}", crel, f"glyph {gid} of the synthetic CFF font: {name.replace('-', ' ')}; the outline is asked for",
                   ["outline", "limit"], REFS_OUTLINE, {"metrics": ["units_per_em", "glyph_count", "outline_format"],
                                                        "advances": [gid], "outlines": [gid]})

    # fallback over damaged fonts and long chains
    NS, HE, AR = "NotoSans-Subset-Regular.ttf", "NotoSansHebrew-Subset-Regular.ttf", "NotoSansArabic-Subset-Regular.ttf"
    mix = "Hi שלום مرحبا ABC"
    REFS_FB = ["https://www.unicode.org/reports/tr29/", "https://learn.microsoft.com/typography/opentype/spec/cmap"]

    def f(path, face=0):
        return {"path": path, "face": face}
    damaged = ["hostile/empty.ttf", "hostile/four-bytes.ttf", "hostile/truncated-directory.ttf", "hostile/truncated-25-percent.ttf",
               "hostile/truncated-75-percent.ttf", "hostile/flipped-bytes-cmap-3.ttf", "hostile/flipped-bytes-hmtx-4.ttf",
               "hostile/num-glyphs-65535.ttf", "hostile/number-of-hmetrics-zero.ttf", "hostile/units-per-em-zero.ttf",
               "hostile/woff-container.woff", "hostile/unknown-sfnt-version.ttf", "hostile/table-past-eof-cmap.ttf",
               "hostile/composite-refers-to-itself.ttf", "hostile/variable-gvar-truncated.ttf", "hostile/cff-truncated-3000.ttf"]
    for rel in damaged:
        stem = rel.split("/")[1].rsplit(".", 1)[0]
        fallback_case(f"damaged-first-{stem}", [f(rel), f(NS), f(HE), f(AR)], mix,
                      f"{stem} is the first font of a chain; the others are intact", ["damaged"], REFS_FB)
        fallback_case(f"damaged-last-{stem}", [f(NS), f(HE), f(rel)], mix,
                      f"{stem} is the last font of a chain; the others are intact", ["damaged"], REFS_FB)
    for name in ("gsub-multiple-8-copies-5-lookups", "gsub-context-calls-itself", "gpos-cursive-chains-in-both-directions",
                 "gsub-flipped-bytes-3", "gpos-flipped-bytes-3", "gsub-coverage-20000-glyphs"):
        fallback_case(f"hostile-layout-{name}", [f(f"robust/{name}.ttf"), f(NS)], "AAAA ABAB שלום",
                      f"the layout font {name} first in a chain, with its letters in the text", ["layout"], REFS_LAYOUT)
    tiny = "robust/gsub-context-calls-itself.ttf"
    for count in (32, 33, 64, 257, 1000):
        fallback_case(f"chain-of-{count}-fonts", [f(tiny)] * count, "ABC ABC",
                      f"a chain of {count} copies of one small font; a library with a cap on the length of a chain may refuse it",
                      ["limit"], REFS_FB)
    return files, font_sha


# The records for fonts/SOURCE.md

def source_rows(files: dict) -> list:
    rows = []
    for rel, data in sorted(files.items()):
        if not rel.startswith("fonts/robust/"):
            continue
        name = rel[len("fonts/"):]
        if name.startswith("robust/variable-"):
            what = ("derived from `NotoSans-Variable-Subset.ttf`", "as `NotoSans-Variable-Subset.ttf`", "OFL-1.1 (`OFL.txt`)",
                    "one table of the font replaced or edited by `tools/record/robust.py`; the case's `provenance.note` says which")
        else:
            what = ("our own synthetic design, no upstream", "none", "CC0-1.0 (`robust/CC0.txt`)",
                    "built from byte arithmetic by `tools/record/robust.py` (squares for letters, hand-assembled tables)")
        rows.append(f"| `{name}` | {what[0]} | {what[1]} | {what[2]} | `{sha(data)}` | {what[3]} |")
    return rows


def main(argv) -> int:
    files, _ = derive()
    if argv == ["--source-rows"]:
        print("\n".join(source_rows(files)))
        return 0
    check = argv == ["--check"]
    if argv and not check:
        print(__doc__)
        return 2
    have = {}
    for d in OWNED:
        for p in sorted((ROOT / d).rglob("*")) if (ROOT / d).exists() else []:
            if p.is_file() and p.name != "CC0.txt":
                have[p.relative_to(ROOT).as_posix()] = p.read_bytes()
    if check:
        problems = [f"missing {r}" for r in sorted(files.keys() - have.keys())]
        problems += [f"extra {r}" for r in sorted(have.keys() - files.keys())]
        problems += [f"differs {r}" for r in sorted(files.keys() & have.keys()) if files[r] != have[r]]
        text = (ROOT / "fonts" / "SOURCE.md").read_text("utf-8")
        problems += [f"no fonts/SOURCE.md row for {r}" for r, d in sorted(files.items())
                     if r.startswith("fonts/robust/") and sha(d) not in text]
        for line in problems[:40]:
            print(line)
        print(f"{len(files)} files checked, {len(problems)} problems")
        return 1 if problems else 0
    for r in have.keys() - files.keys():
        (ROOT / r).unlink()
        try:
            (ROOT / r).parent.rmdir()   # a case directory left empty
        except OSError:
            pass
    for r, data in files.items():
        p = ROOT / r
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    print(f"wrote {len(files)} files")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
