"""Router for the second review (tools/development/route.py, owner #625, #626): order, skips, balancing, determinism."""
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from test_llm_limits import payload, win

from tools.development import route

ROOT = Path(__file__).resolve().parents[3]
NOW = datetime(2026, 11, 26, 19, 40, tzinfo=timezone.utc)  # win() samples are stamped 19:30 that day
WEEK_END = (NOW + timedelta(days=3, hours=12)).isoformat()  # half of the 7d window left: the even pace is 50 %
G7, S7 = "gemini-models:7d", "claude-and-gpt-models:7d"


def old_profiles():
    """Real links and limits with the pre-#652 chain: the lift and skip rules are tested against it, the real order in RealOrderTest."""
    prof = route.load_profiles()
    prof["kinds"]["review-diff"]["chain"] = ["deepseek", "codex", "agy-sonnet", "agy-gemini"]
    return prof


def pool(gem=None, son=None):
    """gemini provider payload parts: used_pct of the two weekly windows (None = no window)."""
    out = []
    for name, used in ((G7, gem), (S7, son)):
        if used is not None:
            out.append(win(name, 100 - used, WEEK_END, used=used))
    return out


def full(gem=60, son=60, codex=60, ds=4.0):
    return payload(gemini=pool(gem, son), codex=[win("7d", 100 - codex, WEEK_END, used=codex)],
                   deepseek=[win("balance", None, value=ds)])


