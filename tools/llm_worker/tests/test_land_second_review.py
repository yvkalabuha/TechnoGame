"""land.second_review reads the review record, never a diagnostic file of a provider that failed before it."""
import json
import os
from unittest import mock
import tempfile
import unittest
from pathlib import Path

from tools.development import land
from tools.llm_worker import seal

HEAD = "a" * 40
RESULT = {"verdict": "accept", "findings": [], "summary": "ok"}


class _Base(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.runs = self.root / "tools" / "llm_worker" / "runs"
        self.runs.mkdir(parents=True)
        self.key = self.root / "seal.key"
        patcher = mock.patch.dict(os.environ, {seal.KEY_ENV: str(self.key)})
        patcher.start()
        self.addCleanup(patcher.stop)

    def put(self, name, sealed=True, **rec):
        rec = {"kind": "review", "head": HEAD, "task": "TASK-0001", "base": "b" * 40, **rec}
        (self.runs / name).write_text(json.dumps(seal.sign_record(rec) if sealed else rec))

    def marks(self, name, confirmed):
        """Sidecar of marks as review-confirm writes it: sealed and bound to the record."""
        rec = json.loads((self.runs / name).read_text())
        (self.runs / (name + ".confirm.json")).write_text(json.dumps(seal.sign_marks({"confirmed": confirmed}, rec)))


class SecondReviewRecordTest(_Base):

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
        self.marks("review-TASK-0001-aaaaaaaa-deepseek.json", {"1": False})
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
        self.marks("review-TASK-0001-aaaaaaaa-codex.json", {"1": False})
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


class SealTest(_Base):
    NAME = "review-TASK-0001-aaaaaaaa-codex.json"

    def good(self, **kw):
        self.put(self.NAME, provider="codex", result=RESULT, created_at="2026-11-29T10:00:00+00:00", **kw)

    def test_sealed_record_passes(self):
        self.good()
        self.assertTrue(land.second_review(self.root, "TASK-0001", "b" * 40, HEAD, run=False)[0])

    def test_forged_accept_without_seal_is_refused(self):
        self.good(sealed=False)
        ok, msg = land.second_review(self.root, "TASK-0001", "b" * 40, HEAD, run=False)
        self.assertFalse(ok)
        self.assertIn("no sealed review record", msg)

    def test_edited_record_is_refused(self):
        self.put(self.NAME, provider="codex", created_at="2026-11-29T10:00:00+00:00",
                 result={"verdict": "changes_requested", "findings": [], "summary": "x"})
        p = self.runs / self.NAME
        rec = json.loads(p.read_text())
        rec["result"]["verdict"] = "accept"  # edited after signing
        p.write_text(json.dumps(rec))
        self.assertFalse(land.second_review(self.root, "TASK-0001", "b" * 40, HEAD, run=False)[0])

    def test_record_sealed_with_another_key_is_refused(self):
        self.good()
        self.key.unlink()
        self.assertFalse(land.second_review(self.root, "TASK-0001", "b" * 40, HEAD, run=False)[0])

    def test_forged_marks_do_not_close_a_finding(self):
        finding = {"severity": "high", "path": "a.py", "line": 1, "claim": "bad"}
        self.put(self.NAME, provider="codex", created_at="2026-11-29T10:00:00+00:00",
                 result={"verdict": "changes_requested", "findings": [finding], "summary": "x"})
        side = self.runs / (self.NAME + ".confirm.json")
        side.write_text(json.dumps({"confirmed": {"1": False}}))
        ok, msg = land.second_review(self.root, "TASK-0001", "b" * 40, HEAD, run=False)
        self.assertFalse(ok)
        self.assertIn("open high", msg)

    def test_sealed_marks_close_a_finding_and_cannot_move_to_another_record(self):
        finding = {"severity": "high", "path": "a.py", "line": 1, "claim": "bad"}
        self.put(self.NAME, provider="codex", created_at="2026-11-29T10:00:00+00:00",
                 result={"verdict": "changes_requested", "findings": [finding], "summary": "x"})
        rec = json.loads((self.runs / self.NAME).read_text())
        body = seal.sign_marks({"confirmed": {"1": False}}, rec)
        side = self.runs / (self.NAME + ".confirm.json")
        side.write_text(json.dumps(body))
        self.assertTrue(land.second_review(self.root, "TASK-0001", "b" * 40, HEAD, run=False)[0])
        other = seal.sign_record({**rec, "created_at": "2026-11-29T11:00:00+00:00"})
        (self.runs / self.NAME).write_text(json.dumps(other))
        self.assertFalse(land.second_review(self.root, "TASK-0001", "b" * 40, HEAD, run=False)[0])

    def test_record_sealed_for_a_narrower_base_is_refused(self):
        self.good(base="c" * 40)  # a review of a smaller diff of the same head
        ok, msg = land.second_review(self.root, "TASK-0001", "b" * 40, HEAD, run=False)
        self.assertFalse(ok)
        self.assertIn("no sealed review record", msg)

    def test_record_sealed_for_another_task_is_refused(self):
        self.good(task="TASK-0002")
        self.assertFalse(land.second_review(self.root, "TASK-0001", "b" * 40, HEAD, run=False)[0])

    def test_record_sealed_with_a_different_key_is_refused(self):
        self.good()
        self.key.write_bytes(b"k" * 32)  # another key, same owner and mode
        os.chmod(self.key, 0o600)
        self.assertFalse(land.second_review(self.root, "TASK-0001", "b" * 40, HEAD, run=False)[0])

    def test_key_creation_leaves_a_whole_key_and_no_temp_file(self):
        seal.load_key(create=True)
        self.assertEqual(len(self.key.read_bytes()), 32)
        self.assertEqual([p.name for p in self.root.iterdir() if p.name.startswith(".seal-key-")], [])

    def test_key_with_open_mode_is_not_used(self):
        self.good()
        os.chmod(self.key, 0o644)
        self.assertFalse(seal.verify_record(json.loads((self.runs / self.NAME).read_text())))
