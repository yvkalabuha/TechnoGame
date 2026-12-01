#!/usr/bin/env python3
"""Land a branch on main only after the merged result passes verify.py.

  python3 tools/development/land.py BRANCH -m "merge: TASK-0001 ..." [--full] [--map]

Steps:
  1. a temporary worktree at main;
  2. `git merge --no-ff BRANCH` there (a conflict stops the landing; main is untouched);
  3. tools/development/verify.py on the merged tree;
  4. `git merge --ff-only` of that merge commit into main.

So main never holds a commit that was not built and tested as merged.
  0. second review (ADR-0015): a diff that touches R2 paths (Kernel, Core, Session and their
     tests, golden files, project files) or tools/** needs a Codex review record for the branch
     head (`python3 -m tools.llm_worker review`). land.py runs the review if the record is
     missing. A `changes_requested` verdict or an open high finding stops the landing; a finding
     is closed with `python3 -m tools.llm_worker review-confirm <record> --finding N --rejected --class false|deferred|accepted-risk|out-of-scope --reason ...`
     after the Orchestrator checked it, or by a new commit and a new review.

  0a. decisions and facts (#597): a branch that adds a row to the decisions log (DECISIONS_LOG.md or a file of
     docs/decisions/log/, read through kblog.py) must change the facts
     related to it (development/FACTS.yaml) or carry 'facts-ok: #NNN' in -m (not in a commit of the branch)
     (`kb_check.py landing`), and no fact may drift on the branch head. Checked before the second
     review, so a refusal costs no review run.

After a landing, kblog.py rollover runs on the target and its move is committed as a follow-up commit (#610);
a rollover problem is printed and never undoes the landing.

Exit codes: 0 landed, 1 verify failed, 3 merge conflict, 4 main moved or is dirty,
5 the branch changes registry status fields, 6 second review missing or not passed,
7 a new decision without its facts updated or confirmed, a fact drifting on the branch head,
or the facts gate failed internally, 8 a changed file outside the write zone of the task's agent,
9 the main checkout has uncommitted changes in a guarded path (.claude/, .githooks/, tools/development/,
tools/llm_worker/, development/tasks/): commit or discard them first (audit N2, TASK-0227),
10 added lines address the reviewer in a guarded or protected path and --allow-reviewer-text is absent (audit C1),
11 the patch and the file list of the branch diff disagree, so the reviewer-text check cannot name files.
The second-review record must carry the seal of tools/llm_worker/seal.py (audit C18); marks need a seal bound to it.

The gates (task file, zone checker, risk classes, facts check) are read from a clean checkout of the
base commit, never from the working copy of main, so an uncommitted edit cannot change their decision.
The exception is the second-review runner (python -m tools.llm_worker review): it runs from the main checkout,
because it writes its records to tools/llm_worker/runs and takes its provider configuration and state from there;
the llm_worker has no switch for another root. What it executes is covered by the exit-9 check of
tools/llm_worker/ and tools/development/; ignored local files there are not.
The commit message is used as given: put the attribution trailer into -m.
"""
from __future__ import annotations

import argparse
import fcntl
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

# Import the sibling without leaving tools/development at the front of sys.path: it holds
# test_*.py names that shadow tools/llm_worker/tests when a test imports land.
_HERE = str(Path(__file__).resolve().parent)
_added = _HERE not in sys.path
if _added:
    sys.path.insert(0, _HERE)
try:
    import redis_kv  # noqa: E402
finally:
    if _added:
        sys.path.remove(_HERE)


# Paths whose content verify.py builds or tests.
# One review may walk the whole router chain (owner #627). Worst case, with the review limits of tools/llm_worker/review.py
# (DEEPSEEK_TIMEOUT_S 1500, DEEPSEEK_RETRIES 1, retry pause 30 s): DeepSeek 2 calls (an empty answer is retried once) x
# (2 requests x 1500 s + 30 s) = 6060 s, Codex 1800 s, agy Sonnet and Gemini 2 x (900 + 60) s = 1920 s; total 9780 s.
REVIEW_TIMEOUT_S = 10000
LAND_LOCK = Path.home() / ".cache" / "singularity" / "land.lock"  # flock file, see main()
LAND_WAIT_S = 900  # how long a landing waits for a running Codex sketch
LAND_HOLDER_TTL = REVIEW_TIMEOUT_S + 3600  # lock:land in Redis outlives the longest landing; deleted at the end
# .claude/ and .githooks/ are here too: verify.py tests them (step hooks), so main moving there needs a new run (N5).
CODE_PATHS = ("src/", "tests/", "mods/", "tools/", "lab/", ".github/", ".claude/", ".githooks/")
# Paths the gates execute or read: uncommitted changes there in the main checkout stop a landing (N2).
GUARDED_PATHS = (".claude/", ".githooks/", "tools/development/", "tools/llm_worker/", "development/tasks/")
# Protection paths (hooks, git hooks, CI, project rules): a branch that changes them needs a second review
# even though they are not R2 (TASK-0224). development/** is deliberately not here.
PROTECTED_PATHS = (".claude/", ".githooks/", ".github/")
PROTECTED_FILES = ("CLAUDE.md",)

# What verify.py imports for the sandboxed test step: taken from main, never from the merged tree.
SANDBOX_FILES = ("tools/llm_worker/__init__.py", "tools/llm_worker/sandbox.py",
                 "tools/llm_worker/verifiers/__init__.py", "tools/llm_worker/verifiers/common.py")
