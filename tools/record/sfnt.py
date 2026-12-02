"""A small, deterministic sfnt writer and the OpenType layout-table builders the robustness cases need.

Everything here is plain byte arithmetic (big-endian packing, no font library), so the fonts it makes are
identical on every machine and Python. The fonts are our own synthetic designs: squares for letters, nothing
copied from any other font.
"""

from __future__ import annotations

import struct


def u8(*v):
    return bytes(v)


def u16(*v):
    return b"".join(struct.pack(">H", x) for x in v)


def i16(*v):
    return b"".join(struct.pack(">h", x) for x in v)


def u32(*v):
    return b"".join(struct.pack(">I", x) for x in v)


def checksum(data: bytes) -> int:
    data += b"\0" * (-len(data) % 4)
    return sum(struct.unpack(f">{len(data) // 4}I", data)) & 0xFFFFFFFF


def read_tables(data: bytes) -> dict:
    """The tables of a single (non-collection) font by tag."""
    n = struct.unpack_from(">H", data, 4)[0]
    out = {}
    for i in range(n):
        tag, _, off, ln = struct.unpack_from(">4sIII", data, 12 + 16 * i)
        out[tag.decode("latin-1")] = data[off:off + ln]
    return out


def sfnt(tables: dict, version: bytes = b"\0\1\0\0") -> bytes:
    """Assemble a font file: sorted directory, 4-byte aligned tables, real checksums."""
    tags = sorted(tables)
    n = len(tags)
    pow2 = 1 << (n.bit_length() - 1)
    out = version + u16(n, pow2 * 16, pow2.bit_length() - 1, n * 16 - pow2 * 16)
    body = b""
    pos = 12 + 16 * n
    head_at = None
    for tag in tags:
        t = tables[tag]
        if tag == "head":
            head_at = pos + len(body)
            t = t[:8] + u32(0) + t[12:]
        out += struct.pack(">4sIII", tag.encode("latin-1"), checksum(t), pos + len(body), len(t))
        body += t + b"\0" * (-len(t) % 4)
    font = bytearray(out + body)
    if head_at is not None:
        font[head_at + 8:head_at + 12] = u32((0xB1B0AFBA - checksum(bytes(font))) & 0xFFFFFFFF)
    return bytes(font)


# ---- the core tables of a small font --------------------------------------------------------------------

def square(w=500, h=700) -> bytes:
    """A simple glyph: one rectangular contour of four on-curve points."""
    return (i16(1, 0, 0, w, h) + u16(3, 0) + bytes([1, 1, 1, 1]) +
            i16(0, w, 0, -w) + i16(0, 0, h, 0))


def head(units=1000, loca_long=1, box=(0, 0, 500, 700)) -> bytes:
    return (u32(0x00010000, 0x00010000, 0, 0x5F0F3CF5) + u16(0x000B, units) + b"\0" * 16 +
            i16(*box) + u16(0, 8) + i16(2, loca_long, 0))


def hhea(n_metrics, advance_max=600) -> bytes:
    return u32(0x00010000) + i16(800, -200, 0) + u16(advance_max) + i16(0, 0, 500, 1, 0, 0, 0, 0, 0, 0, 0) + u16(n_metrics)


def os2() -> bytes:
    return (u16(0, 0, 400, 5, 0) + i16(*[0] * 10) + i16(0) + b"\0" * 10 + u32(0, 0, 0, 0) + b"NONE" +
            u16(0x40, 0x20, 0xFFFF) + i16(800, -200, 0) + u16(800, 200))


def post() -> bytes:
    return u32(0x00030000, 0) + i16(-100, 50) + u32(0, 0, 0, 0, 0)


def name_table(family="Robust Test") -> bytes:
    s = family.encode("utf-16-be")
    return u16(0, 1, 18) + u16(3, 1, 0x409, 1, len(s), 0) + s


def cmap(mapping: dict) -> bytes:
    """A format 4 Unicode (3,1) subtable for BMP code points; runs of consecutive code points and glyph ids
    share a segment."""
    segs = []
    for cp in sorted(mapping):
        gid = mapping[cp]
        if segs and segs[-1][1] + 1 == cp and mapping[segs[-1][1]] + 1 == gid:
            segs[-1][1] = cp
        else:
            segs.append([cp, cp, gid])
    segs.append([0xFFFF, 0xFFFF, 0])
    n = len(segs)
    pow2 = 1 << (n.bit_length() - 1)
    sub = (u16(4, 16 + 8 * n, 0, 2 * n, 2 * pow2, pow2.bit_length() - 1, 2 * n - 2 * pow2) +
           u16(*[s[1] for s in segs]) + u16(0) + u16(*[s[0] for s in segs]) +
           u16(*[(s[2] - s[0]) & 0xFFFF if s[0] != 0xFFFF else 1 for s in segs]) + u16(*[0] * n))
    return u16(0, 1, 3, 1) + u32(12) + sub


