"""The logic of the tools: typed parameters in, typed results out.

Existing scripts of tools/development do the work (called as subprocesses); this module
only builds their arguments from validated values, parses the JSON and cuts it to size.
"""

from __future__ import annotations

import re
from pathlib import Path, PurePosixPath
from typing import Any, Literal

from singularity_mcp.models import (
    CapacityResult, ConsumerLimit, Decision, DecisionsResult, Fact, FactsResult, Item,
    ItemResult, ItemsResult, LimitsResult, LockHolder,
)
from collections.abc import Callable

from singularity_mcp.runner import Runner, ToolFailure, parse_json

MAX_LIMIT = 100
FIELD_CAP = 1500        # characters kept per text field
FILE_CAP = 40_000       # characters of an item file
MAX_FILE_BYTES = 1 << 20  # larger files are not read at all
_WORD_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_. -]{0,59}$")
# Registry ids: TASK-0215, MS-M05, MS-M0, HYP-0001, EXP-0007, ADR-0024, RR-0001, ...
_ITEM_ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9]{0,9}(?:-[A-Za-z0-9]{1,16}){1,3}$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_REF_RE = re.compile(r"^(?:#?(\d{1,5})|(O-\d{1,5}))$", re.I)

KB = "tools/development/kb_db.py"
CAPACITY = "tools/development/capacity.py"
LIMITS = "tools/development/llm_limits.py"


def _word(name: str, value: str | None) -> str | None:
    if value is None or value == "":
        return None
    if not _WORD_RE.match(value):
        raise ToolFailure(f"bad {name}: letters, digits, space, '_', '-', '.' only (max 60)")
    return value


