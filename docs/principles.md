# Principles

The rules every case, adapter and report in the kit follows.

- **The kit judges; adapters answer.** An adapter receives text, fonts and an operation and returns an
  answer in the operation's canonical form. It never sees an expectation and compares nothing. All
  comparison lives in the runner (`tools/onefont_kit/ops/`), so every library is judged by the same code.
- **Expectations follow the standards or recorded reference output, never a library's answer.** Sources are
  the OpenType and Unicode specifications (UAX #9, #14, #29), the Unicode conformance files, and recorded
  black-box output of a reference shaper at a pinned version. Each case's `refs` names its source and
  `provenance` the release or version.
- **A failing library is a result.** A case a library fails is listed in that adapter's `deviations.json`
  with a category and a reason, and reported as a bug against the library. A case is never edited,
  loosened, skipped or deleted to get green.
- **Comparison is full.** Every level and the whole visual order, every break position, every glyph with
  its id, cluster, advance and offsets. A narrower comparison is a named mode on the operation's page,
  never a silent default.
- **Cases survive byte for byte.** Text, fonts and expected output are files read in binary. Byte order
  marks, joiners, variation selectors, format characters, trailing white space and lone surrogates are
  kept. No editor or formatter normalises them, and no Unicode normalisation happens anywhere on the path.
- **Positions are code point indices.** Every position the kit sends or reads (levels, orders, clusters,
  break offsets, fallback runs) counts the case text's code points, so the contract is the same for a
  UTF-8, UTF-16 or UTF-32 library. An adapter converts from its native units.
- **Lists stay true.** A deviation that no longer matches what happens (the case passes, or does not
  exist) fails the run.
- **Reports are generated** from the results file, never written by hand.
- **Clean room.** Other font and text engines are studied only through specifications, public
  documentation and black-box output. Their source never enters the repository.

See [case-format.md](case-format.md), [adapter-protocol.md](adapter-protocol.md),
[result-format.md](result-format.md), [running.md](running.md) and [ops.md](ops.md).
