#!/usr/bin/env python3
"""PreToolUse hook for Agent/Task (main session): an agent starts only on a committed task in a working status.

Owner #591, platform errors ERR-0002 and ERR-0006 (development/errors.yaml):
- The task the dispatch is about must be committed on main with status APPROVED, IN_PROGRESS or REVIEW, and its
  file in the main checkout must not differ from HEAD: an agent worktree is cut from the last commit, so an
  uncommitted task is not there.
- A task that already has a running agent (agents.jsonl: launched, no stop, younger than STALE_H) gets no
  second agent. Older records are treated as dead: watch.py redispatches after its --stop-hours (3).
  A deliberate redispatch puts "[redispatch]" in the description.
The task is the one named in the description, else the ones named as development/tasks/TASK-NNNN paths in the
prompt, else every TASK id in the prompt (same rule as tools/development/watch.py agent_task).
Read-only agent types are not checked. Any git error lets the dispatch through: only evidence blocks.

Owner #597: the prompt of an agent that writes code or data (FACTS_AGENTS) carries a "Факты:" block, the output of
`python3 tools/development/kb_check.py related "<topic>"` (FACT / DECISION lines) or the line
"Факты: нет связанных (kb_check related \"<topic>\")". "Нет связанных" counts only next to a trace of the search
(DEBT-0125 #3): the kb_check command with its topic, its own "nothing related found" line, or a kb_db.py pack header.
This is still a self-attestation; it only makes the search the easy path.
"""
import json
import re
import subprocess
import time

from _common import block, project_dir, read_input

OK_STATUS = {"APPROVED", "IN_PROGRESS", "REVIEW"}
READ_ONLY = {"reviewer", "critic", "advocate", "claude-code-guide", "Explore", "web-fetch"}
# Running agents of these types never hold a task: they review or research beside the agent that writes it.
NOT_OWNERS = READ_ONLY | {"ui-art-director", "research-scientist", "Plan"}
TASK_RE = re.compile(r"TASK-\d{4}")
FACTS_AGENTS = {"developer", "simulation-engineer", "test-engineer", "3d-modeler"}
FACTS_HEAD = re.compile(r"^[ \t>*-]*Факты\s*:(.*)$", re.M)
FACTS_LINE = re.compile(r"^[ \t>*-]*(?:FACT|DECISION)\s+\S", re.M)
FACTS_NONE = re.compile(r"нет\s+связанных|nothing related found", re.I)
FACTS_SEARCHED = re.compile(r"nothing related found in FACTS\.yaml|kb_check(?:\.py)?\s+related\s+\S|kb_db\.py\s+pack", re.I)


def has_facts_block(prompt: str) -> bool:
    """A 'Факты:' header followed (in the same paragraph) by FACT/DECISION lines, or saying there are none next to a
    trace of the search (FACTS_SEARCHED anywhere in the prompt)."""
    searched = bool(FACTS_SEARCHED.search(prompt))
    for m in FACTS_HEAD.finditer(prompt):
        if FACTS_NONE.search(m.group(1)) and searched:
            return True
        after = prompt[m.end():]
        para = re.split(r"\n[ \t]*\n", after.lstrip("\n"), maxsplit=1)[0]
        if FACTS_LINE.search(para) or (FACTS_NONE.search(para.split("\n", 1)[0]) and searched):
            return True
    return False
STALE_H = 3.0


def ordered(ids: list[str]) -> list[str]:
    return list(dict.fromkeys(ids))


def target_tasks(ti: dict) -> list[str]:
    named = ordered(TASK_RE.findall(ti.get("description") or ""))
    if named:
        return named
    prompt = ti.get("prompt") or ""
    paths = ordered(re.findall(r"development/tasks/(TASK-\d{4})", prompt))
    return paths or ordered(TASK_RE.findall(prompt))


