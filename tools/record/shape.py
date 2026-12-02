#!/usr/bin/env python3
"""Records the `shape` suite's expectations from HarfBuzz, used as a black box through uharfbuzz.

    python tools/record/shape.py            write every case directory under suites/shape/
    python tools/record/shape.py --check    re-derive them and fail when a committed file differs,
                                            is missing or is extra

Needs `uharfbuzz` (the version pinned in docs/recording.md), so it runs from a virtual environment, never
from the runner: `bin/kit` does not import this and nothing is shaped at run time.

Input is `suites/shape/<group>/inputs.json`:

    {"font": {"path": "NotoSans-Subset-Regular.ttf", "face": 0},    defaults for the group's cases
     "direction": "ltr", "script": "Latn", "language": null, "features": [],
     "refs": [...], "tags": [...], "revision": "<commit of the seed repository>",
     "cases": [{"name": "liga-fi", "text": "fi", "features": ["-liga"], "note": "..."}, ...]}

A group or case may set `"witness": "instancer"`: the recorder then also pins the instance with fontTools'
instancer and requires HarfBuzz on that static font to give the same glyphs (needs `fonttools`).

A case may add `variations`, an object from axis tag to user-space value (docs/variations.md).

A case sets `text` (a string, written with JSON escapes for anything invisible) or `codepoints`, and may
override any default. The output of a case is `suites/shape/<group>/<name>/case.json` and `text.txt`
(the text, UTF-8, byte for byte).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SHAPE = ROOT / "suites" / "shape"
FONTS = ROOT / "fonts"

# Written into every case so a later reader knows what answered. `check` fails when the installed versions differ.
PINNED_UHARFBUZZ = "0.57.0"


def parse_feature(spec: str) -> tuple[str, int]:
    """One feature in hb-shape's syntax without ranges: `tag`, `+tag`, `-tag`, `tag=N`."""
    s = spec.strip()
    value = 1
    if s.startswith("-"):
        value, s = 0, s[1:]
    elif s.startswith("+"):
        s = s[1:]
    if "=" in s:
        s, v = s.split("=", 1)
        value = int(v)
    if len(s) != 4 or "[" in s:
        raise ValueError(f"feature {spec!r}: expected a four-letter tag, optionally +/- or =value")
    return s, value


_faces: dict = {}


def font_of(hb, ref: dict, variations: dict | None = None):
    """The font at the units per em; with `variations` (axis tag -> user-space value) a fresh font set to that
    instance, so one case's coordinates never leak into the next."""
    key = (ref["path"], ref.get("face", 0))
    if key not in _faces:
        face = hb.Face((FONTS / ref["path"]).read_bytes(), key[1])
        font = hb.Font(face)
        font.scale = (face.upem, face.upem)
        _faces[key] = font
    if not variations:
        return _faces[key]
    font = hb.Font(_faces[key].face)
    font.scale = _faces[key].scale
    font.set_variations(variations)
    return font


def shape(hb, text: str, font_ref: dict, args: dict) -> list[dict]:
    font = font_of(hb, font_ref, args.get("variations"))
    buf = hb.Buffer()
    buf.add_codepoints([ord(c) for c in text])
    buf.direction = args["direction"]
    buf.script = args["script"]
    if args.get("language"):
        buf.language = args["language"]
    features = dict(parse_feature(f) for f in args.get("features", []))
    hb.shape(font, buf, features)
    glyphs = []
    for info, pos in zip(buf.glyph_infos or [], buf.glyph_positions or []):
        glyphs.append({"gid": info.codepoint, "cluster": info.cluster, "ax": pos.x_advance,
                       "ay": pos.y_advance, "dx": pos.x_offset, "dy": pos.y_offset})
    return glyphs


_baked: dict = {}


def instancer_witness(hb, font_ref: dict, variations: dict) -> list[dict] | None:
    """Pins the instance with fontTools' instancer into a static font, which is the second witness for a
    variable-font case: HarfBuzz shaping that static font with no variations must give the same glyphs.
    Returns the static font, or None when the font has no axes."""
    import io

    from fontTools.ttLib import TTFont
    from fontTools.varLib import instancer

    data = (FONTS / font_ref["path"]).read_bytes()
    axes = hb.Face(data).axis_infos
    full = {a.tag: min(max(variations.get(a.tag, a.default_value), a.min_value), a.max_value) for a in axes}
    key = (font_ref["path"], tuple(sorted(full.items())))
    if key not in _baked:
        out = instancer.instantiateVariableFont(TTFont(io.BytesIO(data)), full, inplace=False)
        buf = io.BytesIO()
        out.save(buf)
        _baked[key] = buf.getvalue()
    return _baked[key]


def glyph_lines(glyphs: list[dict]) -> str:
    if not glyphs:
        return "[]"
    rows = ",\n".join("   " + json.dumps(g, separators=(", ", ": ")) for g in glyphs)
    return "[\n" + rows + "\n  ]"


