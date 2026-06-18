from __future__ import annotations

import time
from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen


DEFAULT_TIMEOUT_SECONDS = 10.0


@dataclass(frozen=True)
class WebhookResponse:
    url: str
    status_code: int
    headers: dict[str, str]
    body: bytes
    elapsed_ms: float
    ok: bool
    error: str | None = None

    def body_text(self, limit: int = 10000) -> str:
        text = self.body.decode("utf-8", errors="replace")
        return text[:limit]


def send_webhook(
    endpoint: str,
    payload: bytes,
    *,
    headers: dict[str, str] | None = None,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    dry_run: bool = False,
) -> WebhookResponse:
    endpoint = endpoint.strip()
    _validate_endpoint(endpoint)

    request_headers = {
        "Content-Type": "application/json",
        "User-Agent": "chainlog-webhook-lab/0.1",
    }
    if headers:
        request_headers.update(headers)

    if dry_run:
        return WebhookResponse(
            url=endpoint,
            status_code=0,
            headers={},
            body=b"",
            elapsed_ms=0.0,
            ok=True,
            error="dry-run: request not sent",
        )

    request = Request(endpoint, data=payload, headers=request_headers, method="POST")
    started = time.perf_counter()

    try:
        with urlopen(request, timeout=timeout) as response:
            body = response.read()
            status_code = int(response.getcode())
            response_headers = dict(response.headers.items())
            elapsed_ms = (time.perf_counter() - started) * 1000
            return WebhookResponse(
                url=endpoint,
                status_code=status_code,
                headers=response_headers,
                body=body,
                elapsed_ms=elapsed_ms,
                ok=200 <= status_code < 300,
            )
    except HTTPError as exc:
        elapsed_ms = (time.perf_counter() - started) * 1000
        headers_dict = dict(exc.headers.items()) if exc.headers else {}
        return WebhookResponse(
            url=endpoint,
            status_code=int(exc.code),
            headers=headers_dict,
            body=exc.read(),
            elapsed_ms=elapsed_ms,
            ok=False,
            error=str(exc.reason),
        )
    except URLError as exc:
        elapsed_ms = (time.perf_counter() - started) * 1000
        return WebhookResponse(
            url=endpoint,
            status_code=0,
            headers={},
            body=b"",
            elapsed_ms=elapsed_ms,
            ok=False,
            error=str(exc.reason),
        )


def _validate_endpoint(endpoint: str) -> None:
    parsed = urlparse(endpoint)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("endpoint must be an http:// or https:// URL")
