"""LineBreakTest.txt, GraphemeBreakTest.txt, WordBreakTest.txt and SentenceBreakTest.txt: one text per
line, written as code points with `÷` where the algorithm breaks and `×` where it does not.

A data line is `÷ 0041 × 0308 ÷ 0042 ÷` (a comment follows `#`): a mark, a code point, a mark, ... and a
mark last, so n code points have n + 1 marks. Each data line is one case with the id
`<prefix>:<file>#<line>` (the 1-based line number in the vendored file) and the expected break
positions: the index of every code point that has a `÷` before it, and n when the last mark is a `÷`.
The `kind` (line, grapheme, word, sentence) comes from the source file's metadata. The comment's rule
annotations are not read; they are explanation, and upstream says their format can change
(docs/ops-segment.md).
"""

from __future__ import annotations

from ..cases import Case, CaseError, where_of

FORMAT = "break-test"
KINDS = ("line", "grapheme", "word", "sentence")
BREAK, NO_BREAK = "\u00f7", "\u00d7"
# Shared, never modified: a case holds a reference to one of these.
ARGS = {k: {"kind": k} for k in KINDS}


def parse_line(raw: str) -> tuple[str, list]:
    """The text and the break positions of one data line; ValueError when the line is malformed."""
    tokens = raw.partition("#")[0].split()
    if not tokens or len(tokens) % 2 == 0:
        raise ValueError("marks and code points must alternate, starting and ending with a mark")
    marks, points = tokens[0::2], tokens[1::2]
    if any(m not in (BREAK, NO_BREAK) for m in marks):
        raise ValueError("expected \u00f7 or \u00d7")
    if any(len(h) < 4 or h != h.upper() or h.startswith("+") for h in points):
        raise ValueError("expected an upper-case hexadecimal code point")
    text = "".join(chr(int(h, 16)) for h in points)
    return text, [i for i, m in enumerate(marks) if m == BREAK]


def next_after(breaks: list, index: int):
    """The first break strictly greater than `index`; at the end of the text, the end (docs/ops-segment.md)."""
    return next((b for b in breaks if b > index), breaks[-1])


def read(meta: dict, base) -> list:
    kind = meta["kind"]
    if kind not in KINDS:
        raise CaseError(f"unknown segmentation kind {kind!r}")
    out = []
    for f in sorted(base.glob(meta["files"])):
        where = where_of(f)
        for n, raw in enumerate(f.read_bytes().decode("utf-8").split("\n"), 1):
            raw = raw.rstrip("\r")
            if not raw.strip() or raw.lstrip()[0] == "#":
                continue
            try:
                text, breaks = parse_line(raw)
            except ValueError as e:
                raise CaseError(f"{where}:{n}: cannot read {raw!r}: {e}") from None
            if meta.get("after"):
                # "boundaries": ask from every position that is a break (walking a text one segment at a time).
                # "inside": ask from every other position, which a library may read differently.
                # `every` keeps one line in k, so the second set stays small.
                if n % meta.get("every", 1):
                    continue
                want_break = meta["after"] == "boundaries"
                idx = [i for i in range(len(text) + 1) if (i in breaks) == want_break]
                if not idx:
                    continue
                out.append(Case(
                    id=f"{meta['prefix']}:{f.name}#{n}", suite=meta["suite"], origin=meta["origin"], op="segment",
                    variants=[{"kind": kind, "after": i} for i in idx],
                    expect={"next": {str(i): next_after(breaks, i) for i in idx}}, text=text,
                    refs=meta["refs"], provenance=meta.get("provenance", {}), where=f"{where}:{n}"))
                continue
            out.append(Case(
                id=f"{meta['prefix']}:{f.name}#{n}", suite=meta["suite"], origin=meta["origin"], op="segment",
                variants=[ARGS[kind]], expect={"breaks": breaks}, text=text,
                refs=meta["refs"], provenance=meta.get("provenance", {}), where=f"{where}:{n}"))
    return out
