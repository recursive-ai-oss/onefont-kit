"""Unicode property files read as `property` cases (docs/ops-property.md).

The data line formats it reads, selected by the source file's `style`:

* `ranges`: `0041..005A ; Na # comment`, as in DerivedJoiningType.txt, EastAsianWidth.txt and Scripts.txt. The value
  is the second field. The source file's `kind` says which property it is and its `values` map how a value becomes
  the answer; for scripts, `yes` and `no` list the scripts that answer true and false.
* `arabic-shaping`: `0600; ARABIC NUMBER SIGN; U; No_Joining_Group`, one code point per line, the Joining_Type in
  the third field.

Each data line is one case with the id `<prefix>:<file>#<line>`. It asks the first and the last code point of the
line's range, a middle one, and, for `ranges` files, the code point just before and after the range, so a range
that is too wide or too narrow by one fails. A neighbour is asked only where the file says what it is or where the
source file names a `default` (the value of every code point the file does not list). Scripts are asked only
inside the ranges of the listed scripts.
"""

from __future__ import annotations

import re

from ..cases import Case, CaseError, where_of

FORMAT = "property-file"
_RANGE = re.compile(r"^([0-9A-F]{4,6})(?:\.\.([0-9A-F]{4,6}))?\s*;\s*([A-Za-z_]+)")


def _lines(f):
    for n, raw in enumerate(f.read_bytes().decode("utf-8").split("\n"), 1):
        raw = raw.rstrip("\r")
        if raw.strip() and raw.lstrip()[0] != "#":
            yield n, raw


def _read_ranges(f, where):
    for n, raw in _lines(f):
        m = _RANGE.match(raw)
        if not m:
            raise CaseError(f"{where}:{n}: cannot read {raw!r}")
        lo = int(m.group(1), 16)
        yield n, lo, int(m.group(2) or m.group(1), 16), m.group(3)


def _read_arabic(f, where):
    for n, raw in _lines(f):
        fields = [x.strip() for x in raw.partition("#")[0].split(";")]
        if len(fields) < 3 or not re.fullmatch(r"[0-9A-F]{4,6}", fields[0]):
            raise CaseError(f"{where}:{n}: cannot read {raw!r}")
        cp = int(fields[0], 16)
        yield n, cp, cp, fields[2]


def read(meta: dict, base) -> list:
    kind, style = meta["kind"], meta["style"]
    out = []
    for f in sorted(base.glob(meta["files"])):
        where = where_of(f)
        rows = list(_read_arabic(f, where) if style == "arabic-shaping" else _read_ranges(f, where))
        table = {}
        for _, lo, hi, v in rows:
            for cp in range(lo, hi + 1):
                table[cp] = v
        for n, lo, hi, v in rows:
            points = {lo, hi, (lo + hi) // 2}
            if kind == "syllable-script":
                if v not in meta["yes"] and v not in meta["no"]:
                    continue
                answers = {cp: v in meta["yes"] for cp in points}
            else:
                if v not in meta["values"]:
                    raise CaseError(f"{where}:{n}: unknown value {v!r}")
                if style == "ranges":
                    points |= {p for p in (lo - 1, hi + 1) if 0 <= p <= 0x10FFFF
                               and (p in table or meta.get("default") is not None)}
                answers = {cp: meta["values"][table.get(cp, meta.get("default"))] for cp in points}
            cps = sorted(points)
            out.append(Case(
                id=f"{meta['prefix']}:{f.name}#{n}", suite=meta["suite"], origin=meta["origin"], op="property",
                variants=[{"kind": kind}], expect={"values": [answers[cp] for cp in cps]},
                text="".join(map(chr, cps)), refs=meta["refs"], provenance=meta.get("provenance", {}),
                where=f"{where}:{n}"))
    return out
