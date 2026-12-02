# Fonts

The shared font corpus. A case names a font by its path under this directory and a face index
(`docs/case-format.md`).

**Fonts are not covered by the kit's code licence (`MIT OR Apache-2.0`) or its case licence (CC0).** Each font
keeps its own licence, recorded in `SOURCE.md` with its upstream, copyright line and SHA-256, and the licence
text sits beside the font. Only fonts under the SIL Open Font License 1.1 or the Apache License 2.0 are
accepted. A subset records the recipe that made it. A modified OFL font that has a Reserved Font Name is
renamed as the licence requires; fonts without one are preferred.

The `Noto*` files are subsets of Noto fonts (OFL 1.1), taken unchanged from onefont-csharp's test data; their recipes live in that repository's `tools/fonts/`.

`lookups/` holds the synthetic fonts of the `shape` suite's `lookups` group: a few mostly empty glyphs and hand-written `GSUB`, `GPOS` and `GDEF` tables, made by `tools/fonts/make-lookup-fonts.py`. They are our own work, dedicated to the public domain under CC0 1.0 (`lookups/CC0.txt`), unlike the Noto subsets, which stay under the OFL.

`hostile/` holds deliberately damaged copies of those subsets (truncated, edited, rewrapped) for the `parse` suite. They are not usable fonts; each is listed in `SOURCE.md` with its source and the recipe in `tools/record/hostile.py`, and they keep the licence of the font they come from.
