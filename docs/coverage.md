# Coverage: library features and the kit

The kit's aim is that every public feature of a OneFont library has cases, so that libraries in different
languages can be held to the same behaviour. This page maps the features of the reference library
(RecursiveAI.OneFont 1.5.0 for .NET, the first library of the family) to the kit's operations, says what
covers each today, and lists what is missing as work packages. Library members are named only to say which
feature a row is; the contract is the operation pages ([ops.md](ops.md)), not any library's API.

**Sources of the inventory.** The public types, members, enums and option properties of the published 1.5.0
package (listed from its assembly metadata, no method bodies read), its README, `docs/shaping.md` and change
log, and its tests and test data for what a feature means. Nothing of its implementation.

**Status.**

- **covered**: a kit operation carries the feature and cases judge it fully.
- **partial**: cases exist but leave part of the feature unjudged; the row says which part.
- **unmapped**: no operation can carry the feature yet, or no case exercises it. The row names the contract
  change it needs.
- **API shape only**: not behaviour of its own. It is a second spelling, an overload or buffer form, a
  convenience constructor, an argument check or an implementation limit, and the row names the feature it is
  a form of. A library in another language needs no case for it; it needs the feature it is a form of.

Case counts are those at the time of writing: `parse` 494, `property` 4,837, `shape` 1,772, `segment` 25,039, `fallback` 23,
`bidi` 582,553.

## Summary


| Area | Rows | Covered | Partial | Unmapped | API shape only |
|---|---:|---:|---:|---:|---:|
| Reading a font (`parse`) | 20 | 16 | 0 | 0 | 4 |
| Outlines (`outlines`) | 7 | 7 | 0 | 0 | 0 |
| Variable fonts (`variations`) | 20 | 19 | 0 | 0 | 1 |
| Shaping (`shape`) | 24 | 21 | 0 | 0 | 3 |
| Bidirectional text (`bidi`) | 6 | 5 | 0 | 0 | 1 |
| Segmentation (`segment`) | 10 | 8 | 0 | 0 | 2 |
| Unicode properties (`properties`) | 2 | 2 | 0 | 0 | 0 |
| Font fallback (`fallback`) | 5 | 5 | 0 | 0 | 0 |
| **All** | **94** | **83** | **0** | **0** | **11** |
| **All** | **94** | **72** | **7** | **2** | **13** |

## Reading a font

