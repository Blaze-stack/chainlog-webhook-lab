# Chainlog Webhook Lab

Chainlog Webhook Lab is a small Python CLI for testing webhook integrations safely. It loads local webhook event fixtures, validates their shape, redacts sensitive fields, optionally signs outbound JSON with HMAC, sends requests to Chainlog Webhook Relay or compatible webhook endpoints, captures responses, and writes replay reports for debugging.

The tool is designed for local development and integration debugging. It does not collect credentials, scan your environment for secrets, or make network calls during validation or dry runs.

## Install

From this project folder:

```powershell
python -m pip install -e .
```

Then run:

```powershell
chainlog-webhook-lab --help
```

Without installing, you can also run the module directly:

```powershell
$env:PYTHONPATH = "src"
python -m chainlog_webhook_lab --help
```

## Fixture Format

Fixtures are UTF-8 JSON files. The required fields are `id`, `type`, and `payload`.

```json
{
  "id": "evt_example_order_created",
  "type": "order.created",
  "created_at": "2026-06-18T15:30:00Z",
  "headers": {
    "X-Example-Source": "fixture"
  },
  "payload": {
    "order": {
      "id": "ord_demo_1001",
      "total_cents": 4299,
      "currency": "USD"
    }
  },
  "metadata": {
    "description": "Safe local fixture with no live customer data"
  }
}
```

Optional fields:

- `headers`: scalar request headers to include with the replay.
- `endpoint`: a default destination URL for this fixture. CLI `--endpoint` overrides it.
- `created_at`: source event timestamp for reports.
- `metadata`: notes for humans. Metadata is not sent.

Payloads must be JSON objects or arrays. Unknown top-level fixture fields are ignored.

## Commands

Validate one file, a directory, or a glob:

```powershell
chainlog-webhook-lab validate examples
```

Dry-run a single fixture without network access:

```powershell
chainlog-webhook-lab send examples\order.created.json `
  --endpoint https://relay.chainlog.example.test/webhooks/demo `
  --dry-run
```

Replay every fixture in `examples`:

```powershell
chainlog-webhook-lab replay examples `
  --endpoint https://relay.chainlog.example.test/webhooks/demo
```

By default, `send` and `replay` write a JSON report under `reports/`. Use `--report path\to\report.json` to choose a path or `--no-report` to skip report writing.

## Redaction Model

By default, outbound payloads and fixture headers are redacted before sending. This keeps webhook shape and most debugging context while reducing the chance of exposing secrets to a test relay.

Keys are redacted when they match or contain common sensitive terms such as:

- `authorization`
- `token`
- `secret`
- `password`
- `signature`
- `api_key`
- `private_key`
- `cookie`

Add project-specific keys with repeated `--redact-key` flags:

```powershell
chainlog-webhook-lab replay fixtures `
  --endpoint https://relay.chainlog.example.test/webhooks/demo `
  --redact-key sessionId `
  --redact-key customerAccessCode
```

If you must send the original fixture body and headers to a trusted endpoint you own, pass `--send-original`. Replay reports are still redacted.

## HMAC Signing

HMAC signing is enabled only when you provide a secret explicitly. Prefer environment variables so secrets are not written into shell history.

```powershell
$env:CHAINLOG_WEBHOOK_SECRET = "local-dev-secret"

chainlog-webhook-lab send examples\order.created.json `
  --endpoint https://relay.chainlog.example.test/webhooks/demo `
  --hmac-secret-env CHAINLOG_WEBHOOK_SECRET
```

Defaults:

- Header: `X-Chainlog-Signature`
- Algorithm: `sha256`
- Signature format: `sha256=<hex digest>`

Useful options:

```powershell
--hmac-header X-Webhook-Signature
--hmac-algorithm sha512
--hmac-prefix v1=
--hmac-raw-digest
--timestamp-header X-Chainlog-Timestamp
```

The signature is computed over the exact JSON bytes sent by the CLI. If default redaction is enabled, the redacted payload is signed. If `--send-original` is enabled, the original fixture payload is signed.

## Replay Reports

Reports are JSON documents intended to be safe to attach to an issue or share with another developer.

```json
{
  "tool": "chainlog-webhook-lab",
  "generated_at": "2026-06-18T16:10:00Z",
  "summary": {
    "total": 2,
    "success": 2,
    "failure": 0,
    "status_counts": {
      "200": 2
    }
  },
  "records": [
    {
      "fixture": {
        "path": "examples/order.created.json",
        "id": "evt_example_order_created",
        "type": "order.created"
      },
      "endpoint": "https://relay.chainlog.example.test/webhooks/demo",
      "request": {
        "sent_original": false,
        "headers": {
          "X-Chainlog-Signature": "[REDACTED]"
        },
        "payload": {}
      },
      "response": {
        "ok": true,
        "status_code": 200,
        "elapsed_ms": 42.1,
        "headers": {},
        "body": "",
        "error": null
      }
    }
  ]
}
```

Reports redact request headers, request payloads, response headers, and JSON response bodies. Plain-text response bodies are scanned for common token patterns.

## Safety Notes

- Use dry runs first: `--dry-run` builds the request and report without opening a socket.
- Keep real webhook secrets in environment variables and pass them with `--hmac-secret-env`.
- Do not commit real production fixture payloads. Start from sanitized examples and add only the fields needed to reproduce routing, validation, and signature behavior.
- The CLI only sends HTTP `POST` requests to `http://` or `https://` URLs.
- Unit tests mock the sender and never require live network access.

## Development

Run the test suite from this folder:

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -v
```
