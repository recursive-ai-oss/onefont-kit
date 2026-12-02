# Running

Python 3.10 or newer, standard library only.

```
bin/kit run --adapter onefont-csharp [--suite bidi] [--filter <text in case id>]
bin/kit check [--suite bidi]      # load every case; each operation must have a handler
bin/kit test                      # the kit's own tests (unittest)
bin/kit extract [--check]         # regenerate (or verify) cases lifted into committed files
bin/kit deviations --adapter <name> [--from-results <file> --category <c> --reason <text>]
```

`--filter` runs a partial set of cases; stale-entry checks are then skipped for cases not selected.
`bin/kit run` exits 0 when no case is `fail` or `stale`.

## The C# adapter

Needs the .NET 10 SDK and nuget.org. `run` builds it first (`adapters/onefont-csharp/build.sh`) against the
exact package version in `adapters/onefont-csharp/Versions.props`, the one place the version is named, with
the restore locked to `packages.lock.json`. To move to another version, change `Versions.props` and build
once with `KIT_UPDATE_LOCK=1` to rewrite the lock file.

Environment: `KIT_DOTNET_ARTIFACTS` (build output, default `out/artifacts`), `DOTNET` (the `dotnet`
executable), `KIT_OUT` (results directory, default `out/`).

The full `bidi` suite is 582,553 cases (about 1.1 million requests) and takes under a minute and about
600 MB of memory.

## The Go adapter

Needs Go 1.24 or newer and a local checkout of onefont-go, which is not published as a module, so the
adapter reaches it through a generated `go.work`, never a `go.mod` requirement:

```
ONEFONT_GO_DIR=/path/to/onefont-go bin/kit run --adapter onefont-go
```

Without `ONEFONT_GO_DIR` the runner prints `SKIPPED, not available` and succeeds. `build.sh` builds into
`KIT_GO_ARTIFACTS` (default `out/artifacts/onefont-go`); the hello's `version` is the checkout's git revision.
An operation the adapter has not written yet is `unsupported`. `adapters/onefont-go/README.md` says how to
add one.

## Adding an adapter

Make `adapters/<name>/` with `adapter.json`, the program, and `deviations.json`
([adapter-protocol.md](adapter-protocol.md)). An adapter for a library in a local checkout names the
checkout's environment variable in `requires_env`, so a machine without it skips the adapter.

## Adding an operation or a source format

Each is a new file, so units that add suites do not edit shared ones:

1. `docs/ops-<name>.md`: the `args` and the canonical answer.
2. `tools/onefont_kit/ops/<name>.py` with `NAME` and `judge(case, response, args) -> None | str`. Found by
   listing the directory.
3. `tools/onefont_kit/sources/<format>.py` if the suite vendors an upstream file format
   ([case-format.md](case-format.md)), and the suite's directory under `suites/`.
4. In each adapter, one operation file (`BidiOperation.cs`, `op_bidi.go`).
5. Own tests in `tests/test_<name>.py`.
6. A row in the table of [ops.md](ops.md) and of `suites/README.md`.
