"""bin/kit: run | check | test | extract | deviations."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import unittest
from pathlib import Path

from . import cases as cases_mod
from . import deviations as deviations_mod
from . import ops, protocol, report, runner, sources
from .cases import ROOT


def _load(suites: list[str] | None):
    names = suites or cases_mod.suite_names()
    out = []
    for s in names:
        out += cases_mod.load_suite(s)
    return names, out


def _out_dir() -> Path:
    return Path(os.environ.get("KIT_OUT") or ROOT / "out")


def cmd_check(args) -> int:
    names, cs = _load(args.suite)
    handlers = ops.handlers()
    bad = [c.id for c in cs if c.op not in handlers]
    print(f"{len(cs)} cases in {', '.join(names)}")
    if bad:
        print(f"{len(bad)} cases name an operation with no handler, e.g. {bad[0]}", file=sys.stderr)
        return 1
    return 0


def cmd_run(args) -> int:
    adapter_dir = ROOT / "adapters" / args.adapter
    if not adapter_dir.is_dir():
        print(f"no adapter {args.adapter!r}", file=sys.stderr)
        return 2
    manifest = protocol.load_manifest(adapter_dir)
    miss = protocol.missing_env(manifest)
    if miss:
        print(f"SKIPPED, not available: set {', '.join(miss)}")
        return 0
    names, cs = _load(args.suite)
    if args.filter:
        cs = [c for c in cs if args.filter in c.id]
    out_dir = _out_dir()
    (out_dir / "results").mkdir(parents=True, exist_ok=True)
    log = out_dir / "results" / f"{args.adapter}.stderr.log"
    log.write_bytes(b"")
    results = runner.run(adapter_dir, cs, names, full=not args.filter, log=log, progress=True)
    (out_dir / "results" / f"{args.adapter}.json").write_text(
        json.dumps(results, indent=1) + "\n", encoding="utf-8")
    text = report.render(results)
    (out_dir / "results" / f"{args.adapter}.md").write_text(text, encoding="utf-8")
    print(text)
    return 0 if runner.ok(results) else 1


def cmd_test(args) -> int:
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"), top_level_dir=str(ROOT / "tests"))
    res = unittest.TextTestRunner(verbosity=1).run(suite)
    return 0 if res.wasSuccessful() else 1


def cmd_extract(args) -> int:
    """Write (or with --check, compare) the case files that `extract.json` sources generate."""
    drift = 0
    found = 0
    for name in args.suite or cases_mod.suite_names():
        for p in sorted((cases_mod.SUITES / name).rglob("extract.json")):
            found += 1
            base = p.parent
            out_rel = json.loads(p.read_text("utf-8")).get("out", "cases")
            owned = base / out_rel
            files = sources.extract(p)
            for rel in files:
                if Path(rel).parts[0] != out_rel or ".." in Path(rel).parts:
                    raise cases_mod.CaseError(f"{p}: generated path {rel!r} is outside {out_rel!r}")
            if args.check:
                have = {q.relative_to(base).as_posix() for q in owned.rglob("*") if q.is_file()} if owned.is_dir() else set()
                for rel in sorted(have | set(files)):
                    want = files.get(rel)
                    if want is None or rel not in have or (base / rel).read_bytes() != want:
                        print(f"differs: {cases_mod.where_of(base / rel)}", file=sys.stderr)
                        drift += 1
            else:
                shutil.rmtree(owned, ignore_errors=True)
                for rel, data in files.items():
                    (base / rel).parent.mkdir(parents=True, exist_ok=True)
                    (base / rel).write_bytes(data)
                print(f"{cases_mod.where_of(p)}: wrote {len(files)} files")
    if args.check:
        print(f"{found} extractors checked, {drift} files differ")
    return 1 if drift else 0


def cmd_deviations(args) -> int:
    """Rewrite an adapter's deviations.json in its canonical layout; with --from-results, first add an
    entry for every case that failed in that run (and drop the stale ones)."""
    adapter_dir = ROOT / "adapters" / args.adapter
    manifest = protocol.load_manifest(adapter_dir)
    name = manifest.get("deviations")
    if not name:
        print(f"{args.adapter} names no deviations file", file=sys.stderr)
        return 2
    path = adapter_dir / name
    entries = {e["case"]: e for e in deviations_mod.load(adapter_dir, manifest)}
    if args.from_results:
        if not (args.category and args.reason):
            print("--from-results needs --category and --reason", file=sys.stderr)
            return 2
        res = json.loads(Path(args.from_results).read_text("utf-8"))
        for c in res["cases"]:
            if c["status"] == "stale":
                entries.pop(c["id"], None)
            elif c["status"] == "fail":
                entries[c["id"]] = {"case": c["id"], "suite": c["suite"], "category": args.category,
                                    "reason": args.reason}
    deviations_mod.write(path, list(entries.values()))
    print(f"{path.relative_to(ROOT).as_posix()}: {len(entries)} entries")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="kit")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run an adapter over the suites")
    r.add_argument("--adapter", required=True)
    r.add_argument("--suite", action="append", help="suite to run (repeatable; default all)")
    r.add_argument("--filter", help="only cases whose id contains this text (partial run)")
    r.set_defaults(fn=cmd_run)
    c = sub.add_parser("check", help="load every case and check its operation has a handler")
    c.add_argument("--suite", action="append")
    c.set_defaults(fn=cmd_check)
    t = sub.add_parser("test", help="the kit's own tests")
    t.set_defaults(fn=cmd_test)
    x = sub.add_parser("extract", help="regenerate the case files that extract.json sources describe")
    x.add_argument("--suite", action="append")
    x.add_argument("--check", action="store_true", help="change nothing; fail if committed files differ")
    x.set_defaults(fn=cmd_extract)
    d = sub.add_parser("deviations", help="write an adapter's deviations.json canonically")
    d.add_argument("--adapter", required=True)
    d.add_argument("--from-results", help="a results file: record its failures")
    d.add_argument("--category", choices=sorted(deviations_mod.CATEGORIES))
    d.add_argument("--reason", help="what the library does instead (applies to every recorded failure)")
    d.set_defaults(fn=cmd_deviations)
    args = p.parse_args(argv)
    try:
        return args.fn(args)
    except (cases_mod.CaseError, protocol.AdapterError, deviations_mod.DeviationsError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
