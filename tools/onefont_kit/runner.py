"""Run one adapter over the cases and judge every answer.

Statuses of a case, a fixed set: `pass`; `fail` (a failure no deviation explains); `deviation` (a failure
the adapter's deviations list records); `unsupported` (the adapter lacks the operation or a capability the
case needs, or declined it); `stale` (a deviations entry that no longer matches what happens). A run fails
when any case is `fail` or `stale`.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

from . import cases as cases_mod
from . import deviations as deviations_mod
from . import ops, protocol
from .cases import Case, b64, text_fields

RESULT_FORMAT = "onefont-kit-results/1"
STATUSES = ("pass", "fail", "deviation", "unsupported", "stale")
PROGRESS_EVERY = 50000

_font_bytes: dict[str, bytes] = {}


def build(manifest: dict, directory: Path) -> None:
    cmd = manifest.get("build")
    if cmd:
        r = subprocess.run(cmd, cwd=directory)
        if r.returncode:
            raise protocol.AdapterError(f"build failed ({cmd}): exit {r.returncode}")


def request_payload(case: Case) -> dict:
    """The input fields of every request of a case (docs/adapter-protocol.md, Messages)."""
    payload: dict = {"input": b64(case.input)}
    if case.text is not None:
        payload.update(text_fields(case.text))
    if case.fonts:
        fonts = []
        for f in case.fonts:
            data = _font_bytes.get(f["path"])
            if data is None:
                data = _font_bytes[f["path"]] = (cases_mod.FONTS / f["path"]).read_bytes()
            fonts.append({"path": f["path"], "face": f["face"], "base64": b64(data)})
        payload["fonts"] = fonts
    return payload


def judge_case(case: Case, adapter: protocol.Adapter, handler, capabilities: set) -> tuple[str, str]:
    """(`pass` | `fail` | `unsupported`, detail)."""
    missing = [c for c in [case.op] + case.requires if c not in capabilities]
    if missing:
        return "unsupported", "adapter lacks " + ", ".join(missing)
    payload = request_payload(case)
    problems = []
    for k, args in enumerate(case.variants):
        rid = case.id if len(case.variants) == 1 else f"{case.id}@{k}"
        resp = adapter.run(rid, case.op, payload, args)
        status = resp.get("status")
        if status == "unsupported":
            return "unsupported", str(resp.get("reason", ""))
        if status == "crash":
            problems.append(f"crash: {resp.get('detail', '')}")
            continue
        why = handler.judge(case, resp, args)
        if why:
            label = "" if len(case.variants) == 1 else f"[{json.dumps(args, sort_keys=True)}] "
            problems.append(label + why)
    if problems:
        return "fail", "; ".join(problems)[:600]
    return "pass", ""


def run(adapter_dir: Path, cases: list[Case], suites_run: list[str], full: bool,
        log: Path | None = None, progress: bool = False) -> dict:
    manifest = protocol.load_manifest(adapter_dir)
    handlers = ops.handlers()
    for c in cases:
        if c.op not in handlers:
            raise cases_mod.CaseError(f"{c.id}: no handler for operation {c.op!r}")
    deviations = {e["case"]: e for e in deviations_mod.load(adapter_dir, manifest)}
    build(manifest, adapter_dir)
    adapter = protocol.Adapter(manifest, adapter_dir, log)
    hello = adapter.start()
    capabilities = set(hello.get("capabilities", []))
    counts: dict[str, dict[str, int]] = {}
    listed: list[dict] = []
    unsupported: dict[tuple, int] = {}
    started = time.time()
    try:
        for n, c in enumerate(cases, 1):
            status, detail = judge_case(c, adapter, handlers[c.op], capabilities)
            dev = deviations.pop(c.id, None)
            if dev:
                if status == "fail":
                    status = "deviation"
                else:
                    status, detail = "stale", f"listed as a deviation but the case is {status}"
            row = counts.setdefault(c.suite, {})
            row[status] = row.get(status, 0) + 1
            if status == "unsupported":
                key = (c.suite, c.op, detail)
                unsupported[key] = unsupported.get(key, 0) + 1
            elif status != "pass":
                r = {"id": c.id, "suite": c.suite, "op": c.op, "status": status}
                if detail:
                    r["detail"] = detail
                if dev:
                    r["category"], r["reason"] = dev["category"], dev["reason"]
                listed.append(r)
            if progress and n % PROGRESS_EVERY == 0:
                print(f"  {n}/{len(cases)} cases", file=sys.stderr, flush=True)
    finally:
        adapter.close()
    # In a full run, an entry that names no case is stale too.
    for e in deviations.values():
        if full and e["suite"] in suites_run:
            row = counts.setdefault(e["suite"], {})
            row["stale"] = row.get("stale", 0) + 1
            listed.append({"id": e["case"], "suite": e["suite"], "op": "", "status": "stale",
                           "detail": "the deviation names no case"})
    return {
        "format": RESULT_FORMAT,
        "adapter": {k: hello.get(k) for k in ("name", "version", "language", "capabilities", "info")},
        "suites": suites_run,
        "started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(started)),
        "seconds": round(time.time() - started, 1),
        "counts": counts,
        "cases": listed,
        "unsupported": [{"suite": s, "op": o, "reason": r, "count": n} for (s, o, r), n in sorted(unsupported.items())],
    }


def ok(results: dict) -> bool:
    return not any(c["status"] in ("fail", "stale") for c in results["cases"])
