"""land.second_review reads the review record, never a diagnostic file of a provider that failed before it."""
import json
import tempfile
import unittest
from pathlib import Path

from tools.development import land

HEAD = "a" * 40
RESULT = {"verdict": "accept", "findings": [], "summary": "ok"}


class SecondReviewRecordTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.runs = self.root / "tools" / "llm_worker" / "runs"
        self.runs.mkdir(parents=True)

    def put(self, name, **rec):
        (self.runs / name).write_text(json.dumps({"kind": "review", "head": HEAD, **rec}))

    def test_invalid_diagnostic_file_does_not_hide_the_successful_review(self):
        self.put("review-TASK-0001-aaaaaaaa-codex.json", provider="codex", result=RESULT, created_at="2026-11-29T10:00:00+00:00")
        # sorts after "-codex": DeepSeek failed first and left its raw answer, Codex then succeeded
        self.put("review-TASK-0001-aaaaaaaa-deepseek-invalid.json", provider="deepseek", error="boom", created_at="2026-11-29T09:00:00+00:00")
        ok, line = land.second_review(self.root, "TASK-0001", "b" * 40, HEAD, run=False)
        self.assertTrue(ok, line)
        self.assertIn("codex", line)

    def test_later_explicit_accept_does_not_override_auto_changes(self):
        """DEBT-0136: the auto-route verdict stands against a later explicit --provider accept."""
        changes = {"verdict": "changes_requested", "summary": "no",
                   "findings": [{"severity": "high", "path": "a.py", "line": 1, "claim": "bad"}]}
        self.put("review-TASK-0001-aaaaaaaa-deepseek.json", provider="deepseek", result=changes, route={"chain": []},
                 created_at="2026-11-29T09:00:00+00:00")
        self.put("review-TASK-0001-aaaaaaaa-codex.json", provider="codex", result=RESULT, created_at="2026-11-29T10:00:00+00:00")
        ok, line = land.second_review(self.root, "TASK-0001", "b" * 40, HEAD, run=False)
        self.assertFalse(ok)
        self.assertIn("deepseek", line)

    def test_auto_record_with_all_findings_rejected_lands_despite_explicit_accept(self):
        changes = {"verdict": "changes_requested", "summary": "no",
                   "findings": [{"severity": "medium", "path": "a.py", "line": 1, "claim": "bad"}]}
        self.put("review-TASK-0001-aaaaaaaa-deepseek.json", provider="deepseek", result=changes, route={"chain": []},
                 created_at="2026-11-29T09:00:00+00:00")
        (self.runs / "review-TASK-0001-aaaaaaaa-deepseek.json.confirm.json").write_text(json.dumps({"confirmed": {"1": False}}))
        self.put("review-TASK-0001-aaaaaaaa-codex.json", provider="codex", result=RESULT, created_at="2026-11-29T10:00:00+00:00")
        ok, line = land.second_review(self.root, "TASK-0001", "b" * 40, HEAD, run=False)
        self.assertTrue(ok, line)
        self.assertIn("deepseek", line)

    def test_newer_explicit_with_open_medium_refuses_even_if_auto_accepts(self):
        med = {"verdict": "changes_requested", "summary": "x",
               "findings": [{"severity": "medium", "path": "a.py", "line": 1, "claim": "bad"}]}
        self.put("review-TASK-0001-aaaaaaaa-deepseek.json", provider="deepseek", result=RESULT, route={"chain": []},
                 created_at="2026-11-29T09:00:00+00:00")
        self.put("review-TASK-0001-aaaaaaaa-codex.json", provider="codex", result=med, created_at="2026-11-29T10:00:00+00:00")
        ok, line = land.second_review(self.root, "TASK-0001", "b" * 40, HEAD, run=False)
        self.assertFalse(ok)
        self.assertIn("review-TASK-0001-aaaaaaaa-codex.json", line)
        self.assertIn("review-TASK-0001-aaaaaaaa-deepseek.json", line)

    def test_newer_explicit_with_rejected_findings_does_not_refuse(self):
        med = {"verdict": "changes_requested", "summary": "x",
               "findings": [{"severity": "medium", "path": "a.py", "line": 1, "claim": "bad"}]}
        self.put("review-TASK-0001-aaaaaaaa-deepseek.json", provider="deepseek", result=RESULT, route={"chain": []},
                 created_at="2026-11-29T09:00:00+00:00")
        self.put("review-TASK-0001-aaaaaaaa-codex.json", provider="codex", result=med, created_at="2026-11-29T10:00:00+00:00")
        (self.runs / "review-TASK-0001-aaaaaaaa-codex.json.confirm.json").write_text(json.dumps({"confirmed": {"1": False}}))
        ok, line = land.second_review(self.root, "TASK-0001", "b" * 40, HEAD, run=False)
        self.assertTrue(ok, line)

    def test_same_second_explicit_with_open_high_refuses(self):
        high = {"verdict": "changes_requested", "summary": "x",
                "findings": [{"severity": "high", "path": "a.py", "line": 1, "claim": "bad"}]}
        self.put("review-TASK-0001-aaaaaaaa-deepseek.json", provider="deepseek", result=RESULT, route={"chain": []},
                 created_at="2026-11-29T09:00:00+00:00")
        self.put("review-TASK-0001-aaaaaaaa-codex.json", provider="codex", result=high, created_at="2026-11-29T09:00:00+00:00")
        ok, line = land.second_review(self.root, "TASK-0001", "b" * 40, HEAD, run=False)
        self.assertFalse(ok)
        self.assertIn("codex", line)

    def test_newer_explicit_changes_with_a_low_finding_refuses(self):
        low = {"verdict": "changes_requested", "summary": "x",
               "findings": [{"severity": "low", "path": "a.py", "line": 1, "claim": "nit"}]}
        self.put("review-TASK-0001-aaaaaaaa-deepseek.json", provider="deepseek", result=RESULT, route={"chain": []},
                 created_at="2026-11-29T09:00:00+00:00")
        self.put("review-TASK-0001-aaaaaaaa-codex.json", provider="codex", result=low, created_at="2026-11-29T10:00:00+00:00")
        ok, line = land.second_review(self.root, "TASK-0001", "b" * 40, HEAD, run=False)
        self.assertFalse(ok)

    def test_older_explicit_record_does_not_refuse_the_auto_one(self):
        self.put("review-TASK-0001-aaaaaaaa-codex.json", provider="codex",
                 result={"verdict": "changes_requested", "summary": "x", "findings": []}, created_at="2026-11-29T08:00:00+00:00")
        self.put("review-TASK-0001-aaaaaaaa-deepseek.json", provider="deepseek", result=RESULT, route={"chain": []},
                 created_at="2026-11-29T09:00:00+00:00")
        ok, line = land.second_review(self.root, "TASK-0001", "b" * 40, HEAD, run=False)
        self.assertTrue(ok, line)
        self.assertIn("deepseek", line)

    def test_only_a_diagnostic_file_means_no_review(self):
        self.put("review-TASK-0001-aaaaaaaa-deepseek-invalid.json", provider="deepseek", error="boom")
        ok, line = land.second_review(self.root, "TASK-0001", "b" * 40, HEAD, run=False)
        self.assertFalse(ok)
        self.assertIn("no review record", line)


if __name__ == "__main__":
    unittest.main()
