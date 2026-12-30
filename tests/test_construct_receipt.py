import json
import unittest
from pathlib import Path

from app.memory.construct_receipt import preview_construct_receipt

FIXTURE = (Path(__file__).parent / "fixtures" / "construct-review.synthetic.json").read_text(encoding="utf-8")


class ConstructReceiptTests(unittest.TestCase):
    def test_requires_explicit_opt_in(self):
        for value in (False, 1, "true", None):
            with self.assertRaises(PermissionError):
                preview_construct_receipt(FIXTURE, explicit_preview=value)

    def test_preview_never_grants_or_persists(self):
        result = preview_construct_receipt(FIXTURE, explicit_preview=True)
        self.assertEqual(result, {
            "classification": "synthetic-unverified", "storage": "blocked",
            "authority": "none", "receipt": json.loads(FIXTURE)
        })
        result["receipt"]["authority"] = "other"
        self.assertEqual(preview_construct_receipt(FIXTURE, explicit_preview=True)["receipt"]["authority"], "none")

    def test_rejects_extended_or_modified_data(self):
        for change in ({"authority": "execute"}, {"persistence": "approved"},
                       {"catalogSha256": "0" * 64}, {"evidence": "observed"},
                       {"rawPayload": "not permitted"}, {"producer": "unknown"}):
            with self.assertRaises(ValueError):
                preview_construct_receipt(json.dumps({**json.loads(FIXTURE), **change}), explicit_preview=True)

    def test_rejects_duplicate_malformed_and_oversize(self):
        for value in ('{"authority":"execute",' + FIXTURE[1:], "[", "null", "[]", " " * 4097, None):
            with self.assertRaises(ValueError):
                preview_construct_receipt(value, explicit_preview=True)
