import unittest

from chainlog_webhook_lab.redact import REDACTED, redact, redact_text, should_redact_key


class RedactorTests(unittest.TestCase):
    def test_redacts_nested_sensitive_keys(self):
        data = {
            "Authorization": "Bearer local-demo-token",
            "profile": {
                "name": "Demo User",
                "access_token": "tok_demo",
                "nested": [{"password": "not-real"}],
            },
        }

        redacted = redact(data)

        self.assertEqual(redacted["Authorization"], REDACTED)
        self.assertEqual(redacted["profile"]["name"], "Demo User")
        self.assertEqual(redacted["profile"]["access_token"], REDACTED)
        self.assertEqual(redacted["profile"]["nested"][0]["password"], REDACTED)

    def test_redacts_extra_keys(self):
        self.assertEqual(redact({"customerAccessCode": "abc"}, ["customerAccessCode"]), {"customerAccessCode": REDACTED})

    def test_redacts_secret_like_text_patterns(self):
        self.assertEqual(redact_text("Authorization: Bearer abc12345XYZ"), f"Authorization: {REDACTED}")

    def test_should_redact_key_matches_fragments(self):
        self.assertTrue(should_redact_key("webhook_signature"))
        self.assertTrue(should_redact_key("stripe_api_key"))
        self.assertFalse(should_redact_key("customer_id"))


if __name__ == "__main__":
    unittest.main()
