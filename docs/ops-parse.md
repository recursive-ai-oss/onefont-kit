# `parse`

What a library reads out of one font face: which tables it has, its metrics, its names, the character map, the
advance and bearing of glyphs, and glyph outlines. Plus what it says about a font it cannot read.

## Request

`fonts`: one font, `{"path", "face", "base64"}` ([case-format.md](case-format.md)). `face` is the index in a
TrueType Collection and 0 for a single font.

`args.variations` (optional) selects an instance of a variable font: an object from axis tag to user-space
value. Its meaning, including `avar` and clamping, is in [variations.md](variations.md). Without it the
answers are the default instance's.

`args.instance` (optional, instead of `variations`) names one of the font's named instances: the string is
matched against the instance names (`instances[].name` of the `axes` answer) ignoring case, and the first
instance in the font's order that matches is the one. The answers are those of the instance's coordinates.
A name the font has no instance for is not asked.

`args.transform` (optional, capability `parse-transform`) is six numbers `[a, b, c, d, e, f]`, an affine
map applied to every point of every outline the `outlines` query answers: the point `(x, y)` becomes
`(a*x + c*y + e, b*x + d*y + f)`. It touches no other answer.

`args.queries` is an object with any of these keys; the answer has the same keys:

| Query | Value in the request | What is answered |
|---|---|---|
| `tables` | list of 4-character table tags | for each tag, whether the font's table directory lists it |
| `metrics` | list of metric names (below) | each named value |
| `names` | list of roles: `family`, `subfamily`, `full`, `postscript` | the name string of each role, `null` when the font has none |
| `cmap` | list of code points (integers 0 to 0x10FFFF) | the glyph id of each, 0 when the font maps none |
| `glyphs` | list of glyph ids | each glyph's `advance` and `lsb` (at an instance, only for TrueType outlines: see `glyphs`) |
| `advances` | list of glyph ids | each glyph's advance width alone, at the requested instance |
| `outlines` | list of glyph ids | each glyph's outline commands, at the requested instance |
| `kerning` | list of `[left, right]` glyph id pairs (capability `parse-kerning`) | for each pair the pair adjustment the font defines (see `kerning` below), keyed `"left,right"` |
| `bounds` | list of glyph ids (capability `parse-bounds`) | each glyph's `tight` and `control` box |
| `axes` | `true` | the font's variation axes and named instances, or empty lists for a font that has none |
| `instance_names` | `true` | each named instance's name and PostScript name |
| `variations` | `true` | the user-space value of every axis the instance was made with |
| `normalized` | `true` | the instance's normalised coordinates as 2.14 integers |
| `faces` | `true` | how many faces the file holds |
| `style` | `true` | whether the face is bold and whether it is italic |
| `table_digests` | list of 4-character table tags | for each tag, the table's length and SHA-256, or `null` when the font has none |
| `load` | `true` | nothing: the font is only loaded |

A request asks only for what a case checks, so a library that lacks one query declines that case with
`unsupported` and the others still run. Keys of an object answer (a tag, a metric name, a code point, a glyph
id) are strings; a code point or glyph id is written in decimal.

## Answer

```json
{"status": "ok",
 "tables": {"head": true, "COLR": false},
 "metrics": {"units_per_em": 1000, "outline_format": "truetype"},
 "names": {"family": "Noto Sans", "postscript": "NotoSans-Regular"},
 "cmap": {"65": 36, "4194303": 0},
 "glyphs": {"36": {"advance": 639, "lsb": 8}},
 "outlines": {"36": [["M", 8, 0], ["L", 238, 714], ["Z"]]}}
```

All numbers are integers, except coordinates in `outlines`.

### `metrics`

Every value is in font units and is the number the table field states; a library that derives its own value
(for example, an ascender from a different table) differs from the contract.

