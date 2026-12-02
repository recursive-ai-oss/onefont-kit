# Case format

A suite is a directory under `suites/`. It holds cases of two kinds.

## A case directory

`suites/<suite>/.../<name>/case.json` plus the files it names:

```json
{
 "id": "own:bidi/rtl-run-in-ltr-paragraph",
 "suite": "bidi",
 "origin": "spec",
 "refs": ["https://www.unicode.org/reports/tr9/#L2"],
 "tags": [],
 "requires": [],
 "provenance": {"note": "where the case comes from"},
 "operation": {"type": "bidi", "text": {"file": "text.txt"}, "args": {"direction": "auto"}},
 "expect": {"paragraph_level": 0, "levels": [0, 1, 1], "order": [0, 2, 1]}
}
```

- `id` is stable and path-shaped: `<source>:<path>` such as `own:shape/deva/reph-conjunct` or
  `unicode:BidiTest.txt#4`. Ids are unique across the repository.
- `origin` is one of `spec` (written from a clause of a standard), `unicode` (a Unicode conformance file),
  `harfbuzz` (recorded from the pinned reference shaper), `bug` (a regression found in a library), `own`.
- `refs` names the source of the expectation: a specification clause, a file. Required.
- `provenance` says where the case comes from: a release (`ucd`: `"17.0.0"`), a reference version, a
  source revision.
- `requires` lists capabilities beyond the operation that an adapter must declare.
- `operation.type` is the operation ([ops.md](ops.md)); `args` are its arguments; `variants` (optional)
  replaces `args` with a list of argument objects, each sent as its own request; all must pass.
- What `expect` holds is defined by the operation's page. A `{"file": ...}` anywhere in `expect` is read
  in binary and never normalised; in `args` it becomes `{"base64": ...}` in the request.

### Text

A text operation names its text in `operation` as one of:

- `"text": "<string>"`: a JSON string, taken as written;
- `"text": {"file": "text.txt"}`: a UTF-8 file, read in binary and decoded without removing a byte
  order mark, so U+FEFF, joiners, variation selectors, format characters and trailing white space survive;
- `"codepoints": [97, 55296]`: an array of integers in `0..10FFFF`, for a text a JSON string cannot hold
  faithfully (a lone surrogate, or two surrogates that would be read back as one astral character).

Use `codepoints` or a file when the text matters byte for byte; do not paste invisible characters into
`case.json`. Nothing normalises the text. The runner sends `text` when every code point is a Unicode
scalar value and `codepoints` otherwise ([adapter-protocol.md](adapter-protocol.md)).

### Fonts

A font is named by its path under the kit's `fonts/` directory and a face index (for a TrueType Collection;
0 for a single font):

```json
"fonts": [{"path": "NotoSans-Regular.ttf", "face": 0}, {"path": "NotoSans.ttc", "face": 2}]
```

The path is relative, uses `/`, and may not leave `fonts/`; loading a case whose font is not a file there
is an error. The runner reads the file and sends its path, face index and bytes; an adapter never resolves
paths. Operations that take several fonts (`fallback`) take them in this order.

Every font file in `fonts/` has an entry in `fonts/SOURCE.md` (upstream URL, copyright line, licence, SHA-256
and, for a subset, the recipe that made it) and its licence text beside it. Fonts enter the repository only
under the SIL OFL 1.1 or Apache 2.0. `fonts/README.md` says that fonts are excluded from the code and case
licences.

## A vendored source

A file named `source.json` or `<name>.source.json` names an upstream file format the kit reads directly, so
the vendored files stay unchanged and thousands of tests need not become thousands of directories. Every test
in the matching files is a case with the id `<prefix>:<file>#<line>`, the 1-based line of the test in the file.

```json
{"format": "bidi-test", "suite": "bidi", "prefix": "unicode", "origin": "unicode",
 "files": "BidiTest.txt", "refs": ["..."], "provenance": {"url": "...", "ucd": "17.0.0", "licence": "..."}}
```

A format is one module under `tools/onefont_kit/sources/`, found by listing the directory; it defines
`FORMAT` and `read(meta, base) -> [Case]`. No index file is generated: the line number is the identity.
The vendored directory holds a `SOURCE.md` with the URL, release, licence and SHA-256 of each file; a kit
test checks the hashes.

Formats so far: `bidi-test` and `bidi-character-test` ([ops-bidi.md](ops-bidi.md)).

### Extracted cases

When cases are lifted out of something that is not a test file (assertions in a library's tests, a
recording), they are committed as case directories, not extracted at load time. An `extract.json` beside the
source names a `format` whose module also defines `extract(meta, base) -> {path: bytes}`; the paths are
under the `out` directory (default `cases/`). `bin/kit extract` writes them and `bin/kit extract --check`
fails when a committed file differs, is missing or is extra, so the committed data is reproducible from its
source. Nothing uses this yet.

### Size

Vendored data is stored as it was fetched, uncompressed: a compressed copy would no longer be the upstream
file, and git compresses it in transit. The two bidi files are 15 MB together. A generated input larger
than 1 MB is not committed; the case holds the small recipe and a source reader expands it.
