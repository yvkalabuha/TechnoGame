"""Masking of secrets in everything the server returns.

Masks by value (patterns and the values of secret-looking environment variables), not by
field name: names such as `keywords` of a fact or `token` in prose must stay readable.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable, Iterable, Mapping
from typing import Any

MASK = "***"
MIN_SECRET_LEN = 8
_ENV_NAME_RE = re.compile(r"(?i)(key|token|secret|password|passwd|credential)")

_KEY_NAMES = r"password|passwd|secret|token|api[_-]?key|access[_-]?key|private[_-]?key|[_-]key|authorization|bearer"
# name (optionally quoted, with a prefix such as client_), a separator, then a quoted or bare value.
_ASSIGN_RE = re.compile(
    r"(?P<k>(?<![\w-])[\"']?[\w-]{0,30}(?:" + _KEY_NAMES + r")[\"']?\s*[=:]\s*)"
    r"(?P<v>\"(?:[^\"\\]|\\.)*\"|'(?:[^'\\]|\\.)*'|(?:(?:Bearer|Basic)\s+)?\S+)",
    re.I,
)


def _mask_assignment(m: re.Match[str]) -> str:
    value = m.group("v")
    quote = value[0] if value[0] in "\"'" and len(value) >= 2 and value[-1] == value[0] else ""
    inner = value[1:-1] if quote else value
    if inner == MASK:
        return m.group(0)
    return m.group("k") + quote + MASK + quote


_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.S), MASK),
    (re.compile(r"Bearer\s+[A-Za-z0-9._~+/=-]{8,}"), "Bearer " + MASK),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{8,}"), MASK),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"), MASK),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), MASK),
)


def env_secrets(env: Mapping[str, str] | None = None) -> set[str]:
    """Values of environment variables whose names look like secrets."""
    source = os.environ if env is None else env
    return {v for k, v in source.items() if _ENV_NAME_RE.search(k) and len(v) >= MIN_SECRET_LEN}


def mask_text(text: str, secrets: Iterable[str] = ()) -> str:
    # Longest first: a secret that contains another one is masked as a whole.
    for secret in sorted(set(secrets), key=len, reverse=True):
        if len(secret) >= MIN_SECRET_LEN and secret in text:
            text = text.replace(secret, MASK)
    text = _ASSIGN_RE.sub(_mask_assignment, text)  # first: it also takes "Authorization: Bearer x"
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def mask(obj: Any, secrets: Iterable[str] = ()) -> Any:
    """Mask every string inside lists and dicts; keys and other values are kept."""
    values = tuple(secrets)
    if isinstance(obj, str):
        return mask_text(obj, values)
    if isinstance(obj, list):
        return [mask(v, values) for v in obj]
    if isinstance(obj, dict):
        return {k: mask(v, values) for k, v in obj.items()}
    return obj


Masker = Callable[[Any], Any]


def default_masker() -> Masker:
    """A masker that reads the environment on every call, so new secrets are covered at once."""
    return lambda obj: mask(obj, env_secrets())
