# `shape`

Shaping one text in one font: the glyphs, with their clusters, advances and offsets, as the reference
shaper (HarfBuzz, `hb-shape`) prints them. Expectations are recorded from a pinned HarfBuzz version
([recording.md](recording.md)); nothing is shaped by the kit at run time.

## Request

`text` or `codepoints`: the run, shaped as one piece. `fonts`: exactly one font (corpus path, face index and
bytes, see [case-format.md](case-format.md)). `input` is empty.

`args`:

| Field | Values |
|---|---|
| `direction` | `ltr` or `rtl`: the direction of the whole run. |
| `script` | An ISO 15924 code in title case (`Latn`, `Arab`, `Hebr`, `Hani`, `Hira`, `Grek`, `Cyrl`). The script the reference shapes the run with. A library that works the script out from the text may ignore it; a case is never written so that the script cannot be told from its text, except where its note says so. |
| `language` | A BCP 47 tag (`tr`, `zh-Hans`, `ur`) or `null` for none. |
| `variations` | Optional. An object from axis tag to user-space value selecting an instance of a variable font (`{"wght": 700}`); see [variations.md](variations.md). The glyphs' advances, the positioning lookups' adjustments and the lookups `FeatureVariations` selects are those of the instance. Absent: the default instance. A library that does not read variations answers `error` with category `unsupported-variations` for a font with an `fvar` table. |
| `features` | A list of feature settings, applied in order after the script's defaults, later ones replacing earlier ones. One setting is `tag` or `+tag` (value 1), `-tag` (value 0) or `tag=N` (value N, for example `salt=2`, `kern=0`), with a four-letter OpenType feature tag. Ranges (`tag[3:5]`) are not used. |

Vertical text is not part of the operation.

## Answer

```json
{"status": "ok", "glyphs": [
  {"gid": 766, "cluster": 0, "ax": 602, "ay": 0, "dx": 0, "dy": 0}
]}
```

`glyphs` has one object per glyph, with exactly these integer fields:

- `gid`: the glyph id in the font. A character the font does not map has glyph 0, `.notdef`.
- `cluster`: a code point index into the case text (see below).
- `ax`, `ay`: the x and y advance. `ay` is 0 for horizontal text.
- `dx`, `dy`: the glyph's x and y offset from its pen position, y up.

All distances are in font units at the font's units per em, as `hb-shape` prints them when the font's scale
is its units per em: no scaling, no rounding to pixels.

### Order

The glyphs are in the order `hb-shape` prints them: for a `ltr` run, logical order; for a `rtl` run, visual
order from left to right, which is the reverse of the logical order, with clusters decreasing. A library
that gives clusters in logical order reverses a right-to-left run. Offsets are for the glyph in its place in
that order and are not changed by the reversal.

### Clusters

Clusters are the reference's default cluster level (level 0, monotone graphemes), counted in code points:

- A glyph's cluster is the code point index of the first character it stands for in its cluster.
- Glyphs made from one character share its cluster; the several glyphs a character splits into all carry it.
- A ligature has the cluster of its first component; the characters it replaces appear in no glyph's cluster.
- A combining mark has the cluster of the base it follows, and so does a mark that follows a ligature.
- A character kept as a glyph of its own (for example a joiner the reference keeps as a zero-width glyph)
  has its own index.

A UTF-16 library maps a UTF-16 cluster start to the index of the code point it begins; a UTF-8 library maps
a byte offset. A surrogate pair counts once.

### Empty text

An empty text gives an empty `glyphs` array.

### Errors

`error` with a category is an answer only when a case expects it, and only `robust` cases (below) do. The
categories:

