# onefont-go adapter

Runs the kit against onefont-go (`recursiveai.org/go/onefont`), the Go implementation, from a local checkout.

```
ONEFONT_GO_DIR=/path/to/onefont-go bin/kit run --adapter onefont-go [--suite shape]
```

`ONEFONT_GO_DIR` names the checkout; without it the kit skips this adapter. `build.sh` writes a `go.work` into
the artifacts directory (`KIT_GO_ARTIFACTS`, default `out/artifacts/onefont-go`) that puts the checkout and
this module in one workspace, then builds `adapter` there with the checkout's git revision in the hello's
`version`. Neither `go.mod` names the other, and this module has no third-party requirements. Go 1.24 or newer.

The host (`main.go`) reads requests, calls the registered operation, and writes the answer. An operation with
no registered handler is answered `unsupported`, so a suite whose operation is not written is reported as
unsupported, never as a failure.

## What it answers

| File | Operation | Library calls |
|---|---|---|
| `op_parse.go` | `parse` | `Parse`, face tables, names, metrics, `cmap`, advances, outlines (with `args.transform`), kerning, bounds, variation axes, named instances and instance values, style, table digests |
| `op_shape.go` | `shape` | `Shaper.Shape` and `Shaper.ShapeRuns`, with script, language, features, variations, forced and inferred script, runs and glyph origins |
| `op_bidi.go` | `bidi` | `Bidi.Resolve`: levels and visual order |
| `op_segment.go` | `segment` | `Segmenter` line, grapheme, word and sentence breaks, mandatory breaks and next-break queries |
| `op_property.go` | `property` | `JoiningTypeOf`, `IsEastAsianWide`, `IsSyllableScript` |
| `op_fallback.go` | `fallback` | `FallbackChain.AppendRuns` and `FallbackChain.ShapeRuns` |

The adapter declares the extra capabilities its operations carry (`parse-kerning`, `parse-bounds`,
`parse-transform`, `shape-forced-script`, `shape-inferred-script`, `shape-origins`, `shape-runs`, `shape-grapheme-clusters`, `shape-feature-ranges`,
`fallback-shape` and `fallback-emoji-presentation`). A `parse` font that is a WOFF or WOFF2 file is unpacked with `UnwrapWebFont` before it is parsed.

## Adding an operation

One new file, `op_<name>.go` (`op_parse.go`, `op_bidi.go`, `op_segment.go`, `op_shape.go`, `op_fallback.go`),
and no shared file changes. The answer's fields are in `docs/ops-<name>.md`.

```go
package main

import "recursiveai.org/go/onefont"

func init() { register("bidi", opBidi) }

// opBidi has the signature `func(req *request) (fields []byte, err error)`. It returns the members of the
// answer's JSON object, without braces and without "id" or "status" (the host adds them).
func opBidi(req *request) ([]byte, error) {
	var args struct{ Direction string `json:"direction"` }
	if err := req.decodeArgs(&args); err != nil {
		return nil, err
	}
	cps := req.codePoints()
	// ... call the library ...
	var w jw
	w.key("paragraph_level")
	w.int(0)
	w.raw(`,`)
	w.key("levels")
	w.raw(`[0,1]`)
	return w.b, nil
}
```

- **Text.** `req.codePoints()` is the case text as `[]int` code points, from `text` or from `codepoints` (which
  can hold surrogate code points that a Go string cannot). `utf8Text(cps)` gives UTF-8 bytes and `offsets`,
  where `offsets[i]` is the byte offset of code point `i` and the last entry is the length; a surrogate is
  written in its three-byte form. Return `unsupported("...")` when the library cannot be given such a text.
- **Fonts.** `req.Fonts` holds `{Path, Face, Data}` for each font in order; `Data` is the file's bytes. Never
  resolve `Path`; it is only a label. `req.Input` is the decoded binary input (empty when there is none).
- **Args.** `req.decodeArgs(&v)` decodes `args` into a struct or map.
- **Positions.** Every position in an answer is a code point index. A library that counts UTF-8 bytes converts
  with `byteToCodePoint(offsets)[byteOffset]` (build the map once per request); a break offset at the end of the
  text is `len(cps)`.
- **Statuses.** Return `nil` for `ok`; `unsupported("reason")` to decline the case; `&opError{category, message}`
  when the library refuses the input (`limit`, `syntax`, `other`, or a category the operation's page names);
  any other error, and any panic, is reported as `crash`, which always fails the case.
- **Writing JSON.** Use `jw` (`raw`, `key`, `str`, `int`, `bool`, `null`); it escapes surrogates as `\uD800`-style
  escapes where `encoding/json` would not.
- **Capabilities.** The hello lists the registered operation names. `capability("name")` declares an extra one
  an operation's page defines; declaring it claims every case that needs it will be judged.

Adapters answer, the kit judges: never read an expectation, never compare. Record failures in
`deviations.json` with `bin/kit deviations --adapter onefont-go ...`; do not edit its layout by hand.
Check with `gofmt -l .` and `GOWORK=off go vet ./...` in this directory.