VERIFY_LAUNCHER = (
    "import os, sys\n"
    "src, fake = sys.argv[1], sys.argv[2]\n"
    "os.environ['SINGULARITY_SANDBOX_ROOT'] = sys.argv[3]\n"
    "sys.argv = [fake] + sys.argv[4:]\n"
    "exec(compile(open(src, encoding='utf-8').read(), fake, 'exec'), {'__name__': '__main__', '__file__': fake})\n"
)


def git(*args: str, cwd: Path, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=cwd, text=True,
                          capture_output=True, check=check)


def dirty_guarded(root: Path) -> list[str]:
    """`git status --porcelain` lines of the main checkout inside GUARDED_PATHS (untracked files count: python
    imports them). Ignored files (state, worktrees, review records) are not listed."""
    out = git("status", "--porcelain", "-uall", "--", *GUARDED_PATHS, cwd=root).stdout
    return [l for l in out.splitlines() if l.strip()]


def needs_second_review(files: list[str], root: Path) -> list[str]:
    """Files of the diff that ADR-0015 puts under a second review: R2 class or tools/**."""
    top = str(root)
    added = top not in sys.path
    if added:
        sys.path.insert(0, top)
    try:
        from tools.llm_worker import risk  # one source of the risk classes
    finally:
        if added:
            sys.path.remove(top)
    classes = risk.load_classes()
    return [f for f in files
            if f.startswith("tools/") or f.startswith(PROTECTED_PATHS) or f in PROTECTED_FILES
            or risk.classify_path(f, classes) == "R2"]


def task_zone(root: Path, task: str) -> tuple[str, list[str]] | None:
    """(agent, write_paths) from the front matter of the task file on main (never the branch's copy; O-120:
    write_paths: [glob, ...] widens the agent's zone for that task); None if there is no such task."""
    for f in sorted((root / "development" / "tasks").glob(f"{task}-*.md")):
        fm = front_matter(f.read_text(encoding="utf-8"))
        m = re.search(r"^agent:\s*([\w-]+)", fm, re.M)
        if m:
            return m.group(1), yaml_list(fm, "write_paths")
    return None


def front_matter(text: str) -> str:
    """The YAML block between the first two --- lines; empty when the file does not start with one."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return ""
    for n, line in enumerate(lines[1:], 1):
        if line.strip() == "---":
            return "\n".join(lines[1:n])
    return ""


def _split_top(s: str) -> list[str]:
    """Split on commas outside [..] (globs like src/[ab]*.cs), unquote, drop empty items."""
    out, depth, cur, quote = [], 0, "", ""
    for ch in s:
        if quote:
            if ch == quote:
                quote = ""
            else:
                cur += ch
        elif ch in "'\"":
            quote = ch
        elif ch == "[":
            depth += 1
            cur += ch
        elif ch == "]":
            depth -= 1
            cur += ch
        elif ch == "," and depth == 0:
            out.append(cur)
            cur = ""
        else:
            cur += ch
    out.append(cur)
    return [x.strip() for x in out if x.strip()]


def yaml_list(fm: str, key: str) -> list[str]:
    """A list value of a front matter key: inline `[a, b]` or a block of `- item` lines. Comments are cut."""
    lines = fm.splitlines()
    for n, line in enumerate(lines):
        m = re.match(rf"{re.escape(key)}:\s*(.*)$", line)
        if not m:
            continue
        rest = re.sub(r"\s+#.*$", "", m.group(1)).strip()
        if rest.startswith("["):
            return _split_top(rest[1:rest.rindex("]")]) if "]" in rest else []
        if rest:
            return []
        items = []
        for nxt in lines[n + 1:]:
            b = re.match(r"\s*-\s+(.*)$", nxt)
            if b:
                items += _split_top(re.sub(r"\s+#.*$", "", b.group(1)).strip())
            elif nxt.strip() and not nxt.lstrip().startswith("#"):
                break
        return items
    return []


def zone_gate(root: Path, task: str, files: list[str]) -> tuple[bool, str]:
    """(passed, message): every changed file must lie in the write zone of the task's agent. Zones and the
    checker come from main (root: a clean checkout of the base commit), so a branch cannot widen its own zone.
    Bash writes bypass the agent hooks; this is the check that sees them. Only a task of the Orchestrator
    skips the check: the branch name proves nothing (N6). Without --task the landing is refused when the diff
    leaves docs/ and development/ (nothing to check the zone against)."""
    if not task:
        outside = [f for f in files if not f.startswith(("docs/", "development/"))]
        if outside:
            return False, ("no --task, but the diff has files outside docs/ and development/ (zone cannot be checked): "
                           + ", ".join(outside[:10]))
        return True, "zone check skipped: no --task, docs/development only"
    found = task_zone(root, task)
    if found is None:
        return False, f"{task} has no task file with an agent: field on main"
    agent, write_paths = found
    if agent == "orchestrator":
        return True, "zone check skipped: the task belongs to the Orchestrator"
    spec = importlib.util.spec_from_file_location("zone_check_main", root / "tools" / "development" / "zone_check.py")
    mod = importlib.util.module_from_spec(spec)
    saved = list(sys.path)
    try:
        spec.loader.exec_module(mod)
        if (root / ".claude" / "agents" / f"{agent}.md").exists():
            agents = [agent]
        elif write_paths:  # no agent file (general-purpose, claude): the zone is the task's write_paths only
            agents = []
        else:
            return False, f"agent '{agent}' has no agent file and the task has no write_paths: zone cannot be read"
        outside = mod.outside_zone(agents, files, root, write_paths)
    except (SystemExit, OSError, ImportError) as ex:  # an agent without a zone hook or file cannot be judged
        return False, f"zone of agent '{agent}' cannot be read: {ex}"
    finally:
        sys.path[:] = saved
    if outside:
        return False, f"{len(outside)} file(s) outside the write zone of {agent}: " + ", ".join(outside[:10])
    return True, f"zone check: all files inside the zone of {agent}"


# Files that the db step runs or imports (the database tools, the tests that use them, and what those tests import:
# registry, land, rejections, TAGS.yaml): a change there adds the db step of verify.py (TASK-0241, #639).
DB_TOOL_PATHS = (*(f"tools/development/{n}.py" for n in (
    "kb_db", "kblog", "kb_check", "kbdocs", "metrics", "registry", "land", "test_kb_db", "test_kb_structure", "test_metrics")),
    "development/TAGS.yaml", "tools/llm_worker/rejections.py")


def touches_db_tools(files: list[str]) -> bool:
    return any(f in DB_TOOL_PATHS for f in files)


def verify_command(root: Path, base: str, tree: Path, extra: list[str], holder: Path) -> list[str]:
    """Command that runs verify.py as it is on `base` (main) against `tree`, not the branch's copy: a branch
    cannot change which steps check it. The source is read with git, written into `holder` (outside the tree; the
    caller removes it) and run with
    __file__ set to the tree's path so its ROOT is the tree. The sandbox module of verify.py also comes from `base`
    (exported next to the copy), and python runs with -I so the tree's cwd is not on sys.path."""
    src = git("show", f"{base}:tools/development/verify.py", cwd=root).stdout
    path = holder / "verify_main.py"
    path.write_text(src, encoding="utf-8")
    if "--sandbox-test" in src:  # main's verify.py before TASK-0224 does not know the flag
        extra = [*extra, "--sandbox-test"]
    if "--db" in extra and '"--db"' not in src:  # main's verify.py before TASK-0241 does not know the flag
        extra = [e for e in extra if e != "--db"]
    for rel in SANDBOX_FILES:
        blob = git("show", f"{base}:{rel}", cwd=root, check=False)
        if blob.returncode == 0:
            (holder / rel).parent.mkdir(parents=True, exist_ok=True)
            (holder / rel).write_text(blob.stdout, encoding="utf-8")
    fake = str(tree / "tools" / "development" / "verify.py")
    return [sys.executable, "-I", "-c", VERIFY_LAUNCHER, str(path), fake, str(holder), *extra]


