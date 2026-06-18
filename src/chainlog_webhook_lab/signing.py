from __future__ import annotations

import hashlib
import hmac
import time
from typing import Callable


HashFactory = Callable[[], "hashlib._Hash"]

SUPPORTED_ALGORITHMS: dict[str, HashFactory] = {
    "sha1": hashlib.sha1,
    "sha256": hashlib.sha256,
    "sha512": hashlib.sha512,
}


def sign_payload(
    payload: bytes,
    secret: str,
    *,
    algorithm: str = "sha256",
    prefix: str | None = "sha256=",
) -> str:
    if not secret:
        raise ValueError("HMAC secret must not be empty")

    normalized = algorithm.lower()
    try:
        digestmod = SUPPORTED_ALGORITHMS[normalized]
    except KeyError as exc:
        supported = ", ".join(sorted(SUPPORTED_ALGORITHMS))
        raise ValueError(f"Unsupported HMAC algorithm {algorithm!r}; use one of: {supported}") from exc

    digest = hmac.new(secret.encode("utf-8"), payload, digestmod).hexdigest()
    return f"{prefix}{digest}" if prefix else digest


def build_signature_headers(
    payload: bytes,
    secret: str,
    *,
    header: str = "X-Chainlog-Signature",
    algorithm: str = "sha256",
    prefix: str | None = "sha256=",
    timestamp_header: str | None = None,
    timestamp: int | None = None,
) -> dict[str, str]:
    headers = {
        header: sign_payload(payload, secret, algorithm=algorithm, prefix=prefix),
    }
    if timestamp_header:
        headers[timestamp_header] = str(timestamp if timestamp is not None else int(time.time()))
    return headers
