from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any, Sequence

from .fixtures import (
    FixtureError,
    WebhookFixture,
    canonical_json_bytes,
    load_fixture,
    load_fixtures,
    resolve_fixture_paths,
    validate_fixture_file,
)
from .redact import redact
from .reports import make_replay_record, write_report
from .sender import DEFAULT_TIMEOUT_SECONDS, send_webhook
from .signing import build_signature_headers


class CliError(RuntimeError):
    pass


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        return args.func(args)
    except (CliError, FixtureError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


def main_entry() -> None:
    raise SystemExit(main())


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="chainlog-webhook-lab",
        description="Validate, redact, HMAC-sign, send, and replay webhook fixtures safely.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate = subparsers.add_parser("validate", help="Validate fixture JSON files without sending.")
    validate.add_argument("fixtures", nargs="+", help="Fixture files, directories, or glob patterns.")
    validate.set_defaults(func=cmd_validate)

    send = subparsers.add_parser("send", help="Send one fixture to a webhook endpoint.")
    send.add_argument("fixture", help="Fixture JSON file.")
    _add_delivery_args(send)
    send.set_defaults(func=cmd_send)

    replay = subparsers.add_parser("replay", help="Replay one or more fixture files in order.")
    replay.add_argument("fixtures", nargs="+", help="Fixture files, directories, or glob patterns.")
    _add_delivery_args(replay)
    replay.set_defaults(func=cmd_replay)

    return parser


def cmd_validate(args: argparse.Namespace) -> int:
    paths = resolve_fixture_paths(args.fixtures)
    if not paths:
        raise CliError("no fixtures matched")

    all_valid = True
    for path in paths:
        errors = validate_fixture_file(path)
        if errors:
            all_valid = False
            print(f"FAIL {path}")
            for error in errors:
                print(f"  - {error}")
        else:
            fixture = load_fixture(path)
            print(f"OK   {path} ({fixture.event_id}, {fixture.event_type})")
    return 0 if all_valid else 1


def cmd_send(args: argparse.Namespace) -> int:
    fixture = load_fixture(args.fixture)
    secret = _resolve_hmac_secret(args)
    record = _deliver_fixture(fixture, args, secret)
    _maybe_write_report(args, [record])
    return 0 if record["response"]["ok"] else 1


def cmd_replay(args: argparse.Namespace) -> int:
    fixtures = load_fixtures(args.fixtures)
    if not fixtures:
        raise CliError("no fixtures matched")

    secret = _resolve_hmac_secret(args)
    records = [_deliver_fixture(fixture, args, secret) for fixture in fixtures]
    _maybe_write_report(args, records)
    return 0 if all(record["response"]["ok"] for record in records) else 1


def _deliver_fixture(
    fixture: WebhookFixture,
    args: argparse.Namespace,
    secret: str | None,
) -> dict[str, Any]:
    endpoint = args.endpoint or fixture.endpoint
    if not endpoint:
        raise CliError(f"{fixture.path}: endpoint required; pass --endpoint or set fixture endpoint")

    request_payload = fixture.payload if args.send_original else redact(fixture.payload, args.redact_key)
    payload_bytes = canonical_json_bytes(request_payload)

    request_headers = dict(fixture.headers)
    if not args.send_original:
        request_headers = redact(request_headers, args.redact_key)

    request_headers.setdefault("X-Webhook-Event", fixture.event_type)
    request_headers.setdefault("X-Webhook-Id", fixture.event_id)

    if secret:
        request_headers.update(
            build_signature_headers(
                payload_bytes,
                secret,
                header=args.hmac_header,
                algorithm=args.hmac_algorithm,
                prefix=_hmac_prefix(args),
                timestamp_header=args.timestamp_header,
            )
        )

    response = send_webhook(
        endpoint,
        payload_bytes,
        headers={key: str(value) for key, value in request_headers.items()},
        timeout=args.timeout,
        dry_run=args.dry_run,
    )

    status = "DRY-RUN" if args.dry_run else f"HTTP {response.status_code}"
    print(f"{status} {fixture.path} -> {endpoint} ({response.elapsed_ms:.2f} ms)")
    if response.error and not args.dry_run:
        print(f"  error: {response.error}")

    return make_replay_record(
        fixture=fixture,
        endpoint=endpoint,
        request_headers=request_headers,
        request_payload=request_payload,
        response=response,
        sent_original=args.send_original,
        extra_redact_keys=args.redact_key,
    )


def _add_delivery_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--endpoint", help="Destination Chainlog relay/webhook URL. Overrides fixture endpoint.")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_SECONDS, help="HTTP timeout in seconds.")
    parser.add_argument("--dry-run", action="store_true", help="Build request and report without making a network call.")
    parser.add_argument(
        "--send-original",
        action="store_true",
        help="Send original fixture payload and headers. By default sensitive fields are redacted before sending.",
    )
    parser.add_argument(
        "--redact-key",
        action="append",
        default=[],
        help="Additional case-insensitive field name to redact. Can be used multiple times.",
    )
    parser.add_argument("--report", help="Replay report path. Defaults to reports/chainlog-replay-*.json.")
    parser.add_argument("--no-report", action="store_true", help="Do not write a replay report.")
    parser.add_argument("--hmac-secret", help="HMAC secret value. Prefer --hmac-secret-env for shell history safety.")
    parser.add_argument("--hmac-secret-env", help="Read HMAC secret from this environment variable.")
    parser.add_argument("--hmac-header", default="X-Chainlog-Signature", help="Signature header name.")
    parser.add_argument("--hmac-algorithm", default="sha256", choices=["sha1", "sha256", "sha512"], help="HMAC hash.")
    parser.add_argument("--hmac-prefix", help="Signature prefix. Defaults to '<algorithm>='.")
    parser.add_argument("--hmac-raw-digest", action="store_true", help="Send the raw hex digest without a prefix.")
    parser.add_argument("--timestamp-header", help="Optional header name for a Unix timestamp.")


def _resolve_hmac_secret(args: argparse.Namespace) -> str | None:
    if args.hmac_secret and args.hmac_secret_env:
        raise CliError("use either --hmac-secret or --hmac-secret-env, not both")
    if args.hmac_secret_env:
        secret = os.environ.get(args.hmac_secret_env)
        if not secret:
            raise CliError(f"environment variable {args.hmac_secret_env!r} is not set")
        return secret
    return args.hmac_secret


def _hmac_prefix(args: argparse.Namespace) -> str | None:
    if args.hmac_raw_digest:
        return None
    if args.hmac_prefix is not None:
        return args.hmac_prefix
    return f"{args.hmac_algorithm}="


def _maybe_write_report(args: argparse.Namespace, records: list[dict[str, Any]]) -> None:
    if args.no_report:
        return
    path = write_report(records, Path(args.report) if args.report else None)
    print(f"report: {path}")
