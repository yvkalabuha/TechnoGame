"""TASK-0223 (owner #630, #631): leak guards in git hooks and CI, guard_shots fail closed, no client permit granted
by a subagent, permissions.deny entries. Git hook tests run on temporary repositories with a fake key built at run time
(the source holds no whole key); they skip when gitleaks is not installed, except the fail-closed ones."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOOKS = ROOT / ".claude" / "hooks"
GITHOOKS = ROOT / ".githooks"
sys.path.insert(0, str(GITHOOKS))
import leak_scan  # noqa: E402

GITLEAKS = leak_scan.find_gitleaks()
IN_CI = os.environ.get("CI") == "true"


def requires_gitleaks(obj):
    """Skip without gitleaks locally; in CI gitleaks is installed by the workflow, so a missing one fails the test
    (HookRepo asserts it) instead of skipping it silently."""
    return obj if IN_CI else unittest.skipUnless(GITLEAKS, "gitleaks not installed")(obj)
LAUNCHER = "./run-client" + ".sh"


def fake_key() -> str:
    # an AWS-style access key id in gitleaks' default rule shape; not a real key, split so no source line holds it
    return "AKIA" + "Z7VRSGSTX3EQ" + "LNBK"


class HookRepo:
    """A temporary repository using the checked-in .githooks, with stub registry/kb checks (the real ones need the
    project tree), a bare remote and a home without git config."""

    def __init__(self, case: unittest.TestCase, with_gitleaks: bool = True):
        if with_gitleaks and not GITLEAKS:
            case.fail("gitleaks not found (CI installs it to GITHUB_PATH)")
        base = Path(tempfile.mkdtemp())
        case.addCleanup(shutil.rmtree, base, True)
        self.home = base / "home"
        self.home.mkdir()
        bins = [p for p in os.environ.get("PATH", "").split(os.pathsep)
                if p and not (Path(p) / "gitleaks").exists()]
        if with_gitleaks and GITLEAKS:
            bins.insert(0, str(Path(GITLEAKS).parent))
        self.env = dict(os.environ, HOME=str(self.home), PATH=os.pathsep.join(bins), GIT_CONFIG_NOSYSTEM="1",
                        GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t",
                        GIT_COMMITTER_EMAIL="t@example.invalid")
        self.env.pop("GIT_DIR", None)
        self.env.pop("GIT_INDEX_FILE", None)
        self.remote = base / "remote.git"
        self.repo = base / "repo"
        self.git(None, "init", "-q", "--bare", str(self.remote))
        self.git(None, "init", "-q", "-b", "main", str(self.repo))
        self.git(self.repo, "config", "core.hooksPath", str(GITHOOKS))
        self.git(self.repo, "remote", "add", "origin", str(self.remote))
        for name in ("registry.py", "kb_check.py"):
            self.write(f"tools/development/{name}", "raise SystemExit(0)\n")
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "-c", "core.hooksPath=/dev/null", "commit", "-q", "-m", "init")

    def git(self, cwd, *args, check=True) -> subprocess.CompletedProcess:
        r = subprocess.run(["git", *args], cwd=cwd, env=self.env, capture_output=True, text=True)
        if check and r.returncode != 0:
            raise AssertionError(f"git {args}: {r.stderr}")
        return r

    def write(self, rel: str, text: str, where: Path | None = None) -> None:
        p = (where or self.repo) / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")

    def commit(self, rel: str, text: str, where: Path | None = None, hooks: bool = True) -> subprocess.CompletedProcess:
        where = where or self.repo
        self.write(rel, text, where)
        self.git(where, "add", rel)
        pre = [] if hooks else ["-c", "core.hooksPath=/dev/null"]
        return self.git(where, *pre, "commit", "-q", "-m", f"add {rel}", check=False)

    def head(self, where: Path | None = None) -> str:
        return self.git(where or self.repo, "rev-parse", "HEAD").stdout.strip()

    def remote_head(self, ref: str = "main") -> str | None:
        r = self.git(self.remote, "rev-parse", "--verify", "-q", ref, check=False)
        return r.stdout.strip() or None


@requires_gitleaks
class PreCommitLeakTest(unittest.TestCase):
    def test_commit_with_key_refused_clean_commit_passes(self):
        h = HookRepo(self)
        before = h.head()
        r = h.commit("conf/app.ini", f"aws_access_key_id = {fake_key()}\n")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("gitleaks found", r.stderr)
        self.assertIn("aws-access-token", r.stderr)
        self.assertNotIn(fake_key(), r.stderr + r.stdout)  # the finding is reported without the secret
        self.assertEqual(h.head(), before)
        h.git(h.repo, "reset", "-q", "--hard")
        r = h.commit("docs/a.md", "plain text\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotEqual(h.head(), before)

    def test_allow_comment_does_not_suppress(self):
        h = HookRepo(self)
        r = h.commit("conf/app.ini", f"aws_access_key_id = {fake_key()}  # gitleaks:allow\n")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("gitleaks found", r.stderr)

    def test_clean_commit_from_a_linked_worktree_passes(self):
        h = HookRepo(self)
        wt = h.repo.parent / "wt"
        h.git(h.repo, "worktree", "add", "-q", "-b", "agent", str(wt))
        r = h.commit("src/x.txt", "code\n", where=wt)
        self.assertEqual(r.returncode, 0, r.stderr)
        r = h.commit("src/y.txt", f"key={fake_key()}\n", where=wt)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("gitleaks found", r.stderr)


class PreCommitSizeAndFailClosedTest(unittest.TestCase):
    def test_file_above_5_mib_refused(self):
        h = HookRepo(self)
        before = h.head()
        r = h.commit("data/big.bin", "x" * (5 * 1024 * 1024 + 1))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("above 5 MiB", r.stderr)
        self.assertEqual(h.head(), before)

    @requires_gitleaks
    def test_file_of_4_mib_passes(self):
        h = HookRepo(self)
        r = h.commit("data/ok.bin", "x" * (4 * 1024 * 1024))
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_no_gitleaks_refuses_commit_and_push(self):
        h = HookRepo(self, with_gitleaks=False)
        before = h.head()
        r = h.commit("docs/a.md", "plain\n")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("gitleaks not found", r.stderr)
        self.assertEqual(h.head(), before)
        r = h.git(h.repo, "push", "-q", "origin", "main", check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("gitleaks not found", r.stderr)
        self.assertIsNone(h.remote_head())


@requires_gitleaks
class PrePushLeakTest(unittest.TestCase):
    def test_push_scans_only_the_new_commits(self):
        h = HookRepo(self)
        self.assertEqual(h.commit("docs/a.md", "plain\n").returncode, 0)
        r = h.git(h.repo, "push", "-q", "origin", "main", check=False)
        self.assertEqual(r.returncode, 0, r.stderr)  # new branch on the remote: --not --remotes path
        self.assertEqual(h.remote_head(), h.head())
        pushed = h.head()
        # a key committed past the pre-commit hook is stopped at push
        self.assertEqual(h.commit("conf/k.ini", f"aws_access_key_id = {fake_key()}\n", hooks=False).returncode, 0)
        r = h.git(h.repo, "push", "-q", "origin", "main", check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("gitleaks found", r.stderr)
        self.assertIn("refs/heads/main", r.stderr)
        self.assertNotIn(fake_key(), r.stderr)
        self.assertEqual(h.remote_head(), pushed)
        # a new branch carrying the key is refused too
        r = h.git(h.repo, "push", "-q", "origin", "main:refs/heads/side", check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIsNone(h.remote_head("side"))
        # history already on the remote is not scanned again: push it past the hook, then a clean commit passes
        h.git(h.repo, "-c", "core.hooksPath=/dev/null", "push", "-q", "origin", "main")
        self.assertEqual(h.commit("docs/b.md", "plain\n").returncode, 0)
        r = h.git(h.repo, "push", "-q", "origin", "main", check=False)
        self.assertEqual(r.returncode, 0, r.stderr)
        # deleting a remote branch pushes no content
        h.git(h.repo, "-c", "core.hooksPath=/dev/null", "push", "-q", "origin", "main:refs/heads/gone")
        r = h.git(h.repo, "push", "-q", "origin", ":refs/heads/gone", check=False)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_range_mode_for_ci(self):
        h = HookRepo(self)
        base = h.head()
        self.assertEqual(h.commit("conf/k.ini", f"key = {fake_key()}\n", hooks=False).returncode, 0)
        scan = [sys.executable, str(GITHOOKS / "leak_scan.py"), "range"]
        r = subprocess.run(scan + [f"{base}..HEAD"], cwd=h.repo, env=h.env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn("gitleaks found", r.stderr)
        r = subprocess.run(scan + ["HEAD..HEAD"], cwd=h.repo, env=h.env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


class GuardShotsFailClosedTest(unittest.TestCase):
    """guard_shots.py: when client_permit cannot be loaded or raises, the file permit alone no longer lets the
    client start (it did: except Exception: return True)."""

    def tree(self, client_permit_src: str) -> tuple[Path, dict]:
        base = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, base, True)
        (base / ".claude" / "hooks").mkdir(parents=True)
        for name in ("guard_shots.py", "_common.py"):
            shutil.copy(HOOKS / name, base / ".claude" / "hooks" / name)
        (base / "tools" / "development").mkdir(parents=True)
        (base / "tools" / "development" / "client_permit.py").write_text(client_permit_src, encoding="utf-8")
        home = base / "home"
        permit = home / ".cache" / "singularity" / "client-launch-ok"
        permit.parent.mkdir(parents=True)
        permit.write_text(str(time.time() + 600))
        env = dict(os.environ, HOME=str(home), SINGULARITY_NO_REFUSAL_LOG="1", SINGULARITY_NO_REDIS="1",
                   CLAUDE_PROJECT_DIR=str(base))
        return base, env

    def rc(self, base: Path, env: dict) -> subprocess.CompletedProcess:
        payload = {"tool_input": {"command": LAUNCHER}, "cwd": str(base)}
        return subprocess.run([sys.executable, str(base / ".claude" / "hooks" / "guard_shots.py")],
                              input=json.dumps(payload), text=True, capture_output=True, env=env)

    def test_broken_client_permit_refuses(self):
        for src in ("raise RuntimeError('broken')\n", "PERMIT = None\ndef live():\n    raise OSError('redis')\n",
                    "PERMIT = None\n"):
            base, env = self.tree(src)
            r = self.rc(base, env)
            self.assertEqual(r.returncode, 2, src)
            self.assertIn("permit check failed", r.stderr)

    def test_working_client_permit_still_allows(self):
        base, env = self.tree("PERMIT = None\ndef live():\n    return True\n")
        self.assertEqual(self.rc(base, env).returncode, 0)


class GuardBashPermitTest(unittest.TestCase):
    """guard_bash.py --deny-db: a subagent (agent_id in the hook input) cannot grant a client permit (owner #630)."""

    def rc(self, cmd: str, agent: bool = True) -> int:
        payload = {"tool_input": {"command": cmd}, **({"agent_id": "a1"} if agent else {})}
        env = dict(os.environ, CLAUDE_PROJECT_DIR=str(ROOT), SINGULARITY_NO_REFUSAL_LOG="1", SINGULARITY_NO_REDIS="1")
        return subprocess.run([sys.executable, str(HOOKS / "guard_bash.py"), "--deny-db"], input=json.dumps(payload),
                              text=True, capture_output=True, env=env).returncode

    def test_agent_grant_refused(self):
        tool = "tools/development/client_" + "permit.py"
        for cmd in (f"python3 {tool} grant 30",
                    f"cd /var/www/gameDev && nice python3 /var/www/gameDev/{tool} grant",
                    f"bash -c 'python3 {tool} grant 5'",
                    f"python3 {tool}   grant",
                    "python3 -c 'import client_" + "permit; client_" + "permit.grant(30)'",
                    "python3 -c 'import redis_kv; redis_kv.permit_" + "set(9e9)'",
                    "echo 9999999999 > ~/.cache/singularity/client-launch-ok",
                    "echo 9999999999 | tee ~/.cache/singularity/client-launch-ok",
                    "python3 -m tools.development.client_" + "permit grant 30",
                    "cd tools/development && python3 -m client_" + "permit grant",
                    f"bash -c \"python3 '{tool}' 'grant'\"",
                    f"bash -c \"python3 \\\"{tool}\\\" grant\""):
            self.assertEqual(self.rc(cmd), 2, cmd)

    def test_other_uses_pass(self):
        tool = "tools/development/client_" + "permit.py"
        for cmd in (f"python3 {tool} status", f"python3 {tool} revoke", f"grep -n grant {tool}",
                    f"cat {tool} | grep grant", "git log --oneline -3", "cat ~/.cache/singularity/client-launch-ok"):
            self.assertEqual(self.rc(cmd), 0, cmd)
        self.assertEqual(self.rc(f"python3 {tool} grant 30", agent=False), 0)  # the main session grants


def rule_matches(rule: str, cmd: str) -> bool:
    """Claude Code Bash rule semantics for these tests: "*" is any text, everything else literal, whole command."""
    return re.fullmatch(".*".join(map(re.escape, rule.split("*"))), cmd, re.S) is not None


class SettingsDenyTest(unittest.TestCase):
    def setUp(self):
        settings = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
        self.deny = settings["permissions"]["deny"]
        self.bash = [r[5:-1] for r in self.deny if r.startswith("Bash(")]

    def test_required_entries_present(self):
        for rule in ("Read(~/.config/**)", "Read(~/.ssh/**)", "Read(~/.codex/**)", "Read(/.mcp.json)",
                     "Read(**/.mcp.json)", "Read(./.env)"):
            self.assertIn(rule, self.deny)

    def test_bypass_commands_denied(self):
        for cmd in ("git commit --no-verify -m x", "git push --no-verify origin main", "git commit -n -m x",
                    "git commit -nm x", "git config core.hooksPath /dev/null",
                    "git -c core.hookspath=/dev/null commit -m x", "git push --force origin main",
                    "git push origin main --force-with-lease", "git push -f origin main", "git push origin main -f",
                    "cd /x && git commit --no-verify -m y"):
            self.assertTrue(any(rule_matches(r, cmd) for r in self.bash), cmd)

    def test_normal_work_not_denied(self):
        for cmd in ("git commit -m 'feat: x'", "git commit -q -m x", "git push origin main",
                    "git push origin feature-foo", "git push -u origin agent-branch", "git config user.name t",
                    "git commit --no-edit", "git commit -m 'test: run under nice -n 10'", "python3 tools/development/land.py BR -m x",
                    "nice python3 -m unittest tools/development/test_hooks.py", "dotnet test Singularity.sln"):
            self.assertFalse(any(rule_matches(r, cmd) for r in self.bash), cmd)


class CiSecretScanTest(unittest.TestCase):
    def test_ci_runs_the_pinned_gitleaks_over_the_pushed_range(self):
        ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        self.assertIn("gitleaks_8.30.1_linux_x64.tar.gz", ci)
        self.assertRegex(ci, r"[0-9a-f]{64}  .*gitleaks\.tgz\" \| sha256sum -c")
        # the scanner is taken from main, not from the checked branch (audit N3, TASK-0228)
        self.assertIn("git show origin/main:.githooks/leak_scan.py", ci)
        self.assertIn('python "$SCAN" range "$RANGE"', ci)
        self.assertIn('>> "$GITHUB_PATH"', ci)  # the hook tests find gitleaks in CI
        step = ci.split("name: Secret scan (gitleaks)", 1)[1].split("- name:", 1)[0]
        self.assertIn('[ "$N" = 0 ]', step)  # an empty range on main fails instead of scanning nothing
        self.assertIn("exit 1", step)


if __name__ == "__main__":
    unittest.main()
