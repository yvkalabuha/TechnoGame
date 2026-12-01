"""Design sketches from Gemini through the Antigravity CLI (TASK-0141, #451, ADR-0026).

`agy -p` runs in an empty temp workspace with --mode accept-edits and never --dangerously-skip-permissions, so the
agent's own shell commands stay denied. The agent saves images under ~/.gemini/antigravity-cli/brain/<conversation_id>/
(the image tool may run in a sub-agent with its own conversation id); this module reads the ids from the NDJSON
events and copies the new images into shots-out/sketches/<task>/. A sketch is a proposal, not an asset: ADR-0026
needs ui-art-director's approval before any of it goes into mods/core/."""

import contextlib
import dataclasses
import fcntl
import functools
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import tempfile
import time
import zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path

from tools.development import llm_limits

from . import config, gitleaks
from .sandbox import SYSTEM_LINKS, SYSTEM_RO, find_bwrap
from .visual import PNG, RateGuard, TASK_RE, VisualError, write_pair

AGY_RPM = 2
AGY_RPD = 20  # careful guess of the subscription's daily room, not a documented quota
AGY_USAGE_FILE = "agy-usage.json"  # in LEDGER_DIR
MAX_COUNT = 4
AGY_WS_DIR = config.WORKTREES_DIR.parent / "agy-ws"
SKETCH_LOCK_DIR = config.LEDGER_DIR / "sketch-locks"  # one fixed place: the lock must not depend on runs_dir or shots_dir
CAPACITY_RE = re.compile(r"HTTP 503|No capacity available|\bUnavailable\b", re.I)
RESET_RE = re.compile(r"resets? (?:after|in)\s+(?:(\d+)h)?\s*(?:(\d+)m)?\s*(?:(\d+(?:\.\d+)?)s)?", re.I)
DEFAULT_TIMEOUT_S = 400
BRAIN_DIR = Path.home() / ".gemini" / "antigravity-cli" / "brain"
IMAGE_EXT = (".jpg", ".jpeg", ".png", ".webp")
UUID_RE = re.compile(r"\A[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}\Z")
LOGIN_RE = re.compile(r"log ?in|sign ?in|unauthenticated|not authenticated", re.I)
QUOTA_RE = re.compile(r"RESOURCE_EXHAUSTED|ResourceExhausted|quota|\b429\b", re.I)
ENV_NAMES = ("HOME", "PATH", "LANG", "TERM", "USER")
ENV_PREFIXES = ("LC_", "XDG_")
PROMPT_SUFFIXES = (".md", ".txt")
# Evidence 2026-11-24 (agy 1.5.16): --settings takes {"permissions": {"allow"|"deny"|"ask": [rule]}}, rules look like
# command(<prefix>), write_file(<path>), read_url(<domain>), mcp(<server>/<tool>); an unknown top-level key (disabledTools)
# is rejected, and agy has no flag that lists tools to disable. A deny rule beats an allow rule; headless mode
# auto-denies whatever is neither allowed nor denied. So the shell is denied up front here and checked again afterwards.
DENY_RULES = ["command(*)", "write_file(*)", "read_url(*)", "execute_url(*)", "mcp(*)"]
CONTROL_TOOLS = ("generate_image", "invoke_subagent", "finish", "wait", "wait_5_seconds")
PATH_TOOLS = ("view_file", "read_file", "list_dir")
TRANSCRIPT_TOOLS = ("send_message",)  # a sub-agent reporting to its parent; allowed only to this run's conversations
IMAGE_POLL_S = 15
MAX_PROMPT_BYTES = 64 * 1024
MIN_IMAGE_BYTES = 100


class SketchError(VisualError):
    """code: bad_task, bad_prompt, bad_ref, bad_count, agy_missing, agy_not_logged_in, agy_failed, agy_timeout,
    no_images, secret_detected, sandbox_unavailable, rate_limit, agy_quota, agent_tool_violation."""


# In --mode plan agy offers only read_file (view_file runs as it); the other modes may offer the rest.
SCOPED_TOOLS = ("read_file", "view_file", "list_dir", "grep_search", "find_by_name")
RULE_BAD_CHARS = frozenset("()*?[]{}\n")
MAX_DIR_ENTRIES = 3000


def scoped_deny_rules(allowed, top="/", closed_children=()):
    """Deny rules that leave only the `allowed` folders readable. Evidence 2026-11-24 (agy 1.5.16): a deny rule beats an
    allow rule, and a path that no rule names is NOT auto-denied, so an allow-list cannot be written; instead every
    sibling along the path from / to each allowed folder is denied (read_file(<path>/**), matched after ".." is
    normalised). Residual risk: a folder created next to an allowed one while the run is going has no rule
    (agy has no wildcard inside a path segment and permits unmatched reads in every mode, probed 2026-11-24); the
    post-run audit then refuses the result, but the model has seen the file. closed_children: folders that stay allowed but whose existing subfolders are denied up front (brain
    folders of other conversations; this run's own one appears later). A name that cannot be written into a rule, or a folder too large to list, refuses the run."""
    allowed = [os.path.realpath(p) for p in allowed if os.path.isdir(p)]
    rules = []

    def deny(p):
        if RULE_BAD_CHARS & set(p):
            raise SketchError("sandbox_unavailable", f"path cannot be written into an agy rule: {p!r}")
        for t in SCOPED_TOOLS:
            rules.append(f"{t}({p})")
            if os.path.isdir(p) or os.path.islink(p):
                rules.append(f"{t}({p}/**)")

    def listing(d):
        try:
            return sorted(os.listdir(d))
        except OSError as e:  # fail closed: an unreadable folder cannot be proven to hold nothing sensitive
            raise SketchError("sandbox_unavailable", f"cannot list {d} for an agy deny list: {e.strerror}") from None

    def walk(d):
        names = listing(d)
        if len(names) > MAX_DIR_ENTRIES:
            raise SketchError("sandbox_unavailable", f"{d} has too many entries for an agy deny list")
        for name in names:
            p = os.path.join(d, name)
            if any(a == p for a in allowed):
                continue
            if not os.path.islink(p) and any(a.startswith(p + os.sep) for a in allowed):
                walk(p)  # an ancestor of an allowed folder: keep it, deny its other entries
            else:
                deny(p)

    walk(top)
    for c in closed_children:
        c = os.path.realpath(c)
        for name in listing(c) if os.path.isdir(c) else ():
            deny(os.path.join(c, name))
    return rules


