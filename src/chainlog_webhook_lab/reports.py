from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .fixtures import WebhookFixture
from .redact import redact, redact_text
from .sender import WebhookResponse


def make_replay_record(
    *,
    fixture: WebhookFixture,
    endpoint: str,
    request_headers: dict[str, str],
    request_payload: Any,
    response: WebhookResponse,
    sent_original: bool,
    extra_redact_keys: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "fixture": {
            "path": str(fixture.path),
            "id": fixture.event_id,
            "type": fixture.event_type,
            "created_at": fixture.created_at,
        },
        "endpoint": endpoint,
        "request": {
            "sent_original": sent_original,
            "headers": redact(request_headers, extra_redact_keys),
            "payload": redact(request_payload, extra_redact_keys),
        },
        "response": {
            "ok": response.ok,
            "status_code": response.status_code,
            "elapsed_ms": round(response.elapsed_ms, 2),
            "headers": redact(response.headers, extra_redact_keys),
            "body": _redact_response_body(response.body_text(), extra_redact_keys),
            "error": response.error,
        },
    }


def build_report(records: list[dict[str, Any]]) -> dict[str, Any]:
    status_counts = Counter(str(record["response"]["status_code"]) for record in records)
    success_count = sum(1 for record in records if record["response"]["ok"])
    return {
        "tool": "chainlog-webhook-lab",
        "generated_at": utc_now_iso(),
        "summary": {
            "total": len(records),
            "success": success_count,
            "failure": len(records) - success_count,
            "status_counts": dict(sorted(status_counts.items())),
        },
        "records": records,
    }


def write_report(records: list[dict[str, Any]], output_path: str | Path | None = None) -> Path:
    path = Path(output_path) if output_path else _default_report_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(build_report(records), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _default_report_path() -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    return Path("reports") / f"chainlog-replay-{stamp}.json"


def _redact_response_body(body: str, extra_redact_keys: list[str] | None) -> Any:
    if not body:
        return ""
    try:
        parsed = json.loads(body)
    except json.JSONDecodeError:
        return redact_text(body)
    return redact(parsed, extra_redact_keys)
