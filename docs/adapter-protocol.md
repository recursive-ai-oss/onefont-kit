# Adapter protocol

An adapter connects one library, in any language, to the kit. It is a small program that speaks JSON Lines on
standard input and output: one JSON object per line, UTF-8, no pretty printing. Standard error is kept in
`out/results/<adapter>.stderr.log` and otherwise ignored. One process serves a run, so start-up cost is paid
once. This is protocol 2.

The kit sends requests and judges answers. The adapter never sees an expectation and never compares
anything, so every library is judged by the same code.

## Manifest

`adapters/<name>/adapter.json`:

```json
{
  "format": "onefont-kit-adapter/1",
  "name": "onefont-csharp",
  "language": "csharp",
  "build": ["./build.sh"],
  "command": ["./run.sh"],
  "requires_env": [],
  "timeout_seconds": 20,
  "memory_limit_mb": 4096,
  "deviations": "deviations.json"
}
```

- `build` (optional) runs once in the adapter's directory before the run.
- `command` starts the adapter, in the adapter's directory.
- `timeout_seconds` is the time allowed for one request. An adapter that does not answer in time is killed,
  the request counts as a crash, and a fresh process serves the next one.
- `memory_limit_mb` (optional, POSIX) caps the adapter's address space.
- `deviations` names the list of known deviations (see below).
- `requires_env` (optional) lists environment variables that must be set and non-empty, for a library the
  kit cannot fetch itself (one that lives in a local checkout). When one is missing the adapter is
  *unavailable*: `bin/kit run` prints `SKIPPED, not available: ...` and succeeds.

The library under test is pinned to an exact version or revision in the adapter's own project and lock
file. The adapter reports it in its hello.

## Messages

Kit to adapter:

```json
{"type": "hello", "protocol": 2}
{"type": "run", "id": "unicode:BidiTest.txt#4@1", "op": "bidi", "input": "", "text": "A\u05d0", "args": {"direction": "ltr"}}
{"type": "bye"}
```

A `run` request has:

| Field | Meaning |
|---|---|
| `id` | echoed in the response; `<case id>@<k>` for the k-th variant of a case that has several |
| `op` | the operation ([ops.md](ops.md)) |
| `input` | base64 of the case's binary input; `""` when the operation takes none |
| `text` | the case text as a JSON string, present for a text operation whose text is all Unicode scalar values |
| `codepoints` | the case text as an array of integers, present instead of `text` when it holds a surrogate code point |
| `fonts` | for a font operation, the case's fonts in order: `{"path": "<under fonts/>", "face": <index>, "base64": "<font file>"}` |
| `args` | the operation's argument object (`docs/ops-<op>.md`) |

Exactly one of `text` and `codepoints` is present for a text operation. A large input is one long line, so
read lines whole. **Every position in a request or an answer is a code point index into the case text**, not a
UTF-8 byte offset or a UTF-16 unit; an adapter converts from its library's units.

Adapter to kit, first line:

```json
{"type": "hello", "protocol": 2, "name": "onefont-csharp", "version": "1.4.0", "language": "csharp",
 "capabilities": ["bidi"]}
```

then one response per `run`, with the same `id`:

| `status` | Fields |
|---|---|
| `ok` | the operation's fields |
| `error` | `error`: `{"category", "message"}`. The library refused the input. Categories: `limit`, `syntax`, `other`, or the ones the operation's page defines (`parse` has its own) |
| `unsupported` | `reason`: a short sentence. The adapter declines this case |
| `crash` | `detail`: a short sentence. The library failed with an exception outside its own error types. A defect in the library; the case fails and the adapter keeps serving |

An adapter answers every request and never exits on its own. It treats any input as hostile: a crash, a hang
or an unparseable line fails that request only.

## Writing an adapter

One file per operation, found by the adapter's own registry or reflection, so a new operation is a new file
and no shared file changes: the C# adapter finds every class implementing `IOperation`; a Go adapter keeps
a registry that each `op_<name>.go` fills from `init`. The host (`Program.cs`, `main.go`) only reads lines,
dispatches on `op`, writes the answer and builds the hello from the registered operations.

## Capabilities

The hello lists the operations the adapter implements (by operation name) and any extra capability an
operation's page names. A case needs its operation and its `requires`; if the adapter does not declare
them the case is not sent and is reported `unsupported`, which is neither a pass nor a failure. Declaring a
capability is a claim: every case needing it is then judged.

## Deviations

`deviations.json` lists the cases the library is known to fail:

```json
{"format": "onefont-kit-deviations/1", "entries": [
 {"case": "unicode:BidiTest.txt#4", "suite": "bidi", "category": "library-bug", "reason": "what the library does"}
,{"case": "...", "suite": "...", "category": "intended", "reason": "..."}
]}
```

- `category` is `library-bug` (the library differs from the standard or the reference) or `intended` (a
  documented, deliberate choice of the library). No other value exists.
- `reason` describes the library: what it does instead and, for `intended`, where it documents the choice.
- The kit writes the file in one canonical layout: entries sorted by suite then case id, one entry per line,
  a comma leading every line but the first, so adding an entry changes no other line. Two branches that each
  add entries merge as the union of their entries followed by `bin/kit deviations --adapter <name>`, which
  rewrites the file. Do not edit the layout by hand; a kit test fails when a file is not canonical.
  `bin/kit deviations --adapter <name> --from-results out/results/<name>.json --category <c> --reason <text>`
  also records every failure of that run, with that category and reason, and drops stale entries.

A failing case with an entry is a `deviation`. An entry whose case passes, is unsupported, or no longer
exists (in a full run) is `stale`, and a stale entry fails the run, so the list stays true.
