#!/usr/bin/env python3
"""Provider router for delegated work (owner #625): a port of the devLLMex `rp route pick` (ADR-yk-0008, ADR-yk-0009).

  route.py pick --kind review-diff --author claude [--now ISO] [--limits-file PATH] [--attempts DIR]

pick() is pure and calls no provider. main() reads the llmlimits status through llm_limits.status(), which refreshes its own
cache file (~/.cache/singularity/llm-limits.json); with --limits-file nothing is written at all. Given the same inputs (profiles, author, limits snapshot, past
probes, now) it returns the same answer and the same inputs_sha256. Steps:
  1. base chain of the kind from route_profiles.yaml;
  2. skip links: llmlimits state out (llm_limits.py), links the caller blocks (a remembered Codex limit); low and short stay
     in the chain but block a lift (ADR-yk-0009, D2 of the Orchestrator);
  3. author independence (#626, #627): links of the author's model family keep their place in the chain, are reported in
     `same_family` (the review record is flagged) and are never lifted; nothing is skipped for it;
  4. reorder: a subscription link (Codex, agy Gemini; never a Claude-family one, ADR-yk-0009 2.2) whose weekly window is ahead of the even pace by
     route_limits.surplus_pace_pp (rule A) or almost unused (rule B) is lifted before the first non-subscription link, at
     most probation_max attempts of that link in a sliding 7 days (every attempt counts, also a failed or timed-out one); unknown limits keep the base order (ADR-yk-0009 2.2, 2.4, 2.5).
Not ported: Claude protection (2.3: no chain holds Claude the author), quality statistics (no verdict journal in this
project), the budget and path filters of rp.
"""
import argparse
import hashlib
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

try:
    from tools.development import llm_limits
except ImportError:  # run as a script from tools/development
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import llm_limits  # noqa: E402

PROFILES = Path(__file__).with_name("route_profiles.yaml")
ATTEMPTS = "codex_attempts.jsonl"  # tools/llm_worker/codex.py
PROBE_DAYS = 7
EPOCH = "1970-01-01"


class RouteError(ValueError):
    pass


def load_profiles(path=PROFILES):
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("kinds"), dict) or not isinstance(data.get("links"), dict):
        raise RouteError(f"{path}: kinds and links are required")
    return data


def _utc(text):
    at = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    return at if at.tzinfo else at.replace(tzinfo=timezone.utc)


def _minute(now):
    return now.astimezone(timezone.utc).replace(second=0, microsecond=0)


def attempts_dir_default():
    """Same directory as tools/llm_worker/config.LEDGER_DIR (not imported: the router stays free of llm_worker)."""
    import os
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "singularity-llm"


def probes_from_attempts(directory=None):
    """[{link, ts}] from the append-only attempt log of the second review (codex_attempts.jsonl): one probe per attempt,
    answered or not, so a lifted link that failed or timed out still uses up its slot. No provider field means codex."""
    out = []
    try:
        lines = (Path(directory or attempts_dir_default()) / ATTEMPTS).read_text(encoding="utf-8").splitlines()
    except OSError:
        return out
    for line in lines:
        try:
            rec = json.loads(line)
            out.append({"link": rec.get("provider") or "codex", "ts": _minute(_utc(rec["ts"])).isoformat()})
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
    return out


def _weekly(payload, spec, now):
    """(headroom, expected) of a subscription's weekly window, or None when unknown or unreadable (ADR-yk-0009 2: an
    unstarted window is (100, 0)). Advisory data may be malformed: that is "unknown", never an error."""
    prov = next((p for p in (payload or {}).get("providers", []) if isinstance(p, dict) and p.get("provider") == spec["provider"]), None)
    if not prov or not prov.get("ok") or prov.get("stale"):
        return None
    w = next((w for w in prov.get("windows", []) if isinstance(w, dict) and w.get("window") == spec["window"]), None)
    if not w or not w.get("ok", True) or w.get("used_pct") is None:
        return None
    try:
        used, reset = float(w["used_pct"]), w.get("resets_at")
        if reset is None or str(reset).startswith(EPOCH):
            return (100.0, 0.0) if used == 0 else None  # a started window without a reset time is unknown
        left_h = (_utc(reset) - now).total_seconds() / 3600
    except (ValueError, TypeError, OverflowError):
        return None
    if left_h <= 0:
        return None
    return 100.0 - used, min(100.0, 100.0 * left_h / spec["length_h"])


def link_model(link, profiles=None):
    return (profiles or load_profiles())["links"][link].get("model")


def same_family(link, author, profiles=None):
    """True when the link's model family is the author's. The author is a family name (claude) or a link."""
    links = (profiles or load_profiles())["links"]
    if link not in links:
        return False
    return links[link]["family"] == (links[author]["family"] if author in links else author)


