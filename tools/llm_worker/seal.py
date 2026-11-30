"""Seal of a second-review record (audit C18, TASK-0230).

land.py decides on a review record stored in the working copy, which any process of the user can write. The
llm_worker therefore signs every record it writes with HMAC-SHA256 and a key kept outside the repository
(`~/.local/state/singularity/review-seal.key`, mode 0600, created on the first signature, never printed);
land.py accepts a record only when the signature verifies. A sidecar of marks (`.confirm.json`) is signed too and
bound to the signature of its record. Why HMAC and not the spend ledger: only DeepSeek calls reach the ledger, a
Codex or agy review leaves no entry there.

Limit: the key is readable by the same OS user, so this stops a forged or edited file, not a process that reads the
key on purpose. Unsealed (older) records stay readable for history and reports and never count as a pass.
"""

import hashlib
import hmac
import json
import os
import stat
import tempfile
from pathlib import Path

KEY_ENV = "SINGULARITY_SEAL_KEY_FILE"  # test override; the default lives under ~/.local/state
DEFAULT_KEY = Path.home() / ".local" / "state" / "singularity" / "review-seal.key"
VERSION = 1


class SealError(Exception):
    pass


def key_path():
    return Path(os.environ.get(KEY_ENV) or DEFAULT_KEY)


def _read_key(path):
    st = os.stat(path)
    if st.st_uid != os.getuid() or st.st_mode & (stat.S_IRWXG | stat.S_IRWXO):
        raise SealError("seal key must be owned by the user and have mode 0600")
    key = path.read_bytes()
    if len(key) < 32:
        raise SealError("seal key is too short")
    return key


def load_key(create=False):
    """The key bytes. Missing key: created with mode 0600 when `create`, else None (nothing verifies)."""
    path = key_path()
    try:
        return _read_key(path)
    except FileNotFoundError:
        if not create:
            return None
    except OSError as e:
        raise SealError(f"seal key unreadable: {type(e).__name__}") from None
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    # Write the whole key to a temp file, then link it into place: a reader never sees a half-written key,
    # and a parallel run that got there first wins.
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".seal-key-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(os.urandom(32))
            f.flush()
            os.fsync(f.fileno())
        try:
            os.link(tmp, path)
        except FileExistsError:
            pass
    finally:
        os.unlink(tmp)
    return _read_key(path)


def _canon(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def _mac(key, *parts):
    return hmac.new(key, b"\n".join(parts), hashlib.sha256).hexdigest()


def _without_seal(rec):
    return {k: v for k, v in rec.items() if k != "seal"}


def sign_record(rec):
    """Returns a copy of the record with `seal`."""
    key = load_key(create=True)
    return {**_without_seal(rec), "seal": {"v": VERSION, "hmac": _mac(key, b"record", _canon(_without_seal(rec)))}}


def verify_record(rec):
    """True only when the record carries a seal made with our key over exactly its content."""
    try:
        key = load_key()
        seal = rec["seal"]
        return (key is not None and seal["v"] == VERSION and isinstance(seal["hmac"], str)
                and hmac.compare_digest(seal["hmac"], _mac(key, b"record", _canon(_without_seal(rec)))))
    except (SealError, KeyError, TypeError, AttributeError):
        return False


def sign_marks(marks, rec):
    """Sidecar body with `seal`, bound to the seal of the (sealed) record `rec`."""
    key = load_key(create=True)
    return {**_without_seal(marks), "seal": {"v": VERSION, "hmac": _mac(
        key, b"marks", rec["seal"]["hmac"].encode(), _canon(_without_seal(marks)))}}


def verify_marks(marks, rec):
    try:
        key = load_key()
        seal = marks["seal"]
        return (key is not None and verify_record(rec) and seal["v"] == VERSION and isinstance(seal["hmac"], str)
                and hmac.compare_digest(seal["hmac"], _mac(key, b"marks", rec["seal"]["hmac"].encode(),
                                                           _canon(_without_seal(marks)))))
    except (SealError, KeyError, TypeError, AttributeError):
        return False
