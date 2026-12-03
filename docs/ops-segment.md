# `segment`

Where a text breaks: line break opportunities (UAX #14) and grapheme cluster, word and sentence boundaries
(UAX #29), as code point indices.

## Request

`text` or `codepoints`: the text to segment (any text; it need not be one paragraph or one line).
`input` is empty and no font is sent.

`args`:

| Field | Values |
|---|---|
| `kind` | `line`: UAX #14 line break opportunities, default rules, no tailoring. `grapheme`: UAX #29 section 3, extended grapheme clusters. `word`: UAX #29 section 4, rules WB1 to WB999. `sentence`: UAX #29 section 5, rules SB1 to SB998. |
| `after` | Optional, `word` and `sentence`: ask for the next break after this index instead of the list. The index is a break of the text (`0`, `n` or a position in `breaks`); the answer for any other index is not specified and not tested. |
| `mandatory` | Optional, `line` only, `true` to ask which breaks are mandatory (see below). Absent means not asked. |
| `dictionary` | Optional, `line` only. `true` asks for dictionary line breaking: besides the rules of UAX #14, a break between the words of a run of Thai, Lao, Khmer or Burmese letters (class SA, which the annex leaves to a dictionary under LB1). Absent or `false` is the rules alone, which is what every Unicode conformance case asks for. |

The default rules are meant exactly: no locale tailoring, no abbreviation list for sentences, and the
Unicode release the vendored test files carry (17.0.0). A library on an older or newer Unicode release
fails the cases that differ; that is a result, not a kit defect.

## Answer

```json
{"status": "ok", "breaks": [2, 4, 7], "mandatory": [2, 7]}
```

- `breaks`: every break position, strictly increasing integers. A position `i` is the boundary just before
  code point `i`; `n`, the text's length in code points, is the boundary at the end. Positions count code
  points, so a surrogate pair in a UTF-16 library counts once and no break ever falls inside one.
- `mandatory` (only when the request set `args.mandatory`): the subset of `breaks` at which the line must
  end rather than may end: a break after a hard line break (BK, CR, LF, NL; rules LB4 and LB5). The end of
  the text is in it when the text ends with a hard line break, and is an allowed break otherwise (LB3
  makes the end a break, but nothing is forced there). Without the request, a library that knows the
  distinction may still leave `mandatory` out.

Which positions count:

| Kind | Start (`0`) | End (`n`) |
|---|---|---|
| `line` | never a break (LB2) | always a break (LB3) |
| `grapheme`, `word`, `sentence` | always a break (GB1, WB1, SB1) | always a break (GB2, WB2, SB2) |

So for non-empty text `grapheme`, `word` and `sentence` answers begin with `0` and end with `n`, and a
`line` answer ends with `n` and never contains `0`. An empty text is not tested.

A library whose API returns segment starts (a list that ends with `n`) or one flag per UTF-16 offset
converts to this list.

### Next break

With `args.after` set to `i` the answer is `{"status": "ok", "next": j}`, where `j` is the first break strictly
greater than `i` in the text's `breaks`, and `n` when `i` is `n` (a walk over the text stops at the end). A
library that has a call for the end of the segment starting at a boundary (the way a text is walked one
segment at a time) answers with it; one that has none may decline with `unsupported`. `grapheme` and `line`
are not asked.

## Comparison

All of it: every position of `breaks`, in order, and `mandatory` when the case states it. The judge
rejects a position that is not an integer, is outside `0..n` or is not greater than the one before. A
reason names the positions that are missing and the ones that should not be there.

The test files do not say which line breaks are mandatory, so only own cases state `mandatory`. For `next`
the one integer is compared.

## Cases

`suites/segment/unicode/` holds the Unicode Character Database 17.0.0 files, read as they are
(`break-test` format, one `*.source.json` per file, which names the `kind`):

- `LineBreakTest.txt` (UAX #14), `GraphemeBreakTest.txt`, `WordBreakTest.txt` and `SentenceBreakTest.txt`
  (UAX #29): each data line is one case. A line is code points in hexadecimal with `÷` (break) or `×`
  (no break) before the first, between each pair and after the last; the text is the code points and
  `breaks` is the index of each code point with a `÷` before it, plus `n` for a `÷` after the last. The `#`
  comment, which names the characters, their properties and the rule behind each mark, is not read. Id
  `unicode:<file>#<line>`, the 1-based line in the file.
- The files describe the default rules without tailoring. `LineBreakTest.txt` says in its header that its
  samples may change; the kit follows the vendored release, and the annex's rules govern anything the file
  does not cover.

- `unicode-next:<file>#<line>`: for `WordBreakTest.txt` and `SentenceBreakTest.txt`, the same lines asked as a
  walk: one request per break of the text (each position with a `÷`, from the start to the end), expecting the
  next break after it, derived from the file's own marks (`*-break-test-next.source.json`).

`suites/segment/own/` holds our own cases, which state `mandatory` where they ask for it. `line-mandatory/` has a
case for each hard break of rules LB4 and LB5 (BK as U+000B, U+000C, U+2028 and U+2029, CR, LF, CR LF, NL as
U+0085), for the end of a text that ends with one and one that does not, for a space before one, and for runs
of them.

`suites/segment/own/line-dictionary/` holds the dictionary cases (`dictionary: true`): short sentences in Thai, Lao, Khmer
and Burmese, written for the kit. Their expectations are the line break opportunities of Chrome for Testing 156.0.8078.47
used as a black box (a container of zero width, a break wherever a code point starts a new line), recorded by
`tools/record/linedict.py` and compared as whole lists like every other case. A browser finds the words with ICU's
dictionaries and its own method of choosing among the segmentations, which the annex does not specify, so a library with other
word lists or another method may differ on ambiguous compounds; those are recorded deviations, not a defect of the cases.