def git(root, *args: str) -> tuple[int, str]:
    try:
        r = subprocess.run(["git", "-C", str(root), *args], text=True, capture_output=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return -1, ""
    return r.returncode, r.stdout


def task_status(text: str) -> str | None:
    """The status: field of the frontmatter as the registry reads it (YAML, quotes allowed), or None."""
    m = re.match(r"---\s*\n(.*?)\n---", text, re.S)
    if not m:
        return None
    try:
        import yaml
        meta = yaml.safe_load(m.group(1))
        st = meta.get("status") if isinstance(meta, dict) else None
    except Exception:  # no PyYAML or broken frontmatter: read the line itself
        line = re.search(r"^status:\s*([^#\n]*)", m.group(1), re.M)
        st = line.group(1).strip().strip("'\"") if line else None
    return str(st).strip() if st else None


def check_task(root, task: str) -> str | None:
    """None when the task may get an agent, else the reason."""
    rc, files = git(root, "ls-tree", "-r", "--name-only", "main", "--", "development/tasks")
    if rc != 0:
        return None
    path = next((f for f in files.splitlines() if f.startswith(f"development/tasks/{task}-")), None)
    if path is None:
        rc, local = git(root, "ls-files", "--others", "--", "development/tasks")
        if rc == 0 and any(f"/{task}-" in f for f in local.splitlines()):
            return f"{task} is not committed on main (the agent worktree will not have it): commit it first"
        return f"{task} has no task file on main: create and commit it first"
    rc, text = git(root, "show", f"main:{path}")
    if rc != 0:
        return None
    status = task_status(text)
    if status not in OK_STATUS:
        return f"{task} is {status or 'without a status'} on main; an agent needs APPROVED, IN_PROGRESS or REVIEW"
    # worktree.baseRef is "head": the agent worktree is cut from HEAD of the main checkout, which may lag main
    rc, _ = git(root, "cat-file", "-e", f"HEAD:{path}")
    if rc == 1 or rc == 128:
        return f"{task} is not in HEAD of {root} (the agent worktree is cut from HEAD): check out or merge main first"
    rc, dirty = git(root, "status", "--porcelain", "--", path)
    if rc == 0 and dirty.strip():
        return f"{task} has uncommitted changes ({path}): commit them first, the agent worktree is cut from the last commit"
    return None


def running_agents(root, tasks: set[str], now: float) -> list[str]:
    path = root / ".claude" / ".state" / "agents.jsonl"
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    launched: dict[str, dict] = {}
    stopped: set[str] = set()
    for line in lines:
        try:
            e = json.loads(line)
            t = float(e.get("t") or 0.0)
        except (ValueError, TypeError, AttributeError):
            continue  # a damaged line never blocks a dispatch
        e["t"] = t
        key = e.get("agent_id") or ""
        if not key:
            continue  # a start record (including this very dispatch) or a foreground agent
        if e.get("event") == "stop":
            stopped.add(key)
        elif e.get("event") == "launched":
            launched.setdefault(key, e)
    out = []
    for key, e in launched.items():
        age_h = (now - float(e.get("t") or 0.0)) / 3600.0
        if key in stopped or age_h > STALE_H or e.get("agent_type") in NOT_OWNERS:
            continue
        theirs = set(target_tasks({"description": e.get("description"), "prompt": " ".join(e.get("tasks") or [])}))
        both = sorted(theirs & tasks)
        if both:
            out.append(f"{key} ({e.get('agent_type', '?')}, {', '.join(both)}, started {age_h:.1f} h ago)")
    return out


def main() -> None:
    data = read_input()
    ti = data.get("tool_input") or {}
    agent = ti.get("subagent_type") or "general-purpose"
    if agent in READ_ONLY:
        return
    if agent in FACTS_AGENTS and not has_facts_block(ti.get("prompt") or ""):
        block(f"Blocked dispatch (#597): a {agent} prompt needs a 'Факты:' block. Run "
              "python3 tools/development/kb_check.py related \"<task topic>\" and paste its FACT/DECISION lines "
              "under a line 'Факты:', or write 'Факты: нет связанных (kb_check related \"<task topic>\")' when it "
              "finds nothing.")
    tasks = target_tasks(ti)
    if not tasks:
        return
    root = project_dir(data)
    for task in tasks:
        reason = check_task(root, task)
        if reason:
            block(f"Blocked dispatch (ERR-0002): {reason}. Name the task in the description to scope this check.")
    if "[redispatch]" in (ti.get("description") or ""):
        return
    busy = running_agents(root, set(tasks), time.time())
    if busy:
        block("Blocked dispatch (ERR-0006): the task already has a running agent: " + "; ".join(busy)
              + ". Wait for it or message it (SendMessage); if it is really dead, put [redispatch] in the description.")


if __name__ == "__main__":
    try:
        main()
    except Exception:  # fail open on an internal error; block() exits via SystemExit, so breaches still block
        pass
