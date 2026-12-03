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
| `features` | A list of feature settings, applied in order after the script's defaults, later ones replacing earlier ones. One setting is `tag` or `+tag` (value 1), `-tag` (value 0) or `tag=N` (value N, for example `salt=2`, `kern=0`), with a four-letter OpenType feature tag. A range after the tag, `tag[3:5]`, limits a setting to the characters from index 3 up to but not including 5 (capability `shape-feature-ranges`; see Feature ranges below). |

Vertical text is not part of the operation.

Four further arguments are optional. A case that uses one names the capability in its `requires`, so a library
that does not offer it declines those cases (`unsupported`) and is still judged on all the others.

| Field | Capability | Values |
|---|---|---|
| `script_mode` | `shape-forced-script`, `shape-inferred-script` | `forced`: the run is shaped as `script`, a code the text need not agree with (Arabic letters as `Latn`, digits as `Arab`, a Devanagari consonant and vowel sign as `Latn`). A library that picks the script from the characters cannot offer it. `inferred`: `script` is `null`, and the library works the script out from the text; the run is shaped with the script of its first character that has a script of its own (digits, spaces and punctuation have none), and with no script when none does (a library may instead shape a run made only of Common characters that one script uses, such as U+0640 tatweel or U+060C Arabic comma, with that script, from Script_Extensions; the reference does not, so the kit has no such case). A case's `provenance.note` names the script HarfBuzz worked out. Absent: as before, `script` is what the reference shapes with and a library may work it out itself. |
| `origins` | `shape-origins` | `true`: every glyph of the answer also has `codepoint` and `order` (see Origins below). |
| `runs` | `shape-runs` | A list of `{"start", "end", "direction"}` that tile the case text (code point indices, `end` exclusive), replacing the top-level `direction`. The text is shaped as these runs in order, each on its own as in the sequence of calls a paragraph layout makes; see Runs below. `script` then is the script carried in before the first run, or `null`. |
| `cluster_level` | `shape-grapheme-clusters` | `"grapheme"`: clusters are extended grapheme clusters instead of the reference's default level; see Grapheme clusters below. Absent: the default level. |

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
- A zero width joiner (U+200D) or non-joiner (U+200C) that survives as a glyph takes the cluster of the
  character before it, like a combining mark; at the start of the text it has its own index. Any other
  character kept as a glyph of its own has its own index.

A UTF-16 library maps a UTF-16 cluster start to the index of the code point it begins; a UTF-8 library maps
a byte offset. A surrogate pair counts once.

### Grapheme clusters