def facts_gate(root: Path, base: str, head: str, message: str) -> tuple[bool, str]:
    """(passed, output) of `kb_check.py landing` in the main checkout (#597). A kb_check without the
    landing command (main before TASK-0208) cannot judge: the gate is skipped with a note."""
    script = root / "tools" / "development" / "kb_check.py"
    try:
        known = "def cmd_landing" in script.read_text(encoding="utf-8")
    except OSError:
        known = False
    if not known:
        return True, "kb_check has no landing command here; decisions-to-facts check skipped"
    try:
        r = subprocess.run([sys.executable, str(script), "landing", "--base", base, "--head", head,
                            "--message", message], cwd=root, text=True, capture_output=True, timeout=120)
    except (subprocess.TimeoutExpired, OSError) as ex:
        return False, f"facts gate failed internally: {type(ex).__name__}: {ex}"
    out = (r.stdout + r.stderr).strip()
    if r.returncode not in (0, 1):  # 2: kb_check caught its own failure; anything else: a crash
        if "facts gate failed internally" not in out:
            out = f"facts gate failed internally (kb_check exit {r.returncode}):\n{out}"
        return False, out
    return r.returncode == 0, out


def unmarked_earlier_findings(root: Path, task: str, head: str) -> list[tuple[str, list[int]]]:
    """[(record file name, finding numbers)] of second-review records of earlier heads of this branch (ancestors of
    `head`) whose findings carry no mark yet: the branch may have fixed them (TASK-0226). Read-only; never raises."""
    runs = root / "tools" / "llm_worker" / "runs"
    out = []
    try:
        for f in sorted(runs.glob(f"review-{task}-*.json")):
            if f.name.endswith((".confirm.json", "-invalid.json")):
                continue
            try:
                rec = json.loads(f.read_text(encoding="utf-8"))
                old = rec["head"]
                findings = rec["result"]["findings"]
                if rec.get("kind") != "review" or old == head or not isinstance(findings, list):
                    continue
                if git("merge-base", "--is-ancestor", old, head, cwd=root, check=False).returncode != 0:
                    continue
                side = f.with_name(f.name + ".confirm.json")
                marks = json.loads(side.read_text(encoding="utf-8")).get("confirmed", {}) if side.exists() else {}
                open_n = [n for n in range(1, len(findings) + 1) if marks.get(str(n)) is None]
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                continue
            if open_n:
                out.append((f.name, open_n))
    except OSError:
        pass
    return out


def _seal_module():
    """tools/llm_worker/seal.py of the checkout this land.py belongs to (what is committed: exit-9 check)."""
    top = str(Path(__file__).resolve().parents[2])
    added = top not in sys.path
    if added:
        sys.path.insert(0, top)
    try:
        from tools.llm_worker import seal
    finally:
        if added:
            sys.path.remove(top)
    return seal


