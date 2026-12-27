import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from app.remember import VERSION, capture, qualification


class QualificationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.out = self.root / "summary.json"
        self.calls = []

    def stages(self, fail=None, corrupt=None):
        rows = []
        for name, schema, status, _ in qualification.STAGES:
            def run(root, path, name=name, schema=schema, status=status):
                self.calls.append(name)
                if name == fail:
                    raise ValueError("fixture failure")
                doc = dict(schema=schema, status=status, candidate_version=VERSION,
                           platform=os.name, authority="none", real_data_authorization="held",
                           independent_review="pending",
                           temporary_fixture_cleanup="completed_not_physical_erasure")
                doc["receipt_payload_sha256"] = capture.sha(capture.canonical(doc))
                if name == corrupt:
                    doc["status"] = "bad"
                path.write_bytes(capture.canonical(doc))
                return doc
            rows.append((name, schema, status, run))
        return tuple(rows)

    def test_all_stages_receipt(self):
        with patch.object(qualification, "STAGES", self.stages()):
            receipt = qualification.run_qualification(self.root, self.out)
        self.assertEqual(self.calls, [row[0] for row in qualification.STAGES])
        self.assertEqual(receipt["stages_passed"], 7)
        self.assertEqual(receipt["authority"], "none")
        self.assertEqual(json.loads(self.out.read_bytes()), receipt)
        digest = receipt.pop("receipt_payload_sha256")
        self.assertEqual(digest, capture.sha(capture.canonical(receipt)))
        self.assertEqual(list(self.root.iterdir()), [self.out])

    def test_failure_and_corruption_no_success(self):
        for rows in (self.stages(fail="bridge"), self.stages(corrupt="trust")):
            with patch.object(qualification, "STAGES", rows), self.assertRaises(ValueError):
                qualification.run_qualification(self.root, self.out)
            self.assertEqual(list(self.root.iterdir()), [])

    def test_existing_target_refused_before_execution(self):
        self.out.write_bytes(b"keep")
        with patch.object(qualification, "STAGES", self.stages()), self.assertRaises(ValueError):
            qualification.run_qualification(self.root, self.out)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.out.read_bytes(), b"keep")

    def test_cli_attestation_required(self):
        from app.remember.__main__ import arguments
        with patch("sys.argv", ["remember", "qualification-check", "--scratch-parent",
                                str(self.root), "--out", str(self.out)]):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                arguments()
