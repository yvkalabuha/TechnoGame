#!/usr/bin/env python3
"""SessionStart hook: print the facts a new session must start from (plain
stdout is added to the session context).

  1. the two latest entries of 'Сводка' in CURRENT_STATE.md (#598: the rest on request);
  2. 'Фокус' from development/PLAN.md: the current plan of work;
  3. live checks: CI on main, unpushed commits, dirty files, worktrees,
     owner question queue;
  4. the number of active tasks (the list: registry.py list, kb_db.py q items).

Never blocks and never fails: every probe is optional and time-limited.
"""
import json
import re
import subprocess

from _common import project_dir, read_input

SUMMARY_ENTRIES = 2
MAX_FOCUS = 10
# llm_limits answers within its request timeout (TIMEOUT_S = 1.5) plus the interpreter start (DEBT-0128 #2)
LLM_LIMITS_TIMEOUT_S = 3.0
TASK_ROW = re.compile(r"^- [A-Z]+-\d+ ")


def section(text: str, title: str) -> list[str]:
    m = re.search(rf"^## {re.escape(title)}\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    return [l for l in m.group(1).splitlines() if l.strip()] if m else []


def latest_entries(lines: list[str], n: int = SUMMARY_ENTRIES) -> list[str]:
    """The first n top-level bullets of a section (the newest on top), each with its indented lines."""
    out: list[str] = []
    count = 0
    for line in lines:
        if line.startswith("- "):
            count += 1
            if count > n:
                break
        if count:
            out.append(line)
    return out


def run(root, *cmd: str, timeout: float = 6.0) -> str | None:
    try:
        r = subprocess.run(list(cmd), cwd=root, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def checks(root) -> list[str]:
    out: list[str] = []
    ci = run(root, "gh", "run", "list", "--branch", "main", "--limit", "1",
             "--json", "conclusion,status,displayTitle,createdAt")
    if ci:
        try:
            runs = json.loads(ci)
        except ValueError:
            runs = []
        if runs:
            r = runs[0]
            state = r.get("conclusion") or r.get("status") or "?"
            mark = "OK" if state == "success" else "RED: fix before other work" if state == "failure" else state
            out.append(f"- CI main: {mark} ({r.get('createdAt', '')[:16]}, {r.get('displayTitle', '')[:60]})")
    ahead = run(root, "git", "rev-list", "--count", "origin/main..main")
    if ahead and ahead != "0":
        out.append(f"- Unpushed commits on main: {ahead}")
    dirty = run(root, "git", "status", "--porcelain")
    if dirty:
        out.append(f"- Uncommitted files in the main tree: {len(dirty.splitlines())}")
    wt = run(root, "git", "worktree", "list")
    if wt and len(wt.splitlines()) > 6:
        out.append(f"- Worktrees: {len(wt.splitlines()) - 1} (prune merged ones: tools/development/worktrees.py)")
    w = run(root, "python3", "tools/development/watch.py", "--brief", timeout=10.0)
    if w:
        out.append(f"- Watch: {w}")
    er = run(root, "python3", "tools/development/errors.py", "list", "--brief")
    if er:
        out.append(f"- Error catalogue: {er}")
    ap = run(root, "python3", "tools/development/autopilot.py", "status", "--brief")
    if ap:
        out.append(f"- {ap}")
    kb = run(root, "python3", "tools/development/kb_check.py", "check", "--brief", timeout=15.0)
    if kb:
        out.append(f"- Knowledge base: {kb}")
    lim = run(root, "python3", "tools/development/llm_limits.py", "--session", timeout=LLM_LIMITS_TIMEOUT_S)  # #606, cached, advisory
    if lim:
        out.append(f"- {lim}")
    q = root / "development" / "OPEN_QUESTIONS.md"
    if q.exists():
        n = len(re.findall(r"^\| Q\d+ ", q.read_text(encoding="utf-8"), re.M))
        if n:
            out.append(f"- Owner question queue: {n} (ask on request)")
    return out


def north_star(root) -> list[str]:
    """Owner #529: the short project idea and the automatic checkpoint, so compaction does not lose the thread."""
    out: list[str] = []
    try:
        ns = (root / "docs" / "vision" / "NORTH_STAR.md").read_text(encoding="utf-8").splitlines()
        out += ["North star (docs/vision/NORTH_STAR.md):"] + [l for l in ns if l.startswith("- ")]
    except OSError:
        pass
    cp = root / "development" / "handoff" / "auto-checkpoint.md"
    if cp.exists():
        out.append("Auto-checkpoint written before the last compaction: development/handoff/auto-checkpoint.md — read it first when continuing work.")
    return out


def main() -> None:
    data = read_input()
    root = project_dir(data)
    path = root / "CURRENT_STATE.md"
    if not path.exists():
        print("Project state: CURRENT_STATE.md not found.")
        return
    text = path.read_text(encoding="utf-8")
    lines = [f"Project state (latest {SUMMARY_ENTRIES} entries of 'Сводка' in CURRENT_STATE.md; read the file for more):"]
    lines += latest_entries(section(text, "Сводка"))
    plan = root / "development" / "PLAN.md"
    if plan.exists():
        focus = section(plan.read_text(encoding="utf-8"), "Фокус")[:MAX_FOCUS]
        if focus:
            lines += ["Plan focus (development/PLAN.md; rules: .claude/rules/orchestration.md):"] + focus
    live = checks(root)
    if live:
        lines += ["Checks:"] + live
    active = re.search(r"<!-- registry:active:start -->\n(.*?)<!-- registry:active:end -->", text, re.S)
    if active:
        rows = [l for l in active.group(1).splitlines() if TASK_ROW.match(l)]  # not "_нет активных задач_"
        lines.append(f"Active tasks: {len(rows)} (list: CURRENT_STATE.md or python3 tools/development/kb_db.py q items "
                     "status=IN_PROGRESS)")
    lines += north_star(root)
    print("\n".join(lines))


if __name__ == "__main__":
    main()
