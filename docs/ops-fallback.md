# `fallback`

Which font of an ordered set draws each part of a text: the text is cut into grapheme clusters, each cluster
gets one font by the rule below, and neighbouring clusters with the same font form a run.

## Request

`text` or `codepoints`: the text. `fonts`: the font set in order of preference, at least one font, each a
corpus path with a face index ([case-format.md](case-format.md)). `args`
is empty. No shaping is asked for: only the choice of font.

## The rule

1. **Clusters.** The text is cut into extended grapheme clusters, UAX #29 section 3 (Unicode 17.0.0, default
   rules), as the `segment` operation's `grapheme` kind answers. A base with its combining marks, a variation
   selector, a ZWJ or ZWNJ that follows a letter, an emoji ZWJ sequence, a flag pair and a Hangul syllable
   are each one cluster, so a cluster never splits across fonts.
2. **A font covers a cluster when it has a glyph for the cluster's first code point**: the font's `cmap`
   maps that code point to a glyph other than glyph 0 (the missing-glyph box). The rest of the cluster is
   not asked: marks, variation selectors and joiners follow the base, whether or not that font has them.
   The cmap lookup is the plain nominal one: no variation selector sequence, no shaping.
3. **The first covering font wins.** The cluster takes the lowest-numbered font of the set that covers it.
4. **Nothing covers it.** The cluster takes font 0, the first font, which then draws its missing-glyph
   box.
5. **Invisible characters** take the font of the cluster before them, whatever the fonts cover. A cluster
   is invisible when its first code point is one of: U+0000 to U+001F, U+007F to U+009F (controls, so
   `CR LF` is one invisible cluster), U+00AD (soft hyphen), U+061C, U+200B to U+200F (zero width space,
   ZWNJ, ZWJ, direction marks), U+2028 to U+202E (separators, embedding and override controls), U+2060 to
   U+2064, U+2066 to U+206F (word joiner, invisible operators, isolates, deprecated format characters) and
   U+FEFF. Most of these are clusters of their own because UAX #29 makes them Control; ZWNJ and ZWJ usually
   sit inside the cluster of the letter before them (rule 1) and the question does not arise. An invisible
   cluster that starts the text has no cluster before it and is treated by rules 2 to 4 like any other.
6. **Runs.** Clusters with the same font that follow one another are one run. The runs are the answer.

A library that shapes through the font set (so that a cluster's glyphs come from its font's own tables) gets
the same runs from its clusters by merging neighbours with the same font. A lone surrogate code point is not
tested: libraries disagree about what it is.

## Answer

```json
{"status": "ok", "runs": [[0, 3, 0], [3, 5, 1], [5, 6, 0]]}
```

`runs` is a list of `[start, end, font]` triples: code point indices (`start` inclusive, `end` exclusive) and
the index of the font in the request's `fonts`. They tile the text from 0 to the text's length in code
points, in order, with no gap and no overlap; each run is non-empty; no two neighbouring runs have the same
font. An empty text has no runs: `[]`.

## Errors and robust mode

A library that cannot read one of the fonts answers `error` with `invalid-font`, and one that refuses a chain
longer than it holds answers `error` with `limit` (the other categories of [ops-shape.md](ops-shape.md#errors) are
possible too). Only a `robust` case may expect that: `"expect": {"robust": true}` passes with an `ok` answer that
tiles the text as described below, or with an `error` in those categories, and fails with a crash or a hang.
`suites/fallback/robust/` has chains whose first or last font is damaged, chains led by a hostile layout font, and
chains of 32 to 1000 copies of one font.

## Comparison

All of it: every triple, in order. The judge rejects an answer that does not tile the text, names a font
that is not in the set, or leaves two neighbouring runs on one font before it compares anything.

## Cases

`suites/fallback/recipe.json` lists chains of fonts (the Noto subsets of `fonts/`, in different orders,
including face 1 and face 0 of a collection) and texts written as lists of grapheme clusters. Mixes of Latin,
Arabic, Hebrew, CJK, Devanagari and Thai; digits and spaces that several fonts have; emoji, a ZWJ family and
flags that no font has; combining marks on bases that one font has and the next lacks; variation selectors;
joiners; invisible characters; a single-font chain; empty text.

`tools/record/fallback.py` turns the recipe into one case directory per case under `suites/fallback/own/`.
For each cluster it asks HarfBuzz for the nominal glyph of the cluster's first code point in each font of the
chain, applies the rule, and writes the runs. The kit never asks a library under test for coverage.

Re-recording needs a Python with `uharfbuzz` (recorded with `uharfbuzz` 0.57.0, HarfBuzz 15.0.0, which every
case's `provenance` names):

```
uv venv --python 3.13 <venv> && uv pip install --python <venv>/bin/python uharfbuzz==0.57.0
<venv>/bin/python tools/record/fallback.py            # write
<venv>/bin/python tools/record/fallback.py --check    # fail on any difference
```

`bin/kit test` runs the check when `KIT_RECORD_PYTHON` names such a Python, and skips it, saying so, when it
is not set. The clusters in the recipe are written by hand from UAX #29 and were checked once against the `grapheme`
boundaries of the library under test, which pass the UAX #29 conformance file.