| Name | Source |
|---|---|
| `units_per_em` | `head.unitsPerEm` |
| `glyph_count` | `maxp.numGlyphs` |
| `outline_format` | `"truetype"` when the font has a `glyf` table, `"cff"` when it has a `CFF ` table, `"cff2"` when it has a `CFF2` table |
| `ascender`, `descender`, `line_gap` | `hhea.ascender`, `hhea.descender` (negative below the baseline), `hhea.lineGap` |
| `weight` | `OS/2.usWeightClass` |
| `underline_position`, `underline_thickness` | `post.underlinePosition`, `post.underlineThickness` |
| `strikeout_position`, `strikeout_size` | `OS/2.yStrikeoutPosition`, `OS/2.yStrikeoutSize` |
| `x_height`, `cap_height` | `OS/2.sxHeight`, `OS/2.sCapHeight`; 0 when the `OS/2` version is below 2 |
| `subscript_y_offset`, `superscript_y_offset` | `OS/2.ySubscriptYOffset`, `OS/2.ySuperscriptYOffset` |

At an instance (`variations` present) the same names are answered, and the values are those of the instance:
`MVAR` changes the ones it names (`x_height`, `cap_height`, `strikeout_*`, `underline_*`,
`subscript_y_offset`, `superscript_y_offset`, and `ascender`, `descender`, `line_gap` through its `hasc`,
`hdsc` and `hlgp` records); the rest are the default's. `weight` is the font's `usWeightClass` and does not
follow the axis.

### `names`

The string is the name record with the role's name ID, looked up as the `name` table specification says
Windows software does: platform 3, language 0x409 (English, United States); if none, the Macintosh
English record (platform 1, language 0). The IDs are `family`: 16 (typographic family), else 1;
`subfamily`: 17, else 2; `full`: 4; `postscript`: 6. A case asks only for roles the font has, so `null`
is the answer only for a font without the record.

### `cmap`

The glyph id the font's Unicode character map gives a code point. The map is the best Unicode subtable, in
the order the `cmap` specification's recommendations give: Windows UCS-4 (3, 10), Unicode full repertoire
(0, 4 or 0, 6), Windows BMP (3, 1), then Unicode BMP. A code point the map lacks, or a supplementary one
the BMP-only map cannot hold, is 0. Variation sequences (format 14) are not part of this operation yet.

### `glyphs`

`advance` is the glyph's advance width from `hmtx`, `lsb` its left side bearing from `hmtx`, both unsigned
and signed as the table stores them. A glyph at or after `hhea.numberOfHMetrics` has the last advance and
the bearing from the trailing array. A case asks only for glyph ids below `glyph_count`.

At an instance of a TrueType (`glyf`) variable font `glyphs` is also asked: `advance` is the instance's advance
and `lsb` its left side bearing, which is the instance glyph's `xMin` (the phantom point the `gvar` table moves,
or `HVAR`'s mapping where the font has one). A case asks only the glyphs for which HarfBuzz's extents and the
fontTools instancer's `hmtx` give the same bearing, because the specifications leave open how the interpolated
point is rounded. Instances of `CFF2` fonts are asked for `advances` only.

### `advances`

