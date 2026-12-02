"""Damaged fonts for the `parse` suite, made from a small subset font by byte edits the recipe below names.

Two kinds of case:

* `error`: the font breaks a rule of the OpenType specification that no reader can look past (a table that
  lies outside the file, units per em of zero, no table directory). The library must answer with the named
  error class, whether it notices at load or when it first reads the damaged table.
* `robust`: the damage leaves the specification open (a corrupt glyph, a truncated tail, a container the
  library may or may not read). Answering or refusing with one of the error classes are both right; a crash
  or a hang is not.

Every edit is plain arithmetic on the bytes, so the files are identical wherever the tool runs.
"""

from __future__ import annotations

import hashlib
import struct

QUERIES = {
    "metrics": ["units_per_em", "glyph_count", "outline_format", "ascender", "descender", "line_gap"],
    "cmap": [32, 1488],
    "glyphs": [0, 1, 2],
    "outlines": list(range(0, 24)),
}
REFS = ["https://learn.microsoft.com/typography/opentype/spec/otff"]


class Lcg:
    """A fixed generator, so a seed always gives the same damage."""
    def __init__(self, seed):
        self.s = seed & 0xFFFFFFFF

    def next(self, n):
        self.s = (self.s * 1664525 + 1013904223) & 0xFFFFFFFF
        return (self.s >> 8) % n


def directory(data: bytes, base=0) -> dict:
    n = struct.unpack_from(">H", data, base + 4)[0]
    out = {}
    for i in range(n):
        tag, chk, off, ln = struct.unpack_from(">4sIII", data, base + 12 + 16 * i)
        out[tag.decode("latin-1")] = (base + 12 + 16 * i, off, ln)
    return out


def put(data: bytes, at: int, raw: bytes) -> bytes:
    return data[:at] + raw + data[at + len(raw):]


def composite_gid(data: bytes, tables: dict):
    """The first composite glyph of a TrueType font (numberOfContours < 0): its id and data offset."""
    _, head, _ = tables["head"]
    fmt = struct.unpack_from(">h", data, head + 50)[0]
    _, loca, ln = tables["loca"]
    _, glyf, _ = tables["glyf"]
    n = ln // (4 if fmt else 2) - 1

    def offset(i):
        return struct.unpack_from(">I", data, loca + 4 * i)[0] if fmt else 2 * struct.unpack_from(">H", data, loca + 2 * i)[0]
    for g in range(n):
        if offset(g + 1) > offset(g) and struct.unpack_from(">h", data, glyf + offset(g))[0] < 0:
            return g, glyf + offset(g)
    raise SystemExit("no composite glyph in the base font")


def woff1(data: bytes) -> bytes:
    """The same font in a WOFF 1.0 container with every table stored uncompressed (a table whose
    compressed length equals its original length is stored as it is)."""
    n = struct.unpack_from(">H", data, 4)[0]
    ents = sorted(struct.unpack_from(">4sIII", data, 12 + 16 * i) for i in range(n))
    off = 44 + 20 * n
    directory_bytes, body = b"", b""
    for tag, chk, o, ln in ents:
        directory_bytes += struct.pack(">4sIIII", tag, off + len(body), ln, ln, chk)
        body += data[o:o + ln] + b"\0" * (-ln % 4)
    total = 12 + 16 * n + sum(ln + (-ln % 4) for _, _, _, ln in ents)
    head = struct.pack(">4s4sIHHIHHIIIII", b"wOFF", data[:4], off + len(body), n, 0, total, 1, 0, 0, 0, 0, 0, 0)
    return head + directory_bytes + body