def _text(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    if len(value) > 200 or any(c in value for c in "\n\r\x00"):
        raise ToolFailure("bad text: one line, at most 200 characters")
    return value.strip()


def _limit(n: int) -> int:
    if not 1 <= n <= MAX_LIMIT:
        raise ToolFailure(f"limit must be 1..{MAX_LIMIT}")
    return n


class Service:
    def __init__(self, root: Path, runner: Runner, mask_text: Callable[[str], str]) -> None:
        self.root = root.resolve()
        self.run = runner
        self.mask_text = mask_text

    def _clip(self, v: Any) -> Any:
        """Mask first, then cut: a secret that straddles the cut must not stay partly visible."""
        if not isinstance(v, str):
            return v
        v = self.mask_text(v)
        return v[:FIELD_CAP] + "..." if len(v) > FIELD_CAP else v

    def _visible_match(self, row: dict[str, Any], query: str, fields: tuple[str, ...]) -> bool:
        """DEBT-0138: kb_db filters raw text. If the field the filter targets contains a secret, the row matches
        only if the query is still found in the masked field, so row counts cannot reveal a masked value."""
        strings = [row[f] for f in fields if isinstance(row.get(f), str)]
        masked = [self.mask_text(v) for v in strings]
        if masked == strings:
            return True
        needle = query.casefold()
        return any(needle in m.casefold() for m in masked)

    def _kb(self, table: str, filters: list[str], limit: int,
            match: tuple[str, tuple[str, ...]] | None = None) -> tuple[list[dict[str, Any]], bool]:
        """Rows of a kb_db table; one extra row is asked for to know whether the answer is cut.
        match: (the text filter that was sent, the fields it targets), checked against the masked fields."""
        argv = [KB, "q", table, *filters, f"limit={limit + 1}", "--json"]
        rows = parse_json(self.run(argv), "kb_db")
        if not isinstance(rows, list):
            raise ToolFailure("kb_db: unexpected output")
        dropped = False
        if match:
            kept = [r for r in rows if isinstance(r, dict) and self._visible_match(r, match[0], match[1])]
            dropped = len(kept) < len(rows)  # hidden rows may have filled the DB limit: the answer may be incomplete
            rows = kept
        return [{k: self._clip(v) for k, v in r.items()} for r in rows[:limit]], dropped or len(rows) > limit

    def items(self, type: str | None, status: str | None, agent: str | None,
              milestone: str | None, text: str | None, limit: int) -> ItemsResult:
        f: list[str] = []
        for key, val in (("type", type), ("status", status), ("agent", agent), ("milestone", milestone)):
            v = _word(key, val)
            if v:
                f.append(f"{key}={v}")
        t = _text(text)
        if t:
            f.append(f"text~{t}")
        rows, cut = self._kb("items", f, _limit(limit), (t, ("title",)) if t else None)
        return ItemsResult(items=[Item(**r) for r in rows], count=len(rows), truncated=cut)

    def item(self, id: str, include_text: bool) -> ItemResult:
        if not _ITEM_ID_RE.match(id):
            raise ToolFailure("bad id: expected like TASK-0215")
        rows, _ = self._kb("items", [f"id={id}"], 5)
        rows = [r for r in rows if str(r.get("id", "")).lower() == id.lower()]
        if not rows:
            raise ToolFailure(f"no item {id}")
        item = Item(**rows[0])
        if not include_text or not item.path:
            return ItemResult(item=item)
        body = self.read_repo_file(item.path)
        body = self.mask_text(body)
        return ItemResult(item=item, text=body[:FILE_CAP], text_truncated=len(body) > FILE_CAP)

    def read_repo_file(self, rel: str) -> str:
        """Read a file inside the repository; dot-components and symlink escapes are refused."""
        p = PurePosixPath(rel)
        if p.is_absolute() or any(part in ("..", "") or part.startswith(".") for part in p.parts):
            raise ToolFailure("refused: path is outside the readable part of the repository")
        full = (self.root / rel).resolve()
        try:
            inside = full.relative_to(self.root)
        except ValueError:
            raise ToolFailure("refused: path is outside the repository") from None
        if any(part.startswith(".") for part in inside.parts):
            raise ToolFailure("refused: dot-files and dot-directories are not readable")
        if not full.is_file():
            raise ToolFailure("no such file")
        if full.stat().st_size > MAX_FILE_BYTES:
            raise ToolFailure("refused: file is larger than 1 MiB")
        return full.read_text(encoding="utf-8", errors="replace")

    def facts(self, query: str | None, drift_only: bool, limit: int) -> FactsResult:
        n = _limit(limit)
        base = ["drift=true"] if drift_only else []
        q = _text(query)
        # Every query asks for the first rows by id, the same key as the final order, so a smaller
        # limit returns a prefix of a larger one.
        order = ["order=id"]
        if q is None:
            rows, cut = self._kb("facts", [*base, *order], n)
        else:
            # kb_db ANDs filters, so statement and keyword matches are two queries merged by id.
            a, cut_a = self._kb("facts", [*base, f"text~{q}", *order], n, (q, ("statement",)))
            b, cut_b = self._kb("facts", [*base, f"keywords~{q}", *order], n, (q, ("keywords",)))
            merged = {r["id"]: r for r in [*a, *b]}
            rows = [merged[k] for k in sorted(merged)]
            cut = cut_a or cut_b or len(rows) > n
            rows = rows[:n]
        return FactsResult(facts=[Fact(**r) for r in rows], count=len(rows), truncated=cut)

    def decisions(self, ref: str | None, text: str | None, since: str | None, limit: int) -> DecisionsResult:
        n = _limit(limit)
        if since is not None and not _DATE_RE.match(since):
            raise ToolFailure("bad since: expected YYYY-MM-DD")
        date_f = [f"since={since}"] if since else []
        t = None
        out: list[Decision] = []
        cut = False
        if ref and (text or since):
            raise ToolFailure("ref cannot be combined with text or since: use ref alone, or text/since without ref")
        if ref:
            m = _REF_RE.match(ref.strip())
            if not m:
                raise ToolFailure("bad ref: expected 622, #622 or O-113")
            if m.group(1):
                tables = [("decisions", [f"num={int(m.group(1))}"])]
            else:
                tables = [("orch", [f"id={m.group(2).upper()}"])]
        else:
            t = _text(text)
            f = date_f + ([f"text~{t}"] if t else [])
            tables = [("decisions", f), ("orch", f)]
        for table, f in tables:
            rows, c = self._kb(table, f, n, (t, ("text",)) if t else None)
            cut = cut or c
            for r in rows:
                if table == "decisions":
                    out.append(Decision(kind="log", id=f"#{r['num']}", date=r.get("date"), text=r.get("text"),
                                        source=r.get("source"), superseded_by=r.get("superseded_by"),
                                        file=r.get("file")))
                else:
                    out.append(Decision(kind="orch", id=r["id"], date=r.get("date"), text=r.get("text"),
                                        source=r.get("basis")))
        # Newest first. The sort is stable, so equal dates keep the order of kb_db (its own tie order),
        # which makes the top n of the union the same rows as the top n of each table.
        out.sort(key=lambda d: d.date or "", reverse=True)
        cut = cut or len(out) > n
        return DecisionsResult(decisions=out[:n], count=min(len(out), n), truncated=cut)

    def limits(self) -> LimitsResult:
        data = parse_json(self.run([LIMITS, "--json"]), "llm_limits")
        if not isinstance(data, dict):
            raise ToolFailure("llm_limits: unexpected output")
        return LimitsResult(consumers=[
            ConsumerLimit(consumer=k, state=v.get("state", "unknown"), headroom=v.get("headroom"),
                          resets_at=v.get("resets_at"), reason=v.get("reason"))
            for k, v in sorted(data.items())])

    def capacity(self) -> CapacityResult:
        d = parse_json(self.run([CAPACITY, "--json"]), "capacity")
        if not isinstance(d, dict):
            raise ToolFailure("capacity: unexpected output")
        locks = d.get("locks")
        holders = None if locks is None else [
            LockHolder(name=k, pid=v.get("pid"), since=v.get("since"), branch=v.get("branch"))  # never the command line: it may carry secrets
            for k, v in sorted(locks.items())]
        return CapacityResult(
            cores=d["cores"], load1=d["load1"], heavy=d["heavy"], test_runs=d["test_runs"],
            agent_slots_free=d["agent_slots_free"], autopilot_stopped=d["autopilot_stopped"],
            block_tests=d["block_tests"], locks=holders)
