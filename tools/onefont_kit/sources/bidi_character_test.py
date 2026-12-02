"""BidiCharacterTest.txt: code points, a paragraph direction, and the expected paragraph level, levels
and visual order, `;`-separated.

Each data line is one case with the id `<prefix>:<file>#<line>` (the 1-based line number in the
vendored file). Directions are 0 left to right, 1 right to left, 2 auto (rules P2 and P3).
"""

from __future__ import annotations

from ..cases import Case, CaseError, where_of
from .bidi_test import ARGS

FORMAT = "bidi-character-test"
DIRECTION = {"0": "ltr", "1": "rtl", "2": "auto"}


def read(meta: dict, base) -> list:
    out = []
    for f in sorted(base.glob(meta["files"])):
        where = where_of(f)
        for n, raw in enumerate(f.read_bytes().decode("utf-8").split("\n"), 1):
            raw = raw.rstrip("\r")
            if not raw.strip() or raw.lstrip()[0] == "#":
                continue
            fields = raw.split(";")
            try:
                if len(fields) != 5:
                    raise ValueError
                text = "".join(chr(int(h, 16)) for h in fields[0].split())
                direction = DIRECTION[fields[1].strip()]
                para = int(fields[2])
                levels = ["x" if t == "x" else int(t) for t in fields[3].split()]
                order = [int(t) for t in fields[4].split()]
            except (KeyError, ValueError):
                raise CaseError(f"{where}:{n}: cannot read {raw!r}") from None
            if len(text) != len(levels):
                raise CaseError(f"{where}:{n}: {len(text)} characters but {len(levels)} levels")
            out.append(Case(
                id=f"{meta['prefix']}:{f.name}#{n}", suite=meta["suite"], origin=meta["origin"], op="bidi",
                variants=[ARGS[direction]], expect={"paragraph_level": para, "levels": levels, "order": order},
                text=text, refs=meta["refs"], provenance=meta.get("provenance", {}), where=f"{where}:{n}"))
    return out