class PickTest(unittest.TestCase):
    def pick(self, p, author="claude", **kw):
        return route.pick("review-diff", author, p, NOW, profiles=old_profiles(), **kw)

    def test_deepseek_when_free_and_sonnet_flagged_for_claude_code(self):
        r = self.pick(full())
        self.assertEqual((r["pick"], r["chain_pos"]), ("deepseek", 0))
        self.assertEqual(r["order"], ["deepseek", "codex", "agy-sonnet", "agy-gemini"])  # owner #627, exactly; Sonnet is only flagged
        self.assertEqual(r["same_family"], ["agy-sonnet"])
        self.assertEqual(r["skipped"], [])

    def test_deepseek_out_goes_to_codex_and_exhausted_everything_picks_nothing(self):
        r = self.pick(full(ds=0))
        self.assertEqual((r["pick"], r["skipped"][0]["link"], r["skipped"][0]["reason"]), ("codex", "deepseek", "limit_out"))
        r = self.pick(payload(deepseek=[win("balance", None, value=0)], gemini=[win(G7, 0, WEEK_END), win(S7, 0, WEEK_END)],
                              codex=[win("7d", 0, WEEK_END)]))
        self.assertEqual((r["pick"], r["order"], len(r["skipped"])), (None, [], 4))

    def test_only_out_is_skipped_short_and_low_stay_but_block_a_lift(self):
        r = self.pick(payload(deepseek=[win("balance", None, value=4)], codex=[win("7d", 30, WEEK_END, enough=False, used=70)]))
        self.assertIn("codex", r["order"])  # short forecast: still in the chain
        self.assertEqual(r["skipped"], [])
        short = full()
        short["providers"][0]["windows"][0] = win(G7, 95, WEEK_END, enough=False, used=5)  # Gemini: far ahead of pace, but short
        r = self.pick(short)
        self.assertEqual((r["order"][0], r["reorder"], "agy-gemini" in r["order"]), ("deepseek", [], True))
        low = full(gem=92)  # 8 % left: low
        self.assertEqual(self.pick(low)["skipped"], [])
        r = self.pick(full(), blocked={"codex": "limit_cached"})
        self.assertNotIn("codex", r["order"])
        self.assertEqual([s["reason"] for s in r["skipped"]], ["limit_cached"])

    def test_rule_b_alone_lifts_an_almost_unused_week(self):
        p = full()
        p["providers"][0]["windows"][0] = win(G7, 97, (NOW + timedelta(days=6)).isoformat(), used=3)  # 97 left vs 85.7 expected: A fails
        r = self.pick(p)
        self.assertEqual(r["reorder"], [{"link": "agy-gemini", "from": 3, "to": 0, "reason": "idle"}])
        p["providers"][0]["windows"][0] = win(G7, 90, (NOW + timedelta(days=6)).isoformat(), used=10)  # neither A nor B
        self.assertEqual(self.pick(p)["reorder"], [])

    def test_claude_family_link_is_never_lifted_even_for_another_author(self):
        r = self.pick(full(gem=60, son=0), author="gemini")  # Sonnet is independent of a Gemini author and idle
        self.assertNotIn("agy-sonnet", [x["link"] for x in r["reorder"]])
        self.assertEqual(r["order"], ["deepseek", "codex", "agy-sonnet", "agy-gemini"])

    def test_failed_attempts_use_up_the_probation_slots(self):
        d = Path(tempfile.mkdtemp())
        lines = [{"ts": (NOW - timedelta(days=k)).isoformat(timespec="seconds"), "outcome": "agy_failed", "provider": "agy-gemini"}
                 for k in (1, 2, 3)] + [{"ts": (NOW - timedelta(days=1)).isoformat(timespec="seconds"), "outcome": "codex_failed"}, "junk"]
        (d / route.ATTEMPTS).write_text("\n".join(x if isinstance(x, str) else json.dumps(x) for x in lines))
        probes = route.probes_from_attempts(d)
        self.assertEqual(sorted(p["link"] for p in probes), ["agy-gemini"] * 3 + ["codex"])
        r = self.pick(full(gem=5), probes=probes)  # three failed lifts: no fourth
        self.assertEqual((r["order"][0], r["reorder"]), ("deepseek", []))
        self.assertEqual(route.probes_from_attempts(d / "missing"), [])

    def test_unknown_limits_keep_the_base_order(self):
        r = self.pick(None)
        self.assertEqual(r["order"], ["deepseek", "codex", "agy-sonnet", "agy-gemini"])
        self.assertEqual(len(r["warnings"]), 4)

    def test_independent_author_keeps_base_order_and_no_same_family(self):
        r = self.pick(full(), author="gemini")
        self.assertEqual(r["order"], ["deepseek", "codex", "agy-sonnet", "agy-gemini"])
        self.assertEqual(r["same_family"], ["agy-gemini"])
        r = self.pick(full(), author="deepseek")
        self.assertEqual((r["same_family"], r["order"]), (["deepseek"], ["deepseek", "codex", "agy-sonnet", "agy-gemini"]))  # flagged, not moved

    def test_idle_subscription_ahead_of_pace_is_lifted_before_deepseek(self):
        r = self.pick(full(gem=5, son=60))  # Gemini week: 95 % left, 50 % expected: rule A
        self.assertEqual(r["order"][:2], ["agy-gemini", "deepseek"])
        self.assertEqual(r["reorder"], [{"link": "agy-gemini", "from": 3, "to": 0, "reason": "surplus_pace"}])
        r = self.pick(full(gem=60, son=60))  # 40 % left against 50 % expected: no lift
        self.assertEqual((r["order"][0], r["reorder"]), ("deepseek", []))

    def test_codex_is_lifted_when_idle_and_the_same_family_link_never_is(self):
        r = self.pick(full(gem=60, son=0, codex=0))
        self.assertEqual(r["order"], ["codex", "deepseek", "agy-sonnet", "agy-gemini"])
        self.assertEqual([x["link"] for x in r["reorder"]], ["codex"])  # Sonnet is idle too, but it is Claude's own family
        r = self.pick(full(gem=0, son=0, codex=60), author="gemini")  # Gemini's own link is idle but stays last
        self.assertEqual(r["order"][-1], "agy-gemini")
        self.assertNotIn("agy-gemini", [x["link"] for x in r["reorder"]])

    def test_unstarted_window_is_a_surplus(self):
        p = payload(gemini=[win(G7, 100, None, used=0), win(S7, 40, WEEK_END, used=60)], deepseek=[win("balance", None, value=4)])
        r = self.pick(p)
        self.assertEqual(r["order"][0], "agy-gemini")

    def test_probation_limit_stops_the_lift(self):
        probes = [{"link": "agy-gemini", "ts": (NOW - timedelta(days=d)).isoformat()} for d in (1, 2, 3)]
        r = self.pick(full(gem=5), probes=probes)
        self.assertEqual((r["order"][0], r["reorder"]), ("deepseek", []))
        old = [{"link": "agy-gemini", "ts": (NOW - timedelta(days=d)).isoformat()} for d in (8, 9, 10)]
        self.assertEqual(self.pick(full(gem=5), probes=old)["order"][0], "agy-gemini")

    def test_deterministic_and_future_probes_do_not_count(self):
        a = self.pick(full(gem=5))
        self.assertEqual(a, self.pick(full(gem=5)))
        future = [{"link": "agy-gemini", "ts": (NOW + timedelta(hours=1)).isoformat()}] * 5
        b = self.pick(full(gem=5), probes=future)
        self.assertEqual((a["order"], a["inputs_sha256"]), (b["order"], b["inputs_sha256"]))
        self.assertNotEqual(a["inputs_sha256"], self.pick(full(gem=5, ds=0))["inputs_sha256"])
        self.assertNotEqual(a["inputs_sha256"], route.pick("review-diff", "claude", full(gem=5), NOW + timedelta(minutes=2), profiles=old_profiles())["inputs_sha256"])

    def test_unreadable_weekly_window_is_unknown_not_a_crash(self):
        for bad in ("bad", 12345, {"x": 1}):
            p = full()
            p["providers"][0]["windows"][0] = win(G7, 95, bad, used=5)
            r = self.pick(p)  # a usable forecast.headroom makes the state ok, the reset time is garbage
            self.assertEqual((r["order"][0], r["reorder"]), ("deepseek", []))
            self.assertTrue(any("agy-gemini" in w and "weekly" in w for w in r["warnings"]))

    def test_hash_follows_the_exact_values_rule_a_compares(self):
        def pick_with(used):
            return self.pick(payload(gemini=pool(60, 60), deepseek=[win("balance", None, value=4)],
                                     codex=[win("7d", 100 - used, WEEK_END, used=used)]))
        lift, stay = pick_with(29.999), pick_with(30.001)  # 70.0 - 50.0 against the 20 points threshold
        self.assertEqual((lift["order"][0], stay["order"][0]), ("codex", "deepseek"))
        self.assertNotEqual(lift["inputs_sha256"], stay["inputs_sha256"])

    def test_unknown_kind_and_link_are_errors(self):
        with self.assertRaises(route.RouteError):
            route.pick("nope", "claude", None, NOW)


