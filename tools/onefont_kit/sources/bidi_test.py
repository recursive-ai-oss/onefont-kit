"""BidiTest.txt: a bidi class sequence per line, with the paragraph directions it applies to.

Each data line `<classes>; <bitset>` is one case, with the id `<prefix>:<file>#<line>` (the 1-based
line number in the vendored file) and one request per direction in the bitset (1 auto, 2 left to
right, 4 right to left). The `@Levels:` and `@Reorder:` lines before it give the expected levels and
visual order. The file says nothing about the paragraph level, so the case expects none.

The file gives classes, not characters, and says any character of the class serves; the kit fixes one
per class so every library gets the same text (docs/ops-bidi.md).
"""

from __future__ import annotations

from ..cases import Case, CaseError, where_of

FORMAT = "bidi-test"

REPRESENTATIVE = {
    "L": 0x41, "R": 0x5D0, "AL": 0x627, "EN": 0x30, "ES": 0x2B, "ET": 0x24, "AN": 0x660, "CS": 0x2C,
    "NSM": 0x300, "BN": 0xAD, "B": 0x2029, "S": 0x09, "WS": 0x20, "ON": 0x21,
    "LRE": 0x202A, "LRO": 0x202D, "RLE": 0x202B, "RLO": 0x202E, "PDF": 0x202C,
    "LRI": 0x2066, "RLI": 0x2067, "FSI": 0x2068, "PDI": 0x2069,
}
DIRECTIONS = ((1, "auto"), (2, "ltr"), (4, "rtl"))
# Shared, never modified: a case holds a reference to one of these.
ARGS = {name: {"direction": name} for _, name in DIRECTIONS}


def _numbers(rest: str) -> list:
    return ["x" if t == "x" else int(t) for t in rest.split()]


def read(meta: dict, base) -> list:
    out = []
    for f in sorted(base.glob(meta["files"])):
        levels = order = None
        where = where_of(f)
        for n, raw in enumerate(f.read_bytes().decode("utf-8").split("\n"), 1):
            raw = raw.rstrip("\r")
            if not raw or raw[0] == "#":
                continue
            if raw.startswith("@Levels:"):
                levels = _numbers(raw[8:])
            elif raw.startswith("@Reorder:"):
                order = [int(t) for t in raw[9:].split()]
            elif raw[0] == "@":
                continue
            else:
                if levels is None or order is None:
                    raise CaseError(f"{where}:{n}: data line before @Levels and @Reorder")
                classes, _, bits = raw.partition(";")
                try:
                    text = "".join(chr(REPRESENTATIVE[c]) for c in classes.split())
                    bitset = int(bits)
                except (KeyError, ValueError):
                    raise CaseError(f"{where}:{n}: cannot read {raw!r}") from None
                if len(text) != len(levels):
                    raise CaseError(f"{where}:{n}: {len(text)} characters but {len(levels)} levels")
                out.append(Case(
                    id=f"{meta['prefix']}:{f.name}#{n}", suite=meta["suite"], origin=meta["origin"], op="bidi",
                    variants=[ARGS[name] for bit, name in DIRECTIONS if bitset & bit],
                    # The level and order lists are shared by every line under one @Levels/@Reorder.
                    expect={"levels": levels, "order": order}, text=text,
                    refs=meta["refs"], provenance=meta.get("provenance", {}), where=f"{where}:{n}"))
    return out
