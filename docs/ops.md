# Operations

An operation is a verb the kit asks a library to perform, with a canonical answer the kit can compare.
One page per operation defines its `args`, its canonical answer and how the judge compares. The five
operations below are the family's contract; `bidi` is written in full, the others are sketches that their
own pages replace as each suite lands.

| Operation | Page | Suite |
|---|---|---|
| `bidi` | [ops-bidi.md](ops-bidi.md) | `bidi` |
| `parse` | [ops-parse.md](ops-parse.md) | `parse` |
| `shape` | sketch below | `shape` |
| `segment` | [ops-segment.md](ops-segment.md) | `segment` |
| `fallback` | [ops-fallback.md](ops-fallback.md) | `fallback` |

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

### `shape`

Input: one font and a text, with `args` `direction` (`ltr`, `rtl`), `script` (ISO 15924), `language` (BCP 47)
and `features` (a list of feature settings in the reference shaper's `hb-shape` syntax such as `-liga`,
`smcp`, `ss01=2`). Answer: the glyph run in the form `hb-shape --no-glyph-names` prints: for each glyph, in the
shaper's output order, its glyph id, cluster, x advance, and x and y offsets, in font units at the font's
units per em with no scaling (a y advance only for vertical text), with clusters as code point indices
at the reference's default cluster level. Expectations are recorded from a pinned reference version.
Every glyph and every field is compared.
