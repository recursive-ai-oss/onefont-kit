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


OPEN_END = 2**32 - 1  # HarfBuzz's "to the end of the buffer"


def parse_ranged_feature(spec: str) -> tuple[str, int, int, int]:
    """One feature with an optional range, in hb-shape's syntax with code point indices: `tag`, `+tag`, `-tag`,
    `tag=N`, and after the tag `[a:b]` (indices a up to but not including b), `[a:]`, `[:b]` or `[a]` (one character).
    Returns (tag, value, start, end); without a range the whole text, end OPEN_END."""
    s = spec.strip()
    start, end = 0, OPEN_END
    if "[" in s:
        head, rest = s.split("[", 1)
        if "]" not in rest:
            raise ValueError(f"feature {spec!r}: unclosed range")
        rng, tail = rest.split("]", 1)
        s = head + tail
        if ":" in rng:
            a, b = rng.split(":", 1)
            start = int(a) if a else 0
            end = int(b) if b else OPEN_END
        else:
            start, end = int(rng), int(rng) + 1
    tag, value = parse_feature(s)
    return tag, value, start, end


def hb_features(specs: list) -> dict:
    """The features argument of hb.shape for a list of settings applied in order. A tag with no range keeps one
    value (the last wins); a tag with a range gets the list of (start, end, value) HarfBuzz takes, in order, the
    unranged settings of that tag among them as whole-text entries."""
    parsed = [parse_ranged_feature(f) for f in specs]
    out: dict = {}
    for tag in dict.fromkeys(t for t, *_ in parsed):
        mine = [(a, b, v) for t, v, a, b in parsed if t == tag]
        if all(b == OPEN_END and a == 0 for a, b, _ in mine):
            out[tag] = mine[-1][2]
        else:
            out[tag] = mine
    return out


def has_ranges(specs: list) -> bool:
    return any("[" in f for f in specs)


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


# HarfBuzz names a run with no script of its own (digits, spaces, punctuation) Common, and marks Inherited.
NO_SCRIPT = {"Zyyy", "Zinh", "Zzzz", None, ""}


def infer_script(hb, cps: list) -> str | None:
    """The script HarfBuzz works out from the text alone (`hb_buffer_guess_segment_properties`: the first character
    that has a script of its own). A scratch buffer is used so that the guess cannot set a language from the
    environment on the buffer that is shaped."""
    probe = hb.Buffer()
    probe.add_codepoints(cps)
    probe.direction = "ltr"
    probe.guess_segment_properties()
    return None if probe.script in NO_SCRIPT else probe.script


def _run(hb, font, cps: list, direction: str, script, language, features: dict, level=None):
    buf = hb.Buffer()
    buf.add_codepoints(cps)
    buf.direction = direction
    if script:
        buf.script = script
    if language:
        buf.language = language
    if level is not None:
        buf.cluster_level = level
    hb.shape(font, buf, features)
    return buf


def _glyphs(buf, offset: int = 0) -> list[dict]:
    return [{"gid": i.codepoint, "cluster": i.cluster + offset, "ax": p.x_advance, "ay": p.y_advance,
             "dx": p.x_offset, "dy": p.y_offset} for i, p in zip(buf.glyph_infos or [], buf.glyph_positions or [])]


