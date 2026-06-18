import hmac
import hashlib
import unittest

from chainlog_webhook_lab.signing import build_signature_headers, sign_payload


class SigningTests(unittest.TestCase):
    def test_sign_payload_uses_hmac_sha256_with_prefix(self):
        payload = b'{"ok":true}'
        expected = "sha256=" + hmac.new(b"secret", payload, hashlib.sha256).hexdigest()

        self.assertEqual(sign_payload(payload, "secret"), expected)

    def test_sign_payload_can_emit_raw_digest(self):
        payload = b"demo"
        expected = hmac.new(b"secret", payload, hashlib.sha512).hexdigest()

        self.assertEqual(sign_payload(payload, "secret", algorithm="sha512", prefix=None), expected)

    def test_build_signature_headers_adds_timestamp(self):
        headers = build_signature_headers(
            b"demo",
            "secret",
            header="X-Signature",
            timestamp_header="X-Timestamp",
            timestamp=12345,
        )

        self.assertIn("X-Signature", headers)
        self.assertEqual(headers["X-Timestamp"], "12345")

    def test_unknown_algorithm_fails(self):
        with self.assertRaises(ValueError):
            sign_payload(b"demo", "secret", algorithm="md5")


if __name__ == "__main__":
    unittest.main()