| Row | Library API | What it does | Kit operation and args | Covered today by | Status |
|---|---|---|---|---|---|
| P1 | `FontFace.Load(bytes, faceIndex)`, `FontFormatException` | Load one face of a TrueType, OpenType-CFF, CFF2 or collection file; refuse a damaged font with a font error | `parse` `load`, any query; `error` answers | every font in `fonts/` (both faces of the collection); `own:parse/hostile/*` (57 damaged-font cases in `error` and `robust` modes) | covered |
| P2 | `FontFace.Load`, face index | A face index outside the file is an error, not a clamp | `parse`, `error: face-index-out-of-range` | `own:parse/hostile/face-*` | covered |
| P3 | `FontFace.GetFaceCount(bytes)` | How many faces a file holds: 1 for a plain font, the collection's count (at most 256) for a collection | `parse` `faces` | `own:parse/<font>/faces` for every face (the collection gives 2, a WOFF2 file 1) | covered |
| P4 | `FamilyName`, `SubfamilyName`, `FullName`, `PostScriptName` | Name strings by role (typographic family preferred, else legacy); `null`/placeholder when the font has none | `parse` `names` | `own:parse/<font>/names`; `own:parse/derived-names-*` (no name table, IDs 1 and 2 against 16 and 17, 16 without 17, Macintosh only, Windows over Macintosh, Macintosh filling gaps) | covered |
| P5 | `UnitsPerEm`, `GlyphCount`, `Metrics.UnitsPerEm`, `Metrics.GlyphCount`, `IsCff` | `head.unitsPerEm`, `maxp.numGlyphs`, outline format (`glyf`, `CFF `, `CFF2`) | `parse` `metrics` `units_per_em`, `glyph_count`, `outline_format` | `own:parse/<font>/metrics-core` | covered |
| P6 | `Metrics.Ascender`, `Descender`, `LineGap` | `hhea` line metrics | `parse` `metrics` | `own:parse/<font>/metrics-line` | covered |
| P7 | `Metrics.UnderlinePosition`, `UnderlineThickness`, `StrikeoutPosition`, `StrikeoutSize`, `XHeight`, `CapHeight`, `SuperscriptYOffset`, `SubscriptYOffset` | `post` and `OS/2` metrics (x height and cap height 0 below `OS/2` version 2) | `parse` `metrics` | `own:parse/<font>/metrics-os2-post` | covered |
| P8 | `Weight` | `OS/2.usWeightClass` (400 or 700 default without `OS/2`) | `parse` `metrics` `weight` | `own:parse/<font>/metrics-os2-post`; `own:parse/derived-style-*/weight`; `own:parse/*-variable-subset/instance-*` (the field at every instance, the decision below) | covered (weight is the `usWeightClass` field at every instance; the font without `OS/2` is not asked) |
| P9 | `IsBold`, `IsItalic` | Bold/italic flags from `OS/2.fsSelection`, `head.macStyle` and the weight class | `parse` `style` (`is_bold`, `is_italic`) | `own:parse/<font>/style` for every face; `own:parse/derived-style-*/style` (bold by `fsSelection`, by `macStyle`, by weight 600, weight 599, italic by bit 0, bit 9 and `macStyle`, bold italic, no `OS/2`) | covered |
| P10 | `Metrics.LineHeight` | ascender minus descender plus line gap | a sum of `metrics` already asked | - | API shape only (arithmetic over P6) |
| P11 | `GetGlyphIndex(codePoint)` | Unicode `cmap` lookup, 0 when unmapped (formats 4, 12 and the others the fonts use) | `parse` `cmap` | `own:parse/<font>/cmap` for every font, mapped and unmapped code points | covered |
| P12 | `HasGlyph(codePoint)` | glyph id is not 0 | derived from P11 | - | API shape only |
| P13 | `GetAdvance(glyphId)`, `GetLeftSideBearing(glyphId)` | `hmtx` advance and side bearing, including glyphs past `numberOfHMetrics` | `parse` `glyphs`, `advances` | `own:parse/<font>/glyphs` | covered |
| P14 | `GetAdvance`, `GetOutline` with a glyph id outside the font | The last glyph's advance (advance) and an empty outline (outline) instead of an error | none: the contract asks only valid ids | - | API shape only (outside the font format; a library choice, not family behaviour) |
| P15 | `GetKerning(left, right)` | Pair adjustment two glyphs get (GPOS pair positioning for Latin, else the legacy `kern` table) | `parse` `kerning` (capability `parse-kerning`) | `own:parse/<font>/kerning*` (five Latin fonts, the variable font at three instances) | covered |
| P16 | `HasTable(tag)` | Whether the table directory lists a tag (an empty table is still listed) | `parse` `tables` | `own:parse/<font>/tables` (present and absent tags) | covered |
| P17 | `GetTable(tag)` | The raw bytes of a table as stored, empty when absent | `parse` `table_digests` | `own:parse/<font>/table-digests` for every face and `own:parse/derived-*/table-digests` (every table, an absent tag, a listed empty table) | covered |
| P18 | `GetTable`, `HasTable` with a malformed tag | Tags shorter than four are padded with spaces; longer or non-Latin-1 tags are an argument error | none | - | API shape only (argument validation of the C# call) |
| P19 | WOFF and WOFF2 input | Refused with a font error (not supported) | `parse`, `robust`; WOFF2 as a font the family reads | `own:parse/hostile/woff-container` (WOFF 1.0, `robust`); `own:parse/woff2-notosans-subset-regular/*` (the decoded font answers as its source: the family reads WOFF2, a library that does not deviates) | covered |
| P20 | damaged fonts, every read | Every read is bounds-checked; damage gives a font error or is ignored (layout tables), never a crash | `parse` `error` / `robust` | 57 hostile cases: truncations, byte flips, table offsets, `unitsPerEm`, collection header, loops in composites | covered |

## Outlines

| Row | Library API | What it does | Kit operation and args | Covered today by | Status |
|---|---|---|---|---|---|
| O1 | `FontFace.GetOutline(glyphId)`, `GlyphOutline.Write(sink)`, `IOutlineSink` | Unhinted outline in font units, y up, as move, line, quadratic, cubic and close | `parse` `outlines` (canonical form) | `own:parse/<font>/outlines` (about 18 glyphs each, 28 font faces) | covered |
| O2 | `GetOutline`, composite glyphs | Components resolved with offsets and transforms | `parse` `outlines` | composite glyphs are included in every `glyf` font's sample | covered |
| O3 | `GetOutline`, CFF and CFF2 | Cubic outlines from charstrings, CFF2 `blend` | `parse` `outlines` | `NotoSansCJK-Subset.otf`, `NotoSansCJK-Variable-Subset.otf` | covered |
| O4 | `GlyphOutline.IsEmpty` | A space or an undrawn glyph has no segments | `parse` `outlines` (`[]`) | empty glyphs are in the samples | covered |
| O5 | `GlyphOutline.Write(sink, Matrix3x2)` | Replays the outline with every point mapped through an affine transform (row-vector convention) | `parse` `outlines` with `args.transform` (`parse-transform`) | `own:parse/notosans-subset-regular/transform-*`, `own:parse/notosanscjk-subset/transform-*` | covered |
| O6 | `GlyphOutline.TightBox()`, `ControlBox()` | Exact extents of the curves, and of all points including control points; zeros when empty | `parse` `bounds` (`parse-bounds`) | `own:parse/<font>/bounds` for every face | covered |
| O7 | `GetOutline` on malformed glyph data or past the outline caps | A font error, never a crash or unbounded growth | `parse` `robust` | `own:parse/robust/outline-*`: 60,000 points, 32,767 contours, composites 200 deep, doubling over 40 levels, 20,000 components, 300,000 segments; CFF subroutines doubling, recursive, 1000 deep, 270,000 segments, bad indexes, stack overflow, truncation | covered |

## Variable fonts

| Row | Library API | What it does | Kit operation and args | Covered today by | Status |
|---|---|---|---|---|---|
| V1 | `WithVariations(ReadOnlySpan<FontVariation>)`, `WithVariations(IEnumerable<KeyValuePair<string,float>>)` | An instance of a variable font at user-space axis values | `parse` and `shape` `variations` | `own:parse/notosans-variable-subset/*`, `own:parse/notosanscjk-variable-subset/*`, `harfbuzz:shape/variable*/*` | covered |
| V2 | values clamped to the axis range; unknown tags ignored; default instance returns the same face | Steps 1 of `docs/variations.md` | `parse`/`shape` `variations` | `wght-1500-clamped`, `wght-50-clamped`, `wdth-30-clamped`, `wght-700-opsz-14`, `default-explicit` | covered |
| V3 | `FontVariation.Weight`, `Width`, `Italic`, `Slant`, `OpticalSize` | Constructors for the CSS-mapped registered axes (`wght`, `wdth`, `ital`, `slnt`, `opsz`) | the case sends the axis tag | - | API shape only (expands to a tag and a value; the kit's contract is the tag) |
| V4 | `WithNamedInstance(int)`, `WithNamedInstance(string)` | The `fvar` instance's coordinates; names match ignoring case, first match wins | `variations` as coordinates, or `parse` `args.instance` (name, ignoring case) | `own:parse/*-variable-subset/instance-name-*` (`BOLD`, `extralight`, `demilight`) and the coordinate cases | covered (first match wins is documented; no font has two instances of one name) |
| V5 | `IsVariable` | The font has a usable `fvar` | `parse` `axes` (empty for a static font) | `own:parse/*-variable-subset/axes`; `own:parse/<font>/axes` for every static font | covered |
| V6 | `Axes` (`FontAxis.Tag`, `Name`, `Minimum`, `Default`, `Maximum`, `IsHidden`) | `fvar` axes with their names and hidden flag | `parse` `axes` | both variable fonts | covered |
| V7 | `NamedInstances` (`Name`, `Coordinates`) | `fvar` named instances | `parse` `axes` | both variable fonts | covered |
| V8 | `FontNamedInstance.PostScriptName` | The instance's PostScript name (`postscriptNameID`), null when absent | `parse` `instance_names` | `own:parse/*-variable-subset/instance-names`; static fonts answer `[]` | covered |
| V9 | `Variations` | The coordinates the face was made with, after clamping | `parse` `variations` | `own:parse/*-variable-subset/instance-*` (every axis, clamped, defaults for the unnamed) | covered |
| V10 | `GetNormalizedCoordinates()` | The instance's normalised coordinates after `avar` (2.14 grid; empty at the default) | `parse` `normalized` (2.14 integers, `[]` at the default, tolerance 1) | `own:parse/*-variable-subset/instance-*` and `instance-name-*` | covered |
| V11 | `avar` version 1 maps | Piecewise-linear remapping of normalised values | `variations` | `wght-500`, `wght-650`, `wght-250`, `wdth` cases (both fonts have `avar`) | covered |
| V12 | `gvar` | Shared and private points, intermediate regions, IUP, composite offsets, phantom points | `parse` `outlines`, `advances` | the TrueType font (153 of its 863 tuples omit points; 61 composites vary); `own:parse/onefontkit-glyf*/*` (12 instances each: shared and private point sets, a tuple omitting points that IUP infers, the intermediate region (0, 0.5, 1) at 525, 650 and 775, a composite, phantom points), second witness the instancer | covered |
| V13 | CFF2 `blend`, `vsindex` | Outlines at an instance from the item variation store | `parse` `outlines` | `own:parse/onefontkit-cff2/*` and `harfbuzz:shape/synthetic-cff2/*`: `vsindex` 0, 1 and 2 in charstrings, a private dict default `vsindex`, a local subroutine under a blend, two font dicts; `onefontkit-cff2-fdselect4` is the same with FDSelect format 4 | covered |
| V14 | `HVAR` advances and left side bearings; phantom points without `HVAR` | Advances and bearings at an instance | `parse` `advances`; `shape` | advances with `HVAR` (`onefontkit-glyf`, `onefontkit-cff2`) and without it, from `gvar`'s phantom points (`onefontkit-glyf-nohvar`, `harfbuzz:shape/synthetic-glyf-nohvar/*`). Bearings at an instance are not observable through HarfBuzz and wait for the `glyphs` query at an instance (package 3) | covered (bearings at an instance through `glyphs` with `variations`, `own:parse/notosans-variable-subset/bearings-*`) |
| V15 | `MVAR` and the metrics it moves | `hasc`, `hdsc`, `hlgp`, `tasc`, `tdsc`, `tlgp`, `hcla`, `hcld`, `xhgt`, `cpht`, `und*`, `stro*`, `sbx*`, `spx*` | `parse` `metrics` with `variations` | `own:parse/onefontkit-glyf*/*`: `MVAR` with `hasc`, `hdsc`, `hlgp`, `hcla`, `hcld`, `xhgt`, `cpht`, `undo`, `unds`, `stro`, `strs`, `sbyo`, `spyo`, `sbxo`, `sbxs`, `spxo`, `spxs`, each with its own deltas per axis (`tasc`, `tdsc` and `tlgp` are not tags of the `MVAR` specification; the typographic metrics go through `hasc`, `hdsc`, `hlgp`) | covered |
| V16 | `GPOS` variation indices in value records and anchors (GDEF 1.3 store) | Positioning values that change with the instance | `shape` `variations` | `harfbuzz:shape/variable/kerning-wght-900` and others; `harfbuzz:shape/synthetic-glyf/kern-device-*` (pair values) and `mark-anchors-*` (mark-to-base anchors) over a GDEF 1.3 store, with the instancer as second witness | covered |
| V17 | `FeatureVariations` in `GSUB` and `GPOS`, `rvrn` | The first matching record swaps feature tables | `shape` `variations` `harfbuzz:shape/synthetic-glyf/rvrn-*` (GSUB `rvrn`: both sides of a boundary, one and two axes, overlapping records) and `kern-featurevariations-*` (GPOS `kern` records, the first matching record wins) | covered |
| V18 | `Weight` and `IsBold` follow `wght` at an instance | A reported style that tracks the weight axis | `parse` `metrics` `weight` and `style` at an instance (the font's fields) | `own:parse/*-variable-subset/instance-*` (weight), `own:parse/*-variable-subset/style-wght-900` | covered (the family does not follow the axis; the reference library does, a recorded deviation) |
| V19 | damaged variation tables (`fvar`, `avar`, `gvar`, `HVAR`, `MVAR`) | A header that cannot be read is ignored; bad glyph data is a font error | `parse` `robust` with `variations` | `own:parse/hostile/variable-*` (20 cases); `own:shape/robust/variable-*` and `own:parse/robust/variable-*` (the same fonts shaped, and 31 wider ones: 65 to 1000 axes, 5000 instances, `avar` that cannot be inverted, `gvar` tuple counts, `HVAR` and `MVAR` counts), default and `wght=700` | covered |
| V20 | bounds: 64 axes, 4,096 instances, 4,095 tuples per glyph | Library limits | none | `robust` cases at 65, 200 and 1000 axes, 5000 instances, 4095 tuples per glyph and 200 axes in one `variations` request: survival only, the limits themselves are not judged | covered (survival) |

## Shaping

| Row | Library API | What it does | Kit operation and args | Covered today by | Status |
|---|---|---|---|---|---|
| S1 | `TextShaping.ShapeRun(text, face, rightToLeft, options)` | Glyph ids, clusters, advances and offsets for one run | `shape` | 1,772 cases in 24 groups against HarfBuzz | covered |
| S2 | `GSUB` lookup types 1-8 and `GPOS` types 1-9 with every lookup flag | The lookup engine itself | `shape` | `lookups` group: 375 cases over eight synthetic fonts, one per concern: every `GSUB` type 1-8 and `GPOS` type 1-9 with each subtable format (single 1 and 2, pair 1 and 2, context and chained context 1-3, anchors 1-3), extension wrapping, nested lookups, reverse chaining, ligature components with marks, cursive chains (both directions, with and without the RightToLeft flag), mark-to-mark, every lookup flag (including a filtering set that beats an attachment type) and fonts with no GDEF or no glyph classes | covered |
| S3 | `ShapingOptions.Language` | BCP 47 or OpenType language tag selects the script's language system | `shape` `language` | `ja`, `ko`, `zh*`, `tr`, `ro`, `sr`, `mk`, `bg`, `ca`, `ur`, `fa`, `en`, an unknown tag | covered |
| S4 | `ShapingOptions.Features`, `FontFeature.On/Off`, `new FontFeature(tag, value)` | Feature settings in order, later replacing earlier; value N picks alternate N | `shape` `features` | about 50 distinct settings: `-liga`, `smcp`, `salt=2`, `kern=0`, `-half`, ... | covered |
| S5 | `ShapingOptions.Kerning = KerningMode.None` | The same as `Off("kern")`; an explicit `kern` setting wins | `shape` `features` `-kern` | `-kern` in 19 cases | API shape only (a second spelling of a feature setting) |
| S6 | `ShapingOptions.Script` | Forces the script of the whole run (an OpenType tag), so digits shape as Arabic | `shape` `script_mode` `forced` (`shape-forced-script`) and `inferred` (`shape-inferred-script`) | `harfbuzz:shape/control/forced-*`, `harfbuzz:shape/control/inferred-*` | covered |
| S7 | script shaper: Latin, Greek, Cyrillic (generic) | ligatures, kerning, marks, `locl` | `shape` | `latin`, `mixed` groups | covered |
| S8 | script shaper: Arabic joining | Joining forms, lam-alef, marks, tatweel, joiners | `shape` | `arabic` group (59 cases) | covered |
| S9 | script shaper: Syriac and N'Ko (joining shaper) | As Arabic, with their own joining data | `shape` | `syriac` (93 cases), `nko` (60); the Alaph forms are a recorded `intended` deviation | covered |
| S10 | script shaper: Hebrew | Points and cantillation attach through `mark`/`mkmk` | `shape` | `hebrew` group | covered |
| S11 | Indic shaper (Devanagari, Bengali, Gurmukhi, Gujarati, Oriya, Tamil, Telugu, Kannada, Malayalam) | Syllables, reph, pre-base matras, half forms, feature order, broken clusters | `shape` | nine groups, 1,050 cases | covered |
| S12 | Universal Shaping Engine: Khmer, Myanmar, Sinhala, Tibetan, Balinese, Javanese | Clusters, coeng, medials, kinzi, stacks | `shape` | six groups, 356 cases | covered |
| S13 | Universal Shaping Engine: the other scripts of its list | As above for the remaining USE scripts | `shape` | `taitham`, `batak`, `cham`, `kharoshthi`, `sundanese`, `chakma`, `tirhuta`, `grantha` groups (345 cases) | covered |
| S14 | Thai and Lao shaper | SARA AM split, tone mark stacking, pre-base vowels | `shape` | `thai`, `lao` groups | covered |
| S15 | CJK: ideographs, kana, Hangul, `locl`, `palt`, `halt`, `vert`, width features | Script tables `hani`, `kana`, `hang`; per-language forms | `shape` | `cjk` group (35 cases) and `hangul` (77 cases: jamo composition, `ljmo`/`vjmo`/`tjmo`, fillers, kana rows) | covered |
| S16 | run-internal script stretches; `DFLT`, `dflt`, `latn` fallback | Each stretch shaped with its script's features; spaces and digits join the stretch they are in | `shape` with a mixed text | `mixed` group (19 cases) | covered |
| S17 | `rightToLeft`; offsets for display order | Direction of the run; kerning does not cross a direction change | `shape` `direction` | 103 `rtl` cases | covered |
| S18 | missing glyph, `ShapedCluster.HasMissingGlyph` | Glyph 0 for an unmapped character, flagged on the cluster | `shape` (gid 0) | `digits-missing`, `missing-hangul` and others | covered |
| S19 | clusters: `ShapedCluster.Start/Length`, `ShapedClusterRange`, `Advance`, `GlyphStart/GlyphCount` | Grapheme-like clusters that tile the text; a ligature is one cluster | `shape` clusters (the kit's cluster level is the reference's) | clusters are compared in every case; the library's cluster rule differs from the reference's in recorded `intended` deviations | covered |
| S20 | `ShapeRun(..., ShapedRun result, ...)`, `ShapedRun.Clear`, `CodePointRun.Clear/Count/Item` | The same values in reusable buffers; replaced on every call | `shape` | - | API shape only (allocation behaviour, not shaping) |
| S21 | `TextShaping.ShapeCodePoints(face, codePoints, clusters, ..., ref script)` | Caller-supplied cluster values and a script carried from run to run (digits and spaces after Arabic take Arabic) | `shape` `runs` (`shape-runs`), the script carried from run to run | `harfbuzz:shape/control/*-then-*`, `initial-script-*`, `latin-arabic-latin`, `single-run` | covered |
| S22 | `CodePointGlyph.CodePoint`, `ShapedRun.Origins` (`ShapedGlyphOrigin`) | The first code point each glyph stands for, its cluster offset, and its position in the shaper's order | `shape` `origins` (`shape-origins`): per-glyph `codepoint` and `order` | `harfbuzz:shape/control/` origin cases (ligatures, reordered and split vowel signs, reph, marks, missing glyph) | covered |
| S23 | shaping limits (eight glyphs per character plus 256, nesting depth 6, work budget, `MaxRunLength`) | A hostile font cannot make a run expensive; a run over the cap is refused | none: needs `shape` `robust` mode | `shape` `robust`: `own:shape/robust/*` (hostile layout fonts: self-applying and mutually applying contexts, glyph-multiplying lookups, extension chains, huge lookup, coverage and class tables, cyclic and 20,000-long attachments, truncated and byte-flipped GSUB, GPOS and GDEF; runs of 200,000 and 100,000 characters) | covered |
| S24 | feature ranges inside a string, vertical text, `morx`/`kerx` | Not in the library | - | - | API shape only (not library features; listed so nobody looks for them) |

## Bidirectional text

| Row | Library API | What it does | Kit operation and args | Covered today by | Status |
|---|---|---|---|---|---|
| B1 | `TextShaping.ResolveBidiLevels(codePoints, direction, levels)`, `BidiRemoved` | UAX #9 levels per code point, paragraph level, X9-removed marker | `bidi` | `BidiTest.txt`, `BidiCharacterTest.txt` (582,553 cases) | covered |
| B2 | `TextDirection.Auto`, `LeftToRight`, `RightToLeft` | Paragraph level from the first strong character or forced | `bidi` `direction` | all three in both files | covered |
| B3 | `TextShaping.ResetTrailingWhitespace` | Rule L1 for one line | `bidi` | levels in the answer are after L1 | covered |
| B4 | `TextShaping.GetVisualOrder(levels[, order])` | Rule L2 order; the count of shown characters when markers are present | `bidi` `order` | both files | covered |
| B5 | `TextShaping.GetBidiLevels(text, direction, out paragraphLevel)` (UTF-16, array and buffer forms) | Levels per UTF-16 unit in which removed characters take the previous level | `bidi` | - | API shape only (B1 in UTF-16 units with a documented fill; the fill is the only difference) |
| B6 | paired brackets (N0), isolates, embeddings, overrides, depth limit | UAX #9 rules | `bidi` | `BidiCharacterTest.txt`, `BidiTest.txt` | covered |

## Segmentation

| Row | Library API | What it does | Kit operation and args | Covered today by | Status |
|---|---|---|---|---|---|
| G1 | `TextSegmentation.GetLineBreakOpportunities` (array and buffer forms), `LineBreakOpportunity.Allowed` | UAX #14 break opportunities, default rules, Unicode 17 | `segment` `kind: line` | `LineBreakTest.txt` (19,338 cases at this release) | covered |
| G2 | `LineBreakOpportunity.Mandatory` | Which breaks are forced (BK, CR, LF, NL) | `segment` `mandatory` | `own:segment/line/mandatory/*` (BK as U+000B, U+000C, U+2028 and U+2029, CR, LF, CR LF, NL, the end of a text with and without a hard break, runs) | covered |
| G3 | `GetGraphemeBoundaries`, `FillGraphemeStarts` | UAX #29 extended grapheme clusters | `segment` `kind: grapheme` | `GraphemeBreakTest.txt` | covered |
| G4 | `GetGraphemeLength(text)` | Length of the first grapheme cluster | first break of G3 | - | API shape only |
| G5 | `GetWordBoundaries`, `FillWordStarts` | UAX #29 word boundaries | `segment` `kind: word` | `WordBreakTest.txt` | covered |
| G6 | `GetNextWordBoundary(text, index)` | The next word boundary after an index | `segment` `args.after`, `kind: word` | `unicode-next:WordBreakTest.txt#<line>` (every break of every line) | covered |
| G7 | `GetSentenceBoundaries`, `FillSentenceStarts` | UAX #29 sentence boundaries | `segment` `kind: sentence` | `SentenceBreakTest.txt` | covered |
| G8 | `GetNextSentenceBoundary(text, index)` | The next sentence boundary after an index | `segment` `args.after`, `kind: sentence` | `unicode-next:SentenceBreakTest.txt#<line>` (every break of every line) | covered |
| G9 | `Fill*` forms (one byte per UTF-16 offset) | The same boundaries as flags per UTF-16 unit | converted to code point lists | - | API shape only (UTF-16 representation of G1, G3, G5, G7) |
| G10 | `TextSegmentation.IsEastAsianWide(codePoint)` | East_Asian_Width Fullwidth, Wide or Halfwidth | `property` `east-asian-wide` | `unicode:EastAsianWidth.txt#<line>` | covered |

## Unicode properties

| Row | Library API | What it does | Kit operation and args | Covered today by | Status |
|---|---|---|---|---|---|
| U1 | `UnicodeProperties.GetJoiningKind(codePoint)`, `JoiningKind` | Joining_Type (None, Left, Right, Dual, Causing, Transparent) | `property` `joining-type` | `unicode:DerivedJoiningType.txt#<line>` and `unicode:ArabicShaping.txt#<line>` | covered |
| U2 | `UnicodeProperties.IsSyllableScript(codePoint)` | True for scripts shaped in reordering syllables (Indic, Khmer, Myanmar, Tibetan, other USE scripts), false for Thai, Lao and the rest | `property` `syllable-script` | `unicode:Scripts.txt#<line>` for the scripts of the family's list in `docs/ops-property.md` | covered (the family defines the classification as that list) |

## Font fallback

| Row | Library API | What it does | Kit operation and args | Covered today by | Status |
|---|---|---|---|---|---|
| F1 | `new FontFallbackChain(faces)`, `Faces` | An ordered chain of faces (at most `MaxFaces`) | `fallback` `fonts` | 23 cases over 12 chains, including collection faces | covered |
| F2 | `SelectFace(codePoint)` | The first face with a glyph for the code point; 0 when none has it | `fallback` | `order`, `uncovered`, `edge` cases | covered |
| F3 | `FontFallbackChain.ShapeRun` clusters and `ShapedCluster.FaceIndex` | A grapheme cluster takes one face (first character's coverage), invisible characters keep the previous face; neighbours merge into runs | `fallback` | `marks`, `joiners`, `invisible`, `sequence`, `mix` cases | covered |
| F4 | `FontFallbackChain.ShapeRun` glyphs | Each run shaped with its own face's tables | `fallback` `args.shape` (`fallback-shape`): `run_glyphs` | `own:fallback/shaped/*` | covered |
| F5 | `FontFallbackChain.MaxFaces` | A chain over the limit is refused | none | `own:fallback/robust/chain-of-{32,33,64,257,1000}-fonts` (survival: ok or `limit`) | covered (survival) |

## Not features of the reference library

Things a font library may be expected to do that the reference library does not do, so they are not rows and
no parity is owed on them: `cmap` format 14 (variation sequence) lookups, `name` records by ID, `post` glyph
names, WOFF and WOFF2 reading, colour glyphs, hinting, vertical layout and vertical metrics (`VVAR`, `vhea`),
`avar` version 2, `cvar`, feature ranges inside a string, Apple `morx` and `kerx`, canonical reordering of
combining marks. The reference library says so in its documentation. If the family later wants any of them
in every language, that is a scope decision first and a kit extension after.

## Beyond the reference library

Capabilities some libraries offer that the reference library does not, each behind a capability name, so a
library without it declines those cases (`unsupported`) and is judged on the rest.

| Row | What it does | Kit operation and args | Covered by |
|---|---|---|---|
| X1 | Clusters that are UAX #29 grapheme clusters, conjuncts included (GB9c) | `shape` `cluster_level` `grapheme` (`shape-grapheme-clusters`) | `suites/shape/grapheme-clusters` (11 cases) |
| X2 | Features over a range of the text | `shape` `features` `tag[a:b]` (`shape-feature-ranges`) | `suites/shape/feature-ranges` (18 cases) |
| X3 | Emoji sequences drawn by a colour font | `fallback` `emoji_presentation` (`fallback-emoji-presentation`) | `own:fallback/emoji/*` (7 cases) |
| X4 | Reading WOFF and WOFF2 | `parse` of a WOFF or WOFF2 font; a library that does not read them deviates | `own:parse/woff2-notosans-subset-regular/*` (5 cases) |
| X5 | Tatweel (U+0640) joins on both sides | `shape` | `suites/shape/arabic-tatweel` (10 cases) |

## Gaps: work packages

Each package is a set of the unmapped and partial rows above, sized to one engineer's unit of work. The
"contract" line is what changes in the operation pages and the judges; the "expectations" line is where the
cases' answers come from, always a specification, a Unicode file or recorded black-box output of a reference
tool, never a library under test. Sizes: S about a day, M two to three days, L a week.

### 1. parse: font identity and raw tables (M). Rows P3, P4, P9, P17, P19

**Status: covered.** `faces`, `style`, `table_digests`, nameless and differing-ID fonts and WOFF2 are in `docs/ops-parse.md`; `style` defines bold and italic by table fields (the kit's rule: `fsSelection` bit 5, `macStyle` bit 0, or `usWeightClass` of 600 or more; `fsSelection` bit 0 or bit 9, or `macStyle` bit 1). WOFF2 expects the decoded font; the reference library does not read it, a recorded deviation.

- **Contract.** New `parse` queries: `faces` (the face count of the file), `style` (`bold`, `italic`) and
  `table_digests` (for each requested tag, `{length, sha256}` of the table's bytes, or `null` when absent).
  `names` is asked of a font with no name records and with different IDs 1 and 16/2 and 17. `error:
  unsupported-format` becomes an expected answer for WOFF 2 (the existing WOFF 1.0 case stays `robust`).
- **Expectations.** Face count from the TrueType Collection header and table directories (OpenType `otff`);
  table digests from the file bytes by the table directory; `style` from `OS/2.fsSelection` bits and
  `head.macStyle` (OpenType specification); the rule for the weight class (the reference library also treats
  600 and above as bold) needs a one-line decision on what the family means by bold. Nameless and ID-differing
  fonts, and a WOFF 2 file, are made from the existing subsets with fontTools' subsetter and `ttx` and
  recorded as `own` cases.
- **Fonts.** Derived from the existing OFL subsets, `SOURCE.md` rows.

### 2. parse: kerning and outline geometry (M). Rows P15, O5, O6, O7

- **Contract.** `parse` query `kerning` (list of `[left, right]` glyph pairs, answer the adjustment of the
  left glyph's advance); `outlines` gains an optional `transform` (`[a, b, c, d, e, f]`, the point `(x, y)` goes
  to `(a*x + c*y + e, b*x + d*y + f)`); new query `bounds` giving per glyph the `tight` box (the curves'
  exact extents) and the `control` box (all points), zeros for an empty glyph. A hostile case with a glyph over
  the outline size caps goes in `robust` mode.
- **Expectations.** Transforms and extents are arithmetic over the recorded outlines (quadratic and cubic
  extrema from the curve definitions), cross-checked with HarfBuzz's glyph extents; kerning from HarfBuzz
  shaping the two glyphs' characters with `kern` on and off (the difference of the first advance). The rule
  "GPOS for Latin, legacy `kern` otherwise" is the reference library's; the contract states what the kit asks
  (the adjustment `shape` applies to that pair under default features in `Latn`), and a library may decline
  other scripts.

### 3. variations: queries and the weight decision (S). Rows V4, V5, V8, V9, V10, V14 (bearings), V18, P8

**Status: covered.** `instance_names` (a new query rather than a field of `axes`, so existing `axes` answers stay valid), `variations`, `normalized` (one unit of 1/16384 of tolerance), `glyphs` bearings at an instance for TrueType outlines, `axes` of a static font, and `args.instance`. The kit's decision: `weight` and `style` are the font's own fields at every instance, they do not follow `wght`; the reference library does, a recorded deviation.

- **Contract.** `parse` `axes` instances gain `postscript_name`; new queries `normalized` (the normalised
  coordinates after `avar`, 2.14 integers, `[]` at the default) and `variations` (the coordinates the instance
  was made with after clamping, as a map); `glyphs` may be asked at an instance for `lsb`. Decide and state
  whether `weight` follows `wght` at an instance: the reference library says yes, `docs/ops-parse.md` says it
  is the font's field. `axes` is asked of a static font. Optional `instance` argument (a named instance's name,
  matched ignoring case, first match wins) beside `variations`.
- **Expectations.** Normalised coordinates from HarfBuzz (`get_var_coords_normalized`) and the `avar` rules in
  `docs/variations.md`; names from `ttx`; bearings from the fontTools instancer cross-check already in the
  recorder.

### 4. variations: fonts that exercise every table (L). Rows V12, V13, V14, V15, V16, V17

- **Done.** Four synthetic fonts in `fonts/synthetic/` (built by `tools/record/synth.py`, CC0): `OneFontKit-Glyf`, `-Glyf-NoHVAR`, `-Cff2`, `-Cff2-FDSelect4`. Parse cases at 10 to 12 instances each and three shape groups, each expectation with two witnesses (HarfBuzz and the fontTools instancer). Reference-library failures: `MVAR` `hasc`/`hdsc`/`hlgp` not applied to ascender, descender and line gap; FDSelect format 4 unreadable. Both are recorded deviations.

- **Contract.** None. Cases use the existing `variations` argument.
- **Expectations.** HarfBuzz at the coordinates, cross-checked with the fontTools instancer, as for the
  existing variable cases.
- **Fonts.** The two Noto subsets leave `FeatureVariations`, most `MVAR` tags, `vsindex` other than 0,
  intermediate gvar regions, phantom-point advances (no `HVAR`) and GPOS variation indices unproven. Either
  find OFL or Apache variable fonts that carry them, or build small fonts with fontTools' font builder and
  feature compiler and publish them under the OFL as our own; the second needs a decision from the maintainers,
  because the kit's font rule so far admits only fonts someone else designed.

### 5. shape: script control and caller-supplied runs (M). Rows S6, S21, S22

- **Contract.** `shape` `args.script_mode`: `inferred` (default, today's behaviour) or `forced` (the run is
  shaped with the named script whatever its characters, as `ShapingOptions.Script` does); new args for a
  sequence of runs, each with text, `direction` and the script carried in from the run before
  (`carried_script`), with the answer carrying the script out; optional per-glyph answer fields `codepoint`
  and `order` for libraries that report them (judged only when the case asks). Caller-supplied cluster values
  are an input convention, not behaviour: the kit's clusters stay code point indices.
- **Expectations.** Forced script: HarfBuzz with that script set on the buffer (already how the recorder
  works). The carried script is the reference library's documented rule (characters with no script of their
  own take the script before them); the expectation is HarfBuzz shaping each run with the script the rule
  gives, so the rule itself is an own definition to be written into the contract. Origins have no reference
  answer: define them from the documented meaning (first code point of the glyph's cluster) and judge them
  as an optional field, or leave them out of the family contract; that is a decision.

### 6. shape: scripts with no case yet (L). Rows S9, S13, S15

- **Contract.** None.
- **Expectations.** HarfBuzz recordings with the existing recorder, one group per script.
- **Fonts.** Subsets of OFL Noto fonts for Syriac, N'Ko and the USE scripts the library lists (to be taken
  from its documentation: Brahmi, Tai Tham, Cham, Tai Viet and the like), a fuller Hangul and kana sample
  from the CJK font; `SOURCE.md` rows and the licence text for each.
- **Done.** Groups `syriac`, `nko`, eight USE scripts and `hangul`. Mongolian has no group: the reference library's
  documentation names Arabic, Syriac and N'Ko for joining and says nothing of Mongolian or its free variation
  selectors, so there is no claim to test.

### 7. shape: every lookup type, format and flag (L). Row S2

- **Contract.** None.
- **Expectations.** HarfBuzz recordings over small fonts that use each `GSUB` type 1-8 and `GPOS` type 1-9
  with each format and each lookup flag (ignore bases, ligatures, marks, mark attachment type, mark filtering
  sets), context nesting and a feature-order case.
- **Fonts.** Built with fontTools' font builder and feature compiler from source we write, published under the
  OFL as our own; the same decision as work package 4, taken once for both.

### 8. fallback: shaped output through a chain (M). Row F4

- **Contract.** `fallback` `args.shape` (optional, with the `shape` arguments `direction`, `language`,
  `features`): the answer carries, for each run, the glyphs of the text of that run shaped with that run's
  font in the `shape` form, with clusters as indices into the whole text.
- **Expectations.** The run structure is the existing rule; the glyphs are HarfBuzz shaping each run's text
  with its own font, so a library that applies the first font's tables to every glyph fails.

### 9. robustness: hostile shaping and limits (M). Rows S23, V19 (wider), V20, F5, O7

- **Contract.** A `robust` expectation for `shape` (as `parse` has: an answer or a typed error within the
  timeout, never a crash or a hang), and an `error` category `limit` for a run or chain over a limit. The
  limits themselves (maximum run length, maximum faces, axes and instance counts) are library choices and are
  not judged; only survival is.
- **Expectations.** No expected values. Inputs: mutated copies of the existing subsets with huge lookup
  lists, the variable font at many axis values (including values beyond the range, NaN-free), long runs, a
  chain of many faces. The slow-shaping test font in the reference library's test data has no recorded origin
  and is not used; its effect is rebuilt from a recipe.

### 10. segment: next-boundary and mandatory breaks (S). Rows G2, G6, G8

**Status: covered.** `args.after` for `word` and `sentence` (the index is a break of the text; at the end the answer is the end), and `own:segment/line/mandatory/*`.

- **Contract.** `segment` `args.after` (an index): the answer is `next`, the first boundary strictly greater
  than the index, for `word` and `sentence` (and, for completeness, `grapheme` and `line`); indices at the
  end of the text and inside a surrogate pair are specified (the pair counts once, so the index is in code
  points).
- **Expectations.** Derived from the Unicode conformance break lists already vendored (the next break after
  a given offset); more own `mandatory` cases for BK, CR, LF, CR LF, NEL, LS, PS and the end of the text,
  from UAX #14 rules LB4 and LB5.

### 11. properties: a new operation (M). Rows G10, U1, U2

**Status: covered.** `property` has the kinds `joining-type`, `east-asian-wide` (Fullwidth, Wide or Halfwidth, which is what the reference library answers; not the six-valued property) and `syllable-script`, defined as the explicit list of scripts in `docs/ops-property.md` (the kit's rule; `Scripts.txt` of 17.0.0 is vendored for it).

- **Contract.** New operation `property`, `args.kind` one of `joining-type`, `east-asian-width`,
  `syllable-script`, a list of code points, answer the property value per code point (strings: the Unicode
  short names for Joining_Type and East_Asian_Width; a boolean for `syllable-script`). A new page
  `ops-property.md`.
- **Expectations.** `ArabicShaping.txt` and `DerivedJoiningType.txt`, `EastAsianWidth.txt` of Unicode 17.0.0,
  vendored unchanged like the break files (Unicode License v3, `SOURCE.md` rows), read through a source
  reader. `syllable-script` has no Unicode file: it is the reference library's classification (scripts shaped
  in reordering syllables). Either define it from `Indic_Syllabic_Category.txt` plus the USE script list and
  say so, or leave it out of the family contract; that is a decision.

## Order

Cheapest and most valuable first: 10 and 11 (small, no fonts), 1, 2 and 3 (queries on fonts we have), then 8
and 5 (shape-side contract), then 6, then the font-building ones, 4 and 7, once the decision on our own fonts is
made, and 9 last because it depends on 4 and 7's fonts. Packages 1 to 3, 5, 8, 10 and 11 can run in parallel:
they touch different operation pages. 4, 6, 7 and 9 each add fonts and rows to `fonts/SOURCE.md` and should
not share a unit.

## Decisions the packages need

- Whether the family's `weight` at an instance follows the axis (3): decided, it does not.
- What counts as bold for the `style` query (1): decided, the table-field rule above.
- Whether fonts we build ourselves may be added to the corpus under the OFL (4, 7, 9).
- Whether per-glyph origins and the syllable-script classification belong to the family contract (5, 11).