def shape(hb, text: str, font_ref: dict, args: dict) -> list[dict]:
    font = font_of(hb, font_ref, args.get("variations"))
    cps = [ord(c) for c in text]
    script = args["script"]
    if args.get("script_mode") == "inferred":
        script = infer_script(hb, cps)
    features = hb_features(args.get("features", []))
    buf = _run(hb, font, cps, args["direction"], script, args.get("language"), features)
    glyphs = _glyphs(buf)
    if args.get("cluster_level") == "grapheme":
        # UAX #29 cluster boundaries are given by the case (the HarfBuzz levels know no conjuncts): a glyph's cluster
        # becomes the index of the first character of the grapheme cluster that holds its HarfBuzz cluster.
        starts = args["_graphemes"]
        for g in glyphs:
            g["cluster"] = max(x for x in starts if x <= g["cluster"])
    if args.get("origins"):
        # Origins: the character each glyph came from is its cluster at HarfBuzz's character cluster level (a glyph
        # moved by reordering keeps its own character). `order` is the glyph's place in the shaper's output. The
        # same glyphs come out at both levels; the recorder stops if they did not.
        chars = _run(hb, font, cps, args["direction"], script, args.get("language"), features,
                     hb.BufferClusterLevel.CHARACTERS)
        fine = _glyphs(chars)
        assert [(g["gid"], g["ax"], g["ay"], g["dx"], g["dy"]) for g in glyphs] == \
               [(g["gid"], g["ax"], g["ay"], g["dx"], g["dy"]) for g in fine], "cluster level changed the glyphs"
        for i, (g, f) in enumerate(zip(glyphs, fine)):
            g["codepoint"], g["order"] = cps[f["cluster"]], i
    return glyphs


def shape_runs(hb, text: str, font_ref: dict, args: dict) -> list[dict]:
    """A sequence of runs of one text, each shaped as its own buffer in its own direction. The script of a run is the
    one HarfBuzz works out from the run's own characters; a run of characters with no script of their own (digits,
    spaces) takes the script carried from the run before it, which starts as `args.script`. The result has one
    object per run: the script it was shaped with and its glyphs, with clusters counted in the whole text."""
    font = font_of(hb, font_ref, args.get("variations"))
    cps = [ord(c) for c in text]
    features = hb_features(args.get("features", []))
    carried, out, at = args.get("script"), [], 0
    for r in args["runs"]:
        assert r["start"] == at and r["end"] > r["start"], "runs must tile the text"
        part = cps[r["start"]:r["end"]]
        script = infer_script(hb, part) or carried
        buf = _run(hb, font, part, r["direction"], script, args.get("language"), features)
        out.append({"script": script, "glyphs": _glyphs(buf, r["start"])})
        carried, at = script, r["end"]
    assert at == len(cps), "runs must tile the text"
    return out


_baked: dict = {}


def instancer_witness(hb, font_ref: dict, variations: dict) -> bytes:
    """Pins the instance with fontTools' instancer into a static font, which is the second witness for a
    variable-font case: HarfBuzz shaping that static font with no variations must give the same glyphs."""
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


def check_instancer_witness(hb, label: str, text: str, font_ref: dict, args: dict, glyphs: list[dict]) -> str:
    """Shapes `text` on the instancer's static font and requires the glyphs HarfBuzz gave at the instance."""
    import fontTools

    face = hb.Face(instancer_witness(hb, font_ref, args.get("variations") or {}))
    font = hb.Font(face)
    font.scale = (face.upem, face.upem)
    buf = hb.Buffer()
    buf.add_codepoints([ord(c) for c in text])
    buf.direction, buf.script = args["direction"], args["script"]
    if args.get("language"):
        buf.language = args["language"]
    hb.shape(font, buf, hb_features(args.get("features", [])))
    again = [{"gid": i.codepoint, "cluster": i.cluster, "ax": p.x_advance, "ay": p.y_advance,
              "dx": p.x_offset, "dy": p.y_offset} for i, p in zip(buf.glyph_infos or [], buf.glyph_positions or [])]
    if again != glyphs:
        raise SystemExit(f"{label}: HarfBuzz at the instance and on the instancer's static font differ:\n"
                         f"{glyphs}\n{again}")
    return f"fontTools {fontTools.version} instancer"


def glyph_lines(glyphs: list[dict]) -> str:
    if not glyphs:
        return "[]"
    rows = ",\n".join("   " + json.dumps(g, separators=(", ", ": ")) for g in glyphs)
    return "[\n" + rows + "\n  ]"


