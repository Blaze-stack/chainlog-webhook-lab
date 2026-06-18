import unittest

from chainlog_webhook_lab import sender
from chainlog_webhook_lab.sender import send_webhook


class FakeResponse:
    def __init__(self, status_code=202, body=b'{"accepted":true}', headers=None):
        self._status_code = status_code
        self._body = body
        self.headers = headers or {"Content-Type": "application/json"}

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def read(self):
        return self._body

    def getcode(self):
        return self._status_code


class SenderTests(unittest.TestCase):
    def test_dry_run_does_not_call_urlopen(self):
        original = sender.urlopen

        def fail_urlopen(*args, **kwargs):
            raise AssertionError("urlopen should not be called")

        sender.urlopen = fail_urlopen
        try:
            response = send_webhook("https://relay.chainlog.example.test/webhooks/demo", b"{}", dry_run=True)
        finally:
            sender.urlopen = original

        self.assertTrue(response.ok)
        self.assertEqual(response.status_code, 0)
        self.assertEqual(response.error, "dry-run: request not sent")

    def test_send_webhook_posts_payload_with_mocked_urlopen(self):
        captured = {}
        original = sender.urlopen

        def fake_urlopen(request, timeout):
            captured["request"] = request
            captured["timeout"] = timeout
            return FakeResponse()

        sender.urlopen = fake_urlopen
        try:
            response = send_webhook(
                "https://relay.chainlog.example.test/webhooks/demo",
                b'{"ok":true}',
                headers={"X-Test": "yes"},
                timeout=3.5,
            )
        finally:
            sender.urlopen = original

        self.assertTrue(response.ok)
        self.assertEqual(response.status_code, 202)
        self.assertEqual(captured["timeout"], 3.5)
        self.assertEqual(captured["request"].data, b'{"ok":true}')
        self.assertEqual(captured["request"].get_method(), "POST")

    def test_rejects_non_http_endpoints(self):
        with self.assertRaises(ValueError):
            send_webhook("file:///tmp/webhook", b"{}")


if __name__ == "__main__":
    unittest.main()
