# `bidi`

The Unicode Bidirectional Algorithm (UAX #9) on one paragraph that is displayed as one line: resolved
paragraph level, the level of every character, and the visual order.

## Request

`text` or `codepoints`: the paragraph (the whole case text; a case never has a paragraph separator except as
its last character). `input` is empty.

`args`:

| Field | Values |
|---|---|
| `direction` | `auto`: the paragraph level comes from the first strong character, rules P2 and P3, left to right when there is none. `ltr`: the paragraph level is 0. `rtl`: the paragraph level is 1. |

The levels are for a single line holding the whole text: rule L1 (white space and isolate formatting
characters at the end of the line, and before a segment or paragraph separator, take the paragraph level)
and rule L2 (reordering) apply to that line. Rules L3 and L4 (combining marks, mirroring) are not part of
the answer.

## Answer

```json
{"status": "ok", "paragraph_level": 1, "levels": [1, "x", 2], "order": [2, 0]}
```

- `paragraph_level`: the resolved paragraph embedding level, an integer from 0 to 126.
- `levels`: one entry per code point of the text, in logical order. The level of the character after rule
  L1, an integer from 0 to 126, or the string `"x"` for a character that rule X9 removes (embedding and
  override controls LRE, RLE, LRO, RLO, PDF, and boundary neutrals BN). A removed character has no level;
  it is never given the level of a neighbour.
- `order`: the visual order, from left to right, of the characters that are shown: the logical indices of
  every character that is not `"x"`, each once, after rule L2. Removed characters are skipped.

A library with a different internal representation converts: a level marker becomes `"x"`, UTF-16 offsets
become code point indices.

## Comparison

All of it: `paragraph_level` (when the case states it), every entry of `levels` with its exact value or
`"x"`, and the whole of `order`. `BidiTest.txt` does not state the paragraph level, so a case read from it
compares only `levels` and `order`; the answer must still give a valid `paragraph_level`.

## Cases

`suites/bidi/unicode/` holds the Unicode Character Database 17.0.0 files, read as they are:

- `BidiCharacterTest.txt`: each line is a case; field 0 is the text, 1 the direction (0 `ltr`, 1 `rtl`, 2
  `auto`), 2 the paragraph level, 3 the levels (`x` for removed), 4 the order. Id `unicode:BidiCharacterTest.txt#<line>`.
- `BidiTest.txt`: each data line is a sequence of bidi classes with a bitset of directions (1 `auto`, 2 `ltr`,
  4 `rtl`); the `@Levels` and `@Reorder` lines before it give the expected levels and order. The line is one
  case, sent once per direction in the bitset (`<id>@<k>`, k counting the directions in the bitset in the order
  auto, ltr, rtl; a line with one direction is sent with the plain id). Id `unicode:BidiTest.txt#<line>`.

The file names classes, not characters, and any character of the class serves. The kit fixes one per class
so every library gets the same text, each checked against `DerivedBidiClass.txt` of the same release:

| Class | Code point | Class | Code point | Class | Code point |
|---|---|---|---|---|---|
| L | U+0041 | CS | U+002C | LRE | U+202A |
| R | U+05D0 | NSM | U+0300 | LRO | U+202D |
| AL | U+0627 | BN | U+00AD | RLE | U+202B |
| EN | U+0030 | B | U+2029 | RLO | U+202E |
| ES | U+002B | S | U+0009 | PDF | U+202C |
| ET | U+0024 | WS | U+0020 | LRI | U+2066 |
| AN | U+0660 | ON | U+0021 | RLI | U+2067 |
| | | | | FSI | U+2068 |
| | | | | PDI | U+2069 |

Paired brackets are not among the representatives, as the file requires; `BidiCharacterTest.txt` covers
rule N0.