def render(hb, group: str, spec: dict, case: dict, versions: dict) -> dict[str, bytes]:
    def get(key, default=None):
        return case.get(key, spec.get(key, default))

    clusters = case.get("clusters")
    if "runs" not in case and clusters is None and ("text" in case) == ("codepoints" in case):
        raise ValueError(f"{group}/{case['name']}: give `text` or `codepoints`")
    text = case["text"] if "text" in case else "".join(map(chr, case.get("codepoints", [])))
    if clusters is not None:
        # The text as the grapheme clusters UAX #29 makes of it, written by hand (the `grapheme_clusters` cases).
        text = "".join(clusters)
    if any("\ud800" <= c <= "\udfff" for c in text):
        raise ValueError(f"{group}/{case['name']}: the reference cannot take a lone surrogate")
    font_ref = {"path": get("font")["path"], "face": get("font").get("face", 0)}
    args = {"direction": get("direction"), "script": get("script"), "language": get("language"),
            "features": get("features", [])}
    if get("variations"):
        args["variations"] = get("variations")
    requires = []
    if case.get("script_mode"):
        args["script_mode"] = case["script_mode"]
        requires.append("shape-" + case["script_mode"] + "-script")
        if case["script_mode"] == "inferred":
            args["script"] = None
    if clusters is not None:
        args["cluster_level"] = "grapheme"
        requires.append("shape-grapheme-clusters")
    if has_ranges(args["features"]):
        requires.append("shape-feature-ranges")
    if case.get("origins"):
        args["origins"] = True
        requires.append("shape-origins")
    if "runs" in case:
        if "text" in case or "codepoints" in case:
            raise ValueError(f"{group}/{case['name']}: a runs case gives each run's text, not a text")
        runs, at = [], 0
        for r in case["runs"]:
            runs.append({"start": at, "end": at + len(r["text"]), "direction": r["direction"]})
            at += len(r["text"])
        text = "".join(r["text"] for r in case["runs"])
        del args["direction"]
        args["runs"] = runs
        requires.append("shape-runs")

    placeholders = {}
    if "runs" in args:
        shaped = shape_runs(hb, text, font_ref, args)
        expect = {"runs": [f"@@RUN{i}@@" for i in range(len(shaped))]}
        placeholders = {f'"@@RUN{i}@@"': '{"script": ' + json.dumps(r["script"]) + ', "glyphs": ' + glyph_lines(r["glyphs"]) + "}"
                        for i, r in enumerate(shaped)}
    else:
        if clusters is not None:
            starts, at = [], 0
            for cl in clusters:
                starts.append(at)
                at += len(cl)
            glyphs = shape(hb, text, font_ref, dict(args, _graphemes=starts))
        else:
            glyphs = shape(hb, text, font_ref, args)
        if get("witness") == "instancer":
            witness = check_instancer_witness(hb, f"{group}/{case['name']}", text, font_ref, args, glyphs)
        expect = {"glyphs": "@@GLYPHS@@"}
        placeholders = {'"@@GLYPHS@@"': glyph_lines(glyphs)}
        if args.get("script_mode") == "inferred":
            case = dict(case, note=(case.get("note", "") + " " if case.get("note") else "") +
                        f"HarfBuzz works the script out as {infer_script(hb, [ord(c) for c in text])}")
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
        "expect": expect,
    }
    if requires:
        meta = {**{k: meta[k] for k in ("id", "suite", "origin", "refs", "tags")}, "requires": requires,
                **{k: meta[k] for k in ("provenance", "operation", "expect")}}
    body = json.dumps(meta, indent=1, ensure_ascii=False)
    for k, v in placeholders.items():
        body = body.replace(k, v)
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
        # Groups without an inputs file (such as `robust`) belong to another recorder.
        if p.is_file() and (SHAPE / p.relative_to(SHAPE).parts[0] / "inputs.json").is_file():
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