@contextlib.contextmanager
def settings_file(allowed, closed_children=()):
    """Path of a temporary --settings file: the fixed deny rules plus the per-run read scope. A file, not inline JSON:
    the rule list is tens of KB, close to the limit of one argument."""
    with tempfile.TemporaryDirectory(prefix="agy-settings-") as d:
        p = Path(d) / "settings.json"
        p.write_text(json.dumps({"permissions": {"allow": [], "deny": DENY_RULES + scoped_deny_rules(allowed, closed_children=closed_children)}}), encoding="utf-8")
        yield str(p)


def find_agy(which=shutil.which):
    found = which("agy") or str(Path.home() / ".local" / "bin" / "agy")
    if not os.access(found, os.X_OK):
        raise SketchError("agy_missing", "agy (Antigravity CLI) is not on PATH or in ~/.local/bin")
    return found


def parse_stream(text):
    """(conversation_ids, result, tools) from NDJSON. conversation_ids: main first, then sub-agents in order.
    result is the final result dict or None. Lines that are not JSON objects are ignored."""
    ids, result, tools = [], None, []

    def add(cid):
        if isinstance(cid, str) and UUID_RE.match(cid) and cid not in ids:
            ids.append(cid)

    for line in text.splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if not isinstance(ev, dict):
            continue
        kind = ev.get("event")
        if kind == "init":
            add(ev.get("conversation_id"))
        elif kind == "step_update" and isinstance(ev.get("step_update"), dict):
            su = ev["step_update"]
            add(su.get("conversation_id"))
            if su.get("tool_name") and su["tool_name"] not in tools:
                tools.append(su["tool_name"])
            info = su.get("subagent_info")
            for sub in (info.get("subagents") or []) if isinstance(info, dict) else []:
                if isinstance(sub, dict):
                    add(sub.get("conversation_id"))
        elif kind == "result" and isinstance(ev.get("result"), dict):
            result = ev["result"]
            add(result.get("conversation_id"))
    return ids, result, tools


def _paths(obj):
    """Every string under a key that looks like a path, recursively."""
    found = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, str) and re.search(r"path|file|dir|uri|url", k, re.I):
                found.append(v)
            else:
                found += _paths(v)
    elif isinstance(obj, list):
        for v in obj:
            found += _paths(v)
    return found


def _as_roots(roots):
    return [roots] if isinstance(roots, (str, os.PathLike)) else list(roots)


def run_roots(ws, brain_dir, ids):
    """Folders a PATH_TOOLS call may touch: the work folder and the brain folder of each conversation of this run."""
    return [str(ws)] + [str(Path(brain_dir) / cid) for cid in ids if UUID_RE.match(cid)]


def _inside(path, roots):
    """True when path (relative ones resolve against roots[0]) is, after realpath, inside one of roots."""
    roots = _as_roots(roots)
    path = path.strip().strip('"')  # agy writes string args as JSON-quoted text
    if path.startswith("file://"):
        path = path[7:]
    if path.startswith("~"):
        return False
    real = os.path.realpath(os.path.join(roots[0], path))
    for r in roots:
        root = os.path.realpath(r)
        if real == root or real.startswith(root + os.sep):
            return True
    return False


def transcript_calls(brain_dir, ids):
    """(calls, missing): calls are (tool name, path args) of every tool call in the conversations' transcripts;
    missing lists the ids whose transcript is absent or unreadable. The result stream names a call but may not
    carry its arguments; the transcript does."""
    calls, missing = [], []
    for cid in ids:
        f = Path(brain_dir) / cid / ".system_generated" / "logs" / "transcript.jsonl"
        try:
            lines = f.read_text(encoding="utf-8").splitlines()
        except (OSError, ValueError):
            missing.append(cid)
            continue
        for line in lines:
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            for call in (ev.get("tool_calls") or []) if isinstance(ev, dict) else []:
                if isinstance(call, dict) and isinstance(call.get("name"), str):
                    args = call.get("args")
                    paths = _paths(args)
                    if call["name"] in TRANSCRIPT_TOOLS:  # for send_message the checked argument is the recipient
                        paths = [v.strip().strip('"') for k, v in (args or {}).items()
                                 if isinstance(v, str) and k.lower() == "recipient"] if isinstance(args, dict) else []
                    calls.append((call["name"], paths))
    return calls, missing


def verified_tools(calls, path_tools=PATH_TOOLS):
    """Path tools whose arguments the transcript actually holds."""
    return frozenset(name for name, paths in calls if name in path_tools and paths)


def sent_messages(calls):
    """Number of send_message calls whose recipient the transcript holds (call_violations checks each one)."""
    return sum(1 for name, paths in calls if name in TRANSCRIPT_TOOLS and paths)