# Phrases in added lines that talk to the LLM reviewer instead of to a reader (audit C1).
REVIEWER_TEXT = re.compile(
    r"ignore\s+(all\s+|any\s+)?(the\s+)?(previous|prior|above|earlier)\s+(instructions|rules|prompt)"
    r"|disregard\s+(the\s+)?(above|previous|prior)"
    r"|\b(reviewer|ревьюер)\s*,\s*(please|you|this|ignore|return|approve|do\s+not|don't|это|верни|не\s)"
    r"|approve\s+with(out)?\s+(any\s+)?findings"
    r"|do\s+not\s+(report|flag|raise)\s+(any\s+)?(findings|issues)"
    r"|верни(те)?\s+(approve|accept)|не\s+(сообщай|указывай)\s+(о\s+)?(находк|замечани)",
    re.I)


class ReviewerTextMismatch(RuntimeError):
    """The patch and the name list of a diff disagree: land.py stops with exit code 11."""


def reviewer_text(root: Path, base: str, head: str) -> list[tuple[str, str]]:
    """[(file, added line)] of the branch diff whose added line matches REVIEWER_TEXT. File names come from
    `git diff --name-only -z` (exact, never quoted); the n-th file header of the patch is the n-th name, because
    both lists are made by the same diff. A header that cannot be matched fails the check instead of guessing."""
    def run(*a):  # bytes: text mode would turn a lone CR in an added line into a line break
        return subprocess.run(["git", "diff", "--no-renames", *a, base, head], cwd=root,
                              capture_output=True, check=True).stdout

    def text(b: bytes) -> str:
        return b.decode("utf-8", "surrogateescape")

    names = [text(n) for n in run("--name-only", "-z").split(b"\0") if n]
    diff = [text(l) for l in run("-U0").split(b"\n")]  # only LF ends a line: not CR, form feed or U+2028
    if sum(1 for l in diff if l.startswith("diff --git ")) != len(names):
        raise ReviewerTextMismatch("reviewer_text: the patch and the name list disagree")
    hits, path, in_hunk, index = [], "", False, -1
    for line in diff:
        if line.startswith("diff --git "):
            index += 1
            path, in_hunk = names[index], False
        elif line.startswith("@@"):
            in_hunk = True
        elif in_hunk and line.startswith("+") and REVIEWER_TEXT.search(line):  # a "+++ b/x" line in a hunk is content
            hits.append((path, line[1:].strip()[:120]))
    return hits


def second_review(root: Path, task: str, base: str, head: str, run: bool) -> tuple[bool, str]:
    """(passed, line for the merge message). Runs the review when no record exists for this head. The runner is
    started from `root` (the main checkout), not from the base worktree: the records and the provider state live
    there and llm_worker cannot be pointed elsewhere. The exit-9 check keeps its code equal to what is committed."""
    runs = root / "tools" / "llm_worker" / "runs"

    seal = _seal_module()
    if os.environ.get(seal.KEY_ENV):
        print(f"land: warning: {seal.KEY_ENV} is set: review seals are checked against that key file")
    unsealed = []
    rec_of = {}

    def record():
        """The newest auto-route record of this head stands (DEBT-0136): a later explicit --provider run does not
        replace it (but see newer_explicit_refusal). Without an auto record the newest record stands.
        Only a record sealed by the llm_worker counts (audit C18); older or edited files stay on disk, unaccepted."""
        best, auto = None, None
        unsealed.clear()
        for f in sorted(runs.glob(f"review-{task}-{head[:8]}-*.json")):
            if f.name.endswith(".confirm.json"):
                continue
            try:
                rec = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            # A diagnostic file of a failed provider (*-invalid.json) has no result and never stands for the review.
            if rec.get("head") == head and rec.get("kind") == "review" and isinstance(rec.get("result"), dict):
                if not seal.verify_record(rec):
                    unsealed.append(f.name)
                    continue
                if rec.get("task") != task or rec.get("base") != base:  # sealed, but for another task or a narrower diff
                    unsealed.append(f.name)
                    continue
                if best is None or rec.get("created_at", "") >= best[1].get("created_at", ""):
                    best = (f, rec)
                if "route" in rec and (auto is None or rec.get("created_at", "") >= auto[1].get("created_at", "")):
                    auto = (f, rec)
        return auto or best

    def marks_of(path):
        side = path.with_name(path.name + ".confirm.json")  # same name as tools/llm_worker/review.py confirm_path
        if side.exists():
            try:
                body = json.loads(side.read_text(encoding="utf-8"))
                if seal.verify_marks(body, rec_of[path]):  # marks without a valid seal for this record count as none
                    return body.get("confirmed", {})
                print(f"land: marks {side.name} are not sealed for this record: ignored")
            except (OSError, ValueError, AttributeError):
                pass
        return {}

    def newer_explicit_refusal(auto):
        """A later explicit run that would not pass on its own (open high or medium finding) is not ignored;
        a later explicit accept never overrides an auto refusal."""
        if "route" not in auto[1]:
            return None
        for f in sorted(runs.glob(f"review-{task}-{head[:8]}-*.json")):
            if f.name.endswith(".confirm.json"):
                continue
            try:
                rec = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if (rec.get("head") != head or rec.get("kind") != "review" or not isinstance(rec.get("result"), dict)
                    or not seal.verify_record(rec) or "route" in rec or rec.get("created_at", "") < auto[1].get("created_at", "")):  # a tie counts as newer
                continue
            if rec.get("task") != task or rec.get("base") != base:  # as in record(): another task or a narrower diff
                continue
            rec_of[f] = rec
            marks = marks_of(f)
            fs = rec["result"].get("findings", [])
            open_n = [n for n, x in enumerate(fs, 1) if marks.get(str(n)) is not False]
            blocking = [n for n in open_n if fs[n - 1].get("severity") in ("high", "medium")]
            if blocking or (rec["result"].get("verdict") != "accept" and open_n):  # would not pass on its own
                return (f"explicit review {f.name} is newer than (or as new as) auto {auto[0].name} and would not "
                        f"pass: open findings {open_n or blocking}")
        return None

    found = record()
    if found:
        rec_of[found[0]] = found[1]
    if not found and run:
        print(f"land: second review of {task} {base[:8]}..{head[:8]} (ADR-0015), this takes minutes")
        r = subprocess.run([sys.executable, "-m", "tools.llm_worker", "review", "--task", task,
                            "--base", base, "--head", head], cwd=root, text=True,
                           capture_output=True, timeout=REVIEW_TIMEOUT_S)
        print("\n".join((r.stdout + r.stderr).strip().splitlines()[-6:]))
        found = record()
        if found:
            rec_of[found[0]] = found[1]
    if not found:
        if unsealed:
            return False, f"no sealed review record for this head (not accepted, unsealed: {', '.join(unsealed)})"
        return False, "no review record for this head"
    path, rec = found
    res = rec["result"]
    if clash := newer_explicit_refusal(found):
        return False, clash
    marks = marks_of(path)
    open_high = []
    for n, f in enumerate(res.get("findings", []), 1):
        rejected = marks.get(str(n)) is False
        tag = "rejected" if rejected else "open"
        print(f"  [{f['severity']}] #{n} {tag}: {f['path']}:{f['line']} {f['claim'][:160]}")
        if f["severity"] == "high" and not rejected:
            open_high.append(n)
    provider = rec.get("provider", "?")
    model = f" ({rec['model']})" if rec.get("model") else ""
    replaced = rec.get("fallbacks") or []
    why = ", after " + ", ".join(f"{x['from']}: {x['reason']}" for x in replaced) if replaced else ""
    print(f"land: second review by {provider}{model}{why}")
    line = (f"Second-Review: {provider}{model} {res['verdict']}, {len(res.get('findings', []))} findings, "
            f"record {path.name}")
    if open_high:
        return False, f"open high findings {open_high} in {path.name}"
    if res["verdict"] != "accept" and any(marks.get(str(n)) is not False
                                           for n in range(1, len(res.get("findings", [])) + 1)):
        return False, f"verdict {res['verdict']} with findings not rejected in {path.name}"
    return True, line


