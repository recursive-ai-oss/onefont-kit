# Fonts

The shared font corpus. A case names a font by its path under this directory and a face index
(`docs/case-format.md`).

**Fonts are not covered by the kit's code licence (`MIT OR Apache-2.0`) or its case licence (CC0).** Each font
keeps its own licence, recorded in `SOURCE.md` with its upstream, copyright line and SHA-256, and the licence
text sits beside the font. Only fonts under the SIL Open Font License 1.1 or the Apache License 2.0 are
accepted. A subset records the recipe that made it. A modified OFL font that has a Reserved Font Name is
renamed as the licence requires; fonts without one are preferred.

The `Noto*` files are subsets of Noto fonts (OFL 1.1), taken unchanged from onefont-csharp's test data; their recipes live in that repository's `tools/fonts/`. The Syriac, N'Ko, Tai Tham, Batak, Cham, Kharoshthi, Sundanese, Chakma, Tirhuta, Grantha and Hangul subsets were made for this kit by `tools/fonts/make-script-fonts.py` from the upstream Noto fonts.

`hostile/` holds deliberately damaged copies of those subsets (truncated, edited, rewrapped) for the `parse` suite. They are not usable fonts; each is listed in `SOURCE.md` with its source and the recipe in `tools/record/hostile.py`, and they keep the licence of the font they come from.

`robust/` holds the fonts of the robustness cases: hostile `GSUB`, `GPOS` and `GDEF` tables, outline-limit fonts and wide variable fonts. The `variable-*` files are byte edits of `NotoSans-Variable-Subset.ttf` and keep its OFL licence. The others are our own synthetic designs (squares for letters, tables assembled byte by byte by `tools/record/robust.py`) with no upstream font in them; they are dedicated to the public domain under CC0 1.0 (`robust/CC0.txt`). They are not usable fonts for text.