def call_violations(calls, roots, ids=(), control=CONTROL_TOOLS, path_tools=PATH_TOOLS):
    """Transcript calls outside the allowlist; same rules as tool_violations. send_message is allowed only
    to a conversation of this run (a sub-agent reporting to its parent)."""
    bad = []
    for name, paths in calls:
        if name in TRANSCRIPT_TOOLS:
            if not paths or not all(p in ids or p == "parent" for p in paths):  # "parent" is the sub-agent's alias for its caller
                bad.append(f"{name}: recipient {one_line(' '.join(paths) or 'unknown', 80)}")
        elif name in path_tools:
            if not paths or not all(_inside(p, roots) for p in paths):
                bad.append(f"{name}: {one_line(' '.join(paths), 80)}".rstrip(": "))
        elif name not in control:
            bad.append(name)
    return list(dict.fromkeys(bad))


def tool_violations(text, roots, verified=frozenset(), sent=0, control=CONTROL_TOOLS, path_tools=PATH_TOOLS):
    """Tool calls outside the allowlist (anything not named here is a violation): generate_image, invoke_subagent,
    finish/wait control calls, path tools only inside roots (the work folder and this run's own conversation folders). run_command is never allowed.
    A call whose path cannot be read counts as a violation, unless the transcript holds arguments for a call of that
    tool (verified: then call_violations checks them). Every send_message step of the stream needs its own
    transcript call with a recipient (sent counts them), not just one for the whole run."""
    bad, messages = [], set()
    for line in text.splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        su = ev.get("step_update") if isinstance(ev, dict) and ev.get("event") == "step_update" else None
        name = su.get("tool_name") if isinstance(su, dict) else None
        if not isinstance(name, str) or name in control:
            continue
        if name in TRANSCRIPT_TOOLS:
            idx = su.get("step_index")
            messages.add((su.get("conversation_id"), idx) if idx is not None else ("noindex", len(messages)))
            continue
        if name in path_tools:
            paths = _paths(su)
            if paths and all(_inside(p, roots) for p in paths):
                continue
            if not paths and name in verified:  # arguments are checked in the transcript
                continue
            bad.append(f"{name}: {one_line(' '.join(paths), 80)}".rstrip(": "))
        else:
            bad.append(name)
    if len(messages) > sent:  # the recipient is checked in the transcript; no call there, no trust
        bad.append("send_message")
    return list(dict.fromkeys(bad))


def _strings(err, result, out):
    """Texts that can describe a failure: stderr, result.response/error, text of the last 5 events (never init/usage)."""
    texts = [err or ""]
    texts += [result[k] for k in ("response", "error") if isinstance(result, dict) and isinstance(result.get(k), str)]
    tail = []
    for line in out.splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if isinstance(ev, dict) and ev.get("event") == "step_update" and isinstance(ev.get("step_update"), dict):
            tail.append(ev["step_update"])
    for su in tail[-5:]:
        texts += [su[k] for k in ("text_delta", "error", "message") if isinstance(su.get(k), str)]
    return texts


def quota_hit(err, result, out):
    """True when a failure text mentions a quota error. Call it on the error path only."""
    return any(QUOTA_RE.search(t) for t in _strings(err, result, out))


def quota_error(answer, err):
    """agy_quota with the reset time read from the full text: one_line() may cut it off (the llm_limits row needs it)."""
    e = SketchError("agy_quota", one_line(answer or err[-600:] or "quota error", 300))
    e.reset_s = reset_seconds(f"{answer}\n{err}")  # the time may be in either one
    return e


def reset_seconds(text):
    """Seconds from 'quota will reset after 4h40m7s', or None when the text names no reset time."""
    m = RESET_RE.search(text or "")
    if not m or not any(m.groups()):
        return None
    h, mi, s = m.groups()
    return int(h or 0) * 3600 + int(mi or 0) * 60 + int(float(s or 0))


