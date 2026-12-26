"""Exercise the closed synthetic pilot interface and fail-closed output contract."""
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from unittest.mock import patch

from app.remember.__main__ import main
from app.remember.capture import canonical, sha, PROVIDERS
from app.remember.pilot import run_pilot, SCHEMA


class PilotTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.out = self.root / "receipt.json"

    def test_refuse_existing_and_outside_parent_before_git_access(self):
        self.out.write_bytes(b"untouched")
        with patch("app.remember.pilot.shutil.which", side_effect=AssertionError("Git resolved")):
            with self.assertRaises(ValueError):
                run_pilot(self.root, self.out)
            with self.assertRaises(ValueError):
                run_pilot(self.root, self.root.parent / "outside-receipt.json")
        self.assertEqual(self.out.read_bytes(), b"untouched")
        self.assertEqual(list(self.root.iterdir()), [self.out])

    def test_cli_fixture_flag_is_mandatory(self):
        argv = ["remember", "synthetic-pilot", "--scratch-parent", str(self.root), "--out", str(self.out)]
        with patch.object(sys, "argv", argv), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as cm:
            main()
        self.assertEqual(cm.exception.code, 2)
        self.assertEqual(list(self.root.iterdir()), [])

    @unittest.skipUnless(shutil.which("git"), "local Git unavailable")
    def test_failure_cleans_only_created_temporary_root_and_writes_no_receipt(self):
        sentinel = self.root / "prior.txt"
        sentinel.write_bytes(b"leave this alone")
        def fail(root, git):
            (root / "partial.fixture").write_bytes(b"invented")
            raise ValueError("simulated pilot failure")
        with patch("app.remember.pilot.run_inside", side_effect=fail), self.assertRaises(ValueError):
            run_pilot(self.root, self.out)
        self.assertEqual(list(self.root.iterdir()), [sentinel])
        self.assertEqual(sentinel.read_bytes(), b"leave this alone")

    @unittest.skipUnless(shutil.which("git"), "local Git unavailable")
    def test_full_cli_pilot_receipt(self):
        stdout = io.StringIO()
        argv = ["remember", "synthetic-pilot", "--scratch-parent", str(self.root),
                "--out", str(self.out), "--fixture-only"]
        with patch.object(sys, "argv", argv), redirect_stdout(stdout), patch(
                "getpass.getpass", side_effect=AssertionError("passphrase requested")):
            self.assertEqual(main(), 0)
        receipt = json.loads(self.out.read_bytes())
        self.assertEqual(json.loads(stdout.getvalue()), receipt)
        self.assertEqual(receipt["schema"], SCHEMA)
        self.assertEqual(receipt["authority"], "none")
        self.assertEqual(receipt["status"], "synthetic_pilot_pass")
        self.assertEqual(receipt["providers"], sorted(PROVIDERS))
        self.assertEqual(receipt["imported_conversations"], 13)
        self.assertEqual(receipt["positive_matches"], 12)
        self.assertEqual(receipt["negative_controls"], 1)
        self.assertEqual(receipt["reviewed_messages"], 4)
        self.assertEqual(receipt["remaining_batches_after_withdrawal"], 12)
        self.assertEqual(receipt["repository_count"], 3)
        self.assertEqual(receipt["documents"], 3)
        self.assertEqual(len(receipt["checks"]), 20)
        self.assertTrue(all(v is True for v in receipt["checks"].values()))
        self.assertEqual(receipt["real_data_authorization"], "held")
        self.assertEqual(receipt["independent_review"], "pending")
        digest = receipt.pop("receipt_payload_sha256")
        self.assertEqual(digest, sha(canonical(receipt)))
        self.assertNotIn("INVENTED_PILOT_MARKER", stdout.getvalue())
        self.assertNotIn(str(self.root), stdout.getvalue())
        self.assertEqual(list(self.root.iterdir()), [self.out])
        if os.name != "nt":
            self.assertEqual(self.out.stat().st_mode & 0o777, 0o600)


if __name__ == "__main__":
    unittest.main()
