from __future__ import annotations

import glob
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable


class FixtureError(ValueError):
    """Raised when a webhook fixture cannot be parsed or validated."""


@dataclass(frozen=True)
class WebhookFixture:
    path: Path
    event_id: str
    event_type: str
    payload: Any
    headers: dict[str, str]
    metadata: dict[str, Any]
    created_at: str | None = None
    endpoint: str | None = None

    def body_bytes(self) -> bytes:
        return canonical_json_bytes(self.payload)


def canonical_json_bytes(value: Any) -> bytes:
    """Return stable UTF-8 JSON bytes for signing and replay."""
    return json.dumps(
        value,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")


def load_fixture(path: str | Path) -> WebhookFixture:
    fixture_path = Path(path)
    data = _read_json(fixture_path)
    errors = validate_fixture_data(data)
    if errors:
        joined = "; ".join(errors)
        raise FixtureError(f"{fixture_path}: {joined}")

    headers = _normalize_headers(data.get("headers", {}))
    metadata = data.get("metadata", {})

    return WebhookFixture(
        path=fixture_path,
        event_id=data["id"].strip(),
        event_type=data["type"].strip(),
        created_at=data.get("created_at"),
        payload=data["payload"],
        headers=headers,
        metadata=metadata,
        endpoint=data.get("endpoint"),
    )


def load_fixtures(inputs: Iterable[str | Path]) -> list[WebhookFixture]:
    return [load_fixture(path) for path in resolve_fixture_paths(inputs)]


def validate_fixture_file(path: str | Path) -> list[str]:
    fixture_path = Path(path)
    try:
        data = _read_json(fixture_path)
    except FixtureError as exc:
        return [str(exc)]
    return validate_fixture_data(data)


def validate_fixture_data(data: Any) -> list[str]:
    errors: list[str] = []

    if not isinstance(data, dict):
        return ["fixture root must be a JSON object"]

    for field in ("id", "type"):
        value = data.get(field)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"{field!r} must be a non-empty string")

    if "payload" not in data:
        errors.append("'payload' is required")
    elif not isinstance(data["payload"], (dict, list)):
        errors.append("'payload' must be a JSON object or array")

    if "headers" in data:
        headers = data["headers"]
        if not isinstance(headers, dict):
            errors.append("'headers' must be an object when provided")
        else:
            for key, value in headers.items():
                if not isinstance(key, str) or not key.strip():
                    errors.append("'headers' keys must be non-empty strings")
                if not isinstance(value, (str, int, float, bool)):
                    errors.append(f"header {key!r} must be a scalar value")

    if "metadata" in data and not isinstance(data["metadata"], dict):
        errors.append("'metadata' must be an object when provided")

    if "created_at" in data:
        created_at = data["created_at"]
        if created_at is not None and not isinstance(created_at, str):
            errors.append("'created_at' must be a string when provided")

    if "endpoint" in data:
        endpoint = data["endpoint"]
        if endpoint is not None and (not isinstance(endpoint, str) or not endpoint.strip()):
            errors.append("'endpoint' must be a non-empty string when provided")

    return errors


def resolve_fixture_paths(inputs: Iterable[str | Path]) -> list[Path]:
    paths: list[Path] = []
    for item in inputs:
        item_text = str(item)
        matches = _expand_item(item_text)
        for path in matches:
            if path.is_dir():
                paths.extend(sorted(path.glob("*.json")))
            else:
                paths.append(path)

    seen: set[Path] = set()
    unique: list[Path] = []
    for path in paths:
        resolved = path.resolve()
        if resolved not in seen:
            unique.append(path)
            seen.add(resolved)
    return unique


def _expand_item(item: str) -> list[Path]:
    if any(char in item for char in "*?["):
        matches = sorted(Path(match) for match in glob.glob(item))
        return matches or [Path(item)]
    return [Path(item)]


def _read_json(path: Path) -> Any:
    if not path.exists():
        raise FixtureError(f"{path}: file does not exist")
    if not path.is_file():
        raise FixtureError(f"{path}: not a file")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except UnicodeDecodeError as exc:
        raise FixtureError(f"{path}: must be UTF-8 JSON") from exc
    except json.JSONDecodeError as exc:
        raise FixtureError(f"{path}: invalid JSON at line {exc.lineno}, column {exc.colno}") from exc


def _normalize_headers(headers: dict[str, Any]) -> dict[str, str]:
    return {str(key): str(value) for key, value in headers.items()}