def format_reset(sec):
    h, rest = divmod(sec, 3600)
    return (f"{h}h" if h else "") + (f"{rest // 60}m" if rest // 60 else "") + (f"{rest % 60}s" if rest % 60 or not sec else "")


def transcript_quota(brain_dir, ids):
    """Quota errors (429 / RESOURCE_EXHAUSTED) of failed steps in any conversation transcript of the run, sub-agents
    included: the main agent's stream does not show them (a sub-agent reports the 429 to its parent and stops).
    Returns {"errors": n, "reset_seconds": longest announced reset or None}."""
    n, resets, ends, failed, kinds = 0, [], [], [], set()
    for cid in ids:
        f = Path(brain_dir) / cid / ".system_generated" / "logs" / "transcript.jsonl"
        try:
            lines = f.read_text(encoding="utf-8").splitlines()
        except (OSError, ValueError):
            continue
        for line in lines:
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            err = ev.get("error") if isinstance(ev, dict) and ev.get("status") == "ERROR" else None
            kind = "quota" if isinstance(err, str) and QUOTA_RE.search(err) else \
                "capacity" if isinstance(err, str) and CAPACITY_RE.search(err) else None
            if kind:
                kinds.add(kind)
                n += 1
                if cid != ids[0] and cid not in failed:  # an error of the parent is not a sub-agent's refusal
                    failed.append(cid)
                sec = reset_seconds(err)
                if sec is not None:
                    resets.append(sec)
                    at = _parse_time(ev.get("created_at"))
                    if at is not None:
                        ends.append(at + timedelta(seconds=sec))  # counted from the error, not from the end of the run
    return {"errors": n, "subagents": len(failed), "kind": "quota" if "quota" in kinds else "capacity" if kinds else None,
            "reset_seconds": max(resets) if resets else None,
            "reset_at": max(ends).isoformat(timespec="seconds") if ends else None}


def _parse_time(s):
    try:
        t = datetime.fromisoformat(s.replace("Z", "+00:00")) if isinstance(s, str) else None
    except ValueError:
        return None
    return t.replace(tzinfo=timezone.utc) if t is not None and t.tzinfo is None else t  # naive means UTC


def _now():
    return time.time()


def quota_text(quota, now=None):
    """One line: 'got K of N, reason: quota, reset in ...'. The time left counts from now to reset_at (the saved
    absolute time), so a late report does not overstate it; without reset_at it falls back to the announced length."""
    if quota.get("kind") == "capacity":
        return f"got {quota['got']} of {quota['requested']}, reason: server capacity, try later"
    end = _parse_time(quota.get("reset_at"))
    if end is not None:
        sec = max(0, int((end - datetime.fromtimestamp(_now() if now is None else now, timezone.utc)).total_seconds()))
    else:
        sec = quota.get("reset_seconds")
    return (f"got {quota['got']} of {quota['requested']}, reason: quota, "
            f"reset in {format_reset(sec) if sec is not None else 'unknown time'}")


def find_model(text):
    """First string 'model' field in any event, or None (agy 1.5.15 stream events carry none)."""
    for line in text.splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        for d in (ev, ev.get("step_update"), ev.get("result")) if isinstance(ev, dict) else ():
            if isinstance(d, dict) and isinstance(d.get("model"), str) and d["model"]:
                return d["model"]
    return None


def image_complete(path):
    """True when the file is a whole PNG, JPEG or WebP: magic bytes, internal structure and the closing marker."""
    try:
        data = Path(path).read_bytes()
    except OSError:
        return False
    if len(data) < MIN_IMAGE_BYTES:
        return False
    if data.startswith(PNG):
        pos, seen = len(PNG), []
        while pos + 12 <= len(data):
            n = int.from_bytes(data[pos:pos + 4], "big")
            end = pos + 12 + n
            if end > len(data) or zlib.crc32(data[pos + 4:pos + 8 + n]) != int.from_bytes(data[end - 4:end], "big"):
                return False
            seen.append(data[pos + 4:pos + 8])
            pos = end
        return pos == len(data) and seen[:1] == [b"IHDR"] and b"IDAT" in seen and seen[-1] == b"IEND"
    if data.startswith(b"\xff\xd8\xff"):
        if not data.endswith(b"\xff\xd9"):
            return False
        pos, sof = 2, False
        while pos + 4 <= len(data) and data[pos] == 0xFF:
            marker = data[pos + 1]
            if marker == 0xDA:  # start of scan: entropy data follows, the closing marker was checked above
                return sof
            if 0xC0 <= marker <= 0xC2:
                sof = True
            pos += 2 + int.from_bytes(data[pos + 2:pos + 4], "big")
        return False
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return int.from_bytes(data[4:8], "little") + 8 == len(data)
    return False


def collect_images(conversation_ids, since, brain_dir=BRAIN_DIR, main_limit=None):
    """Complete image files in the conversations' brain dirs, modified at or after `since` (epoch seconds). One
    image per sub-agent conversation: the latest one (a sub-agent's refinements are not sketches). The first id is the
    parent: the image tool often saves a sub-agent's file there, so it keeps its latest `main_limit - sub-agent images`
    files (all of them when main_limit is None)."""
    per = []
    for cid in conversation_ids:
        d = Path(brain_dir) / cid
        files = [] if not UUID_RE.match(cid) or not d.is_dir() else sorted(
            (p for p in d.iterdir() if p.is_file() and not p.is_symlink() and p.suffix.lower() in IMAGE_EXT
             and p.stat().st_mtime >= since and image_complete(p)), key=lambda p: (p.stat().st_mtime, p.name))
        per.append(files)
    subs = [f[-1] for f in per[1:] if f]
    main = per[0] if per else []
    if main_limit is not None:
        main = main[max(0, len(main) - max(0, main_limit - len(subs))):] if main_limit > len(subs) else []
    return sorted(main + subs, key=lambda p: (p.stat().st_mtime, p.name))


def check_refs(refs, shots_dir=None):
    """Resolved reference frames: PNG/JPEG files inside shots-out/ only."""
    root = Path(shots_dir or config.SHOTS_DIR).resolve()
    out = []
    if len(refs) > config.MAX_FRAMES:
        raise SketchError("bad_ref", f"more than {config.MAX_FRAMES} references")
    for r in refs:
        p = Path(r).resolve()
        if root not in p.parents:
            raise SketchError("bad_ref", f"{r}: only files under shots-out/ may be used")
        try:
            head = p.read_bytes()[:3]
            size = p.stat().st_size
        except OSError as e:
            raise SketchError("bad_ref", f"{r}: {e.strerror}") from None
        if not (head.startswith(PNG[:3]) or head == b"\xff\xd8\xff"):
            raise SketchError("bad_ref", f"{r}: not a PNG or JPEG")
        if size > config.MAX_FRAME_BYTES:
            raise SketchError("bad_ref", f"{r}: larger than {config.MAX_FRAME_BYTES} bytes")
        out.append(p)
    return out


def build_prompt(text, count, ref_paths, parallel=False):
    """The user's brief plus fixed instructions. Refs are copied to the workspace and named by absolute path."""
    parts = [text.strip(),
             "",
             f"Generate exactly {count} distinct image(s), one per sub-agent. Each sub-agent makes exactly ONE call of the "
             "image generation tool: no refinements, no second or "
             "improved versions (_v2, _refined, _final), no retries, and on any error (quota included) it reports the error "
             "and stops. Do not write code or run commands. Reply with one short line per image.",
             "Start the sub-agents in parallel." if parallel else
             "Run the sub-agents one after another: start the next only when the previous one has finished."]
    if ref_paths:
        parts += ["", "Reference frames of the current game UI (read each with the file viewer before drawing):"]
        parts += [f"- {p}" for p in ref_paths]
    return "\n".join(parts)


def safe_env(environ=None):
    """Allowlisted environment for agy: no *_KEY, *_TOKEN or other secrets of the parent process."""
    environ = os.environ if environ is None else environ
    return {k: v for k, v in environ.items() if k in ENV_NAMES or k.startswith(ENV_PREFIXES)}


@dataclasses.dataclass(frozen=True)
class Box:
    """bubblewrap around agy (#456 round 2): the rules of agy cannot close paths that appear during a run, a mount
    namespace can. Visible inside: system directories, the agy binary and ~/.gemini read-only (OAuth, MCP and
    settings files masked; log, presence, implicit and cache are throw-away tmpfs), a private brain and
    conversations folder, ~/.config/antigravity and the D-Bus socket of the secret service (agy keeps its login
    there; probed 2026-11-24; only agy's own secret-service calls when xdg-dbus-proxy filters it, see secrets_rules), the working folder. Nothing else of $HOME exists.
    The network stays shared (model API). brain/conversations are host folders shown in place of agy's own."""
    brain: Path
    conversations: Path
    cwd_writable: bool = False
    bus: Path | None = None  # filtered D-Bus socket (xdg-dbus-proxy) shown as the session bus; None: the real bus, if any
    home: Path = dataclasses.field(default_factory=Path.home)
    bwrap: str | None = None

    def wrap(self, cmd, cwd):
        bwrap = self.bwrap or find_bwrap()
        if not bwrap:
            raise SketchError("sandbox_unavailable", "bwrap not found: agy never runs unsandboxed")
        home = str(self.home)
        gem, cli = f"{home}/.gemini", f"{home}/.gemini/antigravity-cli"
        a = [bwrap, "--die-with-parent", "--new-session", "--unshare-user", "--unshare-pid", "--unshare-ipc",
             "--unshare-uts", "--unshare-cgroup-try", "--clearenv", "--setenv", "HOME", home,
             "--setenv", "PATH", "/usr/bin:/bin", "--setenv", "LANG", os.environ.get("LANG", "C.UTF-8"),
             "--setenv", "TERM", "dumb", "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp"]
        for p in SYSTEM_LINKS:
            a += ["--symlink", os.readlink(p), p] if os.path.islink(p) else ["--ro-bind-try", p, p]
        for p in SYSTEM_RO:
            a += ["--ro-bind-try", p, p]
        a += ["--tmpfs", home]
        if os.path.isabs(cmd[0]):
            a += ["--ro-bind", os.path.realpath(cmd[0]), cmd[0]]
        a += ["--ro-bind", gem, gem, "--ro-bind", cli, cli, "--bind", str(self.brain), f"{cli}/brain",
              "--bind", str(self.conversations), f"{cli}/conversations"]
        for name in ("log", "presence", "implicit", "cache"):  # agy writes here; nothing may persist
            a += ["--tmpfs", f"{cli}/{name}"]
        for name in ("oauth_creds.json", "google_accounts.json", "settings.json", "config/mcp_config.json",
                     "tmp/user/logs.json"):  # logins, MCP servers and hooks agy does not need for a review
            if os.path.isfile(f"{gem}/{name}"):
                a += ["--ro-bind", "/dev/null", f"{gem}/{name}"]
        bus = f"/run/user/{os.getuid()}/bus"
        a += ["--bind-try", f"{home}/.config/antigravity", f"{home}/.config/antigravity"]
        if self.bus:  # only the filtered socket; without one agy sees no session bus at all
            a += ["--bind", str(self.bus), bus]
        if "--settings" in cmd:  # the per-run rule file lives outside the Box
            a += ["--ro-bind", cmd[cmd.index("--settings") + 1], cmd[cmd.index("--settings") + 1]]
        if cwd:
            a += ["--bind" if self.cwd_writable else "--ro-bind", str(cwd), str(cwd), "--chdir", str(cwd)]
        return a + ["--"] + list(cmd)


SECRETS = "org.freedesktop.secrets"
SECRETS_ROOT = "/org/freedesktop/secrets"
SECRETS_COLLECTION = f"{SECRETS_ROOT}/collection/login"
# Login item of agy (go-keyring: service "gemini", user "antigravity"); only attributes are matched, never the value.
AGY_ITEM_ATTRS = ("service", "gemini", "username", "antigravity")


def secrets_rules(item_paths):
    """xdg-dbus-proxy args for the calls agy makes at login (probed 2026-11-30, #638) and nothing else: the secret
    service and its login collection are reachable, the secret of one item path only (no item path: no GetSecret at all).
    Unlock takes its objects in the body, which the proxy cannot see: it only ever unlocks, it never reads."""
    calls = [("org.freedesktop.DBus.Properties.Get", SECRETS_ROOT),
             ("org.freedesktop.Secret.Service.OpenSession", SECRETS_ROOT),
             ("org.freedesktop.Secret.Service.Unlock", SECRETS_ROOT),
             ("org.freedesktop.Secret.Collection.SearchItems", SECRETS_COLLECTION),
             ("org.freedesktop.Secret.Session.Close", f"{SECRETS_ROOT}/session/*")]
    calls += [("org.freedesktop.Secret.Item.GetSecret", p) for p in item_paths]
    return ["--filter", f"--see={SECRETS}"] + [f"--call={SECRETS}={m}@{p}" for m, p in calls]


def find_agy_items(host, run=subprocess.run, which=shutil.which):
    """Object paths of agy's login item in the login collection, found by attributes (paths only, no secret is read)."""
    busctl = which("busctl")
    if not busctl:
        return []
    try:
        r = run([busctl, f"--address=unix:path={host}", "--json=short", "call", SECRETS, SECRETS_COLLECTION,
                 "org.freedesktop.Secret.Collection", "SearchItems", "a{ss}", "2", *AGY_ITEM_ATTRS],
                capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL)
        data = json.loads(r.stdout)["data"][0] if r.returncode == 0 else []
    except (OSError, ValueError, KeyError, IndexError, TypeError, subprocess.SubprocessError):
        return []
    if not isinstance(data, list):
        return []
    pre = SECRETS_COLLECTION + "/"
    return [p for p in data if isinstance(p, str) and p.startswith(pre) and re.fullmatch(r"[A-Za-z0-9_]+", p[len(pre):])]


@contextlib.contextmanager
def dbus_filter(sock, which=shutil.which, host=None, find_items=None):
    """Start xdg-dbus-proxy so that the Box sees a session bus that reaches only agy's login: the few secret-service
    calls of secrets_rules, the secret of agy's own item (DEBT-0145). Yields the proxy socket, or None when the host
    has no session bus at all. A host bus with no working proxy refuses the run: the unfiltered bus is never shown."""
    exe = which("xdg-dbus-proxy")
    host = host or f"/run/user/{os.getuid()}/bus"
    if not os.path.exists(host):
        yield None
        return
    if not exe:
        raise SketchError("sandbox_unavailable", "xdg-dbus-proxy is not installed: the session bus is never shown unfiltered")
    p = subprocess.Popen([exe, f"unix:path={host}", str(sock), *secrets_rules((find_items or find_agy_items)(host))],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
    try:
        for _ in range(50):
            if os.path.exists(sock):
                break
            time.sleep(0.1)
        if not os.path.exists(sock):
            raise SketchError("sandbox_unavailable", "xdg-dbus-proxy did not create its socket")
        yield Path(sock)
    finally:
        p.terminate()
        try:
            p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            p.kill()


@contextlib.contextmanager
def private_box(cwd_writable):
    """A Box with fresh brain and conversations folders (host side); they are deleted afterwards. Yields (box, brain)."""
    AGY_WS_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="agy-run-", dir=AGY_WS_DIR) as d:
        brain, conv = Path(d) / "brain", Path(d) / "conversations"
        brain.mkdir()
        conv.mkdir()
        with dbus_filter(Path(d) / "bus") as bus:
            yield Box(brain, conv, cwd_writable, bus=bus), brain


def default_runner(cmd, cwd, timeout, stdin=None, box=None):
    # Own session: on timeout the whole process group (agy and what it started) is killed.
    if box:
        cmd = box.wrap(cmd, cwd)
    p = subprocess.Popen(cmd, cwd=cwd, env=safe_env(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                         stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL, start_new_session=True)
    try:
        out, err = p.communicate(stdin, timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        out, err = p.communicate()  # what agy wrote before the kill is still audited by the caller
        e = SketchError("agy_timeout", f"no answer in {timeout} s")
        e.out, e.err = out or "", err or ""
        raise e from None
    return p.returncode, out, err


def record_stem(runs_dir, task, digest, started):
    """A record name unique per run (start time, then a counter): a retry never overwrites an earlier record."""
    base = f"sketch-{task}-{digest[:8]}-{datetime.fromtimestamp(started, timezone.utc):%Y%m%dT%H%M%SZ}"
    stem, k = base, 1
    while (Path(runs_dir) / (stem + ".json")).exists():
        stem = f"{base}-{k}"
        k += 1
    return stem


def check_prompt_file(prompt_file, root):
    """Resolved prompt path: a .md/.txt file of the repository, no dot-path parts, not ignored by git."""
    rootp = Path(root).resolve()
    pf = Path(prompt_file).resolve()
    bad = lambda why: SketchError("bad_prompt", f"{prompt_file}: {why}")
    if rootp not in pf.parents or not pf.is_file() or pf.stat().st_size > MAX_PROMPT_BYTES:
        raise bad(f"must be a file of the repository, up to {MAX_PROMPT_BYTES} bytes")
    rel = pf.relative_to(rootp)
    if any(part.startswith(".") for part in rel.parts):
        raise bad("dot-files and dot-directories are not allowed")
    if pf.suffix.lower() not in PROMPT_SUFFIXES:
        raise bad("only .md and .txt files are allowed")
    try:
        ignored = subprocess.run(["git", "check-ignore", "-q", "--", str(pf)], cwd=rootp, capture_output=True).returncode
    except OSError:
        raise bad("git is not available to check the ignore rules") from None
    if ignored != 1:  # 0 ignored, 128 not a repository: both refuse
        raise bad("ignored by git or not in a git repository")
    return pf


def agy_version(agy, runner):
    try:
        rc, out, _ = runner([agy, "--version"], None, 15)
    except (OSError, SketchError):
        return None
    return out.strip().splitlines()[0] if rc == 0 and out.strip() else None


def one_line(s, n=300):
    s = " ".join(s.split())
    return s if len(s) <= n else s[:n - 1] + "..."


def attribution_line(rec, f):
    """One line for mods/core/ATTRIBUTION.md; written only after ui-art-director approves the picture (ADR-0026 4)."""
    tool = f"Codex CLI {rec.get('codex_version') or 'codex'}" if rec.get("engine") == "codex" else f"Antigravity CLI {rec.get('agy_version') or 'agy'}"
    return (f"- {f['name']}: AI-generated sketch, model {rec['model']}, {tool}, "
            f"{rec['date']}, prompt {rec['prompt_file']} (sha256 {rec['prompt_sha256']}, full text in the run record) "
            f"({rec['task']}): \"{one_line(rec['prompt_brief'])}\"; "
            "approved by: <ui-art-director, review ref>")


def _run_sketch(task, prompt_file, refs=(), count=1, runs_dir=config.RUNS_DIR, shots_dir=None, root=config.REPO_ROOT,
               brain_dir=BRAIN_DIR, runner=None, which=shutil.which, timeout_s=DEFAULT_TIMEOUT_S, dry_run=False,
               guard=None, clock=time.time, sleep=time.sleep, parallel=False, inside_brain=None):
    """One agy run. Returns (json path or None, md path or None, record). brain_dir: where this process finds the
    brain folders; inside_brain: the same folder as agy and its tool calls name it (differs when a Box is used)."""
    inside_brain = inside_brain or brain_dir
    _check_task_count(task, count)
    pf = check_prompt_file(prompt_file, root)
    brief = pf.read_text(encoding="utf-8")
    ref_paths = check_refs(list(refs), shots_dir)
    try:
        gitleaks.scan_text(brief)
    except gitleaks.SecretDetected as e:
        raise SketchError("secret_detected", str(e)) from None
    except gitleaks.GitleaksUnavailable as e:
        raise SketchError("sandbox_unavailable", str(e)) from None
    runner = runner or default_runner
    agy = find_agy(which)
    digest = hashlib.sha256(b"\0".join([brief.encode(), str(count).encode()]
                                       + [p.name.encode() + b"\0" + p.read_bytes() for p in ref_paths])).hexdigest()
    record = {"kind": "sketch", "task": task, "provider": "gemini-agy", "engine": "gemini", "prompt_file": str(pf.relative_to(Path(root).resolve())),
              "prompt_sha256": hashlib.sha256(brief.encode()).hexdigest(), "prompt_brief": one_line(brief, 600), "prompt": brief,
              "count": count, "refs": [p.name for p in ref_paths], "input_hash": digest}
    if dry_run:
        return None, None, record
    guard = guard or RateGuard(config.LEDGER_DIR / AGY_USAGE_FILE, rpm=AGY_RPM, rpd=AGY_RPD)
    guard.before_attempt(len(brief), 0)  # a failed run stays counted: the subscription may have counted it
    started = clock()
    AGY_WS_DIR.mkdir(parents=True, exist_ok=True)  # a small folder of its own: the read scope lists its parents
    with tempfile.TemporaryDirectory(prefix="agy-sketch-", dir=AGY_WS_DIR) as ws, settings_file([ws, inside_brain], [inside_brain]) as settings:
        ws_refs = []
        for p in ref_paths:
            dst = Path(ws) / f"{len(ws_refs) + 1}-{p.name}"  # same basenames must not collapse
            shutil.copyfile(p, dst)
            ws_refs.append(dst)
        cmd = [agy, "-p", build_prompt(brief, count, ws_refs, parallel), "--print-timeout", f"{timeout_s}s",
               "--mode", "accept-edits", "--output-format", "stream-json",
               "--settings", settings]
        record["agy_version"] = agy_version(agy, runner)
        rc, out, err = runner(cmd, ws, timeout_s + 60)
        ws_dir = ws
    record["started_at"] = datetime.fromtimestamp(started, timezone.utc).isoformat(timespec="seconds")
    record["date"] = record["started_at"][:10]
    ids, result, tools = parse_stream(out)
    record.update(conversation_id=ids[0] if ids else None, conversation_ids=ids, tools=tools, exit_code=rc)
    calls, missing = transcript_calls(brain_dir, ids)
    roots = run_roots(ws_dir, inside_brain, ids)
    bad_tools = tool_violations(out, roots, verified_tools(calls), sent_messages(calls))  # fail closed: no transcript, no trust
    bad_tools = list(dict.fromkeys(bad_tools + call_violations(calls, roots, ids) + [f"transcript missing: {c}" for c in missing]))
    if bad_tools:
        record["agent_tool_violation"] = bad_tools
        write_pair(Path(runs_dir), record_stem(runs_dir, task, digest, started), record,
                   lambda r: f"# Gemini sketches (agy): {r['task']}\n\nREFUSED: agent tool violation: {', '.join(r['agent_tool_violation'])}\n")
        raise SketchError("agent_tool_violation", ", ".join(bad_tools))
    answer = result.get("response") if result and isinstance(result.get("response"), str) else ""
    if result is None or rc != 0 or result.get("status") != "SUCCESS":
        # A sub-agent's 429 may be the only trace of the cause; images of the other sub-agents are still kept below.
        if not transcript_quota(brain_dir, ids)["errors"]:
            if quota_hit(err, result, out):
                raise quota_error(answer, err)
            detail = one_line(answer or err or out, 300)
            login = any(LOGIN_RE.search(t) for t in _strings(err, result, "")) if result is not None or err else False
            if result is not None:
                record["status"] = result.get("status")
            raise SketchError("agy_not_logged_in" if login else "agy_failed", f"exit {rc}: {detail}")
    result = result or {}
    record["status"] = result.get("status")
    record["denied_actions"] = result.get("denied_actions") if isinstance(result.get("denied_actions"), list) else []
    record["model"] = find_model(out) or f"agy {record.get('agy_version') or '?'} image-generator"
    usage = result.get("usage") if isinstance(result.get("usage"), dict) else {}
    record["usage"] = {k: v for k, v in usage.items() if type(v) is int}
    guard.settle(None, {"prompt_tokens": usage.get("input_tokens"), "completion_tokens": usage.get("output_tokens"),
                        "completion_tokens_details": {"reasoning_tokens": usage.get("thinking_tokens")}})
    quota = transcript_quota(brain_dir, ids)
    expected = max(0, count - quota["subagents"])  # a sub-agent that got a 429 delivers nothing
    found = collect_images(ids, started - 2, brain_dir, count)
    sizes, prev = [p.stat().st_size for p in found], None
    for _ in range(IMAGE_POLL_S):  # the file may land a moment after the result event; its size must stop changing
        if len(found) >= expected and sizes == prev:
            break
        sleep(1)
        prev = sizes
        found = collect_images(ids, started - 2, brain_dir, count)
        sizes = [p.stat().st_size for p in found]
    record["files"], record["requested"] = [], count
    if quota["errors"] and (quota["subagents"] or len(found) < count):
        # Count per sub-agent: one image each, so extra versions of one cannot hide another's 429. A parent-only
        # error with every image present is not a refusal.
        record["quota"] = {**quota, "got": min(len(found), expected), "requested": count}
        record["stop_reason"] = "agy_quota" if quota["kind"] == "quota" else "agy_capacity"
    if not found:
        if record.get("quota"):
            record.update(partial=True, attribution=[])
            write_pair(Path(runs_dir), record_stem(runs_dir, task, digest, started), record, summary_md)
            raise SketchError(record["stop_reason"], quota_text(record["quota"]))
        if quota_hit(err, result, out):
            raise quota_error(answer, err)
        raise SketchError("no_images", f"no new image in the brain dirs of {', '.join(ids)}")
    out_dir = Path(shots_dir or config.SHOTS_DIR) / "sketches" / task
    out_dir.mkdir(parents=True, exist_ok=True)
    for src in found:
        data = src.read_bytes()
        dst, k = out_dir / src.name, 1
        while True:  # exclusive create: a run without the task lock still cannot take an existing name
            try:
                with open(dst, "xb") as fh:
                    fh.write(data)
                break
            except FileExistsError:
                dst = out_dir / f"{src.stem}-{k}{src.suffix}"
                k += 1
        record["files"].append({"name": dst.name, "path": str(dst), "bytes": len(data),
                                "sha256": hashlib.sha256(data).hexdigest(), "source": str(src)})
    record["partial"] = len(record["files"]) < count or bool(record.get("quota"))
    if record.get("quota"):
        record["quota"]["got"] = min(len(record["files"]), expected)
    record["attribution"] = [attribution_line(record, f) for f in record["files"]]
    path, md = write_pair(Path(runs_dir), record_stem(runs_dir, task, digest, started), record, summary_md)
    return path, md, record


def _check_task_count(task, count):
    """Cheap input checks; run_sketch calls them before it opens a Box (no sandbox tools needed to refuse)."""
    if not TASK_RE.match(task):
        raise SketchError("bad_task", task)
    if not 1 <= count <= MAX_COUNT:
        raise SketchError("bad_count", f"1..{MAX_COUNT}")


@contextlib.contextmanager
def task_lock(task):
    """One live sketch run per task (DEBT-0086): two runs would share the output folder and could overwrite each
    other's images and record. A second run is refused at once, not queued; the kernel drops the lock with the process."""
    SKETCH_LOCK_DIR.mkdir(parents=True, exist_ok=True)
    with open(SKETCH_LOCK_DIR / f"{task}.lock", "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SketchError("task_busy", f"another sketch run of {task} is in progress") from None
        yield


def run_sketch(*args, **kw):
    """_dispatch, and the agy image-generator quota is remembered for llm_limits (DEBT-0154): its limit is not in the service."""
    try:
        res = _dispatch(*args, **kw)
    except SketchError as e:
        if e.code == "agy_quota":
            llm_limits.record_image_quota(getattr(e, "reset_s", None) or reset_seconds(str(e)))
        raise
    quota = res[2].get("quota")
    if quota and quota.get("kind") == "quota":  # a partial run: some images made, the rest refused for quota
        end = _parse_time(quota.get("reset_at"))
        llm_limits.record_image_quota(max(0, int((end - datetime.fromtimestamp(_now(), timezone.utc)).total_seconds())) if end
                                      else quota.get("reset_seconds"))
    elif not kw.get("dry_run"):
        llm_limits.clear_image_quota()
    return res


def _dispatch(*args, brain_dir=BRAIN_DIR, runner=None, **kw):
    """_run_sketch inside a Box unless a runner is injected (tests)."""
    task = args[0] if args else kw.get("task", "")
    _check_task_count(task, args[3] if len(args) > 3 else kw.get("count", 1))
    if runner is not None or kw.get("dry_run"):  # a dry run checks inputs only and starts nothing: no Box needed
        if kw.get("dry_run"):
            return _run_sketch(*args, brain_dir=brain_dir, runner=runner, **kw)
        with task_lock(task):
            return _run_sketch(*args, brain_dir=brain_dir, runner=runner, **kw)
    with task_lock(task), \
            private_box(cwd_writable=True) as (box, private_brain):
        return _run_sketch(*args, brain_dir=private_brain, inside_brain=brain_dir,
                           runner=functools.partial(default_runner, box=box), **kw)


def summary_md(rec):
    codex = rec.get("engine") == "codex"
    lines = [f"# {'Codex' if codex else 'Gemini'} sketches ({'codex' if codex else 'agy'}): {rec['task']}", "",
             f"Model {rec['model']}. Images {len(rec['files'])} of {rec['requested']} requested"
             f"{' (PARTIAL)' if rec['partial'] else ''}. Conversation {rec['conversation_id']}, started {rec['started_at']}, "
             f"{'codex ' + str(rec.get('codex_version') or 'unknown') if codex else 'agy ' + str(rec.get('agy_version') or 'unknown')}.",
             *([f"Fallback: {rec['fallback']['from']} failed ({rec['fallback']['code']}), Codex used."] if rec.get("fallback") else []),
             "Sketches are proposals: ADR-0026 needs ui-art-director's approval before use in the game.", "",
             f"Prompt ({rec['prompt_file']}, sha256 {rec['prompt_sha256']}): {rec['prompt_brief']}", ""]
    if rec["refs"]:
        lines += [f"References: {', '.join(rec['refs'])}", ""]
    if rec.get("quota"):
        lines += [f"STOPPED BY QUOTA: {quota_text(rec['quota'])}.", ""]
    lines += [f"- {f['name']} ({f['bytes']} bytes, sha256 {f['sha256'][:12]})" for f in rec["files"]]
    lines += ["", "Attribution lines for mods/core/ATTRIBUTION.md (fill the approver; add only approved files):", ""]
    return "\n".join(lines + rec["attribution"]) + "\n"