def glyf_font(glyphs: list, advances: list, mapping: dict, extra: dict | None = None, max_points=4,
              max_contours=1, max_components=0, max_depth=0, box=(0, 0, 500, 700)) -> bytes:
    """A TrueType-outline font from glyph records; `extra` adds or replaces tables."""
    glyf, loca = b"", [0]
    for g in glyphs:
        glyf += g + b"\0" * (-len(g) % 4)
        loca.append(len(glyf))
    n = len(glyphs)
    tables = {
        "head": head(box=box), "hhea": hhea(n, max(advances)),
        "maxp": u32(0x00010000) + u16(n, max_points, max_contours, max_points, max_contours, 2, 0, 0, 0, 0, 0, 0,
                                       max_components, max_depth),
        "hmtx": b"".join(u16(a, 0) for a in advances), "loca": u32(*loca), "glyf": glyf,
        "cmap": cmap(mapping), "post": post(), "OS/2": os2(), "name": name_table(),
    }
    tables.update(extra or {})
    return sfnt(tables)


# ---- layout tables ------------------------------------------------------------------------------------

def build(header, *children) -> bytes:
    """A table whose children follow its header. `header(offsets)` returns the header bytes, whose length
    does not depend on the offsets; a child of None gets offset 0 (no child)."""
    n = len(children)
    length = len(header([0] * n))
    offsets, pos, body = [], length, b""
    for c in children:
        if c is None:
            offsets.append(0)
        else:
            offsets.append(pos)
            pos += len(c)
            body += c
    h = header(offsets)
    assert len(h) == length
    return h + body


def coverage1(gids):
    return u16(1, len(gids), *gids)


def coverage2(ranges):
    return u16(2, len(ranges)) + b"".join(u16(s, e, i) for s, e, i in ranges)


def classdef2(ranges):
    return u16(2, len(ranges)) + b"".join(u16(s, e, c) for s, e, c in ranges)


def anchor(x, y):
    return u16(1) + i16(x, y)


def lookup(kind, subtables, flag=0, order=None, markset=None):
    """A lookup table; `order` lets several entries share one subtable."""
    order = list(range(len(subtables))) if order is None else order
    tail = u16(markset) if markset is not None else b""
    return build(lambda o: u16(kind, flag | (0x10 if markset is not None else 0), len(order), *[o[i] for i in order]) + tail,
                 *subtables)


def lookup_list(lookups, order=None):
    order = list(range(len(lookups))) if order is None else order
    return build(lambda o: u16(len(order), *[o[i] for i in order]), *lookups)


def layout(lookups, features, order=None, script_tags=(b"DFLT", b"latn")) -> bytes:
    """A GSUB or GPOS table: every script maps to one language system that lists all features; `features` is
    [(tag, [lookup indexes])]."""
    features = sorted(features)
    flist = build(lambda o: u16(len(features)) + b"".join(t.encode() + u16(o[i]) for i, (t, _) in enumerate(features)),
                  *[u16(0, len(ix), *ix) for _, ix in features])
    langsys = u16(0, 0xFFFF, len(features), *range(len(features)))
    script = build(lambda o: u16(o[0], 0), langsys)
    slist = build(lambda o: u16(len(script_tags)) + b"".join(t + u16(o[0]) for t in script_tags), script)
    llist = lookup_list(lookups, order)
    return build(lambda o: u32(0x00010000) + u16(*o), slist, flist, llist)


def ext(kind, sub, kind_field=None):
    """An extension subtable (GSUB 7, GPOS 9) whose subtable follows it."""
    return u16(1, kind) + u32(8) + sub


# GSUB subtables

def single_delta(gids, delta):
    return build(lambda o: u16(1, o[0], delta & 0xFFFF), coverage1(gids))


def single_list(gids, subs):
    return build(lambda o: u16(2, o[0], len(subs), *subs), coverage1(gids))


def multiple(gids, seqs):
    return build(lambda o: u16(1, o[0], len(seqs), *o[1:]), coverage1(gids), *[u16(len(s), *s) for s in seqs])


def ligature(gids, sets):
    """sets: per first glyph, a list of (ligature glyph, [the following components])."""
    blobs = []
    for s in sets:
        ligs = [u16(g, len(c) + 1, *c) for g, c in s]
        blobs.append(build(lambda o, n=len(ligs): u16(n, *o), *ligs))
    return build(lambda o: u16(1, o[0], len(blobs), *o[1:]), coverage1(gids), *blobs)


