"""TASK-0224: land.py gates for protection paths, write zones and verify.py taken from main."""
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("land_protection_mod", REPO / "tools" / "development" / "land.py")
land = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(land)

ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")


def git(repo, *a):
    return subprocess.run(["git", "-C", str(repo), *a], check=True, capture_output=True, text=True, env=ENV).stdout.strip()


def put(repo, name, text):
    p = Path(repo) / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


class ProtectedPathsTest(unittest.TestCase):
    def test_protection_paths_need_second_review(self):
        files = [".claude/hooks/guard_zone.py", ".claude/settings.json", ".githooks/pre-commit",
                 ".github/workflows/ci.yml", "CLAUDE.md"]
        self.assertEqual(land.needs_second_review(files, REPO), files)

    def test_plain_docs_and_development_do_not(self):
        files = ["docs/a.md", "development/PLAN.md", "development/tasks/TASK-0001-x.md"]
        self.assertEqual(land.needs_second_review(files, REPO), [])


class ZoneGateTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for rel in (".claude/hooks/_common.py", ".claude/agents/developer.md", "tools/development/zone_check.py"):
            put(self.root, rel, (REPO / rel).read_text(encoding="utf-8"))
        put(self.root, "development/tasks/TASK-0001-x.md", "---\nid: TASK-0001\nagent: developer\n---\n")
        put(self.root, "development/tasks/TASK-0002-x.md", "---\nid: TASK-0002\nagent: orchestrator\n---\n")
        put(self.root, "development/tasks/TASK-0003-x.md", "---\nid: TASK-0003\nagent: ghost\n---\n")
        put(self.root, "development/tasks/TASK-0004-x.md",
            "---\nid: TASK-0004\nagent: developer\nwrite_paths: [.claude/hooks/**, \"CLAUDE.md\"]   # O-120\n---\n")

    def test_inside_zone_passes(self):
        ok, msg = land.zone_gate(self.root, "agent-x", "TASK-0001", ["tools/a.py", "tests/b.cs"])
        self.assertTrue(ok, msg)

    def test_write_outside_zone_refused(self):
        ok, msg = land.zone_gate(self.root, "agent-x", "TASK-0001", ["tools/a.py", ".claude/hooks/guard_zone.py", "docs/x.md"])
        self.assertFalse(ok)
        self.assertIn(".claude/hooks/guard_zone.py", msg)

    def test_unknown_task_and_unreadable_zone_refused(self):
        self.assertFalse(land.zone_gate(self.root, "b", "TASK-0099", ["tools/a.py"])[0])
        self.assertFalse(land.zone_gate(self.root, "b", "TASK-0003", ["tools/a.py"])[0])

    def test_write_paths_widen_the_zone_of_that_task_only(self):
        hook = [".claude/hooks/guard_zone.py", "tools/a.py"]
        self.assertTrue(land.zone_gate(self.root, "b", "TASK-0004", hook)[0])
        self.assertFalse(land.zone_gate(self.root, "b", "TASK-0001", hook)[0])  # same agent, no write_paths
        ok, msg = land.zone_gate(self.root, "b", "TASK-0004", [".claude/settings.json"])
        self.assertFalse(ok, msg)  # outside the listed globs too

    def test_orch_branch_and_orchestrator_task_are_not_checked(self):
        self.assertTrue(land.zone_gate(self.root, "orch/x", "TASK-0001", ["src/x.cs"])[0])
        self.assertTrue(land.zone_gate(self.root, "b", "TASK-0002", ["docs/x.md"])[0])

    def test_no_task_is_refused_unless_the_diff_is_docs_or_development(self):
        self.assertTrue(land.zone_gate(self.root, "b", "", ["docs/x.md", "development/PLAN.md"])[0])
        ok, msg = land.zone_gate(self.root, "b", "", ["docs/x.md", "tools/a.py"])
        self.assertFalse(ok)
        self.assertIn("tools/a.py", msg)

    def test_zone_comes_from_main_not_from_the_branch(self):
        # the checker reads agents/*.md under root (main); a branch copy is never consulted
        agent = self.root / ".claude" / "agents" / "developer.md"
        agent.write_text(agent.read_text(encoding="utf-8").replace('--allow "tools/**"', ""), encoding="utf-8")
        self.assertFalse(land.zone_gate(self.root, "b", "TASK-0001", ["tools/a.py"])[0])

    def test_sys_path_is_restored(self):
        before = list(sys.path)
        land.zone_gate(self.root, "b", "TASK-0001", ["tools/a.py"])
        self.assertEqual(sys.path, before)


