"""Loading cases from suites/.

A suite directory holds two kinds of case source:

* a directory with a `case.json` is one case (our own cases);
* a file named `source.json` or `*.source.json` names an upstream file format the kit reads directly
  (see `sources/`), and every test in those files becomes a case.

Inputs and expected bytes are read in binary and never normalised. Case text is held as a Python `str`,
one element per code point, and may hold lone surrogates; nothing on the path normalises it.
"""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SUITES = ROOT / "suites"
FONTS = ROOT / "fonts"

ORIGINS = {"spec", "unicode", "harfbuzz", "bug", "own"}


class CaseError(Exception):
    pass


@dataclass(slots=True)
class Case:
    id: str
    suite: str
    origin: str
    op: str
    # One entry per request sent for the case; the case passes only when every one passes.
    variants: list
    expect: dict
    # The case text of a text operation, or None.
    text: str | None = None
    # Binary input of an operation that takes bytes (empty otherwise).
    input: bytes = b""
    # Fonts the operation uses, in order: {"path": "<under fonts/>", "face": <index>}.
    fonts: list = field(default_factory=list)
    refs: list = field(default_factory=list)
    tags: list = field(default_factory=list)
    requires: list = field(default_factory=list)
    provenance: dict = field(default_factory=dict)
    where: str = ""


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def has_surrogates(text: str) -> bool:
    return any("\ud800" <= ch <= "\udfff" for ch in text)


def text_fields(text: str) -> dict:
    """How a case text goes into a request: `text` (a JSON string) when every code point is a Unicode
    scalar value, else `codepoints` (an array of integers), because JSON cannot carry a lone surrogate
    and a pair of surrogate escapes would be read back as one astral character."""
    if has_surrogates(text):
        return {"codepoints": [ord(c) for c in text]}
    return {"text": text}


def _file(base: Path, spec) -> bytes:
    """A `{"file": name}` reference is read in binary; a plain JSON value stays as it is."""
    if isinstance(spec, dict) and set(spec) == {"file"}:
        return (base / spec["file"]).read_bytes()
    raise CaseError(f"{base}: expected {{\"file\": ...}}, got {spec!r}")


def _resolve(base: Path, v, to_args: bool):
    """Replace `{"file": name}` objects anywhere inside `v` by the file's bytes (in `expect`), or
    by `{"base64": ...}` (in `args`, which must stay JSON)."""
    if isinstance(v, dict):
        if set(v) == {"file"}:
            data = _file(base, v)
            return {"base64": b64(data)} if to_args else data
        return {k: _resolve(base, x, to_args) for k, x in v.items()}
    if isinstance(v, list):
        return [_resolve(base, x, to_args) for x in v]
    return v


def font_ref(path: Path, f) -> dict:
    """Check a case's font reference: a path under fonts/ with no way out of it, and a face index."""
    if not isinstance(f, dict) or set(f) - {"path", "face"} or not isinstance(f.get("path"), str):
        raise CaseError(f"{path}: a font is {{\"path\": ..., \"face\": n}}, got {f!r}")
    p = Path(f["path"])
    if p.is_absolute() or ".." in p.parts or not (FONTS / p).is_file():
        raise CaseError(f"{path}: font {f['path']!r} is not a file under fonts/")
    face = f.get("face", 0)
    if not isinstance(face, int) or isinstance(face, bool) or face < 0:
        raise CaseError(f"{path}: font face index {face!r} is not a non-negative integer")
    return {"path": p.as_posix(), "face": face}


def load_case_dir(path: Path) -> Case:
    meta = json.loads((path / "case.json").read_text("utf-8"))
    for key in ("id", "suite", "origin", "refs", "operation", "expect"):
        if key not in meta:
            raise CaseError(f"{path}: case.json lacks {key!r}")
    if meta["origin"] not in ORIGINS:
        raise CaseError(f"{path}: unknown origin {meta['origin']!r}")
    op = meta["operation"]
    inp = op.get("input")
    data = _file(path, inp) if inp is not None else b""
    text = None
    if "text" in op and "codepoints" in op:
        raise CaseError(f"{path}: an operation has `text` or `codepoints`, not both")
    if "text" in op:
        t = op["text"]
        # A file is UTF-8 and decoded without removing a byte order mark; a JSON string is taken as it is.
        text = _file(path, t).decode("utf-8") if isinstance(t, dict) else t
    elif "codepoints" in op:
        cps = op["codepoints"]
        if not all(isinstance(c, int) and not isinstance(c, bool) and 0 <= c <= 0x10FFFF for c in cps):
            raise CaseError(f"{path}: codepoints must be integers in 0..10FFFF")
        text = "".join(map(chr, cps))
    # {"file": ...} in `expect` is raw bytes; operations decide how to read them.
    expect = {k: _resolve(path, v, False) for k, v in meta["expect"].items()}
    args = _resolve(path, op.get("args", {}), True)
    variants = [_resolve(path, a, True) for a in op["variants"]] if op.get("variants") else [args]
    return Case(
        id=meta["id"], suite=meta["suite"], origin=meta["origin"], op=op["type"], variants=variants,
        expect=expect, text=text, input=data, fonts=[font_ref(path, f) for f in op.get("fonts", [])],
        refs=meta["refs"], tags=meta.get("tags", []), requires=meta.get("requires", []),
        provenance=meta.get("provenance", {}), where=str(path.relative_to(ROOT)))


def where_of(path: Path) -> str:
    """A path as the kit reports it: relative to the repository when it is inside it."""
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def is_source_file(p: Path) -> bool:
    return p.name == "source.json" or p.name.endswith(".source.json")


def load_suite(name: str, root: Path = SUITES) -> list[Case]:
    from . import sources

    base = root / name
    if not base.is_dir():
        raise CaseError(f"no suite {name!r} under {root}")
    cases: list[Case] = []
    for p in sorted(base.rglob("case.json")):
        cases.append(load_case_dir(p.parent))
    for p in sorted(q for q in base.rglob("*.json") if is_source_file(q)):
        cases.extend(sources.load_source(p))
    seen: dict[str, str] = {}
    for c in cases:
        if c.suite != name:
            raise CaseError(f"{c.where}: suite {c.suite!r} is not the directory's suite {name!r}")
        if c.id in seen:
            raise CaseError(f"duplicate case id {c.id!r} ({seen[c.id]} and {c.where})")
        seen[c.id] = c.where
    cases.sort(key=lambda c: c.id)
    return cases


def suite_names(root: Path = SUITES) -> list[str]:
    return sorted(p.name for p in root.iterdir() if p.is_dir()) if root.is_dir() else []
