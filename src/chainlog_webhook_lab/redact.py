from __future__ import annotations

import copy
import re
from typing import Any, Iterable


REDACTED = "[REDACTED]"

DEFAULT_SENSITIVE_KEYS = {
    "api_key",
    "apikey",
    "authorization",
    "client_secret",
    "cookie",
    "password",
    "private_key",
    "refresh_token",
    "secret",
    "set_cookie",
    "signature",
    "token",
    "webhook_secret",
    "x_api_key",
}

SENSITIVE_FRAGMENTS = (
    "api_key",
    "apikey",
    "authorization",
    "credential",
    "password",
    "private_key",
    "refresh_token",
    "secret",
    "signature",
    "token",
)

SECRET_TEXT_PATTERNS = (
    re.compile(r"Bearer\s+[A-Za-z0-9._~+/=-]+", re.IGNORECASE),
    re.compile(r"\b(?:sk|pk|whsec|ghp|gho|glpat)_[A-Za-z0-9._-]{8,}\b"),
)


def redact(value: Any, extra_keys: Iterable[str] | None = None) -> Any:
    """Return a deep redacted copy of nested JSON-like data."""
    sensitive_keys = set(DEFAULT_SENSITIVE_KEYS)
    if extra_keys:
        sensitive_keys.update(_normalize_key(key) for key in extra_keys)
    return _redact_value(copy.deepcopy(value), sensitive_keys)


def redact_text(text: str) -> str:
    redacted = text
    for pattern in SECRET_TEXT_PATTERNS:
        redacted = pattern.sub(REDACTED, redacted)
    return redacted


def should_redact_key(key: str, sensitive_keys: set[str] | None = None) -> bool:
    normalized = _normalize_key(key)
    keys = sensitive_keys or DEFAULT_SENSITIVE_KEYS
    if normalized in keys:
        return True
    return any(fragment in normalized for fragment in SENSITIVE_FRAGMENTS)


def _redact_value(value: Any, sensitive_keys: set[str]) -> Any:
    if isinstance(value, dict):
        result: dict[str, Any] = {}
        for key, item in value.items():
            key_text = str(key)
            if should_redact_key(key_text, sensitive_keys):
                result[key_text] = REDACTED
            else:
                result[key_text] = _redact_value(item, sensitive_keys)
        return result
    if isinstance(value, list):
        return [_redact_value(item, sensitive_keys) for item in value]
    if isinstance(value, str):
        return redact_text(value)
    return value


def _normalize_key(key: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", key.lower()).strip("_")
