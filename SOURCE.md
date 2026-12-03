# Sources of vendored data

Everything the kit vendors is unchanged upstream data. Each directory that holds some has a `SOURCE.md`
beside it with the URL, the release and the SHA-256 of every file; a kit self-test checks the hashes.

- `suites/bidi/unicode/`: the Unicode Character Database 17.0.0 test files for the Unicode Bidirectional
  Algorithm (`BidiTest.txt`, `BidiCharacterTest.txt`).
- `suites/shape/`: not vendored. Expectations recorded from HarfBuzz 15.0.0 through `uharfbuzz` 0.57.0
  (`docs/recording.md`); texts written for the kit or taken from the tests of onefont-csharp at revision
  `a1a41f3335345f2cae2ea82a10c50a1d625dcc86` (its `tests/OneFont.Tests/*.cs` and `tests/testdata/complex/*.txt`; never its golden digests).
- `suites/segment/unicode/`: the Unicode Character Database 17.0.0 test files for line breaking (UAX #14)
  and grapheme, word and sentence segmentation (UAX #29): `LineBreakTest.txt`, `GraphemeBreakTest.txt`,
  `WordBreakTest.txt`, `SentenceBreakTest.txt`.
- `suites/parse/own/`: expectations recorded from the bytes of `fonts/` with uharfbuzz 0.57.0 (HarfBuzz 15.0.0) and fontTools 4.69.1 (`ttx`), both prebuilt wheels used as black boxes; see `docs/ops-parse.md`, Recording. Our own data, CC0.
- `suites/property/unicode/`: the Unicode Character Database 17.0.0 data files for joining type, East Asian
  width and scripts: `ArabicShaping.txt`, `DerivedJoiningType.txt`, `EastAsianWidth.txt`, `Scripts.txt`.
- `suites/shape/{grapheme-clusters,feature-ranges,arabic-tatweel}`: recorded from HarfBuzz 15.0.0 (`uharfbuzz` 0.57.0)
  like the rest of `suites/shape/`, texts written for the kit. Feature ranges are passed to HarfBuzz as
  `(start, end, value)` triples; a grapheme cluster case lists its UAX #29 clusters by hand and the recorder
  replaces each glyph's HarfBuzz cluster by the start of the grapheme cluster that holds it, so only the cluster
  values come from the specification, the glyphs from HarfBuzz (`docs/ops-shape.md`).
- `suites/fallback/own/emoji/`: as the rest of `suites/fallback/own/`, with the emoji-sequence rule of
  UTS #51 (`docs/ops-fallback.md`) applied by `tools/record/fallback.py`.
- `fonts/`: the shared font corpus, with its own `SOURCE.md` and licence texts (see `docs/case-format.md`).

- `suites/fallback/own/`: not vendored but recorded. Coverage of the Noto subsets in `fonts/` comes from
  HarfBuzz 15.0.0 (`uharfbuzz` 0.57.0, a prebuilt wheel) nominal-glyph lookups, applied by
  `tools/record/fallback.py` to `suites/fallback/recipe.json` (`docs/ops-fallback.md`).

- `suites/segment/own/line-dictionary/`: sentences in Thai, Lao, Khmer and Burmese written for the kit (CC0). Expectations recorded from
  Chrome for Testing 156.0.8078.47 (linux64, sha256 `e6c94490f0b6b337225aeb2d2a5034858516b7017356980ba94f5176d8774a50`)
  as a black box by `tools/record/linedict.py`: the line break opportunities of each text laid out at zero width with default
  line breaking. `docs/ops-segment.md` (`dictionary`).

## Unicode data files

Files from the Unicode Character Database (every `.txt` under `suites/*/unicode/`) are
© Unicode, Inc. and are distributed under the Unicode License v3, whose text is in `LICENSE-UNICODE`
(<https://www.unicode.org/license.txt>). The files carry that notice in their own headers and are
not modified; the kit reads them as they are.

## Not covered

The kit's code is `MIT OR Apache-2.0` (`LICENSE-MIT`, `LICENSE-APACHE`) and its own cases are CC0
(`suites/README.md`). Fonts keep their own licences (`fonts/README.md`).
