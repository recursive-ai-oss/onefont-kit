# Recording expectations

The `shape` suite's expectations are not typed in and not produced by a library under test. They are
HarfBuzz's output, recorded once, committed, and re-derivable.

| Tool | Version | Notes |
|---|---|---|
| `uharfbuzz` | 0.57.0 | prebuilt wheel, used as a black box |
| HarfBuzz | 15.0.0 | the version `uharfbuzz` 0.57.0 reports (`uharfbuzz.version_string()`) |
| CPython | 3.13 | the environment's interpreter |

Every recorded case names both versions in `provenance`. The runner does not need any of this: it reads the
committed files.

## Environment

Any virtual environment outside the repository will do:

```
uv venv --python 3.13 "$VENV"
uv pip install --python "$VENV/bin/python" uharfbuzz==0.57.0
```

## Commands

```
"$VENV/bin/python" tools/record/shape.py           # write suites/shape/*/*/ from the inputs files
"$VENV/bin/python" tools/record/shape.py --check   # re-derive, compare, report missing/extra/differing files
```

`KIT_RECORD_PYTHON=$VENV/bin/python bin/kit test` also runs the `check` as part of the kit's own tests; without
the variable that test is skipped and says so.

A `variations` object in a group's defaults or a case (axis tag to user-space value, as in
[variations.md](variations.md)) is set on a fresh HarfBuzz font for that case, so one case's coordinates never
reach another. The `parse` suite has its own recorder, `tools/record/parse.py` ([ops-parse.md](ops-parse.md),
Recording), which also uses fontTools 4.69.1; its `--check` runs in `bin/kit test` the same way.

## What a case is made from

`suites/shape/<group>/inputs.json` holds the inputs: defaults for the group (`font`, `direction`, `script`,
`language`, `features`, `refs`, `tags`, `revision`) and a list of cases, each with a `name`, a `text` (JSON
escapes for anything invisible) or `codepoints`, and any field it overrides. the recorder shapes every text
with HarfBuzz at the font's units per em, buffer direction and script as the case says, the language when it
has one, the features in order, and the default cluster level, then writes `case.json` and `text.txt`
beside it. A run is shaped as one buffer: the tool does no itemization and no normalization.

To add a case: add it to the group's `inputs.json`, run the recorder, read the new `case.json` and check the
expectation is what the spec or the reference should say. To re-record against another HarfBuzz: change the
pin in `tools/record/shape.py` and here, run the recorder, and review the diff of the expectations.

A new group is a new `suites/shape/<group>/inputs.json`.

## Seeds

Inputs come from the tests and test data of onefont-csharp at the revision the case's `provenance.revision`
names, and from cases written for the kit. The library's golden digests are not used: they are hashes of its
own output.

## The lookup fonts

The `lookups` group shapes with eight small synthetic fonts in `fonts/lookups/`, made for this suite and released
under CC0. `tools/fonts/make-lookup-fonts.py` writes each one: the glyph list, a character map, the `GDEF`, `GSUB`
and `GPOS` tables as TTX text (so each lookup type, subtable format and flag is stated rather than chosen by a
compiler), compiled with fontTools 4.69.1, which is used only as a black box. Timestamps are fixed, so a rebuild
gives the same bytes:

```
"$VENV/bin/python" tools/fonts/make-lookup-fonts.py           # write fonts/lookups/*.ttf
"$VENV/bin/python" tools/fonts/make-lookup-fonts.py --check   # rebuild in memory, report any difference
```

Each font's lookups are reached through features of their own (`ss01`, `ss02`, ...), so one case turns on one
lookup, and a case with no feature shows the nominal glyphs. The fonts' texts avoid two behaviours of the
reference that are not about lookups: a run whose direction is not its script's is reversed before shaping (so
right-to-left cases are written in Hebrew letters, which the fonts map to the glyphs of `a` to `g`), and a font with
marks and no `mark` feature gets marks placed from glyph extents (so such fonts carry a `mark` feature whose only
lookup never matches). To add a case, add it to `suites/shape/lookups/inputs.json` and run the shape recorder; to
add a lookup, edit the font script, rebuild, and update the SHA-256 in `fonts/SOURCE.md`.
