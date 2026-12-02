"""One module per source format: the readers (and, where cases are lifted into committed files, the
extractors) for the upstream data a suite is built from.

A module defines:

    FORMAT                       the name `source.json` / `extract.json` gives in `"format"`
    read(meta, base) -> list[Case]
                                 turn the source files into cases, reading the vendored bytes directly
    extract(meta, base) -> dict[str, bytes]      (optional)
                                 the files, by path relative to `base`, that `bin/kit extract` writes for
                                 a source whose cases are committed as case directories

`source.json` (or `<name>.source.json`), next to the vendored files:

    {"format": "bidi-test",
     "suite": "bidi",
     "prefix": "unicode",                 # case ids are <prefix>:<file>#<line>
     "origin": "unicode",
     "files": "BidiTest.txt",             # glob, relative to the source directory
     "refs": ["https://www.unicode.org/reports/tr9/"],
     "provenance": {"url": "...", "version": "17.0.0", "licence": "Unicode License v3"}}

Adding a format is adding a module here; nothing else is edited.
"""

import importlib
import json
import pkgutil
from pathlib import Path

from ..cases import CaseError


def formats() -> dict:
    found = {}
    for m in pkgutil.iter_modules(__path__):
        mod = importlib.import_module(f"{__name__}.{m.name}")
        if hasattr(mod, "FORMAT"):
            found[mod.FORMAT] = mod
    return found


def _module(path: Path, meta: dict):
    mod = formats().get(meta.get("format"))
    if mod is None:
        raise CaseError(f"{path}: unknown source format {meta.get('format')!r}")
    return mod


def load_source(path: Path) -> list:
    meta = json.loads(path.read_text("utf-8"))
    cases = _module(path, meta).read(meta, path.parent)
    if not cases:
        raise CaseError(f"{path}: no cases found for {meta.get('files')!r}")
    return cases


def extract(path: Path) -> dict:
    """The files an `extract.json` asks for, by path relative to its directory."""
    meta = json.loads(path.read_text("utf-8"))
    mod = _module(path, meta)
    if not hasattr(mod, "extract"):
        raise CaseError(f"{path}: format {meta['format']!r} has no extractor")
    return mod.extract(meta, path.parent)
