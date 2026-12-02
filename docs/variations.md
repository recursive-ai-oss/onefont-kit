# Variations

How `parse` and `shape` ask for an instance of a variable font. The contract is the same for every library
and says nothing about any library's API: a request names user-space axis values by four-character axis tag,
and this page says what instance those values mean.

## The `variations` argument

`args.variations` (optional) is an object from axis tag to a number: `{"wght": 700, "wdth": 87.5}`.

- A number is a **user-space** value: the same scale as the `fvar` table's minimum, default and maximum
  (for `wght`, the CSS-style 100 to 900). It is not a normalised coordinate.
- An axis the object does not name stays at its `fvar` default.
- A tag the font has no axis for is ignored. A font without an `fvar` table has only its one design, whatever
  `variations` says: the answer is the font's ordinary answer.
- Absent or `{}` is the default instance, the font as it is without variations.
- Every value is finite. Only version 1.0 of `avar` is covered (no `avar` version 2).

A named instance is asked either by its coordinates (which the `axes` query of `parse` lists) written as
`variations`, or, in `parse`, by `args.instance`, the instance's name matched ignoring case, first match wins; the
two are not combined. The instance's weight and style are the font's own fields, not the `wght` value
([ops-parse.md](ops-parse.md), `style`).

## From user-space values to the instance

For each axis of the font, in this order (OpenType `fvar`, `avar`):

1. **Clamp** the value to the axis's `[minValue, maxValue]` from `fvar`. A value beyond the range is the end of
   the range, so `wght=1500` on an axis that ends at 900 is `wght=900` (no error, no extrapolation).
2. **Normalise** to `[-1, 1]`. With `d` the default: a value equal to `d` is `0`; a value `v` below `d` is
   `(v - d) / (d - min)`; above, `(v - d) / (max - d)`.
3. **Map through `avar`** when the font has the table and a segment map for the axis: the normalised value is
   moved along the piecewise-linear map of `(fromCoordinate, toCoordinate)` pairs (linear interpolation between
   the two pairs that surround it; a value on a pair is that pair's `toCoordinate`). An axis with no segment map
   keeps its normalised value.
4. **Quantise** to the 2.14 fixed-point format in which every table that uses normalised coordinates stores
   them (the nearest multiple of 1/16384). A library that keeps more precision can differ in the last bits of an
   interpolated value; the comparisons below leave room for that.

The result, one normalised coordinate per axis, selects the instance everywhere the font varies.

## What varies

For the instance the answers use, as far as the font has them:

| Where | What changes | Specification |
|---|---|---|
| `glyf` with `gvar` | outline points: the tuple variations scaled by their region's scalar and added, with the deltas of points a tuple leaves out inferred from their neighbours in the contour (interpolation of untouched points, "IUP"), and the deltas of a composite glyph's components | [`gvar`](https://learn.microsoft.com/typography/opentype/spec/gvar) |
| `CFF2` | outlines: the `blend` operator and the `vsindex` of the font's item variation store | [`CFF2`](https://learn.microsoft.com/typography/opentype/spec/cff2) |
| `hmtx` with `HVAR` | advance widths (`gvar`'s phantom points when `HVAR` is absent) | [`HVAR`](https://learn.microsoft.com/typography/opentype/spec/hvar) |
| `OS/2`, `hhea`, `post` with `MVAR` | the metrics `MVAR` names by tag (`xhgt`, `cpht`, `stro`, `hasc`, ...) | [`MVAR`](https://learn.microsoft.com/typography/opentype/spec/mvar) |
| `GPOS`, `GDEF` | a value record's, anchor's or caret's variation index into the item variation store | [`GPOS`](https://learn.microsoft.com/typography/opentype/spec/gpos), [`GDEF`](https://learn.microsoft.com/typography/opentype/spec/gdef) |
| `GSUB`, `GPOS` with `FeatureVariations` | which lookups a feature uses, chosen by the first record whose conditions the normalised coordinates meet | [`FeatureVariations`](https://learn.microsoft.com/typography/opentype/spec/chapter2#featurevariations-table) |

An interpolated advance or metric is the default value plus the delta, rounded to the nearest whole font unit,
as the reference rounds it. Outline coordinates are not rounded by the contract (see `parse`).

Nothing else changes with the instance: character maps, glyph ids, glyph counts, names and the table
directory are the font's.

## Unsupported

A library that does not read variations answers `error` with category `unsupported-variations` when the
request carries `variations` for a font that has an `fvar` table. It must not answer with the default
instance: that answer would be wrong, and silently so.