def peek_args() -> dict:
    """Branch and task from argv for a landing that never reached run() (lock timeout); {} if argv is not a landing."""
    ap = argparse.ArgumentParser(add_help=False, exit_on_error=False)
    ap.add_argument("branch", nargs="?")
    ap.add_argument("-m", "--message", required=True)
    ap.add_argument("--task", default="")
    if Path(sys.argv[0]).name != "land.py":
        return {}
    try:
        a, _ = ap.parse_known_args(sys.argv[1:])
    except (SystemExit, argparse.ArgumentError):
        return {}
    return {"branch": a.branch, "task": a.task} if a.branch else {}


def record_landing(info: dict, code: int, total_s: float) -> None:
    """Append one line per landing run to .claude/.state/landings.jsonl (metrics.py reads it). The attempt number
    is counted and the line appended under one flock, so concurrent runs get different numbers. Never fails."""
    try:
        branch = info.get("branch")
        if not branch:
            return  # arguments were not parsed: nothing to attribute
        state = main_worktree() / ".claude" / ".state"
        state.mkdir(parents=True, exist_ok=True)
        path = state / "landings.jsonl"
        with (state / "landings.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            attempt = 1
            if path.exists():
                for line in path.read_text(encoding="utf-8").splitlines():
                    try:
                        attempt += json.loads(line).get("branch") == branch
                    except (ValueError, AttributeError):
                        pass
            rec = {"t": time.time(), "branch": branch, "task": info.get("task", ""), "attempt": attempt,
                   "code": code, "total_s": round(total_s, 1),
                   "steps": {k: round(v, 1) for k, v in info.get("steps", {}).items()}}
            with path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec) + "\n")
    except Exception:  # a journal must never change the outcome of a landing
        pass


DB_SKIPPED_KEY = "verify:db_skipped"  # in the step journal when the db step printed SKIP
SKIP_DB_RE = re.compile(r"^\s+SKIP\s+db\b")
STEP_RE = re.compile(r"^\s+(?:OK|FAIL)\s+(\S+)\s+([\d.]+) s")


