# Operations

An operation is a verb the kit asks a library to perform, with a canonical answer the kit can compare.
One page per operation defines its `args`, its canonical answer and how the judge compares. The five
operations below are the family's contract; `bidi` is written in full, the others are sketches that their
own pages replace as each suite lands.

| Operation | Page | Suite |
|---|---|---|
| `bidi` | [ops-bidi.md](ops-bidi.md) | `bidi` |
| `parse` | sketch below | `parse` |
| `shape` | sketch below | `shape` |
| `segment` | sketch below | `segment` |
| `fallback` | sketch below | `fallback` |

A case that names an operation with no handler is a load error.

## Common to every operation

- **Positions are code point indices** into the case text, whatever the library counts in: levels and
  visual orders in `bidi`, break offsets in `segment`, clusters in `shape`, run bounds in `fallback`. An
  index `i` is the `i`-th code point; a break offset `i` is the boundary before it and `n` (the text's
  length in code points) is the end. A surrogate pair in a UTF-16 library counts once.
- **Text** travels as `text` (a JSON string) or, when it holds a surrogate code point, `codepoints` (an array
  of integers); see [adapter-protocol.md](adapter-protocol.md). **Fonts** travel as `fonts`, each with its
  corpus path, face index and bytes ([case-format.md](case-format.md)).
- Statuses: `ok` carries the operation's fields. `error` says the library refused the input, with
  `error: {"category", "message"}`; an operation's page says when an error is the expected answer.
  `unsupported` (`reason`) means the adapter declines the case. `crash` (`detail`) means the library
  failed with an exception outside its own error types, which is always a failure.
- Numbers are JSON integers; a judge rejects a float or a boolean where an integer is expected.

## Sketches

### `parse`

Input: one font (`fonts`, with its face index). Answer: a JSON summary of the face: the table tags it has;
`head`, `hhea`, `OS/2` and `post` metrics; selected `name` records; the `cmap` lookups for the code points
the case lists (`args`); and, for the glyph ids the case lists, advances and outlines as path commands
(`M`, `L`, `Q`, `C`, `Z`) in font units. Expectations come from the OpenType specification applied to the
bytes and from a reference shaper's black-box answers (nominal glyph, advances, extents, outlines). The
whole summary is compared.

### `shape`

Input: one font and a text, with `args` `direction` (`ltr`, `rtl`), `script` (ISO 15924), `language` (BCP 47)
and `features` (a list of feature settings in the reference shaper's `hb-shape` syntax such as `-liga`,
`smcp`, `ss01=2`). Answer: the glyph run in the form `hb-shape --no-glyph-names` prints: for each glyph, in the
shaper's output order, its glyph id, cluster, x advance, and x and y offsets, in font units at the font's
units per em with no scaling (a y advance only for vertical text), with clusters as code point indices
at the reference's default cluster level. Expectations are recorded from a pinned reference version.
Every glyph and every field is compared.

### `segment`

Input: a text and `args.kind`: `line`, `grapheme`, `word` or `sentence`. Answer: the break positions, as
code point offsets in increasing order, in the `÷` / `×` form of the Unicode test files (a boundary between
two characters, and at the start and end of the text as the algorithm defines). For `line`, a case can ask
that each position say whether it is a mandatory break or an allowed one. Expectations are the UCD
conformance files (UAX #14, #29) and the annexes' rules. All positions are compared.

### `fallback`

Input: a text and a font set in order (`fonts`). Answer: the runs the fallback rule assigns, as
`(start, end, font index)` triples of code point offsets that tile the text, each run one font chosen by
the rule the family documents (the first font with a glyph for the cluster's first character; characters no
font covers stay with the first; invisible characters stay with the preceding cluster). Expected coverage
is computed from a reference shaper's nominal-glyph answers, never from the library under test. Every run
is compared.
