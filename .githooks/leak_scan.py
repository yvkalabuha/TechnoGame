#!/usr/bin/env python3
"""Secret and size guard for git hooks and CI (TASK-0223, owner #631). Python stdlib only.

  leak_scan.py staged                 pre-commit: gitleaks over the index, and no staged file above 5 MiB
  leak_scan.py pre-push REMOTE        pre-push: gitleaks over the commits each pushed ref adds (refs on stdin)
  leak_scan.py range LOG_OPTS         CI: gitleaks over a git log range ("A..B")

Fail closed: no gitleaks, a gitleaks crash or an unreadable git state refuses (exit 1). Findings are printed as rule,
file, line and commit only; the secret itself is redacted. As in tools/llm_worker/gitleaks.py nothing may weaken the
scan: an explicit default config, `gitleaks:allow` comments and .gitleaksignore files are ignored.
This is protection against mistakes, not a security boundary: `git commit --no-verify` or another hooksPath skips it
(Claude Code permissions.deny forbids both to agents; the CI step and GitHub push protection stay behind it).
Only the commits a push adds are scanned: history before 2026-11-30 holds three false positives (generic-api-key).
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

LEAK_EXIT = 2  # with --exit-code, so a crash (1) is not read as "clean" or as a finding
MAX_BYTES = 5 * 1024 * 1024
ZERO = "0" * 40


def refuse(msg: str) -> None:
    print(f"leak_scan: REFUSED. {msg}", file=sys.stderr)
    sys.exit(1)


def find_gitleaks() -> str | None:
    local = Path.home() / ".local" / "bin" / "gitleaks"
    return shutil.which("gitleaks") or (str(local) if os.access(local, os.X_OK) else None)


def git(*args: str, cwd: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], capture_output=True, text=True, cwd=cwd)


def top() -> str:
    r = git("rev-parse", "--show-toplevel")
    if r.returncode != 0 or not r.stdout.strip():
        refuse("not inside a git work tree")
    return r.stdout.strip()


def gitleaks(repo: str, extra: list[str], what: str) -> None:
    exe = find_gitleaks()
    if not exe:
        refuse("gitleaks not found (PATH or ~/.local/bin/gitleaks): nothing is committed or pushed unscanned. "
               "Install gitleaks 8.30.1 to ~/.local/bin.")
    with tempfile.TemporaryDirectory() as d:
        conf = Path(d) / "gitleaks.toml"
        conf.write_text("[extend]\nuseDefault = true\n", encoding="utf-8")
        empty = Path(d) / "empty"
        empty.mkdir()
        report = Path(d) / "report.json"
        env = {k: v for k, v in os.environ.items() if not k.startswith("GITLEAKS_")}
        cmd = [exe, "git", repo, *extra, "-c", str(conf), "--ignore-gitleaks-allow", "--gitleaks-ignore-path",
               str(empty), "--no-banner", "--no-color", "--redact", "--log-level", "error",
               "--exit-code", str(LEAK_EXIT), "--report-format", "json", "--report-path", str(report)]
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, env=env, cwd=repo, timeout=600)
        except (OSError, subprocess.SubprocessError) as e:
            refuse(f"gitleaks failed to run ({type(e).__name__})")
        if p.returncode == 0:
            return
        if p.returncode != LEAK_EXIT:
            refuse(f"gitleaks failed (rc {p.returncode}): {p.stderr.strip()[:300]}")
        try:
            found = json.loads(report.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            found = []
    lines = [f"  {f.get('RuleID', '?')}  {f.get('File', '?')}:{f.get('StartLine', '?')}"
             + (f"  commit {str(f.get('Commit'))[:10]}" if f.get("Commit") else "") for f in found[:20]]
    refuse(f"gitleaks found {len(found) or 'a'} possible secret(s) in {what}:\n" + "\n".join(lines)
           + "\nRemove the secret (keep keys in ~/.config, never in the repository). A test key is built at run "
             "time from parts, so that the source holds no whole key.")


def staged() -> None:
    repo = top()
    r = git("diff", "--cached", "--name-only", "-z", "--diff-filter=ACMRT", cwd=repo)
    if r.returncode != 0:
        refuse("cannot list staged files")
    big = []
    for path in filter(None, r.stdout.split("\0")):
        s = git("cat-file", "-s", f":{path}", cwd=repo)
        if s.returncode != 0:
            refuse(f"cannot read the staged size of {path}")
        if int(s.stdout.strip()) > MAX_BYTES:
            big.append(f"  {path} ({int(s.stdout.strip()) / 1048576:.1f} MiB)")
    if big:
        refuse("staged file(s) above 5 MiB (owner #631):\n" + "\n".join(big)
               + "\nKeep large binaries out of git (build them, or store them outside the repository).")
    gitleaks(repo, ["--pre-commit", "--staged"], "the staged changes")


def pushed(remote: str, refs: str) -> None:
    repo = top()
    for line in refs.splitlines():
        parts = line.split()
        if len(parts) != 4:
            continue
        local_ref, local_sha, _, remote_sha = parts
        if local_sha == ZERO:
            continue  # a delete pushes no content
        known = remote_sha != ZERO and git("cat-file", "-e", f"{remote_sha}^{{commit}}", cwd=repo).returncode == 0
        opts = f"{remote_sha}..{local_sha}" if known else f"{local_sha} --not --remotes={remote}"
        n = git("rev-list", "--count", *opts.split(), cwd=repo)
        if n.returncode != 0:
            refuse(f"cannot list the commits pushed by {local_ref}")
        if n.stdout.strip() == "0":
            continue
        gitleaks(repo, ["--log-opts", opts], f"the commits pushed by {local_ref}")


def main() -> None:
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "staged":
        staged()
    elif mode == "pre-push":
        pushed(sys.argv[2] if len(sys.argv) > 2 else "origin", sys.stdin.read())
    elif mode == "range" and len(sys.argv) == 3:
        gitleaks(top(), ["--log-opts", sys.argv[2]], sys.argv[2])
    else:
        refuse("usage: leak_scan.py staged | pre-push REMOTE | range LOG_OPTS")


if __name__ == "__main__":
    main()
