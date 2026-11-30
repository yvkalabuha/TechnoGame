"""Checked downloads for the audio tools (code audit C3, C4).

Only https on a short list of hosts is fetched; redirects are checked the same way; file:// and other schemes are refused.
"""
import hashlib
import urllib.parse
import urllib.request

# Hosts the audio tools really use (checked against tools/audio/listening_pack_manifest.json and the script sources).
ALLOWED_HOSTS = frozenset({
    "freesound.org", "www.freesound.org", "cdn.freesound.org",
    "bigsoundbank.com", "www.bigsoundbank.com",
    "commons.wikimedia.org", "upload.wikimedia.org",
    "scottbuckley.com.au", "www.scottbuckley.com.au",
    "opengameart.org",
})


class DownloadRefused(ValueError):
    """The address is not https on an allowed host."""


class HashMismatch(Exception):
    """Downloaded bytes do not match the pinned sha256. Deliberately not a ValueError: callers must not skip it."""


def check_url(url, upgrade_http=False):
    """Returns the url to fetch or raises DownloadRefused. upgrade_http turns http:// of a listed host into https://."""
    parts = urllib.parse.urlsplit(url)
    scheme = parts.scheme.lower()
    if scheme == "http" and upgrade_http:
        scheme = "https"
    if scheme != "https":
        raise DownloadRefused("only https is allowed: %r" % url)
    host = (parts.hostname or "").lower()
    try:
        port = parts.port
    except ValueError:
        raise DownloadRefused("bad port: %r" % url)
    if host not in ALLOWED_HOSTS or parts.username or parts.password:
        raise DownloadRefused("host is not on the allowed list: %r" % host)
    if port not in (None, 443):
        raise DownloadRefused("only port 443 is allowed: %r" % url)
    return urllib.parse.urlunsplit((scheme,) + tuple(parts)[1:])


class _CheckedRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


# No FileHandler/FTPHandler: only http(s) can be opened even if a check were bypassed.
_OPENER = urllib.request.OpenerDirector()
for _h in (urllib.request.HTTPHandler, urllib.request.HTTPSHandler, urllib.request.HTTPDefaultErrorHandler,
           _CheckedRedirect, urllib.request.HTTPErrorProcessor):
    _OPENER.add_handler(_h())


def _open(req, timeout):
    return _OPENER.open(req, timeout=timeout)


def fetch_bytes(url, headers=None, timeout=120):
    req = urllib.request.Request(check_url(url, upgrade_http=True), headers=headers or {})
    with _open(req, timeout) as r:
        return r.read()


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()