def build(hebrew_path, cff_path, ttc_path, versions, case_json, dump, variable_path=None) -> dict:
    base = hebrew_path.read_bytes()
    cff = cff_path.read_bytes()
    ttc = ttc_path.read_bytes()
    t = directory(base)
    files = {}
    cases = []

    def add(name, data, expect, note, face=0, source=None):
        cases.append((name, data, face, expect, note, source))

    # Invalid whichever way a library reads the font, eagerly or lazily.
    add("empty", b"", {"error": "invalid-font"}, "an empty file")
    add("four-bytes", base[:4], {"error": "invalid-font"}, "only the sfnt version")
    add("truncated-directory", base[:60], {"error": "invalid-font"}, "the table directory is cut after three entries")
    add("unknown-sfnt-version", b"ABCD" + base[4:], {"error": "invalid-font"}, "the sfnt version is not 0x00010000, OTTO, true or typ1")
    for tag in ("head", "maxp", "hhea", "hmtx", "cmap", "loca", "glyf"):
        e = t[tag][0]
        add(f"table-past-eof-{tag}", put(base, e + 8, struct.pack(">I", len(base) + 16)),
            {"error": "invalid-font"}, f"the {tag} directory entry's offset is past the end of the file")
    add("table-length-overflow-cmap", put(base, t["cmap"][0] + 12, struct.pack(">I", 0xFFFFFFF0)),
        {"error": "invalid-font"}, "the cmap directory entry's length runs far past the end of the file")
    add("units-per-em-zero", put(base, t["head"][1] + 18, b"\0\0"), {"error": "invalid-font"},
        "head.unitsPerEm is 0; the specification allows 16 to 16384")
    add("units-per-em-65535", put(base, t["head"][1] + 18, b"\xff\xff"), {"error": "invalid-font"},
        "head.unitsPerEm is 65535; the specification allows 16 to 16384")
    add("cff-truncated-directory", cff[:100], {"error": "invalid-font"}, "an OpenType-CFF font cut inside its table directory")
    add("ttc-truncated-header", ttc[:14], {"error": "invalid-font"}, "a collection cut inside its header")
    add("ttc-offset-past-eof", put(ttc, 12, struct.pack(">I", len(ttc) + 64)), {"error": "invalid-font"},
        "the first face's offset in the collection header is past the end of the file")
    add("face-1-of-single-font", None, {"error": "face-index-out-of-range"}, "face 1 of a file with one face", 1, hebrew_path)
    add("face-2-of-two-face-collection", None, {"error": "face-index-out-of-range"}, "face 2 of a collection with two faces", 2, ttc_path)
    add("face-1000-of-two-face-collection", None, {"error": "face-index-out-of-range"}, "face 1000 of a collection with two faces", 1000, ttc_path)
    # The specification leaves these open.
    for pct in (25, 50, 75):
        add(f"truncated-{pct}-percent", base[: len(base) * pct // 100], {"robust": True}, f"the file cut at {pct}% of its length")
    add("cff-truncated-3000", cff[:3000], {"robust": True}, "an OpenType-CFF font cut at 3000 bytes")
    for seed, tag in enumerate(("glyf", "loca", "cmap", "hmtx", "glyf", "glyf"), 1):
        _, off, ln = t[tag]
        rng, data = Lcg(seed), base
        for _ in range(8):
            data = put(data, off + rng.next(ln), bytes([rng.next(256)]))
        add(f"flipped-bytes-{tag}-{seed}", data, {"robust": True}, f"eight bytes of the {tag} table replaced (seed {seed})")
    gid, goff = composite_gid(base, t)
    add("composite-refers-to-itself", put(base, goff + 12, struct.pack(">H", gid)), {"robust": True},
        f"composite glyph {gid} has itself as its first component")
    loca = base[t["loca"][1]: t["loca"][1] + t["loca"][2]]
    rev = b"".join(loca[i:i + 2] for i in range(len(loca) - 2, -2, -2))
    add("loca-offsets-reversed", put(base, t["loca"][1], rev), {"robust": True}, "the glyph offsets in loca run backwards")
    add("loca-offsets-past-glyf", put(base, t["loca"][1] + t["loca"][2] - 4, b"\xff\xff\xff\xff"), {"robust": True},
        "the last two loca entries point past the glyf table")
    add("num-glyphs-65535", put(base, t["maxp"][1] + 4, b"\xff\xff"), {"robust": True}, "maxp.numGlyphs is 65535")
    add("number-of-hmetrics-zero", put(base, t["hhea"][1] + 34, b"\0\0"), {"robust": True}, "hhea.numberOfHMetrics is 0")
    add("number-of-hmetrics-65535", put(base, t["hhea"][1] + 34, b"\xff\xff"), {"robust": True}, "hhea.numberOfHMetrics is 65535")
    add("woff-container", woff1(base), {"robust": True}, "the font in an uncompressed WOFF 1.0 container; a library may read WOFF or refuse it")

    variable_cases = []
    if variable_path is not None:
        vbase = variable_path.read_bytes()
        vt = directory(vbase)

        def shorten(tag, length):
            return put(vbase, vt[tag][0] + 12, struct.pack(">I", length))

        def setat(tag, at, raw):
            return put(vbase, vt[tag][1] + at, raw)
        garbage = vbase
        rng = Lcg(11)
        for _ in range(10):
            garbage = put(garbage, vt["gvar"][1] + rng.next(160), bytes([rng.next(256)]))
        for name, data, note in (
            ("fvar-truncated", shorten("fvar", 20), "the fvar table is cut to 20 bytes, inside its header"),
            ("fvar-axis-count-65535", setat("fvar", 8, b"\xff\xff"), "fvar.axisCount is 65535"),
            ("fvar-axis-size-zero", setat("fvar", 10, b"\0\0"), "fvar.axisSize is 0"),
            ("avar-truncated", shorten("avar", 6), "the avar table is cut to 6 bytes, inside its first segment map"),
            ("gvar-truncated", shorten("gvar", vt["gvar"][2] // 2), "the gvar table is cut to half its length"),
            ("gvar-shared-tuples-past-end", setat("gvar", 8, struct.pack(">I", 0x7FFFFFF0)), "gvar.sharedTuplesOffset is far past the table"),
            ("gvar-header-bytes-replaced", garbage, "ten bytes of the gvar header and offsets replaced (seed 11)"),
            ("hvar-truncated", shorten("HVAR", 12), "the HVAR table is cut to 12 bytes, before its item variation store"),
            ("hvar-store-offset-past-end", setat("HVAR", 4, struct.pack(">I", 0x00FFFFFF)), "HVAR.itemVariationStoreOffset is past the table"),
            ("mvar-truncated", shorten("MVAR", 10), "the MVAR table is cut to 10 bytes"),
        ):
            variable_cases.append((name, data, note))

    for name, data, face, expect, note, source in cases:
        if data is None:
            rel = source.name
            sha = hashlib.sha256(source.read_bytes()).hexdigest()
        else:
            rel = f"hostile/{name}.woff" if name == "woff-container" else f"hostile/{name}.ttf"
            files[f"fonts/{rel}"] = data
            sha = hashlib.sha256(data).hexdigest()
        prov = {"font": rel, "face": face, "font_sha256": sha, "note": note, "recipe": "tools/record/hostile.py"}
        op = {"type": "parse", "fonts": [{"path": rel, "face": face}], "args": {"queries": QUERIES}}
        files[f"suites/parse/own/hostile/{name}/case.json"] = case_json(
            f"own:parse/hostile/{name}", "spec" if "error" in expect else "own", REFS, op, expect, prov, tags=["hostile"])
    vq = {"axes": True, "advances": list(range(0, 12)), "outlines": list(range(0, 24))}
    for name, data, note in variable_cases:
        rel = f"hostile/variable-{name}.ttf"
        files[f"fonts/{rel}"] = data
        sha = hashlib.sha256(data).hexdigest()
        for suffix, variations in (("", None), ("-wght-700", {"wght": 700})):
            args = {"queries": vq} if variations is None else {"variations": variations, "queries": vq}
            prov = {"font": rel, "face": 0, "font_sha256": sha, "note": note, "recipe": "tools/record/hostile.py"}
            op = {"type": "parse", "fonts": [{"path": rel, "face": 0}], "args": args}
            files[f"suites/parse/own/hostile/variable-{name}{suffix}/case.json"] = case_json(
                f"own:parse/hostile/variable-{name}{suffix}", "own", REFS, op, {"robust": True}, prov, tags=["hostile", "variations"])
    return files


def source_rows(files: dict) -> list:
    """Rows for fonts/SOURCE.md, one per generated font."""
    rows = []
    for rel, data in sorted(files.items()):
        if not rel.startswith("fonts/hostile/"):
            continue
        name = rel.rsplit("/", 1)[1]
        base = ("NotoSans-Variable-Subset.ttf" if name.startswith("variable-") else
                "NotoSansCJK-Subset.otf" if name.startswith("cff-") else
                "NotoSans-Subset.ttc" if name.startswith("ttc-") else "NotoSansHebrew-Subset-Regular.ttf")
        rows.append(f"| `{rel[6:]}` | derived from `{base}` | as `{base}` | OFL-1.1 (`OFL.txt`) | "
                    f"`{hashlib.sha256(data).hexdigest()}` | byte edits made by `tools/record/hostile.py` (the case's `provenance.note` says which) |")
    return rows