def pick(kind, author, payload, now, profiles=None, probes=(), blocked=None):
    """Result dict: pick (link or None), chain_pos, order, skipped [{link, reason, resets_at}], reorder, same_family
    (links of the author's family), warnings, inputs_sha256. `payload` is the llmlimits status (None = unknown),
    `blocked` {link: reason} comes from the caller."""
    prof = profiles or load_profiles()
    spec = prof["kinds"].get(kind)
    if spec is None:
        raise RouteError(f"unknown kind {kind!r}")
    links = prof["links"]
    now = _minute(now)
    cmap = llm_limits.load_map()
    blocked = dict(sorted((blocked or {}).items()))
    states, skipped, warnings = {}, [], []
    for link in spec["chain"]:
        if link not in links or links[link]["consumer"] not in cmap:
            raise RouteError(f"link {link!r} has no entry in links or no llm_limits consumer")
        st = llm_limits.safe_state(payload, links[link]["consumer"], cmap, now)
        states[link] = {"state": st["state"], "headroom": st["headroom"], "resets_at": st["resets_at"]}
        reason = None
        if link in blocked:
            reason = blocked[link]
        elif st["state"] == llm_limits.OUT:
            reason = "limit_out"
        elif st["state"] == llm_limits.UNKNOWN:
            warnings.append(f"{link}: limits unknown ({st['reason']})")
        if reason:
            skipped.append({"link": link, "reason": reason, "resets_at": st["resets_at"] if reason.startswith("limit_") else None})
    gone = {s["link"] for s in skipped}
    order = [l for l in spec["chain"] if l not in gone]
    own = [l for l in spec["chain"] if spec.get("independent") and same_family(l, author, prof)]
    lim, reorder, weekly = prof.get("route_limits") or {}, [], {}
    since = now - timedelta(days=PROBE_DAYS)
    counts = {l: sum(1 for p in probes if p["link"] == l and since < _utc(p["ts"]) <= now) for l in spec["chain"]}  # ts <= now only
    subs = prof.get("subscriptions") or {}
    for link in [l for l in order if l in subs and l not in own and links[l]["family"] != "claude"]:
        if order.index(link) == 0 or states[link]["state"] != llm_limits.OK or counts[link] >= lim.get("probation_max", 3):
            continue
        w = weekly[link] = _weekly(payload, subs[link], now)
        if w is None:
            warnings.append(f"{link}: weekly window unknown or unreadable")
            continue
        ahead = w[0] - w[1] >= lim.get("surplus_pace_pp", 20)  # rule A
        idle = 100.0 - w[0] <= lim.get("idle_used_pct", 5) and w[0] >= lim.get("surplus_min_headroom", 15)  # rule B
        first = next((i for i, l in enumerate(order) if l not in subs), None)
        if (ahead or idle) and first is not None and first < order.index(link):
            reorder.append({"link": link, "from": order.index(link), "to": first, "reason": "surplus_pace" if ahead else "idle"})
            order.remove(link)
            order.insert(first, link)
    inputs = {"kind": kind, "author": author, "now": now.isoformat(), "profile": spec, "links": links, "route_limits": lim,
              "subscriptions": subs, "states": states,
              "weekly": {k: None if v is None else [repr(v[0]), repr(v[1])] for k, v in sorted(weekly.items())},  # exact: rule A compares them
              "probes_7d": counts, "blocked": blocked}
    digest = hashlib.sha256(json.dumps(inputs, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()
    return {"pick": order[0] if order else None, "chain_pos": spec["chain"].index(order[0]) if order else None, "order": order,
            "skipped": skipped, "reorder": reorder, "same_family": own, "warnings": warnings, "inputs_sha256": digest}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pick")
    p.add_argument("--kind", required=True)
    p.add_argument("--author", required=True, help="model family of the code author, e.g. claude")
    p.add_argument("--now", help="ISO time; default now, rounded to the minute")
    p.add_argument("--limits-file", type=Path, help="llmlimits status JSON instead of the service (repeatable runs)")
    p.add_argument("--attempts", type=Path, default=None, help="directory of codex_attempts.jsonl (default: the llm_worker ledger dir)")
    a = ap.parse_args(argv)
    now = _utc(a.now) if a.now else datetime.now(timezone.utc)
    payload = llm_limits.status(now, f"file:{a.limits_file}" if a.limits_file else None)
    try:
        res = pick(a.kind, a.author, payload, now, probes=probes_from_attempts(a.attempts))
    except RouteError as e:
        print(f"route: {e}", file=sys.stderr)
        return 2
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0 if res["pick"] else 3


if __name__ == "__main__":
    sys.exit(main())