def context1(gids, rulesets):
    """rulesets: per first glyph, a list of (the following input glyphs, [(sequence index, lookup index)])."""
    sets = []
    for rules in rulesets:
        rb = [u16(len(inp) + 1, len(rec), *inp) + b"".join(u16(a, b) for a, b in rec) for inp, rec in rules]
        sets.append(build(lambda o, n=len(rb): u16(n, *o), *rb))
    return build(lambda o: u16(1, o[0], len(sets), *o[1:]), coverage1(gids), *sets)


def context2(gids, classdef, sets):
    """sets: per class, a list of rules like context1's, or None."""
    blobs = []
    for rules in sets:
        if rules is None:
            blobs.append(None)
            continue
        rb = [u16(len(inp) + 1, len(rec), *inp) + b"".join(u16(a, b) for a, b in rec) for inp, rec in rules]
        blobs.append(build(lambda o, n=len(rb): u16(n, *o), *rb))
    return build(lambda o: u16(2, o[0], o[1], len(blobs), *o[2:]), coverage1(gids), classdef, *blobs)


def chain3(backtrack, inp, lookahead, records):
    """Chained context format 3; each argument but `records` is a list of glyph lists (coverages)."""
    covs = [coverage1(c) for c in backtrack + inp + lookahead]
    nb, ni, nl = len(backtrack), len(inp), len(lookahead)

    def header(o):
        return (u16(3, nb, *o[:nb], ni, *o[nb:nb + ni], nl, *o[nb + ni:], len(records)) +
                b"".join(u16(a, b) for a, b in records))
    return build(header, *covs)


def reverse_chain(gids, backtrack, lookahead, subs):
    covs = [coverage1(c) for c in backtrack + lookahead]
    nb = len(backtrack)
    return build(lambda o: u16(1, o[0], nb, *o[1:1 + nb], len(lookahead), *o[1 + nb:], len(subs), *subs),
                 coverage1(gids), *covs)


# GPOS subtables

def pos_single(gids, advance):
    return build(lambda o: u16(1, o[0], 4) + i16(advance), coverage1(gids))


def pair_classes(gids, class1, class2, c1_count, c2_count, values):
    """Pair positioning format 2 with an x advance per class pair (`values` is a flat list)."""
    return build(lambda o: u16(2, o[0], 4, 0, o[1], o[2], c1_count, c2_count), coverage1(gids), class1, class2) + i16(*values)


def cursive(gids, entry, exit_):
    n = len(gids)
    return build(lambda o: u16(1, o[0], n) + u16(o[1], o[2]) * n, coverage1(gids), anchor(*entry), anchor(*exit_))


def mark_attach(kind_mark_cov, base_cov, marks, bases, base_xy, mark_xy):
    """Mark-to-base (GPOS 4) and mark-to-mark (GPOS 6) share one layout; one mark class."""
    nm, nb = len(marks), len(bases)
    mark_array = u16(nm) + b"".join(u16(0, 2 + 4 * nm) for _ in marks) + anchor(*mark_xy)
    base_array = u16(nb) + b"".join(u16(2 + 2 * nb) for _ in bases) + anchor(*base_xy)
    return build(lambda o: u16(1, o[0], o[1], 1, o[2], o[3]), coverage1(kind_mark_cov), coverage1(base_cov), mark_array, base_array)


def gdef(classes, mark_sets=None, attach=None, lig_carets=None, mark_attach_classes=None) -> bytes:
    """GDEF 1.2; `classes` are (start, end, class) ranges."""
    kids = [classdef2(classes),
            None if attach is None else build(lambda o: u16(o[0], len(attach)) + u16(*o[1:]),
                                              coverage1([g for g, _ in attach]), *[u16(len(p), *p) for _, p in attach]),
            None if lig_carets is None else build(lambda o: u16(o[0], len(lig_carets)) + u16(*o[1:]),
                                                  coverage1([g for g, _ in lig_carets]),
                                                  *[build(lambda p, n=len(c): u16(n, *p), *[u16(1, x) for x in c]) for _, c in lig_carets]),
            None if mark_attach_classes is None else classdef2(mark_attach_classes),
            None if mark_sets is None else build(lambda o: u16(1, len(mark_sets)) + u32(*o), *[coverage1(s) for s in mark_sets])]
    return build(lambda o: u16(1, 2) + u16(*o[:4]) + u16(o[4]), *kids)