`advance` as in `glyphs`, one integer per glyph, and the only per-glyph metric a variable instance is asked
for (the side bearing of an instance depends on whether the font carries an `HVAR` mapping for it, which the
specification leaves to the font). At an instance the advance is the `hmtx` value changed by `HVAR` (or by
`gvar`'s phantom points) as [variations.md](variations.md) says.

### `axes`

The `fvar` table, in the font's order:

```json
{"axes": [{"tag": "wght", "name": "Weight", "min": 100, "default": 400, "max": 900, "hidden": false}],
 "instances": [{"name": "Bold", "coordinates": {"wght": 700, "wdth": 100}}]}
```

`name` is the `name` string of the axis's name ID, and of an instance's subfamily name ID, chosen as for
`names`. `min`, `default` and `max` are the user-space values (numbers, 62.5 stays 62.5). `hidden` is bit 0 of the
axis flags. `coordinates` has every axis of the font. A font without `fvar` answers `{"axes": [], "instances": []}`.

### `instance_names`

The named instances of the `fvar` table in the font's order, each `{"name": ..., "postscript_name": ...}`: the name is
the `name` string of the instance's subfamily name ID (as in `axes`), `postscript_name` the string of its
`postscriptNameID` (chosen as for `names`), `null` when the font gives the instance none (the ID is absent or
0xFFFF). A font without `fvar` answers `[]`.

### `variations`

`{tag: value}` for every axis of the font in `fvar` order: the user-space value the instance has after clamping
(step 1 of [variations.md](variations.md)), the axis's default for an axis the request did not name. A font
without `fvar` answers `{}`. Numbers are not rounded (62.5 stays 62.5).

### `normalized`

The normalised coordinate of every axis in `fvar` order, after `avar` and rounded to the 2.14 grid, as the
integer `round(c * 16384)` (so 1.0 is 16384). At the default instance, where every coordinate is zero, and for
a font without `fvar`, the answer is `[]`. Libraries that round once at the end and libraries that round at each
step differ by one unit in places, so a case allows `normalized_tolerance` (1) units of 1/16384; the length is
exact.

### `faces`

The number of faces the file holds: the `numFonts` of a TrueType Collection's header, 1 for any other font. It does
not depend on the `face` of the request.

### `style`

```json
{"style": {"is_bold": true, "is_italic": false}}
```

The family's reading of the style fields of the tables. They are the font's own and do not follow a variation axis:
an instance of a regular font at `wght` 900 is as bold as the font (not bold), which is also why `weight` is the
`usWeightClass` field at every instance.

- `is_bold` is true when `OS/2.fsSelection` bit 5 (BOLD) is set, or `head.macStyle` bit 0 (Bold) is set, or the
  `OS/2` table is present and `usWeightClass` is 600 or more (the weights from semi-bold up).
- `is_italic` is true when `OS/2.fsSelection` bit 0 (ITALIC) or bit 9 (OBLIQUE) is set, or `head.macStyle` bit 1
  (Italic) is set.

A font with no `OS/2` table has only `head.macStyle` to go on. A case records the field values it was made from
in its `provenance.fields`. The reference library documents bold as these three sources and italic as italic or
oblique; the 600 threshold and the oblique bit are written out here so that two libraries agree.

### `table_digests`

For each asked tag, `{"length": n, "sha256": "<64 lower-case hex digits>"}` of the table's bytes exactly as the file
stores them (the directory's offset and length, no padding, no decoding), or `null` for a tag the table directory
does not list. A table of length 0 that the directory lists is `{"length": 0, "sha256": "e3b0c442..."}`, not
`null`. For a collection face, the face's own directory.

### `kerning`

The pair adjustment the font defines for two adjacent glyphs, in font units (at the requested instance): the x-advance
adjustment of the first glyph in the pair positioning of the GPOS `kern` feature (Latin script, default language) or,
for a font with no GPOS `kern` feature, the pair's value in its legacy `kern` table (format 0, summed over horizontal
subtables). Negative tightens. A pair the font does not adjust is `0`. The answer is what the font says, not what
shaping does with it: shaping a font whose only kerning is the legacy table splits the value between the two glyphs
(the left glyph's advance changes by half of it), and that split is not the answer. Cases ask pairs of glyphs of
ordinary letters, whose characters do not ligate or substitute. The adjustment is an integer.

```json
{"kerning": {"36,57": -88, "36,36": 0}}
```

### `bounds`

Per glyph, in font units at the requested instance (`transform` does not apply to it):

```json
{"bounds": {"36": {"tight": [8, 0, 631, 714], "control": [8, 0, 631, 714]}}}
```

- `control`: `[xMin, yMin, xMax, yMax]` of every point of the outline, off-curve control points included.
- `tight`: the same box of the curves themselves, where a quadratic or cubic that bulges past its end points is
  measured at its extremum and a control point outside the curve does not widen the box.
- A glyph with no outline is `[0, 0, 0, 0]` in both.

Numbers may be fractions (a curve's extremum is rarely a whole unit). The judge compares each to within
0.01 unit. A library that measures after rounding its outline to whole units differs from the contract.

### `outlines`

A glyph's outline in font units, y up, unhinted, as a list of commands:

| Command | Meaning |
|---|---|
| `["M", x, y]` | start a contour at a point |
| `["L", x, y]` | line to a point |
| `["Q", cx, cy, x, y]` | quadratic curve with control point and end point (TrueType) |
| `["C", c1x, c1y, c2x, c2y, x, y]` | cubic curve (OpenType-CFF) |
| `["Z"]` | close the contour |

Every contour is `M`, segments, `Z`. Composite glyphs are resolved: the components' contours with their
offsets and transforms applied, in component order. A glyph with no outline (a space) is `[]`. TrueType curves
stay quadratic and CFF curves stay cubic: a library never converts one to the other. A TrueType contour's
implied on-curve points (the midpoint between two consecutive off-curve points, which the format leaves
unwritten) are made explicit, so every `Q` ends on a point of the curve; the midpoint of two integer
coordinates may be a half, so coordinates are JSON numbers, not only integers.

With `args.transform` the same outlines are answered after the map, as above; comparison is the canonical form
below. A transform that reverses orientation (negative determinant) keeps the commands' order, so the winding the
font gives is reversed with it; the judge does not renormalise.

**Canonical form.** A font does not say where a contour starts, and a library may or may not write the
line that closes a contour. Two correct libraries can differ in both. The judge therefore compares
`canonical_outline` of each side (`tools/onefont_kit/ops/parse.py`):

1. A line that does not move is dropped. The line that returns to the start point is made explicit, and
   dropped again at the end: `Z` is the closing line.
2. Each contour is rotated to start at the lowest vertex (smallest x, then smallest y; among equal vertices
   the rotation whose command list sorts first).
3. A contour with no segments is dropped.
4. Coordinates are compared in thousandths of a unit, so a 32-bit float that stores 348.5 equals 348.5, and 0.1
   equals 0.1000000015.

The contour order and each contour's winding direction are kept: they are the font's, and the winding decides
what is filled. A contour that is left open (no `Z`), a `Z` before an `M`, or a command with the wrong
number of numbers is a failed case.

### Errors

A font the library refuses answers `status: "error"` with `error.category` one of:

| Category | Meaning |
|---|---|
| `invalid-font` | the bytes are not a font the specification allows: truncated, a table outside the file, a field outside its range |
| `unsupported-variations` | the request has `variations`, the font has an `fvar` table, and the library does not read variations ([variations.md](variations.md#unsupported)) |
| `unsupported-format` | a valid font in a form the library does not read (WOFF, a variable-font feature) |
| `face-index-out-of-range` | `face` is not a face of the file |
| `limit` | the font is within the format but over a limit of the library (a glyph with too many points, composites nested too deep, a charstring that runs too long); allowed in `robust` mode only |

A case written for a font a library cannot read at all (a `CFF2` font for a library without `CFF2`) is
answered with `invalid-font` or `unsupported-format`; the case fails and the library's deviations say why.

An exception outside the library's own error types is `crash`, always a failure.

## Judging

A case states what it expects in `expect`:

- **Values** (`tables`, `metrics`, `names`, `cmap`, `glyphs`, `outlines`, `variations`, `style`, `table_digests`):
  every requested entry is compared in full; the answer must have exactly the requested keys. `faces` is one
  integer, `normalized` a list of integers (with its tolerance), `instance_names` a list compared entry by entry.
- **Bounds and kerning** (`bounds`, `kerning`): every requested key is present; `kerning` values are exactly equal
  integers; each `bounds` number is within 0.01 of the expected one.
- **Variable instances.** When `variations` is present the case may carry `outline_tolerance` (always 1 font
  unit in this suite): each outline coordinate may differ by up to that much, because the specifications leave
  open whether a library rounds interpolated points to whole units or keeps fractions, and a TrueType contour's
  implied on-curve points then differ by up to a unit. The tolerance applies to coordinates only: the commands,
  their order, contour order, and every advance and metric are compared exactly. Contours are matched at any
  start point. Without `outline_tolerance` outlines are exact (after canonical form).
- **`{"error": "<category>"}`**: the font breaks a rule that no reader can look past (no table directory, a
  table outside the file, `unitsPerEm` outside 16 to 16384, a collection face that does not exist). The
  answer must be an error of that category, whether the library notices when loading or when it first reads
  the damaged table: the request asks for something from every table the font needs.
- **`{"robust": true}`**: the damage leaves the specification open (corrupt glyph data, a font cut
  short, a WOFF wrapper a library may or may not read). Either an `ok` answer or an error of one of the
  error categories passes. A crash, a hang past the timeout, or another error category fails. This is a named,
  narrower comparison: it checks that the library survives, not what it answers.

## Cases

`suites/parse/own/`: for each face of each font in `fonts/` (both faces of the collection), the cases `tables`,
`metrics-core`, `metrics-line`, `metrics-os2-post`, `names`, `cmap`, `glyphs` and `outlines`, with ids such as
`own:parse/notosans-subset-face1/outlines`; and `hostile/`, damaged fonts made by `tools/record/hostile.py`
from a small subset (a byte edit each, recorded in the case's `provenance.note`) and kept under
`fonts/hostile/`. The sampled glyphs and code points are a spread over the font, the first and last, the
glyphs past `numberOfHMetrics`, composite glyphs, empty glyphs, and code points the font does not map
(0, 0xFFFF, 0x10FFFF and the ones next to the mapped range).

**Variable fonts.** `NotoSans-Variable-Subset.ttf` (`glyf` with `gvar`, `avar`, `HVAR`, `MVAR`; axes `wght` and
`wdth`) and `NotoSansCJK-Variable-Subset.otf` (`CFF2` with `avar`, `HVAR`; axis `wght`) get the cases above at
their default instance, an `axes` case, and one case per instance in `INSTANCES` of `tools/record/variable.py`,
named after the coordinates (`own:parse/notosans-variable-subset/wght-700`). Each instance case asks for
`metrics`, `advances` and `outlines` of about twenty glyphs (letters, accented composites, ligature, Greek and
Cyrillic, kana and ideographs; the TrueType font's `gvar` has tuples with inferred deltas and composites that
move). The instances cover the axis ends, a named instance, values `avar` moves, two axes at once, values
beyond an axis's range (their expectation is the clamped instance's), an axis the font does not have, and the
default named explicitly. The `hostile/variable-*` cases are the TrueType variable font with its `fvar`, `avar`,
`gvar`, `HVAR` or `MVAR` table truncated or its fields corrupted, each asked at the default instance and at
`wght=700` in `robust` mode.

**Identity and raw tables.** Every face of every font gets `faces`, `style` and `table-digests` (every table of
its directory, and an absent tag) and, for a font without `fvar`, `axes` (empty) with `instance_names` (empty).
`fonts/derived/` holds copies of `NotoSans-Subset-Regular.ttf` with one fact changed by `tools/record/identity.py`
(its recipe is in each case's `provenance.recipe`): `style-*` (bold by `fsSelection`, by `macStyle`, by weight
600; weight 599; italic by `fsSelection` bit 0, bit 9 and `macStyle`; bold italic; no `OS/2` table), `names-*`
(no `name` table; IDs 1 and 2 differing from 16 and 17; ID 16 without 17; Macintosh records only; Windows over
Macintosh; Macintosh filling the IDs Windows lacks) and `empty-table` (a listed table of length 0), each with its
`names`, `tables`, `style`, `weight` and `table-digests` cases. `woff2-notosans-subset-regular` is the WOFF2
packaging of the same font, asked for `metrics`, `names`, `cmap`, `glyphs` and `faces`; the expectation is the
source font's, because a WOFF2 file holds the same font. A library that does not read WOFF2 deviates.

**Variable instances.** For each instance case `instance-<name>` asks `variations`, `normalized` and the `weight`
metric (the font's field, 400 for the TrueType font at every instance); `instance-name-<name>` asks a named
instance by its name in a different case (`BOLD`, `extralight`, `demilight`); `bearings-<name>` asks `glyphs` of
the TrueType font at three instances; `style-wght-900` asks `style` at the weight axis's end; `instance-names`
asks the PostScript names of the instances (the CJK font has them, the TrueType font none).

## Robustness cases

`suites/parse/robust/` (ids `own:parse/robust/<name>`, all `{"robust": true}`) asks for the outline of one glyph at
a time from two synthetic fonts that break the limits a library has to keep: a TrueType font with a glyph of 60,000
points, one of 32,767 contours, composites nested 200 deep, a composite that doubles at each of 40 levels, one of
20,000 components, one 30 wide and 6 deep, a two-glyph cycle, a component that does not exist and a composite cut
short; and a CFF font with subroutines that double at each of 40 levels (local and global), call themselves or each
other, nest 1000 deep, draw 270,000 segments by repeated calls, take 200 operands, call an index that does not exist
or end in the middle of a number. It also runs the wide hostile variable fonts (an `fvar` with 65, 200 and 1000 axes
and 5000 instances, `avar` maps that cannot be inverted or hold 30,000 pairs, `gvar` tuple counts at the format's
maximum, `HVAR` and `MVAR` counts of 65535) at the default instance and at `wght=700`, and requests whose
`variations` hold the largest finite float, the smallest, two hundred unknown tags and values far outside the axes.
`tools/record/robust.py` builds the fonts (`fonts/robust/`) and writes the cases; `--check` verifies them.

## Recording

Expectations are recorded from the font bytes, not from any library under test, by
`tools/record/parse.py` in a venv that holds these wheels (installed as prebuilt binaries):

| Tool | Version | Used for |
|---|---|---|
| uharfbuzz | 0.57.0 (HarfBuzz 15.0.0) | nominal glyph (`cmap` answers), advances, outlines through draw callbacks |
| fonttools | 4.69.1 (`ttx` command line) | the table directory, `head`, `hhea`, `maxp`, `post`, `OS/2`, `name`, `hmtx`, `cmap`, `fvar` tables as the bytes state them |
| brotli | any 1.x | only to write `fonts/derived/NotoSans-Subset-Regular.woff2`; without it the committed file is kept and `--check` leaves it alone |
| fonttools | 4.69.1 (`varLib.instancer`) | a second route for variable instances: the same coordinates baked into a static font that HarfBuzz reads with no variations |

```
uv venv --python 3.13 venv && VIRTUAL_ENV=venv uv pip install uharfbuzz==0.57.0 fonttools==4.69.1
venv/bin/python tools/record/parse.py            # rewrite suites/parse/own/ and fonts/hostile/
venv/bin/python tools/record/parse.py --check    # fail when a committed file differs
```

An instance case is recorded from HarfBuzz with the coordinates set, and written only when the instancer's
static font agrees: advances exactly, metrics and outline coordinates within one unit (the instancer rounds
points to whole units, HarfBuzz does not), and HarfBuzz at a value beyond an axis's range matches HarfBuzz at
the clamped value exactly. At the default instance HarfBuzz's metric answers are checked against the table
fields the contract names.

The recorder checks, for every code point and glyph it records, that HarfBuzz and the table dump agree, and
stops if they do not. Its `provenance` in each case names the HarfBuzz, uharfbuzz and fontTools versions and the
font's SHA-256. The runner never calls it.
