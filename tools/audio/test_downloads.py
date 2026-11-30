"""Audit C3/C4: checked audio downloads. No network: safe_download._open is replaced by a fake."""
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_listening_pack as blp  # noqa: E402
import prepare_external as pe  # noqa: E402
import safe_download as sd  # noqa: E402


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def serving(data):
    return mock.patch.object(sd, "_open", lambda req, timeout: FakeResp(data))


class UrlChecks(unittest.TestCase):
    def test_file_scheme_refused_and_not_read(self):
        with tempfile.NamedTemporaryFile(suffix=".txt") as t:
            t.write(b"secret")
            t.flush()
            with self.assertRaises(ValueError):
                blp.http("file://" + t.name, binary=True)

    def test_foreign_host_refused(self):
        for u in ("https://evil.example/a.mp3", "https://upload.wikimedia.org.evil.example/a.ogg",
                  "https://user@cdn.freesound.org/a.mp3", "ftp://cdn.freesound.org/a.mp3"):
            with self.assertRaises(sd.DownloadRefused, msg=u):
                sd.check_url(u)

    def test_plain_http_refused_unless_upgraded(self):
        with self.assertRaises(sd.DownloadRefused):
            sd.check_url("http://cdn.freesound.org/a.mp3")
        self.assertEqual(sd.check_url("http://www.scottbuckley.com.au/a.mp3", upgrade_http=True),
                         "https://www.scottbuckley.com.au/a.mp3")

    def test_redirect_to_foreign_target_refused(self):
        with self.assertRaises(sd.DownloadRefused):
            sd._CheckedRedirect().redirect_request(mock.Mock(), None, 302, "Found", {}, "file:///etc/hostname")

    def test_redirect_to_foreign_https_host_refused(self):
        with self.assertRaises(sd.DownloadRefused):
            sd._CheckedRedirect().redirect_request(mock.Mock(), None, 302, "Found", {}, "https://evil.example/a.mp3")

    def test_redirect_downgrade_to_http_refused(self):
        with self.assertRaises(sd.DownloadRefused):
            sd._CheckedRedirect().redirect_request(mock.Mock(), None, 302, "Found", {}, "http://cdn.freesound.org/a.mp3")

    def test_non_default_port_refused(self):
        for u in ("https://cdn.freesound.org:8443/a.mp3", "https://cdn.freesound.org:99999/a.mp3"):
            with self.assertRaises(sd.DownloadRefused, msg=u):
                sd.check_url(u)
        sd.check_url("https://cdn.freesound.org:443/a.mp3")

    def test_listed_host_fetches(self):
        with serving(b"data"):
            self.assertEqual(blp.http("https://cdn.freesound.org/previews/1/1-hq.mp3", binary=True), b"data")

    def test_manifest_hosts_are_allowed(self):
        with open(blp.MANIFEST, encoding="utf-8") as f:
            for s in json.load(f)["sources"].values():
                sd.check_url(s["audio_url"], upgrade_http=True)
                sd.check_url(s["page"], upgrade_http=True)


class HostCheck(unittest.TestCase):
    def test_on_host_compares_the_hostname_not_a_substring(self):
        self.assertTrue(blp.on_host("https://commons.wikimedia.org/wiki/File:A.ogg", "wikimedia.org"))
        self.assertTrue(blp.on_host("https://upload.wikimedia.org/x", "wikimedia.org"))
        self.assertFalse(blp.on_host("https://evil.example/?u=wikimedia.org", "wikimedia.org"))
        self.assertFalse(blp.on_host("https://wikimedia.org.evil.example/", "wikimedia.org"))
        self.assertFalse(blp.on_host("https://notwikimedia.org/", "wikimedia.org"))


