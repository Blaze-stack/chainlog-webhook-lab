import json
import tempfile
import unittest
from pathlib import Path

from chainlog_webhook_lab.fixtures import WebhookFixture
from chainlog_webhook_lab.reports import build_report, make_replay_record, write_report
from chainlog_webhook_lab.sender import WebhookResponse


class ReportTests(unittest.TestCase):
    def test_make_replay_record_redacts_request_and_response(self):
        fixture = WebhookFixture(
            path=Path("event.json"),
            event_id="evt_1",
            event_type="demo.created",
            payload={"secret": "original"},
            headers={},
            metadata={},
        )
        response = WebhookResponse(
            url="https://relay.chainlog.example.test/webhooks/demo",
            status_code=200,
            headers={"Set-Cookie": "session=demo"},
            body=b'{"access_token":"tok_demo","ok":true}',
            elapsed_ms=12.345,
            ok=True,
        )

        record = make_replay_record(
            fixture=fixture,
            endpoint=response.url,
            request_headers={"Authorization": "Bearer demo12345"},
            request_payload={"secret": "payload-secret", "visible": "ok"},
            response=response,
            sent_original=False,
        )

        self.assertEqual(record["request"]["headers"]["Authorization"], "[REDACTED]")
        self.assertEqual(record["request"]["payload"]["secret"], "[REDACTED]")
        self.assertEqual(record["response"]["headers"]["Set-Cookie"], "[REDACTED]")
        self.assertEqual(record["response"]["body"]["access_token"], "[REDACTED]")
        self.assertEqual(record["response"]["body"]["ok"], True)

    def test_write_report_outputs_summary(self):
        records = [
            {"response": {"ok": True, "status_code": 200}},
            {"response": {"ok": False, "status_code": 500}},
        ]

        with tempfile.TemporaryDirectory() as tmp:
            path = write_report(records, Path(tmp) / "report.json")
            data = json.loads(path.read_text(encoding="utf-8"))

        self.assertEqual(data["summary"]["total"], 2)
        self.assertEqual(data["summary"]["success"], 1)
        self.assertEqual(data["summary"]["failure"], 1)
        self.assertEqual(data["summary"]["status_counts"], {"200": 1, "500": 1})

    def test_build_report_includes_tool_name(self):
        report = build_report([])
        self.assertEqual(report["tool"], "chainlog-webhook-lab")
        self.assertEqual(report["summary"]["total"], 0)


if __name__ == "__main__":
    unittest.main()