class VerifyFromMainTest(unittest.TestCase):
    def test_verify_runs_the_copy_from_base_against_the_tree(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        repo = Path(tmp.name) / "repo"
        repo.mkdir()
        git(repo, "init", "-q", "-b", "main")
        git(repo, "config", "user.name", "t")
        git(repo, "config", "user.email", "t@t")
        main_src = ("import os, sys\nfrom pathlib import Path\n"
                    "print('VERIFY=main ROOT=' + str(Path(__file__).resolve().parents[2]) + ' SANDBOX_ROOT=' + os.environ['SINGULARITY_SANDBOX_ROOT'] + ' ARGS=' + ','.join(sys.argv[1:]))\n")
        put(repo, "tools/development/verify.py", main_src)
        put(repo, "tools/llm_worker/sandbox.py", "MAIN_SANDBOX\n")
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "main")
        base = git(repo, "rev-parse", "HEAD")
        tree = Path(tmp.name) / "tree"  # the merged tree carries the branch's own (hostile) verify.py
        put(tree, "tools/development/verify.py", "print('VERIFY=branch')\n")
        put(tree, "tools/llm_worker/sandbox.py", "BRANCH_SANDBOX\n")
        holder = Path(tempfile.mkdtemp(prefix="land-verify-test-"))
        self.addCleanup(shutil.rmtree, holder, True)
        cmd = land.verify_command(repo, base, tree, ["--full"], holder)
        out = subprocess.run(cmd, cwd=tree, capture_output=True, text=True).stdout
        self.assertIn("VERIFY=main", out)
        self.assertNotIn("VERIFY=branch", out)
        self.assertIn(f"ROOT={tree.resolve()}", out)
        self.assertIn(f"SANDBOX_ROOT={holder}", out)
        self.assertEqual((holder / "tools/llm_worker/sandbox.py").read_text(), "MAIN_SANDBOX\n")  # from base, not the tree
        self.assertIn("ARGS=--full", out)  # old verify.py without the flag does not get --sandbox-test
        self.assertNotIn("--sandbox-test", out)

    def test_sandbox_flag_is_passed_when_main_verify_knows_it(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        repo = Path(tmp.name)
        git(repo, "init", "-q", "-b", "main")
        put(repo, "tools/development/verify.py", "# knows '--sandbox-test'\n")
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "main")
        holder = Path(tempfile.mkdtemp(prefix="land-verify-test-"))
        self.addCleanup(shutil.rmtree, holder, True)
        cmd = land.verify_command(repo, git(repo, "rev-parse", "HEAD"), repo, [], holder)
        self.assertEqual(cmd[-1], "--sandbox-test")


class TaskFrontMatterTest(unittest.TestCase):
    def zone(self, text):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        put(tmp.name, "development/tasks/TASK-0001-x.md", text)
        return land.task_zone(Path(tmp.name), "TASK-0001")

    def test_block_list_and_brackets_in_globs(self):
        self.assertEqual(self.zone("---\nagent: developer\nwrite_paths:\n  - .claude/hooks/**   # why\n  - 'src/[ab]*.cs'\n---\n"),
                         ("developer", [".claude/hooks/**", "src/[ab]*.cs"]))
        self.assertEqual(self.zone("---\nagent: developer\nwrite_paths: [src/[ab]*.cs, \"x/**\"]\n---\n"),
                         ("developer", ["src/[ab]*.cs", "x/**"]))

    def test_only_the_front_matter_counts(self):
        text = "---\nagent: developer\n---\n# T\nwrite_paths: [.claude/**]\nagent: orchestrator\n"
        self.assertEqual(self.zone(text), ("developer", []))
        self.assertIsNone(self.zone("# no front matter\nagent: developer\nwrite_paths: [x]\n"))

    def test_empty_and_missing_list(self):
        self.assertEqual(self.zone("---\nagent: developer\nwrite_paths: []\nrelated: [a]\n---\n"), ("developer", []))
        self.assertEqual(self.zone("---\nagent: developer\nwrite_paths:\ntags: [a]\n---\n"), ("developer", []))


