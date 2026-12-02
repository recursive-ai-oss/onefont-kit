# onefont-kit

A language-neutral conformance kit for font and text-shaping libraries: font parsing, OpenType shaping,
bidirectional text, text segmentation and font fallback. Cases are data; a small runner judges every
library by the same code; each library has a thin adapter that speaks JSON Lines.

```
bin/kit run --adapter onefont-csharp --suite bidi   # results and report in out/results/
bin/kit test                                        # the kit's own tests
```

- `docs/`: [principles](docs/principles.md), [case format](docs/case-format.md),
  [adapter protocol](docs/adapter-protocol.md), [result format](docs/result-format.md),
  [running](docs/running.md), and one page per operation ([ops](docs/ops.md)), and the [feature coverage map](docs/coverage.md).
- `suites/`: the cases. `bidi` (the Unicode 17.0.0 conformance files for UAX #9) and `parse`.
- `fonts/`: the shared font corpus that cases name by path .
- `adapters/`: one directory per library; `onefont-csharp` over the published NuGet package.
- `tools/onefont_kit/`: the runner (Python 3.10+, standard library only).

Licensed under either of MIT or Apache-2.0 at your option (`LICENSE-MIT`, `LICENSE-APACHE`). Our own cases
are CC0 (`suites/README.md`). Vendored Unicode data keeps the Unicode License v3 (`LICENSE-UNICODE`,
`SOURCE.md`). Fonts are not covered by the code or case licences: each keeps its own licence
(`fonts/README.md`). Copyright Recursive AI, LLC.
