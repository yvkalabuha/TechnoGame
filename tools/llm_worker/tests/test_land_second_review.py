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

    def test_only_a_diagnostic_file_means_no_review(self):
        self.put("review-TASK-0001-aaaaaaaa-deepseek-invalid.json", provider="deepseek", error="boom")
        ok, line = land.second_review(self.root, "TASK-0001", "b" * 40, HEAD, run=False)
        self.assertFalse(ok)
        self.assertIn("no review record", line)


if __name__ == "__main__":
    unittest.main()