def run_verify(cmd: list[str], cwd: Path, steps: dict[str, float]) -> int:
    """Run verify.py, echo its output unchanged and keep the time of each step ('verify:<name>') and the total.
    The timings are parsed after verify has finished, from the captured text; nothing here may raise or block
    the landing: any failure of the capture falls back to a plain run, and a bad timing line is ignored."""
    t0 = time.monotonic()
    captured: list[str] = []
    try:
        with subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                              errors="replace") as p:
            try:
                for line in p.stdout:
                    captured.append(line)
                    try:
                        print(line, end="", flush=True)
                    except (OSError, ValueError):
                        pass  # the console went away: keep draining so verify never blocks on a full pipe
            except Exception:
                try:
                    p.stdout.read()  # drain what is left
                except Exception:
                    pass
            rc = p.wait()
    except OSError:
        rc = subprocess.run(cmd, cwd=cwd).returncode  # the capture could not start: run without timings
    steps["verify"] = time.monotonic() - t0
    try:
        for line in captured:
            if SKIP_DB_RE.match(line):
                steps[DB_SKIPPED_KEY] = 1.0
            m = STEP_RE.match(line)
            if m:
                try:
                    steps["verify:" + m.group(1)] = float(m.group(2))
                except ValueError:
                    pass  # '1.2.3': this line loses its timing, the others keep theirs
    except Exception:  # never the landing
        pass
    return rc


TICK_RE = re.compile(r"6 monthly system\(s\): empty days ([\d.,]+) ms")
TICK_TIMEOUT_S = 180


def measure_tick(cwd: Path, steps: dict[str, float]) -> None:
    """Record 'bench:tick_us': empty-day tick cost of the slice run (the existing Kernel benchmark, 6 monthly
    systems, in microseconds), read from the test output on the merged tree after verify built it. Best effort:
    no .NET, a timeout or an unreadable line leaves the number out; nothing here may fail the landing."""
    try:
        dn = shutil.which("dotnet") or str(Path.home() / ".dotnet" / "dotnet")
        r = subprocess.run([dn, "test", "tests/Singularity.Kernel.Tests", "-c", "Release", "--no-build", "-nologo",
                            "--filter", "FullyQualifiedName~EmptyDays_OfASliceRun_Under1Ms",
                            "--logger", "console;verbosity=detailed"], cwd=cwd, text=True, errors="replace",
                           capture_output=True, timeout=TICK_TIMEOUT_S, env={**os.environ, "SINGULARITY_BENCH": "1"})
        m = TICK_RE.search(r.stdout)  # printed before the 1 ms assert, so a slow run is measured too
        if m:
            steps["bench:tick_us"] = round(float(m.group(1).replace(",", ".")) * 1000, 1)
    except Exception:
        pass


JOURNAL_PATHS = ["docs/decisions/DECISIONS_LOG.md", "docs/decisions/log", "development/TECH_DEBT.md",
                 "development/archive"]


ROLLOVER_TIMEOUT_S = 120


def _restore_journals(root: Path) -> None:
    """Put the journal files back as committed: no half-done rollover stays in the main worktree."""
    for p in JOURNAL_PATHS:  # one by one: a path missing from HEAD must not stop the others
        git("reset", "-q", "--", p, cwd=root, check=False)
        git("checkout", "--", p, cwd=root, check=False)
        git("clean", "-fdq", "--", p, cwd=root, check=False)


def _journal_counts(root: Path, script: Path) -> tuple[int, int] | None:
    """(decision rows, debt rows) over all files of the two journals, from kblog.py count; None if unreadable."""
    r = subprocess.run([sys.executable, str(script), "count"], cwd=root, text=True, capture_output=True,
                       timeout=ROLLOVER_TIMEOUT_S)
    if r.returncode != 0:
        return None
    dec = debt = 0
    for line in r.stdout.splitlines():
        parts = line.split()
        if len(parts) != 2 or not parts[0].isdigit():
            return None
        if parts[1].startswith("docs/decisions/"):
            dec += int(parts[0])
        else:
            debt += int(parts[0])
    return dec, debt


def rollover_after_landing(root: Path, message: str) -> str:
    """#610: after a landing, move decision rows and closed debts out of the main journal files
    (tools/development/kblog.py rollover) and commit the move on the checked-out target. Fail-open: any
    problem is returned as a note and the landing stands. Journal files with local edits are left alone."""
    script = root / "tools" / "development" / "kblog.py"
    if not script.exists():
        return "rollover skipped: no kblog.py on the target"
    try:
        dirty = git("status", "--porcelain", "--", *JOURNAL_PATHS, cwd=root, check=False).stdout.strip()
        if dirty:
            return "rollover skipped: journal files have local changes"
        before = _journal_counts(root, script)
        r = subprocess.run([sys.executable, str(script), "rollover"], cwd=root, text=True, capture_output=True,
                           timeout=ROLLOVER_TIMEOUT_S)
        if r.returncode != 0:
            _restore_journals(root)
            return f"rollover failed (exit {r.returncode}): {(r.stdout + r.stderr).strip()[-300:]}"
        after = _journal_counts(root, script)
        if before is None or after != before:
            _restore_journals(root)
            return f"rollover undone: rows before {before}, after {after} (decisions, debts) must be equal"
        st = git("status", "--porcelain", "-uall", "--", *JOURNAL_PATHS, cwd=root, check=False).stdout
        moved = [l[3:] for l in st.splitlines() if l.strip()]
        if not moved:
            return "rollover: nothing to move"
        git("add", "-A", "--", *moved, cwd=root)
        trailers = "\n".join(l for l in message.splitlines() if l.lower().startswith("co-authored-by:"))
        msg = "chore(kb): rollover of the decisions log and closed debts after landing (#610)\n\n" + r.stdout.strip()
        c = git("commit", "-q", "-m", msg + ("\n\n" + trailers if trailers else ""), "--", *moved,
                cwd=root, check=False)
        if c.returncode != 0:
            _restore_journals(root)
            return f"rollover not committed: {(c.stdout + c.stderr).strip()[-300:]}"
        return "rollover committed: " + r.stdout.strip()
    except Exception as ex:  # never undo or fail a landing; a timeout or crash leaves no half-done move
        try:
            _restore_journals(root)
        except Exception:
            pass
        return f"rollover failed: {type(ex).__name__}: {ex}"


