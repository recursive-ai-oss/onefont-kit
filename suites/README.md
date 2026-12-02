# Suites

Cases for font and text libraries, one directory per suite. See `docs/case-format.md` for the layout.

| Suite | Operation | Contents |
|---|---|---|
| `bidi` | `bidi` | the Unicode 17.0.0 `BidiTest.txt` and `BidiCharacterTest.txt` (`unicode/`, vendored) |
| `segment` | `segment` | the Unicode 17.0.0 `LineBreakTest.txt`, `GraphemeBreakTest.txt`, `WordBreakTest.txt` and `SentenceBreakTest.txt` (`unicode/`, vendored) and our own cases (`own/`) |
| `property` | `property` | the Unicode 17.0.0 `ArabicShaping.txt`, `DerivedJoiningType.txt`, `EastAsianWidth.txt` and `Scripts.txt` (`unicode/`, vendored) |
| `shape` | `shape` | glyph runs recorded from HarfBuzz for Latin, Greek, Cyrillic, CJK, Arabic, Hebrew, Balinese, Javanese, Khmer, Myanmar, Thai, Lao, Tibetan, Syriac, N'Ko, Tai Tham, Batak, Cham, Kharoshthi, Sundanese, Chakma, Tirhuta, Grantha, Hangul and mixed-direction texts, the synthetic variable fonts' `FeatureVariations`, variation indices and CFF2 `vsindex`, and script control, run sequences and glyph origins (`control/`) (`<group>/`, generated from `<group>/inputs.json`) |
| `fallback` | `fallback` | our own cases (`own/`), generated from `recipe.json` by `tools/record/fallback.py` over the Noto subsets in `fonts/` |
| `parse` | `parse` | tables, metrics, names, cmap, advances and outlines of every font in `fonts/`, recorded from the font bytes (`own/`), and damaged fonts (`own/hostile/`), variable-font instances (`own/<font>/<instance>/`, including those of the synthetic fonts in `fonts/synthetic/`), and kerning, bounds and transformed outlines (`own/<font>/kerning*`, `bounds`, `transform-*`) |

## Licences

- Vendored Unicode files (`*/unicode/`) are unchanged copies under the Unicode License v3
  (`LICENSE-UNICODE` at the top of the repository), each directory holding a `SOURCE.md` with the URL,
  release and SHA-256 of every file.
- Our own cases (everything under a directory named `own/`, and the `shape` suite, whose texts are ours and whose
  expectations are recorded facts about a font and a text) are dedicated to the public domain under
  CC0 1.0: <https://creativecommons.org/publicdomain/zero/1.0/>.
- Fonts are excluded from that and keep their own licences, stated in `fonts/README.md`.
- The kit's code is `MIT OR Apache-2.0`.
