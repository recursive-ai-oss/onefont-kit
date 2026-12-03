#!/usr/bin/env python3
"""Writes (or with --check verifies) the `fallback` cases from suites/fallback/recipe.json.

Needs `uharfbuzz`, so it runs in a virtual environment that has it; the runner never calls it
(docs/recording.md). A recipe case lists a font chain and the text as a list of grapheme clusters
(each one UAX #29 extended grapheme cluster, written by hand from the rules). For every cluster the tool
asks HarfBuzz whether each font has a glyph for the cluster's first character (the nominal glyph the
font's `cmap` gives) and applies the rule of docs/ops-fallback.md. The kit never asks a library under
test for coverage.

    python tools/record/fallback.py            # write suites/fallback/own/<name>/case.json
    python tools/record/fallback.py --check    # fail when a committed file differs, is missing or is extra
"""

import argparse
import json
import sys
from pathlib import Path

import uharfbuzz as hb

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from record import shape as shape_record  # noqa: E402
SUITE = ROOT / "suites" / "fallback"
RECIPE = SUITE / "recipe.json"
OUT = SUITE / "own"


def is_invisible(cp: int) -> bool:
    """Characters that take the font of the cluster before them (docs/ops-fallback.md)."""
    return (cp <= 0x1F or 0x7F <= cp <= 0x9F or cp in (0xAD, 0x61C, 0xFEFF) or 0x200B <= cp <= 0x200F
            or 0x2028 <= cp <= 0x202E or 0x2060 <= cp <= 0x2064 or 0x2066 <= cp <= 0x206F)


def is_emoji_sequence(cps: list) -> bool:
    """A cluster that asks for emoji presentation (docs/ops-fallback.md, Emoji presentation): no U+FE0E, and a
    U+FE0F, a keycap U+20E3, an emoji modifier, a ZWJ after a pictograph, or two regional indicators."""
    if len(cps) < 2 or 0xFE0E in cps:
        return False
    if any(c in (0xFE0F, 0x20E3) or 0x1F3FB <= c <= 0x1F3FF for c in cps):
        return True
    if any(c == 0x200D and i > 0 and is_pictograph(cps[i - 1]) for i, c in enumerate(cps)):
        return True
    return sum(0x1F1E6 <= c <= 0x1F1FF for c in cps) >= 2


def is_pictograph(cp: int) -> bool:
    """Extended_Pictographic for the code points the cases use: the emoji blocks, and the symbols and dingbats that
    have emoji forms (emoji-data.txt, Unicode 17.0.0)."""
    return (0x1F300 <= cp <= 0x1FAFF or cp in (0xA9, 0xAE, 0x203C, 0x2049, 0x2122, 0x2139) or 0x2190 <= cp <= 0x21FF
            or 0x2300 <= cp <= 0x23FF or 0x2600 <= cp <= 0x27BF or 0x2B00 <= cp <= 0x2BFF)


COLOUR_TABLES = ("CBDT", "COLR", "sbix", "SVG ")


class Fonts:
    def __init__(self):
        self.cache = {}

    def has_colour(self, ref: dict) -> bool:
        self.covers(ref, 0x20)
        return any(t in COLOUR_TABLES for t in self.cache[(ref["path"], ref.get("face", 0))].face.table_tags)

    def covers(self, ref: dict, cp: int) -> bool:
        key = (ref["path"], ref.get("face", 0))
        if key not in self.cache:
            face = hb.Face(hb.Blob.from_file_path(str(ROOT / "fonts" / ref["path"])), key[1])
            self.cache[key] = hb.Font(face)
        gid = self.cache[key].get_nominal_glyph(cp)
        return gid is not None and gid != 0


def runs_for(fonts: Fonts, chain: list, clusters: list, emoji: bool = False) -> list:
    """The runs the rule gives: one font per cluster, adjacent clusters of one font merged."""
    runs, pos, prev = [], 0, None
    for text in clusters:
        cps = [ord(c) for c in text]
        if prev is not None and is_invisible(cps[0]):
            font = prev
        else:
            font = next((i for i, f in enumerate(chain) if fonts.covers(f, cps[0])), 0)
            if emoji and is_emoji_sequence(cps):
                font = next((i for i, f in enumerate(chain) if fonts.has_colour(f) and fonts.covers(f, cps[0])), font)
        if runs and runs[-1][2] == font:
            runs[-1][1] = pos + len(cps)
        else:
            runs.append([pos, pos + len(cps), font])
        pos += len(cps)
        prev = font
    return runs


