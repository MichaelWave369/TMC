"""Synthetic qualification of byte-preserving streamed array capture."""
import hashlib
import io
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from app.remember.__main__ import main
from app.remember.capture import canonical
from app.remember.stream import preview_stream
from app.remember.vault import Vault
from app.remember.discovery import search

SCOPE = {"provider": "kimi", "account": "fixture", "fmt": "generic"}
PASSWORD = "synthetic-stream-fixture-passphrase"


def row(n):
    return {"id": str(n), "title": "Imagined fixture",
            "messages": [{"id": "m", "role": "user", "content": 'Invented optical {} [ ] \\ " λ'}]}


class StreamTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.path = self.root / "test.json"
        self.raw = b" \n[" + b",\r\n".join(canonical(row(i)) for i in range(4)) + b"]\t\n"
        self.path.write_bytes(self.raw)
        self.vault = Vault(self.root / "vault.sqlite", PASSWORD, create=True)
        self.addCleanup(patch.stopall)
        patch("app.remember.stream.TARGET_SEGMENT", 50).start()
        patch("app.remember.stream.BLOCK", 7).start()

    def preview(self, **scope):
        return preview_stream(self.path, **(SCOPE | scope))

    def commit(self, approval=None):
        return self.vault.import_stream(self.path, **SCOPE, approval=approval or self.preview()["approval_sha256"])

    def test_roundtrip_idempotence_and_search(self):
        p = self.preview()
        self.assertEqual(len(p["segments"]), 4)
        self.assertEqual(p["source_sha256"], hashlib.sha256(self.raw).hexdigest())
        self.assertNotIn("Invented optical", json.dumps(p))
        self.assertNotEqual(p["approval_sha256"], self.preview(account="another")["approval_sha256"])
        result = self.commit(p["approval_sha256"])
        self.assertEqual(result["imported"], 4)
        self.assertEqual(self.commit()["duplicates"], 4)
        self.assertEqual(self.vault.verify(), 4)
        matches = search(self.vault, "optical")
        self.assertEqual({m["sources"][0]["stream"]["original_pointer"][0] for m in matches}, set(range(4)))
        out = self.root / "restore.json"
        sid = result["stream_id"]
        self.assertEqual(self.vault.restore_stream(sid, sid, out), 4)
        self.assertEqual(out.read_bytes(), self.raw)
        with self.assertRaises(FileExistsError):
            self.vault.restore_stream(sid, sid, out)
        with self.assertRaises(ValueError):
            self.vault.restore_stream(sid, "wrong", self.root / "wrong.json")
        bid = result["segments"][0]["batch_id"]
        with self.assertRaises(ValueError):
            self.vault.delete(bid, bid)
        with self.assertRaises(ValueError):
            self.vault.delete_stream(sid, "wrong")
        self.assertEqual(self.vault.delete_stream(sid, sid), 4)
        self.assertEqual(self.vault.verify(), 0)

    def test_malformed_duplicate_and_non_array(self):
        for raw in (b"[]", b"[{}]", b"[", b"[{}] trailing", b"{}", b"[{},]",
                    b"[1]", b"[{\"id\":1,\"id\":2}]", b"[" + canonical(row(1)) + b"," + canonical(row(1)) + b"]"):
            self.path.write_bytes(raw)
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                self.preview()
        self.assertEqual(self.vault.verify(), 0)

    def test_after_approval_change_and_late_rollback(self):
        p = self.preview()
        self.path.write_bytes(self.raw + b" ")
        with self.assertRaises(ValueError):
            self.commit(p["approval_sha256"])
        self.path.write_bytes(self.raw)
        with patch("app.remember.vault.MAX_BATCHES", 2), self.assertRaises(ValueError):
            self.commit(p["approval_sha256"])
        self.assertEqual(self.vault.verify(), 0)
        from app.remember.stream import entries
        def changed(path, manifest, approval):
            for i, entry in enumerate(entries(path, manifest, approval)):
                if i == 2:
                    raise ValueError("synthetic second-pass mutation")
                yield entry
        with patch("app.remember.stream.entries", changed), self.assertRaises(ValueError):
            self.commit(p["approval_sha256"])
        self.assertEqual(self.vault.verify(), 0)

    def test_missing_segment_detected(self):
        result = self.commit()
        with sqlite3.connect(self.vault.path) as db:
            db.execute("DELETE FROM batches WHERE id=?", (result["segments"][1]["batch_id"],))
        with self.assertRaises(ValueError):
            self.vault.verify()
        with self.assertRaises(ValueError):
            self.vault.restore_stream(result["stream_id"], result["stream_id"], self.root / "out")
        self.assertFalse((self.root / "out").exists())

    def test_input_limits_and_links(self):
        with patch("app.remember.stream.MAX_SOURCE", 10), self.assertRaises(ValueError):
            self.preview()
        with patch("app.remember.stream.MAX_SEGMENTS", 2), self.assertRaises(ValueError):
            self.preview()
        with patch("app.remember.stream.MAX_SEGMENT", 10), self.assertRaises(ValueError):
            self.preview()
        link = self.root / "link.json"
        try:
            os.link(self.path, link)
        except OSError:
            self.skipTest("hardlinks unavailable")
        with self.assertRaises(ValueError):
            self.preview()

    def test_cli_preview_import_restore_delete(self):
        scope = ["--provider", "kimi", "--account", "fixture", "--format", "generic", "--fixture-only"]
        vault = ["--vault", str(self.vault.path)]
        def cli(args):
            output = io.StringIO()
            with patch.object(sys, "argv", ["remember", *args]), patch(
                    "getpass.getpass", return_value=PASSWORD), redirect_stdout(output):
                self.assertEqual(main(), 0)
            return json.loads(output.getvalue())
        p = cli(["stream-preview", str(self.path), *scope])
        result = cli(["stream-import", str(self.path), *scope, *vault,
                      "--approve-sha256", p["approval_sha256"]])
        sid = result["stream_id"]
        self.assertEqual(cli(["verify", *vault])["batches"], 4)
        self.assertEqual(cli(["list", *vault])[0]["stream"]["id"], sid)
        group = ["--stream-id", sid, "--approve-stream-id", sid, *vault]
        out = self.root / "cli-restored.json"
        cli(["stream-restore", *group, "--out", str(out)])
        self.assertEqual(out.read_bytes(), self.raw)
        self.assertEqual(cli(["stream-delete", *group])["deleted_segments"], 4)

    def test_chatgpt_and_claude_adapter_shapes(self):
        for provider, rows in (
            ("chatgpt", [{"id": str(i), "mapping": {"m": {"parent": None,
             "message": {"author": {"role": "user"}, "content": {"parts": ["Invented optics"]}}}},
             "current_node": "m"} for i in range(2)]),
            ("claude", [{"uuid": str(i), "name": "Imagined fixture",
             "chat_messages": [{"uuid": "m", "sender": "human", "text": "Invented optics"}]}
             for i in range(2)])):
            with self.subTest(provider=provider):
                self.path.write_bytes(canonical(rows))
                scope = {"provider": provider, "account": "fixture", "fmt": provider}
                p = preview_stream(self.path, **scope)
                result = self.vault.import_stream(self.path, **scope, approval=p["approval_sha256"])
                self.assertEqual(result["imported"], 2)
                matches = search(self.vault, "optics", provider=provider)
                self.assertEqual({m["sources"][0]["stream"]["original_pointer"][0] for m in matches}, {0, 1})
        self.assertEqual(self.vault.verify(), 4)

    def test_real_larger_than_single_file_limit(self):
        # Actual >32 MiB, without allocating the whole source in the test.
        patch.stopall()
        padding = b" " * (1024 * 1024)
        with self.path.open("wb") as f:
            f.write(b"[")
            for i in range(9):
                if i:
                    f.write(b",")
                f.write(canonical(row(i)))
                for _ in range(4):
                    f.write(padding)
            f.write(b"]")
        p = self.preview()
        self.assertGreater(p["source_bytes"], 32 * 1024 * 1024)
        self.assertEqual(len(p["segments"]), 9)
        result = self.commit(p["approval_sha256"])
        self.assertEqual(result["imported"], 9)
        self.assertEqual(self.vault.verify(), 9)
        out = self.root / "large-restore.json"
        self.vault.restore_stream(result["stream_id"], result["stream_id"], out)
        with out.open("rb") as f:
            digest = hashlib.sha256()
            for block in iter(lambda: f.read(65536), b""):
                digest.update(block)
            self.assertEqual(digest.hexdigest(), p["source_sha256"])


if __name__ == "__main__":
    unittest.main()