With `cluster_level` `"grapheme"` every glyph's `cluster` is the code point index of the first character of the UAX #29 extended
grapheme cluster (Unicode 17.0.0, with the conjunct rule GB9c) that holds the character the default level gives it. Glyphs, advances and
offsets are those of the default level; only the cluster values merge. The two levels differ where a script
stacks consonants with a virama: HarfBuzz starts a new cluster at the consonant after a half form, so Devanagari
`स्ते` (four code points) is two clusters at the default level, and one grapheme cluster under GB9c. The case lists its grapheme
clusters (`clusters` in the group's `inputs.json`) and the recorder shapes the joined text with HarfBuzz and
replaces each cluster by the start of its grapheme cluster. Expectations are therefore HarfBuzz's glyphs with
UAX #29's boundaries, not HarfBuzz's cluster values.

### Feature ranges

A setting `tag[a:b]` (also `+tag[a:b]`, `-tag[a:b]` and `tag[a:b]=N`) applies only to the characters at code point
indices a up to but not including b of the case text: `[a:]` runs to the end, `[:b]` starts at 0 and `[a]` is the one
character a. Indices are logical (text) positions, whatever the direction. A glyph is inside a range when its cluster at the reference's default level is. A ligature forms only when every
character it would join has the feature on, so a range that turns the feature off and holds any one of them (even the
second letter alone) stops it, as in `hb-shape`. Settings of one tag
apply in the order given, later ones over earlier ones where they overlap; a setting without a range
covers the whole text. An empty or reversed range, or one past the end, changes nothing.

### Origins

With `origins` each glyph object has two more integer fields, `codepoint` and `order`:

- `codepoint`: the code point the glyph was made from. For a glyph that stands for one character it is that
  character; for a ligature, the first character it stands for; for each glyph a character is split into (a
  Bengali vowel sign drawn on both sides of its consonant, Thai sara am), that character; for a glyph the shaper
  moved (a Devanagari vowel sign drawn before its consonant, a reph drawn after its base), the character it came
  from, not the one whose cluster it joined. It is the character at the glyph's cluster at HarfBuzz's character
  cluster level, where `cluster` is the monotone grapheme level the rest of this page describes. A glyph for a
  missing character has the missing character's code point.
- `order`: the glyph's position in the order the shaper produced the glyphs, counted from 0 in the order of the
  `glyphs` array of the reference: for a `rtl` run the shaper's order is the visual order `hb-shape` prints. A
  library that holds the glyphs in another order internally (for example sorted by cluster) says where each came
  from here; a library that has no such order answers the glyph's index in its array.

The glyphs, clusters, advances and offsets are the same as without `origins`.

### Runs

A paragraph layout shapes a paragraph in runs of one direction (and one face, which is outside this operation),
and keeps the script from one run to the next, so that digits, spaces and punctuation after Arabic text are
shaped as Arabic. With `runs`:

- Each run is shaped alone: its characters only, in its own direction, with the same `language`, `features` and
  `variations`.
- The script of a run is the script of its first character that has a script of its own. A run without such a
  character takes the script carried from the run before it, which for the first run is `script`. The script that
  shaped a run is carried to the next one.
- The answer has `runs`, one object per run, in order:

```json
{"status": "ok", "runs": [
  {"script": "Arab", "glyphs": [{"gid": 32, "cluster": 4, "ax": 291, "ay": 0, "dx": 0, "dy": 0}]},
  {"script": "Arab", "glyphs": []}]}
```

  `script` is the ISO 15924 code the run was shaped with and carries out (`null` when there was none) and
  `glyphs` are the run's glyphs in the form above, in the run's own reading order (display order for `rtl`), with
  clusters counted in the whole case text, not in the run. There is no top-level `glyphs`.

Cases that use `runs` keep each run to one script (plus characters without one), so that the script rule is the
only rule they test.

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

Every glyph of the answer is compared with the expectation: the count, and for each glyph all six fields (eight
with `origins`),
exactly. A failure reports the first differing glyph and prints both runs in `hb-shape`'s glyph-string form
(`[gid=cluster@dx,dy+ax|...]`, offsets only when not both zero, a y advance only when not zero). With `runs`
the number of runs, each run's `script` and each run's glyphs are compared.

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
| `control` | `NotoSansArabic-Subset-Regular.ttf`, `NotoSans-Bidi-Subset.ttf`, the Devanagari, Thai, Bengali, Hebrew, Latin and CJK subsets | `script_mode` forced and inferred, `runs` with a carried script, and `origins` (ligatures, reordered and split vowel signs, reph, marks, missing glyphs) |
| `lookups` | `lookups/*.ttf`, eight synthetic fonts ([recording.md](recording.md#the-lookup-fonts)) | one case per lookup type, subtable format and lookup flag, with the texts that exercise them (extension and nested lookups, reverse chaining, ligature components with marks, cursive chains, GDEF edge cases); right-to-left runs are written in Hebrew letters the fonts map to the same glyphs |
| `mixed` | `NotoSans-Bidi-Subset.ttf` | texts of several scripts shaped as one run of one direction, with the script the case names |
| `devanagari`, `bengali`, `gurmukhi`, `gujarati`, `oriya`, `tamil`, `telugu`, `kannada`, `malayalam`, `sinhala` | the script's `NotoSans<Script>-Subset-Regular.ttf` | words and sequences from a library's test texts, plus sequences the Microsoft script documents call out: reph, pre-base and split vowel signs, half forms, below- and post-base forms, nukta, ZWJ and ZWNJ, broken clusters with a dotted circle, switching features off |
| `balinese`, `javanese` | `NotoSansBalinese-Subset-Regular.ttf`, `NotoSansJavanese-Subset-Regular.ttf` | Universal Shaping Engine scripts: stacks and virama, ZWJ and ZWNJ, vowel signs, final signs, medials, broken clusters (a dotted circle) |
| `khmer` | `NotoSansKhmer-Subset-Regular.ttf` | coeng and subscripts, subscript ro before the base, pre-base and split vowels, register shifters, joiners, broken clusters |
| `myanmar` | `NotoSansMyanmar-Subset-Regular.ttf` | medials, pre-base vowel e, kinzi after the base, stacked consonants, joiners, broken clusters |
| `thai`, `lao` | `NotoSansThai-Subset-Regular.ttf`, `NotoSansLao-Subset-Regular.ttf` | sara am, tone mark and vowel stacking, pre-base vowels, descender forms, broken clusters |
| `tibetan` | `NotoSerifTibetan-Subset-Regular.ttf` | subjoined letters and stacks, vowel signs and their order, precomposed vowels, tsheg |
| `syriac`, `nko` | `NotoSansSyriac-Subset-Regular.ttf`, `NotoSansNKo-Subset-Regular.ttf` | right-to-left joining scripts: isolated, initial, medial and final forms, the Alaph forms (`fin2`, `fin3`, `med2`) by preceding letter, vowel and diacritic marks, ZWJ and ZWNJ, tatweel, the abbreviation mark and its `stch` stretch, digits, punctuation, switching features off |
| `taitham`, `batak`, `cham`, `kharoshthi`, `sundanese`, `chakma`, `tirhuta`, `grantha` | the script's `NotoSans<Script>-Subset-Regular.ttf` | further Universal Shaping Engine scripts (Kharoshthi runs right to left): consonants, vowel signs, medials, final consonants, virama conjuncts and stacks, ZWJ and ZWNJ, reph, signs, broken clusters (a dotted circle), digits, switching features off |
| `hangul` | `NotoSansCJKkr-Subset-Hangul.otf` (CFF) | precomposed syllables; conjoining jamo that compose to a syllable (`ljmo`, `vjmo`, `tjmo` and the composition step), jamo that do not compose, fillers, archaic and extended jamo, compatibility jamo, joiners; the full hiragana and katakana rows, voiced marks, width and locale features |

Neither variable font carries a `FeatureVariations` table, so no case covers the lookups it selects; the contract ([variations.md](variations.md)) names it for fonts that do.
