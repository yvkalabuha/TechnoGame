#!/usr/bin/env python3
"""Read-only review accounting for the router (TASK-0226): per executor and kind of work, from tools/llm_worker/runs.

Counts runs, findings by severity, confirmed and rejected marks (rejections by class), run time and tokens. Marks live in
the sidecar `<record>.confirm.json` (`confirmed`, `classes`); records and sidecars written before TASK-0226 have no
`run` or `classes` and are counted as "no time" and class "unclassified". Writes nothing.

  python3 tools/development/route_stats.py [--runs DIR] [--date YYYY-MM-DD] [--json]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from decimal import Decimal
from pathlib import Path

DEFAULT_RUNS = Path(__file__).resolve().parents[1] / "llm_worker" / "runs"
SEVERITY = ("high", "medium", "low")
CLASSES = ("false", "deferred", "accepted-risk", "out-of-scope", "unclassified")


def _load(path: Path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _findings(rec: dict) -> list:
    res = rec.get("result")
    if not isinstance(res, dict):
        return []
    fs = res.get("FINDINGS" if rec.get("kind") == "gate" else "findings")
    return [f for f in fs if isinstance(f, dict)] if isinstance(fs, list) else []


def _tokens(usage) -> int:
    if not isinstance(usage, dict):
        return 0
    if type(usage.get("total_tokens")) is int:
        return usage["total_tokens"]
    return sum(v for k, v in usage.items() if type(v) is int and k in ("prompt_tokens", "completion_tokens", "input_tokens", "output_tokens"))


def _row():
    return {"runs": 0, "findings": {k: 0 for k in SEVERITY}, "confirmed": 0, "rejected": {k: 0 for k in CLASSES},
            "unmarked": 0, "timed_runs": 0, "seconds": 0.0, "tokens": 0, "failed_over": 0, "usd": None}


def ledger_key(rec: dict):
    """The ledger key the run was booked under: the task id (review) or gate:<ID> (gate); None if unknown."""
    if rec.get("kind") == "gate":
        return "gate:" + "-".join(Path(str(rec.get("item", ""))).stem.split("-")[:2]) if rec.get("item") else None
    return str(rec["task"]) if rec.get("task") else None


def collect(runs_dir, costs=None) -> dict:
    """{(kind, provider): row} over review-*.json and gate-*.json; sidecars and -invalid records are not runs.
    `costs` is {ledger key: Decimal} (settled DeepSeek spend per key). The cost of a key is split evenly over its
    DeepSeek runs (provider name starts with "deepseek"), so a row's `usd` is an estimate; other providers keep None."""
    out: dict = {}
    keyed: list = []  # (row, key) of every DeepSeek run
    for p in sorted(Path(runs_dir).glob("*.json")):
        if p.name.endswith((".confirm.json", "-invalid.json")) or not p.name.startswith(("review-", "gate-")):
            continue
        rec = _load(p)
        if not rec or rec.get("kind") not in ("review", "gate") or not isinstance(rec.get("result"), dict):
            continue
        side = _load(p.with_name(p.name + ".confirm.json")) or {}
        marks = side.get("confirmed") if isinstance(side.get("confirmed"), dict) else {}
        classes = side.get("classes") if isinstance(side.get("classes"), dict) else {}
        prov = str(rec.get("provider") or "?")
        row = out.setdefault((rec["kind"], prov), _row())
        row["runs"] += 1
        if prov.startswith("deepseek") and costs is not None and ledger_key(rec) in costs:
            keyed.append((row, ledger_key(rec)))
        row["tokens"] += _tokens(rec.get("usage"))
        if rec.get("fallbacks"):
            row["failed_over"] += 1  # this run answered after another link failed or was skipped
        run = rec.get("run")
        if isinstance(run, dict) and isinstance(run.get("seconds"), (int, float)):
            row["timed_runs"] += 1
            row["seconds"] += run["seconds"]
        for n, f in enumerate(_findings(rec), 1):
            sev = f.get("severity") if f.get("severity") in SEVERITY else "low"
            row["findings"][sev] += 1
            m = marks.get(str(n))
            if m is True:
                row["confirmed"] += 1
            elif m is False:
                cls = classes.get(str(n))
                row["rejected"][cls if cls in CLASSES else "unclassified"] += 1
            else:
                row["unmarked"] += 1
    shares = {}
    for _, key in keyed:
        shares[key] = shares.get(key, 0) + 1
    for row, key in keyed:
        row["usd"] = (row["usd"] or Decimal(0)) + costs[key] / shares[key]
    return out


def ledger_costs(directory=None):
    """{key: Decimal} from the ledger's settled spend per task; None when the ledger is missing or unreadable."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    try:
        from tools.llm_worker import config
        from tools.llm_worker.ledger import Ledger
        summary = Ledger(directory or config.LEDGER_DIR).summary()
    except Exception:  # cost is optional: a missing or broken ledger leaves the column empty
        return None
    return dict(summary["by_task"]) if summary else None


def render(stats: dict, date: str) -> str:
    lines = [f"# Review accounting, snapshot {date}", "",
             "| kind | executor | runs | high/med/low | confirmed | rejected (" + "/".join(CLASSES) + ") | unmarked | avg s (timed runs) | tokens | est. USD |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for (kind, prov), r in sorted(stats.items()):
        f = r["findings"]
        usd = "-" if r["usd"] is None else f"{r['usd']:.4f}"
        avg = f"{r['seconds'] / r['timed_runs']:.0f} ({r['timed_runs']})" if r["timed_runs"] else "-"
        lines.append(f"| {kind} | {prov} | {r['runs']} | {f['high']}/{f['medium']}/{f['low']} | {r['confirmed']} | "
                     f"{'/'.join(str(r['rejected'][k]) for k in CLASSES)} | {r['unmarked']} | {avg} | {r['tokens']} | "
                     f"{usd} |")
    if not stats:
        lines.append("| - | no records | 0 | - | - | - | - | - | - |")
    lines += ["", "est. USD: DeepSeek spend from the ledger (settled entries) per task key (review: TASK id; gate: gate:<ID>), split "
              "evenly over that key's DeepSeek runs here. It also includes other DeepSeek calls booked under the same key "
              "(for example worker runs). Subscription executors (Codex, agy) show '-'."]
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--runs", type=Path, default=DEFAULT_RUNS)
    ap.add_argument("--date", default=dt.date.today().isoformat(), help="snapshot date in the heading")
    ap.add_argument("--ledger-dir", type=Path, default=None, help="LLM ledger directory (default: the worker's)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    stats = collect(a.runs, ledger_costs(a.ledger_dir))
    if a.json:
        print(json.dumps({"date": a.date, "rows": [{"kind": k, "provider": p, **r} for (k, p), r in sorted(stats.items())]}, indent=2, default=str))
    else:
        print(render(stats, a.date))
    return 0


if __name__ == "__main__":
    sys.exit(main())
