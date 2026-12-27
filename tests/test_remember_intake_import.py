"""Mixed-provider fixture import: explicit approval, exact recovery and rollback."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from app.remember import capture, intake
from app.remember.discovery import search
from app.remember.export_fixtures import authored_cases
from app.remember.vault import Vault


class IntakeImportTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.manifest = self.root / "intake.json"
        self.password = "synthetic-intake-fixture-only"
        self.vault = Vault(self.root / "vault.sqlite", self.password, create=True)
        self.rows = []
        for label, provider, fmt, raw, member, _, _ in authored_cases()[:5]:
            filename = label + ".json"
            (self.root / filename).write_bytes(raw)
            self.rows.append(dict(file=filename, provider=provider, format=fmt,
                                  account="fixture-private-alias", member=member))
        self.write(self.rows)

    def write(self, rows):
        self.manifest.write_bytes(capture.canonical({"schema": intake.SCHEMA, "entries": rows}))

    def approval(self):
        return intake.review_manifest(self.manifest)["receipt_payload_sha256"]

    def test_atomic_five_provider_roundtrip_discovery_and_duplicates(self):
        proof = self.approval()
        source_before = {r["file"]: (self.root / r["file"]).read_bytes() for r in self.rows}
        result = self.vault.import_intake(self.manifest, approval=proof)
        self.assertEqual(result["imported"], 5)
        self.assertEqual(self.vault.verify(), 5)
        for row, result_row in zip(self.rows, result["entries"]):
            self.assertEqual(self.vault.source(result_row["batch_id"]), source_before[row["file"]])
            self.assertEqual((self.root / row["file"]).read_bytes(), source_before[row["file"]])
        self.assertNotIn("fixture-private-alias", json.dumps(result))
        self.assertNotIn(self.rows[0]["file"], json.dumps(result))
        self.assertEqual({entry["provider"] for entry in search(self.vault, "question")}, set(r["provider"] for r in self.rows))
        replay = self.vault.import_intake(self.manifest, approval=proof)
        self.assertEqual(replay["duplicates"], 5)
        self.assertEqual(replay["imported"], 0)

    def test_changed_bytes_and_scope_refused(self):
        approval = self.approval()
        path = self.root / self.rows[-1]["file"]
        original = path.read_bytes()
        path.write_bytes(original + b" ")
        with self.assertRaises(ValueError):
            self.vault.import_intake(self.manifest, approval=approval)
        path.write_bytes(original)
        self.write([*self.rows[:-1], dict(self.rows[-1], account="another")])
        with self.assertRaises(ValueError):
            self.vault.import_intake(self.manifest, approval=approval)
        self.assertEqual(self.vault.verify(), 0)

    def test_late_budget_failure_rolls_back_and_preserves_prior(self):
        self.write(self.rows[:1])
        original = self.vault.import_intake(self.manifest, approval=self.approval())
        self.write(self.rows)
        approval = self.approval()
        with patch("app.remember.vault.MAX_BATCHES", 3), self.assertRaises(ValueError):
            self.vault.import_intake(self.manifest, approval=approval)
        self.assertEqual(self.vault.verify(), 1)
        self.assertEqual(self.vault.source(original["entries"][0]["batch_id"]),
                         (self.root / self.rows[0]["file"]).read_bytes())
        with patch.object(intake, "MAX_PREPARED", 10), self.assertRaises(ValueError):
            self.vault.import_intake(self.manifest, approval=approval)
        self.assertEqual(self.vault.verify(), 1)

    def test_cli_attestation_and_approval(self):
        from app.remember.__main__ import arguments, main
        argv = ["remember", "intake-import", str(self.manifest),
                "--vault", str(self.vault.path), "--approve-sha256", self.approval()]
        with patch("sys.argv", argv), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            arguments()
        with patch("sys.argv", argv + ["--fixture-only"]), patch("getpass.getpass", return_value=self.password), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(), 0)
        self.assertEqual(json.loads(out.getvalue())["imported"], 5)

    def test_zip_exact_recovery_and_late_invalid_input(self):
        _, provider, fmt, raw, member, _, _ = authored_cases()[-1]
        path = self.root / "selected.zip"
        path.write_bytes(raw)
        row = dict(file=path.name, provider=provider, format=fmt,
                   account="fixture-zip", member=member)
        self.write([self.rows[0], row])
        approval = self.approval()
        path.write_bytes(b"not a ZIP")
        with self.assertRaises(ValueError):
            self.vault.import_intake(self.manifest, approval=approval)
        self.assertEqual(self.vault.verify(), 0)
        path.write_bytes(raw)
        result = self.vault.import_intake(self.manifest, approval=approval)
        self.assertEqual(self.vault.source(result["entries"][1]["batch_id"]), raw)
        self.assertEqual(self.vault.verify(), 2)

    def test_identical_bytes_distinct_scope_preserved(self):
        path = self.root / self.rows[-1]["file"]
        (self.root / "copy.json").write_bytes(path.read_bytes())
        self.write([self.rows[-1], dict(self.rows[-1], file="copy.json", account="other-fixture")])
        result = self.vault.import_intake(self.manifest, approval=self.approval())
        self.assertEqual(result["imported"], 2)
        self.assertEqual(self.vault.verify(), 2)
        self.assertNotEqual(result["entries"][0]["batch_id"], result["entries"][1]["batch_id"])
