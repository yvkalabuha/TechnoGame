#!/usr/bin/env python3
"""Self-tests for route_stats.py (stdlib unittest, fixtures in a temporary runs directory)."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import route_stats  # noqa: E402


def rec(provider, findings, **extra):
    return {"kind": "review", "provider": provider, "result": {"verdict": "accept", "findings": findings},
            "usage": {"prompt_tokens": 10, "completion_tokens": 5}, **extra}


def fnd(sev):
    return {"severity": sev, "path": "a.py", "claim": "c", "evidence": ""}


class RouteStatsTest(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())

    def put(self, name, data, side=None):
        (self.d / name).write_text(json.dumps(data))
        if side is not None:
            (self.d / (name + ".confirm.json")).write_text(json.dumps(side))

    def test_counts_marks_classes_and_time(self):
        self.put("review-T-aaaa-codex.json", rec("codex", [fnd("high"), fnd("low"), fnd("low")],
                                               run={"seconds": 40.0}),
                 {"confirmed": {"1": True, "2": False}, "classes": {"2": "deferred"}})
        self.put("review-T-bbbb-codex.json", rec("codex", [fnd("medium")], run={"seconds": 20.0}))
        self.put("review-T-cccc-deepseek.json", rec("deepseek", [], fallbacks=[{"from": "x", "reason": "r"}]))
        s = route_stats.collect(self.d)
        c = s[("review", "codex")]
        self.assertEqual((c["runs"], c["confirmed"], c["rejected"]["deferred"], c["unmarked"]), (2, 1, 1, 2))
        self.assertEqual(c["findings"], {"high": 1, "medium": 1, "low": 2})
        self.assertEqual((c["timed_runs"], c["seconds"], c["tokens"]), (2, 60.0, 30))
        self.assertEqual(s[("review", "deepseek")]["failed_over"], 1)

    def test_old_records_without_class_or_time_are_readable(self):
        self.put("review-T-aaaa-codex.json", rec("codex", [fnd("high")]), {"confirmed": {"1": False}})
        r = route_stats.collect(self.d)[("review", "codex")]
        self.assertEqual((r["rejected"]["unclassified"], r["timed_runs"]), (1, 0))

    def test_skips_sidecars_invalid_and_broken_files(self):
        self.put("review-T-aaaa-codex-invalid.json", rec("codex", [fnd("high")]))
        self.put("review-T-bbbb-codex.json", rec("codex", []), {"confirmed": {}})
        (self.d / "review-T-cccc-codex.json").write_text("{not json")
        self.assertEqual(route_stats.collect(self.d)[("review", "codex")]["runs"], 1)

    def test_cost_split_evenly_over_deepseek_runs_of_a_task(self):
        from decimal import Decimal
        self.put("review-T-aaaa-deepseek.json", rec("deepseek", [], task="T"))
        self.put("review-T-bbbb-deepseek.json", rec("deepseek", [], task="T"))
        self.put("review-T-cccc-codex.json", rec("codex", [], task="T"))
        self.put("gate-X-deepseek.json", {"kind": "gate", "provider": "deepseek-flash", "item": "docs/ADR-0009-x.md",
                                          "result": {"FINDINGS": []}})
        s = route_stats.collect(self.d, {"T": Decimal("0.30"), "gate:ADR-0009": Decimal("0.05")})
        self.assertEqual(s[("review", "deepseek")]["usd"], Decimal("0.30"))
        self.assertEqual(s[("gate", "deepseek-flash")]["usd"], Decimal("0.05"))
        self.assertIsNone(s[("review", "codex")]["usd"])
        self.assertIsNone(route_stats.collect(self.d)[("review", "deepseek")]["usd"])  # no ledger: no cost
        self.assertIn("| 0.3000 |", route_stats.render(s, "d"))

    def test_gate_records_and_output(self):
        self.put("gate-X-deepseek.json", {"kind": "gate", "provider": "deepseek",
                                          "result": {"FINDINGS": [{"item": "i", "reason": "r", "severity": "medium"}]}})
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(route_stats.main(["--runs", str(self.d), "--date", "2026-11-30", "--ledger-dir", str(self.d / "none")]), 0)
        text = out.getvalue()
        self.assertIn("snapshot 2026-11-30", text)
        self.assertIn("| gate | deepseek | 1 | 0/1/0 |", text)
        self.assertEqual(list(self.d.glob("*stats*")), [])  # read-only


if __name__ == "__main__":
    unittest.main()