class RealOrderTest(unittest.TestCase):
    """The shipped route_profiles.yaml: owner #652 puts Gemini neon first."""

    def test_real_chain_starts_with_agy_gemini(self):
        self.assertEqual(route.load_profiles()["kinds"]["review-diff"]["chain"], ["agy-gemini", "deepseek", "codex", "agy-sonnet"])
        self.assertEqual(route.link_model("agy-gemini"), "gemini-4-neon-high")

    def test_gemini_first_then_falls_through_when_its_window_is_out(self):
        r = route.pick("review-diff", "claude", full(), NOW)
        self.assertEqual((r["pick"], r["order"], r["reorder"]), ("agy-gemini", ["agy-gemini", "deepseek", "codex", "agy-sonnet"], []))
        r = route.pick("review-diff", "claude", full(gem=100), NOW)
        self.assertEqual((r["pick"], r["skipped"][0]["link"]), ("deepseek", "agy-gemini"))

    def test_idle_codex_is_lifted_on_the_real_chain_and_gemini_never_moves(self):
        r = route.pick("review-diff", "claude", full(codex=5), NOW)
        self.assertEqual(r["order"], ["agy-gemini", "codex", "deepseek", "agy-sonnet"])
        self.assertEqual((r["reorder"][0]["link"], r["reorder"][0]["from"], r["reorder"][0]["to"]), ("codex", 2, 1))
        r = route.pick("review-diff", "claude", full(gem=100, codex=5), NOW)
        self.assertEqual(r["pick"], "codex")
        for case in (full(codex=5), full(gem=100, codex=5), full(gem=5, codex=5), full()):
            self.assertNotIn("agy-gemini", [x["link"] for x in route.pick("review-diff", "claude", case, NOW)["reorder"]])

    def test_gemini_author_keeps_gemini_first_but_flagged(self):
        r = route.pick("review-diff", "gemini", full(), NOW)
        self.assertEqual((r["order"][0], r["same_family"]), ("agy-gemini", ["agy-gemini"]))


class CliTest(unittest.TestCase):
    def run_cli(self, p):
        d = Path(tempfile.mkdtemp())
        f = d / "limits.json"
        f.write_text(json.dumps(p))
        args = [sys.executable, str(ROOT / "tools/development/route.py"), "pick", "--kind", "review-diff", "--author", "claude",
                "--now", NOW.isoformat(), "--limits-file", str(f), "--attempts", str(d)]
        a = subprocess.run(args, capture_output=True, text=True, timeout=30, cwd=ROOT)
        b = subprocess.run(args, capture_output=True, text=True, timeout=30, cwd=ROOT)
        self.assertEqual((a.returncode, a.stdout), (b.returncode, b.stdout))  # repeatable
        self.assertEqual(sorted(x.name for x in d.iterdir()), ["limits.json"])  # read-only
        return a, json.loads(a.stdout)

    def test_deepseek_when_it_has_balance(self):
        a, out = self.run_cli(full(gem=100))  # Gemini week used up: the next link in the real chain
        self.assertEqual((a.returncode, out["pick"], out["same_family"]), (0, "deepseek", ["agy-sonnet"]))

    def test_codex_when_deepseek_is_out(self):
        a, out = self.run_cli(full(gem=100, ds=0))
        self.assertEqual((a.returncode, out["pick"], out["skipped"][1]["reason"]), (0, "codex", "limit_out"))

    def test_gemini_first_when_it_has_quota(self):
        a, out = self.run_cli(full())
        self.assertEqual((a.returncode, out["pick"]), (0, "agy-gemini"))

    def test_gemini_first_even_when_idle_and_nothing_to_pick(self):  # a lift of the first link is a no-op: reorder stays empty
        out = self.run_cli(full(gem=5))[1]
        self.assertEqual((out["pick"], out["reorder"]), ("agy-gemini", []))
        a, out = self.run_cli(payload(deepseek=[win("balance", None, value=0)], gemini=[win(G7, 0, WEEK_END), win(S7, 0, WEEK_END)],
                                      codex=[win("7d", 0, WEEK_END)]))
        self.assertEqual((a.returncode, out["pick"]), (3, None))


if __name__ == "__main__":
    unittest.main()
