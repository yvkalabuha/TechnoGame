#!/usr/bin/env python3
"""Grant or revoke the permit for game client launches (hook guard_shots.py). Orchestrator only, after the owner allows.

Usage: client_permit.py grant [minutes=30] | revoke | status

The permit is the file ~/.cache/singularity/client-launch-ok (expiry, unix seconds) and, when Redis is up, the key
permit:client with the same expiry as its EX (owner #590). live() needs the file; when Redis answers it needs the key
too, so a revoke made while Redis was down is never undone by Redis, and Redis can only refuse, never allow.
Without Redis everything works on the file alone, as before.
A grant made while Redis is down also writes the marker client-launch-ok.nokey (the same expiry): once Redis answers
again, live() restores the key from it instead of refusing that grant (DEBT-0124). A file without the key and without a
matching marker is still refused.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import redis_kv  # noqa: E402

PERMIT = Path.home() / ".cache" / "singularity" / "client-launch-ok"


def file_expiry(path: Path | None = None) -> float | None:
    try:
        return float((path or PERMIT).read_text().strip())
    except (OSError, ValueError):
        return None


def marker(path: Path | None = None) -> Path:
    """The file that marks a grant made while Redis was down."""
    p = path or PERMIT
    return p.with_name(p.name + ".nokey")


def live(path: Path | None = None, now: float | None = None) -> bool:
    now = time.time() if now is None else now
    exp = file_expiry(path)
    if exp is None or exp <= now:
        return False
    reachable, rexp = redis_kv.permit_get()
    if not reachable or (rexp is not None and rexp > now):
        return True
    if rexp is None and file_expiry(marker(path)) == exp and redis_kv.permit_set(exp):
        marker(path).unlink(missing_ok=True)  # the grant made while Redis was down now has its key
        return True
    return False


def grant(minutes: float) -> str:
    expiry = time.time() + minutes * 60
    PERMIT.parent.mkdir(parents=True, exist_ok=True)
    PERMIT.write_text(str(expiry))
    if redis_kv.permit_set(expiry):
        marker().unlink(missing_ok=True)
        return "file + redis"
    marker().write_text(str(expiry))
    return "file"


def revoke() -> None:
    PERMIT.unlink(missing_ok=True)
    marker().unlink(missing_ok=True)
    redis_kv.permit_clear()


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "grant":
        minutes = float(sys.argv[2]) if len(sys.argv) > 2 else 30
        where = grant(minutes)
        print(f"client launches allowed for {minutes:g} min ({where})")
    elif cmd == "revoke":
        revoke()
        print("client launches blocked")
    else:
        exp = file_expiry()
        if exp is None:
            print("permit: none")
        elif not live():
            print("permit: expired" if exp <= time.time() else "permit: refused (file live, no Redis key: grant again)")
        else:
            print(f"permit: {max(0, exp - time.time()) / 60:.0f} min left")


if __name__ == "__main__":
    main()