def render(hb, group: str, spec: dict, case: dict, versions: dict) -> dict[str, bytes]:
    def get(key, default=None):
        return case.get(key, spec.get(key, default))

    if ("text" in case) == ("codepoints" in case):
        raise ValueError(f"{group}/{case['name']}: give `text` or `codepoints`")
    text = case["text"] if "text" in case else "".join(map(chr, case["codepoints"]))
    if any("\ud800" <= c <= "\udfff" for c in text):
        raise ValueError(f"{group}/{case['name']}: the reference cannot take a lone surrogate")
    font_ref = {"path": get("font")["path"], "face": get("font").get("face", 0)}
    args = {"direction": get("direction"), "script": get("script"), "language": get("language"),
            "features": get("features", [])}
    if get("variations"):
        args["variations"] = get("variations")
    glyphs = shape(hb, text, font_ref, args)
    if get("witness") == "instancer":
        import fontTools

        static = instancer_witness(hb, font_ref, args.get("variations") or {})
        buf = hb.Buffer()
        buf.add_codepoints([ord(c) for c in text])
        buf.direction, buf.script = args["direction"], args["script"]
        if args.get("language"):
            buf.language = args["language"]
        face = hb.Face(static)
        font = hb.Font(face)
        font.scale = (face.upem, face.upem)
        hb.shape(font, buf, dict(parse_feature(f) for f in args.get("features", [])))
        again = [{"gid": i.codepoint, "cluster": i.cluster, "ax": p.x_advance, "ay": p.y_advance,
                  "dx": p.x_offset, "dy": p.y_offset} for i, p in zip(buf.glyph_infos or [], buf.glyph_positions or [])]
        if again != glyphs:
            raise SystemExit(f"{group}/{case['name']}: HarfBuzz at the instance and on the instancer's static font differ:\n"
                             f"{glyphs}\n{again}")
        witness = f"fontTools {fontTools.version} instancer"

    prov = {"harfbuzz": versions["harfbuzz"], "uharfbuzz": versions["uharfbuzz"]}
    if get("revision"):
        prov["revision"] = get("revision")
    if get("seed"):
        prov["seed"] = get("seed")
    if get("witness") == "instancer":
        prov["witness"] = witness
    if case.get("note"):
        prov["note"] = case["note"]
    meta = {
        "id": f"harfbuzz:shape/{group}/{case['name']}",
        "suite": "shape",
        "origin": "harfbuzz",
        "refs": get("refs"),
        "tags": get("tags", []),
        "provenance": prov,
        "operation": {"type": "shape", "text": {"file": "text.txt"}, "fonts": [font_ref], "args": args},
        "expect": {"glyphs": "@@GLYPHS@@"},
    }
    body = json.dumps(meta, indent=1, ensure_ascii=False).replace('"@@GLYPHS@@"', glyph_lines(glyphs))
    base = f"{group}/{case['name']}"
    return {f"{base}/case.json": (body + "\n").encode("utf-8"), f"{base}/text.txt": text.encode("utf-8")}


def versions_of(hb) -> dict:
    return {"harfbuzz": hb.version_string(), "uharfbuzz": getattr(hb, "__version__", "?")}


def derive() -> dict[str, bytes]:
    import uharfbuzz as hb

    versions = versions_of(hb)
    if versions["uharfbuzz"] != PINNED_UHARFBUZZ:
        raise SystemExit(f"uharfbuzz {versions['uharfbuzz']} is installed, {PINNED_UHARFBUZZ} is pinned")
    out: dict[str, bytes] = {}
    for p in sorted(SHAPE.glob("*/inputs.json")):
        group = p.parent.name
        spec = json.loads(p.read_text("utf-8"))
        names = set()
        for case in spec["cases"]:
            if case["name"] in names:
                raise SystemExit(f"{group}: duplicate case name {case['name']!r}")
            names.add(case["name"])
            out.update(render(hb, group, spec, case, versions))
    return out


def on_disk() -> dict[str, bytes]:
    found = {}
    for p in sorted(SHAPE.glob("*/*/*")):
        if p.is_file():
            found[p.relative_to(SHAPE).as_posix()] = p.read_bytes()
    return found


def main(argv: list[str]) -> int:
    check = argv == ["--check"]
    if argv and not check:
        print(__doc__)
        return 2
    want = derive()
    have = on_disk()
    if check:
        problems = [f"missing {r}" for r in sorted(want.keys() - have.keys())]
        problems += [f"extra {r}" for r in sorted(have.keys() - want.keys())]
        problems += [f"differs {r}" for r in sorted(want.keys() & have.keys()) if want[r] != have[r]]
        for line in problems[:50]:
            print(line)
        print(f"{len(want) // 2} cases checked, {len(problems)} problems")
        return 1 if problems else 0
    for rel in have.keys() - want.keys():
        (SHAPE / rel).unlink()
        try:
            (SHAPE / rel).parent.rmdir()
        except OSError:
            pass
    for rel, data in want.items():
        path = SHAPE / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if have.get(rel) != data:
            path.write_bytes(data)
    print(f"wrote {len(want) // 2} cases")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
