"""The list of cases a library is known to fail (`deviations.json`), in one canonical layout.

The kit writes the file, never a person, so two branches that each add entries merge as a union followed
by a rewrite: entries sorted by suite then case id, one per line, each line holding one entry and nothing
else that changes when a neighbour is added.
"""

from __future__ import annotations

import json
from pathlib import Path

FORMAT = "onefont-kit-deviations/1"
# `library-bug`: the library differs from the standard or the reference. `intended`: a documented,
# deliberate choice of the library. Each reason describes what the library does.
CATEGORIES = {"library-bug", "intended"}
KEYS = ("case", "suite", "category", "reason")


class DeviationsError(Exception):
    pass


def check(entries: list, name: str = "deviations.json") -> None:
    seen = set()
    for e in entries:
        if not isinstance(e, dict) or set(e) != set(KEYS):
            raise DeviationsError(f"{name}: entry {e!r} must have exactly {', '.join(KEYS)}")
        for k in KEYS:
            if not isinstance(e[k], str) or not e[k]:
                raise DeviationsError(f"{name}: entry {e!r} lacks {k!r}")
        if e["category"] not in CATEGORIES:
            raise DeviationsError(f"{name}: {e['case']!r} has unknown category {e['category']!r}")
        if e["case"] in seen:
            raise DeviationsError(f"{name}: {e['case']!r} is listed twice")
        seen.add(e["case"])


def render(entries: list) -> str:
    """The canonical text of a list of entries."""
    check(entries)
    ordered = sorted(entries, key=lambda e: (e["suite"], e["case"]))
    lines = [json.dumps({k: e[k] for k in KEYS}, ensure_ascii=False) for e in ordered]
    head = f'{{"format": "{FORMAT}", "entries": ['
    if not lines:
        return head + "]}\n"
    # A comma leads every line but the first, so adding an entry changes no other line.
    body = "\n".join((" " if i == 0 else ",") + line for i, line in enumerate(lines))
    return f"{head}\n{body}\n]}}\n"


def load_text(text: str, name: str = "deviations.json") -> list:
    doc = json.loads(text)
    if doc.get("format") != FORMAT:
        raise DeviationsError(f"{name}: unknown format {doc.get('format')!r}")
    check(doc["entries"], name)
    return doc["entries"]


def load(directory: Path, manifest: dict) -> list:
    name = manifest.get("deviations")
    if not name:
        return []
    return load_text((directory / name).read_text("utf-8"), name)


def write(path: Path, entries: list) -> None:
    path.write_text(render(entries), encoding="utf-8")
