"""llmlimits client, consumer states, review chain skip and the capacity.py line (TASK-0211). The source is always pinned."""
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from tools.development import llm_limits as ll
from tools.llm_worker import limitstate, review

ROOT = Path(__file__).resolve().parents[3]
NOW = datetime(2026, 11, 26, 19, 40, tzinfo=timezone.utc)
CMAP = ll.load_map()


def win(name, head, reset=None, enough=True, used=None, value=None):
    return {"window": name, "ok": True, "used_pct": used, "value": value, "resets_at": reset, "sampled_at": "2026-11-26T19:30:00Z",
            "forecast": {"headroom": head, "enough_until_reset": enough}}


def payload(**provs):
    return {"providers": [{"provider": p, "ok": True, "stale": False, "windows": w} for p, w in provs.items()]}


def state(p, consumer):
    return ll.consumer_state(p, consumer, CMAP, NOW)


class StatesTest(unittest.TestCase):
    def test_map_covers_consumers_and_splits_gemini_groups(self):
        self.assertEqual(list(CMAP), ["claude", "codex", "agy-sonnet", "gemini-ui", "deepseek"])
        self.assertEqual(CMAP["agy-sonnet"]["windows"][0], "claude-and-gpt-models:5h")
        self.assertEqual(CMAP["gemini-ui"]["windows"][0], "gemini-models:5h")
        self.assertEqual(CMAP["deepseek"]["usd_low"], 1.0)

    def test_out_takes_latest_reset_of_exhausted_windows(self):
        p = payload(codex=[win("5h", 0, "2026-11-27T01:00:00Z"), win("7d", 0, "2026-11-28T08:04:03Z")])
        s = state(p, "codex")
        self.assertEqual((s["state"], s["resets_at"]), ("out", "2026-11-28T08:04:03+00:00"))

    def test_window_already_reset_since_sample_is_ignored(self):
        p = payload(codex=[win("5h", 0, "2026-11-26T19:21:48Z"), win("7d", 50, "2026-11-28T08:04:03Z")])
        self.assertEqual(state(p, "codex")["state"], "ok")

    def test_short_low_ok_by_forecast_not_advice(self):
        p = payload(claude=[win("5h", 95, "2026-11-26T23:30:00Z"), win("7d", 16, "2026-11-29T04:00:00Z", enough=False)])
        p["advice"] = {"recommendation": "proceed"}
        self.assertEqual(state(p, "claude")["state"], "short")
        self.assertEqual(state(payload(claude=[win("7d", 9, "2026-11-29T04:00:00Z")]), "claude")["state"], "low")
        self.assertEqual(state(payload(claude=[win("7d", 60, "2026-11-29T04:00:00Z")]), "claude")["state"], "ok")

    def test_resets_at_is_the_deciding_window(self):
        p = payload(claude=[win("5h", 95, "2026-11-26T23:30:00Z"), win("7d", 16, "2026-11-29T04:00:00Z", enough=False)])
        self.assertEqual(state(p, "claude")["resets_at"], "2026-11-29T04:00:00+00:00")
        p = payload(claude=[win("5h", 5, "2026-11-26T23:30:00Z"), win("7d", 50, "2026-11-29T04:00:00Z")])
        self.assertEqual(state(p, "claude")["resets_at"], "2026-11-26T23:30:00+00:00")

    def test_gemini_groups_are_independent(self):
        p = payload(gemini=[win("claude-and-gpt-models:7d", 0, "2026-12-02T02:00:00Z"), win("gemini-models:7d", 98, "2026-12-03T13:00:00Z")])
        self.assertEqual(state(p, "agy-sonnet")["state"], "out")
        self.assertEqual(state(p, "gemini-ui")["state"], "ok")

    def test_deepseek_uses_balance_not_ledger_cap(self):
        cap = win("ledger_cap", 0, used=100)
        self.assertEqual(state(payload(deepseek=[win("balance", None, value=4.31), cap]), "deepseek")["state"], "ok")
        self.assertEqual(state(payload(deepseek=[win("balance", None, value=0.5)]), "deepseek")["state"], "low")
        self.assertEqual(state(payload(deepseek=[win("balance", None, value=0.0)]), "deepseek")["state"], "out")

    def test_stale_missing_or_old_sample_is_unknown(self):
        p = payload(codex=[win("7d", 0, "2026-11-28T08:04:03Z")])
        p["providers"][0]["stale"] = True
        self.assertEqual(state(p, "codex")["state"], "unknown")
        self.assertEqual(state(None, "codex")["state"], "unknown")
        self.assertEqual(state(payload(), "codex")["state"], "unknown")
        old = win("7d", 0, "2026-11-28T08:04:03Z")
        old["sampled_at"] = "2026-11-26T10:00:00Z"
        self.assertEqual(state(payload(codex=[old]), "codex")["state"], "unknown")


class BadPayloadTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.cache = self.tmp / "cache.json"

    def from_file(self, data):
        f = self.tmp / "s.json"
        f.write_text(json.dumps(data))
        return ll.check("codex", NOW, "file:" + str(f), self.cache)

    def test_wrong_shapes_are_unknown_not_a_crash(self):
        good = win("7d", 0, "2026-11-28T08:04:03Z")
        bad_head = dict(good, forecast={"headroom": "n/a", "enough_until_reset": True})
        for data in ({"providers": "x"}, {"providers": ["x"]}, [1], "x", {"providers": [{"provider": "codex", "ok": True, "windows": "x"}]},
                     payload(codex=[bad_head])):
            s = self.from_file(data)
            self.assertEqual(s["state"], "unknown", data)
        s = self.from_file(payload(codex=[bad_head]))
        self.assertEqual(s["reason"], "bad payload")
        bad_balance = payload(deepseek=[win("balance", None, value="4.31")])
        self.assertEqual(ll.safe_state(bad_balance, "deepseek", CMAP, NOW)["state"], "unknown")

    def test_corrupt_or_misshapen_cache_is_refetched(self):
        url = "http://127.0.0.1:8790/x"
        for junk in ("{not json", json.dumps({"source": url, "fetched_at": NOW.timestamp(), "payload": {"providers": "x"}}),
                     json.dumps([1, 2])):
            self.cache.write_text(junk)
            orig = ll._fetch
            ll._fetch = lambda s: {"providers": []}
            try:
                self.assertEqual(ll.status(NOW, url, self.cache), {"providers": []})
            finally:
                ll._fetch = orig


class SourceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.cache = self.tmp / "cache.json"

    def test_off_and_unreachable_give_no_data_and_unknown(self):
        self.assertIsNone(ll.status(NOW, "off", self.cache))
        self.assertIsNone(ll.status(NOW, "http://127.0.0.1:9/x", self.cache))
        self.assertIsNone(ll.status(NOW, "http://example.com/status", self.cache))  # not loopback: no request
        self.assertEqual(ll.check("codex", NOW, "off", self.cache)["state"], "unknown")

    def test_file_source_and_line(self):
        f = self.tmp / "s.json"
        f.write_text(json.dumps(payload(codex=[win("7d", 0, "2026-11-28T08:04:03Z")])))
        st = ll.summary(NOW, "file:" + str(f), self.cache)
        self.assertEqual(st["codex"]["state"], "out")
        self.assertIn("codex out until 11-28 08:04Z", ll.line(st))
        self.assertIn("claude unknown", ll.line(st))

    def test_cache_ttl(self):
        calls = []
        orig = ll._fetch
        ll._fetch = lambda s: calls.append(s) or {"providers": []}
        try:
            ll.status(NOW, "http://127.0.0.1:8790/x", self.cache)
            ll.status(NOW + timedelta(seconds=30), "http://127.0.0.1:8790/x", self.cache)
            ll.status(NOW + timedelta(seconds=90), "http://127.0.0.1:8790/x", self.cache)
        finally:
            ll._fetch = orig
        self.assertEqual(len(calls), 2)

    def test_failed_fetch_is_remembered_for_a_minute(self):
        """DEBT-0126: a hanging service costs one timeout a minute, not one per provider of a review."""
        calls = []
        orig = ll._fetch
        ll._fetch = lambda s: calls.append(s) and None
        url = "http://127.0.0.1:8790/x"
        try:
            self.assertIsNone(ll.status(NOW, url, self.cache))
            self.assertIsNone(ll.status(NOW + timedelta(seconds=30), url, self.cache))
            self.assertEqual(len(calls), 1)
            self.assertIsNone(ll.status(NOW + timedelta(seconds=30), "http://127.0.0.1:8790/y", self.cache))  # other source
            self.assertEqual(len(calls), 2)
            ll._fetch = lambda s: calls.append(s) or {"providers": []}
            self.assertEqual(ll.status(NOW + timedelta(seconds=95), "http://127.0.0.1:8790/y", self.cache), {"providers": []})
            self.assertEqual(ll.status(NOW + timedelta(seconds=100), "http://127.0.0.1:8790/y", self.cache), {"providers": []})
        finally:
            ll._fetch = orig
        self.assertEqual(len(calls), 3)


    def test_failed_fetch_keeps_the_last_good_answer(self):
        """DEBT-0128: a failed request must not wipe the last good answer for the fail window."""
        good = {"providers": [{"provider": "codex"}]}
        url = "http://127.0.0.1:8790/x"
        orig = ll._fetch
        try:
            ll._fetch = lambda s: good
            self.assertEqual(ll.status(NOW, url, self.cache), good)
            ll._fetch = lambda s: None
            self.assertEqual(ll.status(NOW + timedelta(seconds=90), url, self.cache), good)  # fetch fails, stale good
            self.assertEqual(ll.status(NOW + timedelta(seconds=100), url, self.cache), good)  # inside the fail window
            self.assertIsNone(ll.status(NOW + timedelta(seconds=700), url, self.cache))  # too stale
        finally:
            ll._fetch = orig


    def test_failed_fetch_does_not_overwrite_a_newer_good_cache(self):
        """A concurrent caller stored a good answer while this fetch was failing: it must survive."""
        newer = {"providers": [{"provider": "claude"}]}
        url = "http://127.0.0.1:8790/x"

        def fetch(s):
            ll._store(self.cache, {"source": url, "fetched_at": (NOW + timedelta(seconds=2)).timestamp(), "payload": newer})
            return None
        orig = ll._fetch
        ll._fetch = fetch
        try:
            self.assertEqual(ll.status(NOW, url, self.cache), newer)
        finally:
            ll._fetch = orig
        self.assertNotIn("failed", json.loads(Path(self.cache).read_text(encoding="utf-8")))


class SessionLineTest(unittest.TestCase):
    def test_only_not_ok_consumers_with_utc_reset(self):
        p = payload(codex=[win("7d", 0, "2026-11-28T10:04:03+02:00")], claude=[win("7d", 60, "2026-11-29T04:00:00Z")],
                    deepseek=[win("balance", None, value=0.5)])
        st = {c: state(p, c) for c in CMAP}
        self.assertEqual(ll.session_line(st), "Лимиты: codex out до 11-28 08:04Z, deepseek low")

    def test_all_ok_or_all_unknown(self):
        p = payload(claude=[win("7d", 60, "2026-11-29T04:00:00Z")])
        self.assertEqual(ll.session_line({c: state(p, c) for c in CMAP}), "Лимиты: всё в норме")
        self.assertIsNone(ll.session_line({c: state(None, c) for c in CMAP}))


class ImageQuotaTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "q.json"

    def test_gemini_ui_ok_but_image_quota_out_until_reset(self):
        p = payload(gemini=[win("gemini-models:5h", 43, "2026-11-26T22:00:00Z")])
        self.assertEqual(state(p, "gemini-ui")["state"], ll.OK)  # the service does not see the image quota
        ll.record_image_quota(2 * 3600 + 59 * 60, NOW, self.path)
        s = ll.image_state(NOW + timedelta(hours=1), self.path)
        self.assertEqual((s["state"], s["resets_at"]), (ll.OUT, "2026-11-26T22:39:00+00:00"))
        self.assertNotIn("assumed", s["reason"])

    def test_after_reset_missing_or_corrupt_file_is_unknown(self):
        self.assertEqual(ll.image_state(NOW, self.path)["state"], ll.UNKNOWN)
        ll.record_image_quota(60, NOW, self.path)
        self.assertEqual(ll.image_state(NOW + timedelta(minutes=2), self.path)["state"], ll.UNKNOWN)
        self.path.write_text("[1]")
        self.assertEqual(ll.image_state(NOW, self.path)["state"], ll.UNKNOWN)

    def test_unknown_reset_is_assumed_for_an_hour_and_marked(self):
        ll.record_image_quota(None, NOW, self.path)
        s = ll.image_state(NOW + timedelta(minutes=30), self.path)
        self.assertEqual(s["state"], ll.OUT)
        self.assertIn("assumed", s["reason"])
        self.assertEqual(ll.image_state(NOW + timedelta(hours=2), self.path)["state"], ll.UNKNOWN)

    def test_session_line_appends_the_extra_part_without_string_compare(self):
        p = payload(claude=[win("7d", 60, "2026-11-29T04:00:00Z")])
        st = {c: state(p, c) for c in CMAP}
        self.assertEqual(ll.session_line(st, "X"), "Лимиты: X")
        p2 = payload(codex=[win("7d", 0, "2026-11-28T10:04:03+02:00")])
        self.assertEqual(ll.session_line({c: state(p2, c) for c in CMAP}, "X"), "Лимиты: codex out до 11-28 08:04Z, X")

    def test_clear_removes_it(self):
        ll.record_image_quota(3600, NOW, self.path)
        ll.clear_image_quota(self.path)
        self.assertEqual(ll.image_state(NOW, self.path)["state"], ll.UNKNOWN)


def out_codex(consumer):
    if consumer == "codex":
        return {"state": "out", "resets_at": "2026-11-28T08:04:03+00:00"}
    return {"state": "ok", "resets_at": None}


class ChainTest(unittest.TestCase):
    def test_codex_out_is_dropped_with_reason_and_time(self):
        fb = []
        chain, reset = review._service_skip(["codex", "deepseek"], out_codex, fb)
        self.assertEqual(chain, ["deepseek"])  # no Claude model takes Codex's place (#623)
        self.assertEqual(fb, [{"from": "codex", "reason": "codex_limit_service", "codex_reset_at": "2026-11-28T08:04:03+00:00"}])
        self.assertEqual(reset, datetime.fromisoformat("2026-11-28T08:04:03+00:00"))

    def test_explicit_provider_never_writes_shared_state(self):
        sd = Path(tempfile.mkdtemp())
        review._service_skip(["codex", "deepseek"], out_codex, [])
        self.assertIsNone(limitstate.limited_until(NOW, sd))

    def test_last_provider_is_never_dropped_and_no_limits_is_noop(self):
        everything_out = lambda c: {"state": "out", "resets_at": None}
        chain, _ = review._service_skip(["codex", "deepseek"], everything_out, [])
        self.assertEqual(chain, ["deepseek"])
        self.assertEqual(review._service_skip(["codex", "deepseek"], None, []), (["codex", "deepseek"], None))


class CapacityTest(unittest.TestCase):
    def run_cap(self, source, *args):
        env = {"SINGULARITY_LLM_LIMITS": source, "PATH": "/usr/bin:/bin", "HOME": tempfile.mkdtemp()}
        return subprocess.run([sys.executable, str(ROOT / "tools/development/capacity.py"), *args], capture_output=True, text=True,
                              env=env, timeout=20, cwd=ROOT)

    def test_off_prints_unknown_line_and_json_field(self):
        r = self.run_cap("off")
        self.assertIn("limits: claude unknown", r.stdout)
        data = json.loads(self.run_cap("off", "--json").stdout)
        self.assertEqual(data["limits"]["codex"]["state"], "unknown")
        self.assertIn("agent_slots_free", data)

    def test_file_source_shows_out(self):
        f = Path(tempfile.mkdtemp()) / "s.json"
        # capacity.py runs on the real clock and distrusts samples older than llm_limits.MAX_AGE, so sample "now"
        w = win("7d", 0, "2099-01-01T00:00:00Z")
        w["sampled_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        f.write_text(json.dumps(payload(codex=[w])))
        self.assertIn("codex out until", self.run_cap("file:" + str(f)).stdout)


if __name__ == "__main__":
    unittest.main()
