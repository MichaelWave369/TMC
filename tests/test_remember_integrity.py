"""Authored archive state and backup safety checks, no external data."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from app.remember import capture, integrity
from app.remember.integrity_fixtures import add, run_integrity_fixture_check
from app.remember.vault import Vault


class IntegrityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.path = self.root / "vault.sqlite"
        self.password = "invented fixture passphrase 423"
        self.vault = Vault(self.path,self.password,create=True)
        add(self.vault,"first")

    def test_checkpoint_no_source_change_and_no_plaintext(self):
        before = self.path.read_bytes()
        cp = integrity.checkpoint(self.path,self.password)
        self.assertEqual(cp["batches"],1)
        self.assertEqual(cp,integrity.checkpoint(self.path,self.password))
        self.assertNotIn("Invented",json.dumps(cp))
        self.assertNotIn("first",json.dumps(cp))
        self.assertEqual(before,self.path.read_bytes())

    def test_checkpoint_file_explicit_fresh_output(self):
        out = self.root/"checkpoint.json"
        cp = integrity.checkpoint(self.path,self.password,out)
        self.assertEqual(cp,integrity.read_checkpoint(out))
        self.assertEqual(integrity.verify_checkpoint(self.path,self.password,cp)["status"],"expected_checkpoint_match")
        with self.assertRaises(ValueError):
            integrity.checkpoint(self.path,self.password,out)

    def test_identity_separates_distinct_vaults(self):
        other = self.root/"other.sqlite"
        v = Vault(other,self.password,create=True)
        add(v,"first")
        with self.assertRaises(ValueError):
            integrity.verify_checkpoint(other,self.password,integrity.checkpoint(self.path,self.password))

    def test_unexpected_schema_refused(self):
        with self.vault.connect() as db:
            db.execute("CREATE TABLE unexpected (value TEXT)")
        with self.assertRaises(ValueError):
            integrity.checkpoint(self.path,self.password)

    def test_target_sidecars_and_same_path_refused(self):
        out = self.root/"backup.sqlite"
        Path(str(out)+"-wal").write_bytes(b"fixture")
        for target in (out,self.path,self.root/"backup-journal"):
            with self.subTest(target=target.name), self.assertRaises(ValueError):
                integrity.backup_preview(self.path,self.password,target)

    def test_staged_verification_failure_not_published(self):
        out = self.root/"backup.sqlite"
        approval = integrity.backup_preview(self.path,self.password,out)["approval_sha256"]
        before = self.path.read_bytes()
        with patch("app.remember.integrity.match_checkpoint",side_effect=ValueError("fixture forced mismatch")):
            with self.assertRaises(ValueError):
                integrity.backup(self.path,self.password,out,approval)
        self.assertFalse(out.exists())
        self.assertEqual(list(self.root.glob("phi-backup-*")),[])
        self.assertEqual(self.path.read_bytes(),before)

    def test_backup_approval_binds_exact_destination(self):
        out = self.root/"backup.sqlite"
        another = self.root/"other.sqlite"
        plan = integrity.backup_preview(self.path,self.password,out)
        with self.assertRaises(ValueError):
            integrity.backup(self.path,self.password,another,plan["approval_sha256"])
        self.assertFalse(another.exists())

    def test_duplicate_checkpoint_fields_refused(self):
        out = self.root/"checkpoint.json"
        out.write_text('{"schema":"phi.remember.vault-checkpoint.v1","schema":"phi.remember.vault-checkpoint.v1"}',encoding="utf-8")
        with self.assertRaises(ValueError):
            integrity.read_checkpoint(out)

    def test_checkpoint_byte_limit(self):
        out = self.root/"oversize.json"
        out.write_bytes(b"x" * (integrity.MAX_CHECKPOINT+1))
        with self.assertRaises(ValueError):
            integrity.read_checkpoint(out)

    def test_cli_requires_fixture_attestation(self):
        from app.remember.__main__ import arguments
        import contextlib, io
        with patch("sys.argv", ["remember", "vault-checkpoint", "--vault", str(self.path)]), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            arguments()

    def test_closed_recovery_receipt(self):
        out = self.root/"receipt.json"
        receipt = run_integrity_fixture_check(self.root,out)
        self.assertGreaterEqual(receipt["checks_passed"],18)
        self.assertTrue(all(receipt["checks"].values()))
        self.assertEqual(receipt["real_data_authorization"],"held")
        self.assertEqual(receipt["power_loss_durability"],"not_qualified")
        self.assertEqual(json.loads(out.read_bytes()),receipt)
        digest = receipt.pop("receipt_payload_sha256")
        self.assertEqual(capture.sha(capture.canonical(receipt)),digest)
        self.assertEqual(list(self.root.glob("phiremember-integrity-fixture-*")),[])
        with self.assertRaises(ValueError):
            run_integrity_fixture_check(self.root,out)


if __name__ == "__main__":
    unittest.main()
