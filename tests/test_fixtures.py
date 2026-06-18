import json
import tempfile
import unittest
from pathlib import Path

from chainlog_webhook_lab.fixtures import (
    FixtureError,
    canonical_json_bytes,
    load_fixture,
    resolve_fixture_paths,
    validate_fixture_data,
    validate_fixture_file,
)


class FixtureTests(unittest.TestCase):
    def test_load_valid_fixture_normalizes_headers(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "event.json"
            path.write_text(
                json.dumps(
                    {
                        "id": "evt_1",
                        "type": "order.created",
                        "headers": {"X-Attempt": 2},
                        "payload": {"ok": True},
                        "metadata": {"note": "safe"},
                    }
                ),
                encoding="utf-8",
            )

            fixture = load_fixture(path)

            self.assertEqual(fixture.event_id, "evt_1")
            self.assertEqual(fixture.event_type, "order.created")
            self.assertEqual(fixture.headers["X-Attempt"], "2")
            self.assertEqual(fixture.body_bytes(), b'{"ok":true}')

    def test_missing_payload_is_invalid(self):
        errors = validate_fixture_data({"id": "evt_1", "type": "demo"})
        self.assertIn("'payload' is required", errors)

    def test_invalid_json_reports_line_and_column(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "broken.json"
            path.write_text('{"id": ', encoding="utf-8")

            errors = validate_fixture_file(path)

            self.assertTrue(errors)
            self.assertIn("invalid JSON", errors[0])

    def test_load_fixture_raises_for_non_object_payload(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "event.json"
            path.write_text(json.dumps({"id": "evt", "type": "demo", "payload": "bad"}), encoding="utf-8")

            with self.assertRaises(FixtureError):
                load_fixture(path)

    def test_resolve_fixture_paths_expands_directories(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "b.json").write_text("{}", encoding="utf-8")
            (root / "a.json").write_text("{}", encoding="utf-8")
            (root / "notes.txt").write_text("ignored", encoding="utf-8")

            paths = resolve_fixture_paths([root])

            self.assertEqual([path.name for path in paths], ["a.json", "b.json"])

    def test_canonical_json_bytes_are_stable(self):
        self.assertEqual(canonical_json_bytes({"b": 2, "a": 1}), b'{"a":1,"b":2}')


if __name__ == "__main__":
    unittest.main()
