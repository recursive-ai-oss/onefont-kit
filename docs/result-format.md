# Result format

`bin/kit run` writes `out/results/<adapter>.json` and `out/results/<adapter>.md` (`KIT_OUT` moves `out/`).
The report is generated from the JSON.

## Statuses

A fixed set; every case ends in exactly one:

| Status | Meaning |
|---|---|
| `pass` | the answer equals the expectation |
| `fail` | it does not, and no deviation explains it |
| `deviation` | it does not, and the adapter's `deviations.json` lists the case |
| `unsupported` | the adapter lacks the operation or a capability the case needs, or declined it |
| `stale` | a deviations entry whose case passes, is unsupported, or no longer exists |

A run fails (exit status 1) when any case is `fail` or `stale`.

## The file

```json
{"format": "onefont-kit-results/1",
 "adapter": {"name": "onefont-csharp", "version": "1.4.0", "language": "csharp", "capabilities": ["bidi"]},
 "suites": ["bidi"], "started": "2026-12-01T00:00:00Z", "seconds": 17.3,
 "counts": {"bidi": {"pass": 582553}},
 "cases": [{"id": "...", "suite": "bidi", "op": "bidi", "status": "fail", "detail": "levels[1]: expected 1, got 2"}],
 "unsupported": [{"suite": "shape", "op": "shape", "reason": "adapter lacks shape", "count": 4200}]}
```

- `counts` is the number of cases per suite and status.
- `cases` lists every case that is not a `pass` or `unsupported`: `id`, `suite`, `op`, `status`, `detail`
  (what differed) and, for a `deviation`, its `category` and `reason`. Passes are only counted, because a
  suite has hundreds of thousands of them.
- `unsupported` groups the unsupported cases by suite, operation and reason, with a count.
