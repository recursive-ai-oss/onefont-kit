# Fonts

The shared font corpus. A case names a font by its path under this directory and a face index
(`docs/case-format.md`).

**Fonts are not covered by the kit's code licence (`MIT OR Apache-2.0`) or its case licence (CC0).** Each font
keeps its own licence, recorded in `SOURCE.md` with its upstream, copyright line and SHA-256, and the licence
text sits beside the font. Fonts someone else designed are accepted only under the SIL Open Font License 1.1 or the Apache License 2.0;
fonts made for this kit (`synthetic/`) are dedicated to the public domain under CC0 1.0. A subset records the recipe that made it. A modified OFL font that has a Reserved Font Name is
renamed as the licence requires; fonts without one are preferred.

The `Noto*` files are subsets of Noto fonts (OFL 1.1), taken unchanged from onefont-csharp's test data; their recipes live in that repository's `tools/fonts/`. The Syriac, N'Ko, Tai Tham, Batak, Cham, Kharoshthi, Sundanese, Chakma, Tirhuta, Grantha and Hangul subsets were made for this kit by `tools/fonts/make-script-fonts.py` from the upstream Noto fonts.

`lookups/` holds the synthetic fonts of the `shape` suite's `lookups` group: a few mostly empty glyphs and hand-written `GSUB`, `GPOS` and `GDEF` tables, made by `tools/fonts/make-lookup-fonts.py`. They are our own work, dedicated to the public domain under CC0 1.0 (`lookups/CC0.txt`), unlike the Noto subsets, which stay under the OFL.

`hostile/` holds deliberately damaged copies of those subsets (truncated, edited, rewrapped) for the `parse` suite. They are not usable fonts; each is listed in `SOURCE.md` with its source and the recipe in `tools/record/hostile.py`, and they keep the licence of the font they come from.

`synthetic/` holds small variable fonts made for the kit by `tools/record/synth.py`. They carry the tables and paths the Noto subsets leave unexercised: `FeatureVariations` in `GSUB` and `GPOS`, `MVAR` for every metric `parse` reports, `gvar` with intermediate regions and phantom points (with and without `HVAR`), variation indices in `GPOS` and `GDEF`, and CFF2 `vsindex`, private subroutines and both FDSelect formats. Their licence text is `synthetic/LICENSE-CC0.txt`.

`derived/` holds copies of `NotoSans-Subset-Regular.ttf` with one fact changed (style bits, name records, an empty table, no `OS/2` table) and a WOFF2 copy, for the `parse` suite's identity cases. Each is listed in `SOURCE.md`, made by `tools/record/identity.py`, and keeps the font's licence (SIL OFL 1.1; the original has no Reserved Font Name).

`robust/` holds the fonts of the robustness cases: hostile `GSUB`, `GPOS` and `GDEF` tables, outline-limit fonts and wide variable fonts. The `variable-*` files are byte edits of `NotoSans-Variable-Subset.ttf` and keep its OFL licence. The others are our own synthetic designs (squares for letters, tables assembled byte by byte by `tools/record/robust.py`) with no upstream font in them; they are dedicated to the public domain under CC0 1.0 (`robust/CC0.txt`). They are not usable fonts for text.

`colour/` holds a subset of Noto Color Emoji (bitmap glyphs only, no outlines) for the `fallback` suite's emoji presentation cases. It is not a `parse` subject.
