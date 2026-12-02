"""The Markdown report, generated from a results file."""

from __future__ import annotations

from .runner import STATUSES

MAX_LISTED = 200


def render(results: dict) -> str:
    a = results["adapter"]
    out = [f"# {a['name']} {a.get('version') or ''}".rstrip(), "",
           f"Language: {a.get('language')}. Run {results['started']}, {results['seconds']} s.", "",
           "| Suite | Cases | " + " | ".join(STATUSES) + " |",
           "|---|---:|" + "---:|" * len(STATUSES)]
    for suite in sorted(results["counts"]):
        r = results["counts"][suite]
        out.append(f"| {suite} | {sum(r.values())} | " + " | ".join(str(r.get(c, 0)) for c in STATUSES) + " |")
    for status, title in (("fail", "Failures"), ("stale", "Stale deviation entries")):
        items = [c for c in results["cases"] if c["status"] == status]
        if items:
            out += ["", f"## {title} ({len(items)})", ""]
            out += [f"- `{c['id']}`: {c.get('detail', '')}" for c in items[:MAX_LISTED]]
            if len(items) > MAX_LISTED:
                out.append(f"- ... and {len(items) - MAX_LISTED} more")
    dev = [c for c in results["cases"] if c["status"] == "deviation"]
    if dev:
        cats: dict[str, int] = {}
        for c in dev:
            cats[c["category"]] = cats.get(c["category"], 0) + 1
        out += ["", f"## Deviations ({len(dev)})", ""]
        out += [f"- {k}: {v}" for k, v in sorted(cats.items())]
        out += [""] + [f"- `{c['id']}` ({c['category']}): {c['reason']}" for c in dev[:MAX_LISTED]]
        if len(dev) > MAX_LISTED:
            out.append(f"- ... and {len(dev) - MAX_LISTED} more (see deviations.json)")
    if results["unsupported"]:
        total = sum(u["count"] for u in results["unsupported"])
        out += ["", f"## Unsupported ({total})", ""]
        out += [f"- {u['count']} x {u['suite']}/{u['op']}: {u['reason']}" for u in results["unsupported"]]
    return "\n".join(out) + "\n"