class ListeningPackPin(unittest.TestCase):
    INFO = {"title": "t", "author": "a", "licence": "CC0 1.0", "attribution": False, "licence_url": "u",
            "audio_url": "https://cdn.freesound.org/previews/1/1-hq.mp3", "grade": "g"}

    def fetch(self, work, data, pinned_sha, repin=False):
        man = os.path.join(work, "m.json")
        with open(man, "w") as f:
            json.dump({"sources": {"k": {"sha256": pinned_sha}}}, f)
        fake_http = lambda u, binary=False: data if binary else "page"  # noqa: E731
        with mock.patch.object(blp, "SOURCES", {"k": "https://freesound.org/people/x/sounds/1/"}), \
                mock.patch.object(blp, "MANIFEST", man), mock.patch.object(blp, "http", fake_http), \
                mock.patch.object(blp, "parse_page", lambda *a: dict(self.INFO)):
            return blp.fetch_all(work, repin)[0]

    def test_mismatch_is_error_and_file_removed(self):
        with tempfile.TemporaryDirectory() as work:
            with self.assertRaises(sd.HashMismatch):
                self.fetch(work, b"changed", sd.sha256_bytes(b"original"))
            self.assertFalse(os.path.exists(os.path.join(work, "raw", "k.mp3")))

    def test_unpinned_source_needs_repin(self):
        for pin in (None, ""):
            with tempfile.TemporaryDirectory() as work:
                with self.assertRaises(sd.HashMismatch):
                    self.fetch(work, b"x", pin)
                self.assertFalse(os.path.exists(os.path.join(work, "raw", "k.mp3")))
        with tempfile.TemporaryDirectory() as work:
            self.assertEqual(self.fetch(work, b"x", None, repin=True)["k"]["sha256"], sd.sha256_bytes(b"x"))

    def test_refused_url_stops_the_run(self):
        # second review 9c8af861 #1: DownloadRefused is a ValueError and must not be filed as "not obtained"
        with tempfile.TemporaryDirectory() as work, \
                mock.patch.object(blp, "SOURCES", {"k": "https://example.org/page"}), \
                mock.patch.object(blp, "load_pins", lambda: {}), \
                mock.patch.object(blp, "http", side_effect=sd.DownloadRefused("host not allowed")):
            with self.assertRaises(sd.DownloadRefused):
                blp.fetch_all(work)

    def test_not_obtained_source_keeps_its_pin(self):
        pinned = {"a": {"sha256": "aa", "page": "p"}, "b": {"sha256": "bb"}}
        got = {"b": {f: "new" for f in ("page", "audio_url", "sha256", "title", "author", "licence", "licence_url", "grade")}}
        out = blp.manifest_sources(got, [{"key": "a", "page": "p", "reason": "refused"}], pinned)
        self.assertEqual(out["a"], {"sha256": "aa", "page": "p"})
        self.assertEqual(out["b"]["sha256"], "new")

    def test_match_passes(self):
        with tempfile.TemporaryDirectory() as work:
            got = self.fetch(work, b"original", sd.sha256_bytes(b"original"))
            self.assertEqual(got["k"]["sha256"], sd.sha256_bytes(b"original"))

    def test_repin_accepts_change(self):
        with tempfile.TemporaryDirectory() as work:
            got = self.fetch(work, b"changed", sd.sha256_bytes(b"original"), repin=True)
            self.assertEqual(got["k"]["sha256"], sd.sha256_bytes(b"changed"))


class PrepareExternal(unittest.TestCase):
    ITEMS = [("irradiated_skies.ogg", "m/x.ogg", -23.0, 0)]

    def run_main(self, pin):
        with tempfile.TemporaryDirectory() as root, serving(b"abc"), \
                mock.patch.object(pe, "ROOT", root), mock.patch.object(pe, "ITEMS", self.ITEMS), \
                mock.patch.dict(pe.PINS, {"irradiated_skies.ogg": pin}), \
                mock.patch.object(pe.subprocess, "run") as run:
            with self.assertRaises(sd.HashMismatch):
                pe.main()
            run.assert_not_called()  # ffmpeg never sees an unverified file
            self.assertEqual(os.listdir(root), [])

    def test_unpinned_refused(self):
        self.run_main(None)

    def test_mismatch_refused_and_nothing_written(self):
        self.run_main(sd.sha256_bytes(b"other"))

    def test_pinned_match_passes_check(self):
        with mock.patch.dict(pe.PINS, {"a": sd.sha256_bytes(b"abc")}):
            pe.check_pin("a", b"abc")

    def test_foreign_base_refused(self):
        with mock.patch.object(pe, "BASE", "https://evil.example/"), serving(b"abc"), \
                mock.patch.object(pe, "ITEMS", self.ITEMS), self.assertRaises(sd.DownloadRefused):
            pe.main()


if __name__ == "__main__":
    unittest.main()
