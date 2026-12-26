from __future__ import annotations

import io
import json
import os
import sqlite3
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from cryptography.exceptions import InvalidTag

from app.remember.__main__ import main
from app.remember.bulk import preview_folder
from app.remember.capture import canonical, prepare
from app.remember.vault import Vault

PASSWORD = "synthetic-bulk-fixture-passphrase"
SCOPE = {"provider": "kimi", "account": "fixture", "fmt": "generic"}


def source(label):
    return canonical([{"id": label, "title": "Invented fixture",
                       "messages": [{"id": "m1", "role": "user", "content": f"Imagined project {label}"}]}])


def zip_source(raw, member="conversations.json"):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        archive.writestr(member, raw)
    return stream.getvalue()


class FolderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.folder = self.root / "fixtures"
        self.folder.mkdir()
        self.a = source("first")
        self.b = source("second")
        (self.folder / "b.JSON").write_bytes(self.b)
        (self.folder / "a.json").write_bytes(self.a)
        self.path = self.root / "archive.sqlite3"
        self.vault = Vault(self.path, PASSWORD, create=True)

    def preview(self, **extra):
        return preview_folder(self.folder, **(SCOPE | extra))

    def commit(self, approval=None, **extra):
        if approval is None:
            approval = self.preview(**extra)["approval_sha256"]
        return self.vault.import_folder(self.folder, approval=approval, **(SCOPE | extra))

    def test_sorted_preview_scope_and_no_text(self):
        p = self.preview()
        self.assertEqual([f["relative_path"] for f in p["files"]], ["a.json", "b.JSON"])
        self.assertNotIn("Imagined project", json.dumps(p))
        self.assertEqual(p["approval_sha256"], self.preview()["approval_sha256"])
        self.assertNotEqual(p["approval_sha256"], self.preview(account="different")["approval_sha256"])
        self.assertNotEqual(p["approval_sha256"], self.preview(depth=1)["approval_sha256"])
        self.assertEqual(self.vault.verify(), 0)
        other = self.root / "other"
        other.mkdir()
        for name, data in (("a.json", self.a), ("b.JSON", self.b)):
            (other / name).write_bytes(data)
        self.assertNotEqual(preview_folder(other, **SCOPE)["approval_sha256"], p["approval_sha256"])

    def test_batch_commit_idempotency_and_byte_exact_restore(self):
        # One duplicate in the same folder, then an idempotent repeated run.
        (self.folder / "c.json").write_bytes(self.a)
        p = self.preview()
        result = self.commit(p["approval_sha256"])
        self.assertEqual((result["imported"], result["duplicates"]), (2, 1))
        self.assertEqual(result["files"][0]["batch_id"], result["files"][2]["batch_id"])
        self.assertEqual(self.vault.verify(), 2)
        self.assertEqual(self.vault.source(result["files"][0]["batch_id"]), self.a)
        self.assertEqual(self.vault.source(result["files"][1]["batch_id"]), self.b)
        self.assertEqual((self.folder / "a.json").read_bytes(), self.a)
        self.assertNotIn(b"Imagined project", self.path.read_bytes())
        self.assertNotIn(b"a.json", self.path.read_bytes())
        repeat = self.commit(p["approval_sha256"])
        self.assertEqual((repeat["imported"], repeat["duplicates"]), (0, 3))

    def test_existing_single_import_uses_same_id(self):
        _, digest = prepare(self.a, "kimi", "fixture", "generic")
        existing = self.vault.import_source(self.a, **SCOPE, approval=digest)
        result = self.commit()
        self.assertEqual(result["files"][0]["batch_id"], existing["batch_id"])
        self.assertEqual(result["files"][0]["status"], "duplicate")
        self.assertEqual(result["imported"], 1)

    def test_changed_contents_refused(self):
        p = self.preview()
        (self.folder / "b.JSON").write_bytes(source("changed"))
        with self.assertRaises(ValueError):
            self.commit(p["approval_sha256"])
        self.assertEqual(self.vault.verify(), 0)

    def test_added_removed_renamed_or_scope_changed_refused(self):
        p = self.preview()
        (self.folder / "c.json").write_bytes(source("new"))
        with self.assertRaises(ValueError):
            self.commit(p["approval_sha256"])
        (self.folder / "c.json").unlink()
        (self.folder / "a.json").rename(self.folder / "renamed.json")
        with self.assertRaises(ValueError):
            self.commit(p["approval_sha256"])
        (self.folder / "renamed.json").rename(self.folder / "a.json")
        (self.folder / "a.json").unlink()
        with self.assertRaises(ValueError):
            self.commit(p["approval_sha256"])
        self.assertEqual(self.vault.verify(), 0)

    def test_scope_and_depth_refusals(self):
        p = self.preview()
        with self.assertRaises(ValueError):
            self.commit(p["approval_sha256"], account="different")
        with self.assertRaises(ValueError):
            self.commit(p["approval_sha256"], depth=1)
        with self.assertRaises(ValueError):
            self.preview(depth=4)
        with self.assertRaises(ValueError):
            preview_folder(self.folder / ".." / "fixtures", **SCOPE)
        self.assertEqual(self.vault.verify(), 0)

    def test_malformed_file_refuses_entire_folder(self):
        (self.folder / "z.json").write_text("{malformed", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.preview()
        with self.assertRaises(ValueError):
            self.commit("0" * 64)
        self.assertEqual(self.vault.verify(), 0)

    def test_vault_count_limit_rolls_back(self):
        p = self.preview()
        with patch("app.remember.vault.MAX_BATCHES", 1):
            with self.assertRaises(ValueError):
                self.commit(p["approval_sha256"])
        self.assertEqual(self.vault.verify(), 0)

    def test_vault_size_limit_rolls_back(self):
        p = self.preview()
        with patch("app.remember.vault.MAX_VAULT_BYTES", p["raw_bytes"] + p["normalized_bytes"] + 56):
            with self.assertRaises(ValueError):
                self.commit(p["approval_sha256"])
        self.assertEqual(self.vault.verify(), 0)

    def test_tampered_duplicate_rolls_back_new_inserts(self):
        _, digest = prepare(self.b, "kimi", "fixture", "generic")
        existing = self.vault.import_source(self.b, **SCOPE, approval=digest)
        with sqlite3.connect(self.path) as conn:
            original = conn.execute("SELECT record FROM batches WHERE id=?", (existing["batch_id"],)).fetchone()[0]
            corrupted = original[:-1] + bytes([original[-1] ^ 1])
            conn.execute("UPDATE batches SET record=? WHERE id=?", (corrupted, existing["batch_id"]))
        with self.assertRaises(InvalidTag):
            self.commit()
        with sqlite3.connect(self.path) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM batches").fetchone()[0], 1)

    def test_bounds_on_directory_and_bytes(self):
        for constant, limit in (("MAX_FOLDER_FILES", 1), ("MAX_SCAN_ENTRIES", 1),
                                ("MAX_FOLDER_RAW", len(self.a)), ("MAX_FOLDER_PREPARED", 1)):
            with self.subTest(constant=constant):
                with patch(f"app.remember.bulk.{constant}", limit):
                    with self.assertRaises(ValueError):
                        self.preview()
        self.assertEqual(self.vault.verify(), 0)

    def test_no_recursion_by_default_and_hidden_exclusion(self):
        (self.folder / "ignored.bin").write_bytes(b"fixture")
        (self.folder / ".hidden.json").write_bytes(b"malformed")
        (self.folder / "sub").mkdir()
        (self.folder / "sub" / "nested.json").write_bytes(source("nested"))
        (self.folder / "sub" / "deeper").mkdir()
        (self.folder / "sub" / "deeper" / "deep.json").write_bytes(source("deep"))
        self.assertEqual(len(self.preview()["files"]), 2)
        self.assertEqual(len(self.preview(depth=1)["files"]), 3)
        self.assertEqual(len(self.preview(depth=2)["files"]), 4)

    def test_zip_and_json_mixed_explicit_member(self):
        raw_zip = zip_source(source("third"), "selected.json")
        (self.folder / "c.zip").write_bytes(raw_zip)
        with self.assertRaises(ValueError):
            self.preview()
        p = self.preview(member="selected.json")
        self.assertEqual([f["zip_member"] for f in p["files"]], [None, None, "selected.json"])
        result = self.commit(p["approval_sha256"], member="selected.json")
        self.assertEqual(result["imported"], 3)
        self.assertEqual(self.vault.source(result["files"][2]["batch_id"]), raw_zip)

    def test_zip_suffix_disagreement_and_unused_member(self):
        with self.assertRaises(ValueError):
            self.preview(member="not-used.json")
        (self.folder / "fake.zip").write_bytes(self.a)
        with self.assertRaises(ValueError):
            self.preview()

    def test_text_format_selects_only_text(self):
        (self.folder / "notes.md").write_text("Invented markdown fixture", encoding="utf-8")
        p = self.preview(fmt="text")
        self.assertEqual([f["relative_path"] for f in p["files"]], ["notes.md"])
        self.assertEqual(self.commit(p["approval_sha256"], fmt="text")["imported"], 1)

    def test_link_and_root_link_refused(self):
        try:
            (self.folder / "link.json").symlink_to(self.root / "outside.json")
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable on this host")
        (self.root / "outside.json").write_bytes(source("outside"))
        with self.assertRaises(ValueError):
            self.preview()
        (self.folder / "link.json").unlink()
        try:
            (self.root / "root-link").symlink_to(self.folder, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("directory symlinks unavailable on this host")
        with self.assertRaises(ValueError):
            preview_folder(self.root / "root-link", **SCOPE)

    def test_hardlink_refused(self):
        try:
            os.link(self.folder / "a.json", self.folder / "hard.json")
        except (OSError, NotImplementedError):
            self.skipTest("hardlinks unavailable on this host")
        with self.assertRaises(ValueError):
            self.preview()

    def test_cli_preview_requires_fixture_and_import_reuses_digest(self):
        args = [str(self.folder), "--provider", "kimi", "--account", "fixture", "--format", "generic"]
        def cli(*a):
            stdout, stderr = io.StringIO(), io.StringIO()
            with patch.object(sys, "argv", ["app.remember", *a]), \
                 patch("app.remember.__main__.getpass.getpass", return_value=PASSWORD), \
                 redirect_stdout(stdout), redirect_stderr(stderr):
                try:
                    code = main()
                except SystemExit as exc:
                    code = exc.code
            return code, stdout.getvalue(), stderr.getvalue()
        self.assertNotEqual(cli("folder-preview", *args)[0], 0)
        code, out, err = cli("folder-preview", *args, "--fixture-only")
        self.assertEqual(code, 0, err)
        digest = json.loads(out)["approval_sha256"]
        code, out, err = cli("folder-import", *args, "--fixture-only", "--vault", str(self.path),
                             "--approve-sha256", digest)
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["imported"], 2)
        self.assertEqual(self.vault.verify(), 2)


if __name__ == "__main__":
    unittest.main()