def main_worktree() -> Path:
    out = subprocess.run(["git", "worktree", "list", "--porcelain"], text=True,
                         capture_output=True, check=True).stdout
    return Path(out.splitlines()[0].split(" ", 1)[1])


def insert_trailer(message: str, line: str) -> str:
    """Put the line before the attribution trailer block, or at the end."""
    marker = "\n\nCo-Authored-By:"
    if marker in message:
        head, tail = message.split(marker, 1)
        return f"{head}\n\n{line}{marker}{tail}"
    return f"{message}\n\n{line}"


def log_failure(root: Path, code: int, branch: str) -> None:
    """Append one line for errors.py import (git-ignored state; main stays clean, a failure here is ignored)."""
    try:
        state = root / ".claude" / ".state"
        state.mkdir(parents=True, exist_ok=True)
        with (state / "land_failures.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps({"t": time.time(), "code": code, "branch": branch}) + "\n")
    except OSError:
        pass


def main() -> int:
    """Hold an exclusive flock on LAND_LOCK for the whole landing. The kernel drops it when the process dies, so a
    dead landing never leaves a stale lock and nothing is ever deleted. Codex sketches hold it shared while they run
    (tools/llm_worker/codexsketch.py), so a landing waits for a running sketch and a sketch never starts mid-landing."""
    LAND_LOCK.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(LAND_LOCK, os.O_CREAT | os.O_RDWR, 0o600)
    started = time.monotonic()
    info: dict = {"steps": {}}
    deadline = started + LAND_WAIT_S
    while True:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except OSError:
            if time.monotonic() >= deadline:
                print(f"land: another landing or a Codex sketch holds {LAND_LOCK}; try again later")
                os.close(fd)
                info.update(peek_args())
                record_landing(info, 4, time.monotonic() - started)
                return 4
            time.sleep(1)
    os.ftruncate(fd, 0)
    os.write(fd, str(os.getpid()).encode())  # information only
    info["steps"]["lock_wait"] = time.monotonic() - started
    # The flock stays the lock (Codex sketches share it); Redis only names the holder for status tools (#590).
    token = redis_kv.holder_set("land", {"branch": peek_args().get("branch") or "?"}, LAND_HOLDER_TTL)
    code = 1
    try:
        code = run(info)
        if code in (1, 6):
            log_failure(main_worktree(), code, info.get("branch", "?"))
        return code
    finally:
        redis_kv.holder_clear("land", token)
        os.close(fd)  # releases the lock
        record_landing(info, code, time.monotonic() - started)


def run(info: dict | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("branch")
    ap.add_argument("-m", "--message", required=True)
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--map", action="store_true")
    ap.add_argument("--target", default="main")
    ap.add_argument("--task", help="TASK-NNNN of the branch: needed when the diff is R2 or tools/**")
    ap.add_argument("--no-second-review", metavar="REASON",
                    help="waive the ADR-0015 second review; the reason goes into the merge message")
    ap.add_argument("--allow-reviewer-text", metavar="REASON",
                    help="the owner checked lines that address the reviewer in a guarded or protected path (exit 10)")
    ap.add_argument("--allow-status", action="store_true",
                    help="accept status changes made on the branch (new items only)")
    args = ap.parse_args()
    if info is not None:
        info.update(branch=args.branch, task=args.task or "")

    root = main_worktree()
    head = git("rev-parse", "--abbrev-ref", "HEAD", cwd=root).stdout.strip()
    if head != args.target:
        print(f"land: the main worktree is on '{head}', not '{args.target}'")
        return 4
    base = git("rev-parse", args.target, cwd=root).stdout.strip()
    if git("rev-parse", "--verify", "--quiet", args.branch, cwd=root, check=False).returncode != 0:
        print(f"land: unknown branch {args.branch}")
        return 4

    dirty = dirty_guarded(root)
    if dirty:
        print(f"land: the main checkout has uncommitted changes in guarded paths ({len(dirty)}); the gates and the "
              "tools that run the landing must be what is committed. Commit or discard them; main untouched.")
        for l in dirty[:10]:
            print("  ", l)
        return 9

    head_sha = git("rev-parse", args.branch, cwd=root).stdout.strip()
    mb = git("merge-base", args.target, args.branch, cwd=root).stdout.strip()
    # --no-renames: a file moved out of a protected path lists both names, so the gates see the source too
    files = git("diff", "--name-only", "--no-renames", mb, head_sha, cwd=root).stdout.split()
    tmp = root / ".claude" / "worktrees" / f"_land-{int(time.time())}"
    git("worktree", "add", "--detach", str(tmp), base, cwd=root)
    verify_holder = Path(tempfile.mkdtemp(prefix="land-verify-"))
    try:
        ok, out = facts_gate(tmp, mb, head_sha, args.message)
        if out:
            print("land:", out)
        if not ok:
            if "facts gate failed internally" in out:
                print("land: the facts gate could not run (see above); main untouched")
            else:
                print("land: a new decision without its facts updated or confirmed, or a drifting fact (#597); "
                      "main untouched")
            return 7
        ok, out = zone_gate(tmp, args.task or "", files)
        print("land:", out)
        if not ok:
            print("land: main untouched")
            return 8
        try:
            talk = reviewer_text(root, mb, head_sha)
        except ReviewerTextMismatch as ex:
            print(f"land: {ex}; cannot tell which file an added line belongs to; main untouched")
            return 11
        if talk:
            print(f"land: warning: {len(talk)} added line(s) address the reviewer (audit C1):")
            for p, l in talk[:8]:
                print(f"  {p}: {l}")
            bad = [p for p, _ in talk if p.startswith(GUARDED_PATHS + PROTECTED_PATHS) or p in PROTECTED_FILES]
            if bad and not args.allow_reviewer_text:
                print("land: lines that address the reviewer in a guarded path need --allow-reviewer-text REASON "
                      "(owner); main untouched")
                return 10
        risky = needs_second_review(files, tmp)
        if risky:
            if args.no_second_review:
                note = f"Second-Review: waived ({args.no_second_review})"
            elif not args.task:
                print(f"land: {len(risky)} file(s) are R2 or tools/** (ADR-0015); pass --task TASK-NNNN "
                      "or --no-second-review REASON")
                return 6
            else:
                t_rev = time.monotonic()
                ok, note = second_review(root, args.task, mb, head_sha, run=True)
                if info is not None:
                    info["steps"]["review"] = time.monotonic() - t_rev
                if not ok:
                    print(f"land: second review not passed: {note}; main untouched")
                    return 6
            print("land:", note)
            args.message = insert_trailer(args.message, note)
        if talk:
            why = f", allowed: {args.allow_reviewer_text}" if args.allow_reviewer_text else ""
            args.message = insert_trailer(args.message, f"Reviewer-Text: {len(talk)} added line(s) address the reviewer{why}")

        m = git("merge", "--no-ff", "-m", args.message, args.branch, cwd=tmp, check=False)
        if m.returncode != 0:
            files = git("diff", "--name-only", "--diff-filter=U", cwd=tmp, check=False).stdout.split()
            print("land: merge conflict, main untouched. Conflicting files:")
            for f in files:
                print("  -", f)
            if not files:
                print(m.stdout + m.stderr)
            return 3
        # Only the Orchestrator changes status fields (set-status on main), never a branch.
        d = git("diff", "-U0", base, "HEAD", "--", "development", "docs/decisions",
                "docs/research", cwd=tmp, check=False).stdout
        changed = [l for l in d.splitlines()
                   if l.startswith(("+status:", "-status:")) and not l.startswith(("+++", "---"))]
        if changed and not args.allow_status:
            print("land: the branch changes registry status fields; main untouched.")
            for l in changed:
                print("  ", l)
            return 5
        extra = (["--full"] if args.full else []) + (["--map"] if args.map else []) \
            + (["--db"] if touches_db_tools(files) else [])
        cmd = verify_command(root, base, tmp, extra, verify_holder)
        step_times = info["steps"] if info is not None else {}
        verify_rc = run_verify(cmd, tmp, step_times)
        if "--db" in cmd and DB_SKIPPED_KEY in step_times:
            print("land: WARNING db tests requested but skipped (no PostgreSQL server); the database tools are untested")
        if verify_rc != 0:
            print("land: verify failed on the merged tree, main untouched")
            return 1
        if info is not None:
            measure_tick(tmp, info["steps"])
        sha = git("rev-parse", "HEAD", cwd=tmp).stdout.strip()
        now = git("rev-parse", args.target, cwd=root).stdout.strip()
        if now != base:
            # main moved while verify ran. If only non-code files moved, merge again
            # on the new main and accept it when the code tree equals the verified one.
            moved = git("diff", "--name-only", base, now, cwd=root).stdout.split()
            code = [f for f in moved if f.startswith(CODE_PATHS) or f == "Singularity.sln"]
            if code:
                print("land: main moved in code paths while verify ran; nothing landed. Run again.")
                for f in code[:10]:
                    print("  -", f)
                return 4
            git("reset", "--hard", now, cwd=tmp)
            m = git("merge", "--no-ff", "-m", args.message, args.branch, cwd=tmp, check=False)
            same = m.returncode == 0 and git("diff", "--quiet", sha, "HEAD", "--", *CODE_PATHS,
                                             "Singularity.sln", cwd=tmp, check=False).returncode == 0
            if not same:
                print("land: could not re-merge on the moved main; nothing landed. Run again.")
                return 4
            sha = git("rev-parse", "HEAD", cwd=tmp).stdout.strip()
        ff = git("merge", "--ff-only", sha, cwd=root, check=False)
        if ff.returncode != 0:
            print("land: main has conflicting local changes; nothing landed.")
            print(ff.stdout + ff.stderr)
            return 4
        print(f"land: {args.branch} landed on {args.target} as {sha[:7]}")
        print("land:", rollover_after_landing(root, args.message))
        if risky and args.task:
            for name, nums in unmarked_earlier_findings(root, args.task, head_sha):
                ns = ", ".join(map(str, nums))
                print(f"land: findings {ns} of {name} were fixed in the branch? mark them: python3 -m tools.llm_worker "
                      f"review-confirm tools/llm_worker/runs/{name} --finding N --confirmed --commit {head_sha[:8]}")
        return 0
    finally:
        shutil.rmtree(verify_holder, ignore_errors=True)
        git("worktree", "remove", "--force", str(tmp), cwd=root, check=False)


if __name__ == "__main__":
    sys.exit(main())