| Category | Meaning |
|---|---|
| `invalid-font` | the bytes are not a font the specification allows, or a table the shaper needs cannot be read |
| `limit` | the run or the work it asks for is over a limit of the library (a run longer than its maximum length, a budget spent) |
| `unsupported-format` | a valid font in a form the library does not read |
| `unsupported-variations` | the request has `variations`, the font has an `fvar` table, and the library does not read variations ([variations.md](variations.md#unsupported)) |

A library that does not read variations answers `unsupported-variations`; a case that expects glyphs then fails,
and the library's deviations record it. A library that cannot read a font a case expects glyphs from answers
`error`, which fails the case.

## Comparison

Every glyph of the answer is compared with the expectation: the count, and for each glyph all six fields,
exactly. A failure reports the first differing glyph and prints both runs in `hb-shape`'s glyph-string form
(`[gid=cluster@dx,dy+ax|...]`, offsets only when not both zero, a y advance only when not zero).

### Robust mode

A case with `"expect": {"robust": true}` carries no glyphs. The font or the run is hostile or beyond any sensible
size: a lookup that applies itself, lookups that multiply the glyph count, a chain of extension subtables a
thousand deep, a coverage table of tens of thousands of glyphs, marks attached in a cycle, a table cut short or
damaged byte by byte, a variable font whose `fvar`, `avar`, `gvar`, `HVAR` or `MVAR` lies about its counts, a run
of 100,000 characters. An answer passes when it is `ok` (with well-formed glyphs, whatever they are) or an `error`
in the categories above. A `crash`, an `unsupported`, an error of another category, an answer that is not
well-formed, or no answer within the adapter's time limit fails. This is a named, narrower comparison: it checks
that a library survives, not what it answers, and it does not judge where a library draws its limits. The time limit
is the judge of hangs, so a case is built to finish at once in a library that bounds its work.

The robust cases are `suites/shape/robust/`, ids `own:shape/robust/<name>`; the same fonts and the damaged variable
fonts also feed `parse` and `fallback` robust cases ([ops-parse.md](ops-parse.md), [ops-fallback.md](ops-fallback.md)).

## Cases

`suites/shape/<group>/<name>/` holds `case.json` and `text.txt` (the text, UTF-8, kept byte for byte). They
are generated from `suites/shape/<group>/inputs.json` by `tools/record/shape.py` ([recording.md](recording.md)):
the inputs file is the source, the expectation is HarfBuzz's output. Ids are
`harfbuzz:shape/<group>/<name>`; `origin` is `harfbuzz`; `provenance` names the HarfBuzz and uharfbuzz
versions, and for an input taken from a library's own tests the revision it came from. The groups so far:

| Group | Font | Covers |
|---|---|---|
| `latin` | `NotoSans-Shaping-Subset.ttf`, the regular and bold subsets, the collection's faces | ligatures, GPOS and legacy `kern` kerning, combining marks, Greek and Cyrillic, language-specific forms, optional features and their order |
| `cjk` | `NotoSansCJK-Subset.otf` (CFF) | ideographs, kana, per-language forms, width and positioning features, missing glyphs |
| `arabic` | `NotoSansArabic-Subset-Regular.ttf` | joining forms, lam-alef, marks, tatweel, joiners, digits, features |
| `hebrew` | `NotoSansHebrew-Subset-Regular.ttf` | final forms, points, cantillation, presentation forms, joiners |
| `variable` | `NotoSans-Variable-Subset.ttf` | the TrueType variable font at the default instance and at `variations` (axis ends, a named instance, an `avar`-moved value, two axes, a clamped value, an axis the font lacks), with kerning, ligatures and composites at an instance |
| `variable-cff2` | `NotoSansCJK-Variable-Subset.otf` | the `CFF2` variable font at the default instance and at `wght` values (CJK advances from `HVAR`, `palt` at an instance) |
| `mixed` | `NotoSans-Bidi-Subset.ttf` | texts of several scripts shaped as one run of one direction, with the script the case names |
| `devanagari`, `bengali`, `gurmukhi`, `gujarati`, `oriya`, `tamil`, `telugu`, `kannada`, `malayalam`, `sinhala` | the script's `NotoSans<Script>-Subset-Regular.ttf` | words and sequences from a library's test texts, plus sequences the Microsoft script documents call out: reph, pre-base and split vowel signs, half forms, below- and post-base forms, nukta, ZWJ and ZWNJ, broken clusters with a dotted circle, switching features off |
| `balinese`, `javanese` | `NotoSansBalinese-Subset-Regular.ttf`, `NotoSansJavanese-Subset-Regular.ttf` | Universal Shaping Engine scripts: stacks and virama, ZWJ and ZWNJ, vowel signs, final signs, medials, broken clusters (a dotted circle) |
| `khmer` | `NotoSansKhmer-Subset-Regular.ttf` | coeng and subscripts, subscript ro before the base, pre-base and split vowels, register shifters, joiners, broken clusters |
| `myanmar` | `NotoSansMyanmar-Subset-Regular.ttf` | medials, pre-base vowel e, kinzi after the base, stacked consonants, joiners, broken clusters |
| `thai`, `lao` | `NotoSansThai-Subset-Regular.ttf`, `NotoSansLao-Subset-Regular.ttf` | sara am, tone mark and vowel stacking, pre-base vowels, descender forms, broken clusters |
| `tibetan` | `NotoSerifTibetan-Subset-Regular.ttf` | subjoined letters and stacks, vowel signs and their order, precomposed vowels, tsheg |

Neither variable font carries a `FeatureVariations` table, so no case covers the lookups it selects; the contract ([variations.md](variations.md)) names it for fonts that do.
