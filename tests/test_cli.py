import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from chainlog_webhook_lab import cli
from chainlog_webhook_lab.sender import WebhookResponse


def run_cli(args):
    stdout = io.StringIO()
    stderr = io.StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        code = cli.main(args)
    return code, stdout.getvalue(), stderr.getvalue()


def write_fixture(path: Path, payload=None):
    data = {
        "id": "evt_cli_1",
        "type": "demo.created",
        "headers": {"X-Test": "fixture"},
        "payload": payload if payload is not None else {"visible": "ok"},
    }
    path.write_text(json.dumps(data), encoding="utf-8")


class CliTests(unittest.TestCase):
    def test_validate_command_succeeds_for_valid_fixture(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Path(tmp) / "event.json"
            write_fixture(fixture)

            code, stdout, stderr = run_cli(["validate", str(fixture)])

        self.assertEqual(code, 0)
        self.assertIn("OK", stdout)
        self.assertEqual(stderr, "")

    def test_validate_command_returns_one_for_invalid_fixture(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Path(tmp) / "event.json"
            fixture.write_text(json.dumps({"id": "evt", "type": "demo"}), encoding="utf-8")

            code, stdout, stderr = run_cli(["validate", str(fixture)])

        self.assertEqual(code, 1)
        self.assertIn("FAIL", stdout)
        self.assertIn("'payload' is required", stdout)
        self.assertEqual(stderr, "")

    def test_replay_dry_run_writes_report_without_network(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = root / "event.json"
            report = root / "report.json"
            write_fixture(fixture, {"secret": "fake", "visible": "ok"})

            code, stdout, stderr = run_cli(
                [
                    "replay",
                    str(fixture),
                    "--endpoint",
                    "https://relay.chainlog.example.test/webhooks/demo",
                    "--dry-run",
                    "--report",
                    str(report),
                ]
            )

            data = json.loads(report.read_text(encoding="utf-8"))

        self.assertEqual(code, 0)
        self.assertIn("DRY-RUN", stdout)
        self.assertIn("report:", stdout)
        self.assertEqual(stderr, "")
        self.assertEqual(data["summary"]["total"], 1)
        self.assertEqual(data["records"][0]["request"]["payload"]["secret"], "[REDACTED]")
        self.assertEqual(data["records"][0]["response"]["status_code"], 0)

    def test_send_command_signs_redacted_payload_with_mocked_sender(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Path(tmp) / "event.json"
            write_fixture(fixture, {"secret": "fake-secret", "visible": "ok"})

            captured = {}
            original = cli.send_webhook

            def fake_send_webhook(endpoint, payload, *, headers, timeout, dry_run):
                captured["endpoint"] = endpoint
                captured["payload"] = payload
                captured["headers"] = headers
                captured["timeout"] = timeout
                captured["dry_run"] = dry_run
                return WebhookResponse(
                    url=endpoint,
                    status_code=204,
                    headers={},
                    body=b"",
                    elapsed_ms=1.25,
                    ok=True,
                )

            cli.send_webhook = fake_send_webhook
            try:
                code, stdout, stderr = run_cli(
                    [
                        "send",
                        str(fixture),
                        "--endpoint",
                        "https://relay.chainlog.example.test/webhooks/demo",
                        "--hmac-secret",
                        "local-secret",
                        "--no-report",
                    ]
                )
            finally:
                cli.send_webhook = original

        self.assertEqual(code, 0)
        self.assertIn("HTTP 204", stdout)
        self.assertEqual(stderr, "")
        self.assertEqual(captured["endpoint"], "https://relay.chainlog.example.test/webhooks/demo")
        self.assertIn(b"[REDACTED]", captured["payload"])
        self.assertNotIn(b"fake-secret", captured["payload"])
        self.assertTrue(captured["headers"]["X-Chainlog-Signature"].startswith("sha256="))

    def test_missing_hmac_env_returns_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Path(tmp) / "event.json"
            write_fixture(fixture)

            code, stdout, stderr = run_cli(
                [
                    "send",
                    str(fixture),
                    "--endpoint",
                    "https://relay.chainlog.example.test/webhooks/demo",
                    "--hmac-secret-env",
                    "CHAINLOG_WEBHOOK_LAB_TEST_MISSING",
                    "--dry-run",
                ]
            )

        self.assertEqual(code, 2)
        self.assertEqual(stdout, "")
        self.assertIn("environment variable", stderr)


if __name__ == "__main__":
    unittest.main()