class RunRefusalTest(unittest.TestCase):
    """land.run in a throwaway repository: a branch changing a protection path is refused without a review."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        git(self.repo, "init", "-q", "-b", "main")
        git(self.repo, "config", "user.name", "t")  # land.py merges with the process environment: CI has no identity
        git(self.repo, "config", "user.email", "t@t")
        lw = self.repo / "tools" / "llm_worker"
        lw.mkdir(parents=True)
        for n in ("risk.py", "paths.py", "risk_paths.json"):
            shutil.copy(REPO / "tools" / "llm_worker" / n, lw / n)
        (lw / "__init__.py").write_text("")
        put(self.repo, "README.md", "x\n")
        put(self.repo, "tools/development/verify.py", "print(1)\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "base")

    def branch_with(self, rel):
        git(self.repo, "checkout", "-q", "-b", "feature")
        put(self.repo, rel, "changed\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "change")
        git(self.repo, "checkout", "-q", "main")

    def land(self, *extra):
        old = os.getcwd()
        os.chdir(self.repo)
        try:
            with mock.patch.object(sys, "argv", ["land.py", "feature", "-m", "m", *extra]), \
                 mock.patch.object(land, "run_verify", return_value=1):
                return land.run({"steps": {}})
        finally:
            os.chdir(old)

    def test_hook_change_without_task_is_refused_before_any_merge(self):
        self.branch_with(".claude/hooks/guard_zone.py")
        self.assertEqual(self.land(), 8)  # no --task and files outside docs/development: stopped by the zone gate
        self.assertEqual(self.land("--task", "TASK-0099"), 8)  # unknown task

    def test_hook_change_with_write_paths_task_passes_the_zone_gate(self):
        for rel in (".claude/hooks/_common.py", ".claude/agents/developer.md", "tools/development/zone_check.py"):
            put(self.repo, rel, (REPO / rel).read_text(encoding="utf-8"))
        put(self.repo, "development/tasks/TASK-0004-x.md",
            "---\nid: TASK-0004\nagent: developer\nwrite_paths: [.claude/hooks/**]\n---\n")
        put(self.repo, "development/tasks/TASK-0005-x.md", "---\nid: TASK-0005\nagent: developer\n---\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "tasks")
        self.branch_with(".claude/hooks/guard_zone.py")
        self.assertEqual(self.land("--task", "TASK-0005"), 8)  # developer zone alone: refused
        # with write_paths the zone gate passes; the protection path then needs the review (6 without a record)
        with mock.patch.object(land, "second_review", return_value=(False, "no review record")):
            self.assertEqual(self.land("--task", "TASK-0004"), 6)

    def test_protected_file_renamed_into_docs_is_still_seen(self):
        put(self.repo, ".claude/hooks/guard_zone.py", "print(1)\n" * 20)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "hook")
        git(self.repo, "checkout", "-q", "-b", "feature")
        (self.repo / "docs").mkdir()
        git(self.repo, "mv", ".claude/hooks/guard_zone.py", "docs/guard_zone.py.txt")
        git(self.repo, "commit", "-q", "-m", "move")
        git(self.repo, "checkout", "-q", "main")
        self.assertEqual(self.land(), 8)  # with rename detection the diff names only docs/ and the landing goes on

    def test_code_change_without_task_is_refused_with_code_8(self):
        self.branch_with("src/a.cs")
        self.assertEqual(self.land(), 8)

    def test_docs_change_goes_on_to_verify(self):
        self.branch_with("docs/a.md")
        self.assertEqual(self.land(), 1)  # 1 = the (mocked) verify failed: no review was demanded


class UnmarkedFindingsHintTest(unittest.TestCase):
    """TASK-0226: findings of an earlier head's review that carry no mark are listed after landing."""

    def test_hint_lists_only_unmarked_findings_of_ancestor_heads(self):
        import json
        repo = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, repo, True)
        git(repo, "init", "-q", "-b", "main")
        put(repo, "a.txt", "1")
        git(repo, "add", "-A"); git(repo, "commit", "-qm", "one")
        old = git(repo, "rev-parse", "HEAD")
        put(repo, "a.txt", "2")
        git(repo, "commit", "-qam", "two")
        new = git(repo, "rev-parse", "HEAD")
        runs = repo / "tools" / "llm_worker" / "runs"
        runs.mkdir(parents=True)
        fs = [{"severity": "high"}, {"severity": "low"}, {"severity": "low"}]
        rec = {"kind": "review", "head": old, "result": {"findings": fs}}
        (runs / f"review-TASK-1-{old[:8]}-codex.json").write_text(json.dumps(rec))
        (runs / f"review-TASK-1-{old[:8]}-codex.json.confirm.json").write_text(json.dumps({"confirmed": {"2": False, "3": True}}))
        (runs / f"review-TASK-1-{new[:8]}-codex.json").write_text(json.dumps({**rec, "head": new}))  # the landed head
        (runs / "review-TASK-1-ffffffff-codex.json").write_text(json.dumps({**rec, "head": "f" * 40}))  # not an ancestor
        got = land.unmarked_earlier_findings(repo, "TASK-1", new)
        self.assertEqual(got, [(f"review-TASK-1-{old[:8]}-codex.json", [1])])
        self.assertEqual(land.unmarked_earlier_findings(repo, "TASK-2", new), [])


if __name__ == "__main__":
    unittest.main()