def shaped_runs(chain: list, cps: list, runs: list, shape: dict, name: str) -> list:
    """The glyphs of each run: its text shaped on its own with HarfBuzz, in its font, in the case's direction, with
    the script HarfBuzz works out from the run (docs/ops-fallback.md, Shaped output). Clusters count the whole text.
    A run must not mix scripts, so that the script rule is not what a case tests."""
    out = []
    features = dict(shape_record.parse_feature(f) for f in shape.get("features", []))
    for start, end, font_index in runs:
        part = cps[start:end]
        scripts = {shape_record.infer_script(hb, [c]) for c in part} - {None}
        # a script is a script of its own whatever the character: only distinct real scripts are a problem
        if len(scripts) > 1:
            raise SystemExit(f"{name}: run {start}-{end} mixes scripts {sorted(scripts)}")
        font = shape_record.font_of(hb, chain[font_index])
        buf = shape_record._run(hb, font, part, shape["direction"], shape_record.infer_script(hb, part),
                                shape.get("language"), features)
        out.append(shape_record._glyphs(buf, start))
    return out


def generate() -> dict:
    recipe = json.loads(RECIPE.read_text("utf-8"))
    chains = recipe["chains"]
    fonts = Fonts()
    provenance = {"harfbuzz": hb.version_string(), "uharfbuzz": hb.__version__,
                  "note": "coverage from HarfBuzz nominal glyphs over fonts/, then the rule of docs/ops-fallback.md"}
    files = {}
    for c in recipe["cases"]:
        chain = [{"path": p, "face": face} for p, face in chains[c["chain"]]]
        cps = [ord(ch) for cl in c["clusters"] for ch in cl]
        if any(0xD800 <= x <= 0xDFFF for x in cps) or any(not cl for cl in c["clusters"]):
            raise SystemExit(f"{c['name']}: a cluster is empty or holds a surrogate code point")
        case = {
            "id": f"own:fallback/{c['name']}", "suite": "fallback", "origin": "harfbuzz",
            "refs": ["https://www.unicode.org/reports/tr29/#Grapheme_Cluster_Boundaries", "docs/ops-fallback.md"],
            "tags": c.get("tags", []), "requires": [],
            "provenance": dict(provenance, why=c["why"]),
            "operation": {"type": "fallback", "codepoints": cps, "fonts": chain, "args": {}},
            "expect": {"runs": runs_for(fonts, chain, c["clusters"], bool(c.get("emoji_presentation")))},
        }
        body = None
        if c.get("emoji_presentation"):
            case["requires"] = ["fallback-emoji-presentation"]
            case["operation"]["args"] = {"emoji_presentation": True}
            case["provenance"]["note"] += "; emoji sequences take the first colour font that covers them"
        if c.get("shape"):
            case["requires"] += ["fallback-shape"]
            case["operation"]["args"] = dict(case["operation"]["args"], shape=c["shape"])
            case["provenance"]["note"] += "; then each run shaped alone by HarfBuzz in its font"
            glyphs = shaped_runs(chain, cps, case["expect"]["runs"], c["shape"], c["name"])
            case["expect"]["run_glyphs"] = [f"@@RUN{i}@@" for i in range(len(glyphs))]
            body = json.dumps(case, indent=1, ensure_ascii=False)
            for i, g in enumerate(glyphs):
                body = body.replace(f'"@@RUN{i}@@"', shape_record.glyph_lines(g))
            body += "\n"
        if body is None:
            body = json.dumps(case, indent=1, ensure_ascii=False) + "\n"
        files[f"{c['name']}/case.json"] = body.encode("utf-8")
    return files


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    files = generate()
    have = {p.relative_to(OUT).as_posix() for p in OUT.rglob("case.json")} if OUT.is_dir() else set()
    if args.check:
        bad = [n for n in sorted(files) if not (OUT / n).is_file() or (OUT / n).read_bytes() != files[n]]
        bad += [f"{n} (extra)" for n in sorted(have - set(files))]
        for n in bad:
            print(f"differs: {n}")
        print(f"{len(files)} cases checked, {len(bad)} differ")
        return 1 if bad else 0
    for n in have - set(files):
        (OUT / n).unlink()
    for n, data in files.items():
        (OUT / n).parent.mkdir(parents=True, exist_ok=True)
        (OUT / n).write_bytes(data)
    print(f"wrote {len(files)} cases")
    return 0


if __name__ == "__main__":
    sys.exit(main())
