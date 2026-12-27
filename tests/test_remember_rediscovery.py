"""Queryless rediscovery fixture tests; no real data."""
import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from app.remember import capture, discovery, rediscovery, review_queue
from app.remember.vault import Vault


class RediscoveryTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.pw = "rediscovery-fixture-passphrase"
        self.vault = Vault(self.root / "archive.sqlite", self.pw, create=True)
        for provider in ("kimi", "grok"):
            messages = [{"id": str(i), "role": role, "timestamp": stamp, "content": content}
                        for i, (role, stamp, content) in enumerate([
                            ("user", "2026-01-02T00:00:00Z", "What if fixture later?"),
                            ("user", "2025-01-01T00:00:00Z", "Could we fixture oldest? " + "x" * 300),
                            ("user", None, "Idea fixture unknown date"),
                            ("user", 123, "Need to fixture numeric unknown"),
                            ("assistant", "2024-01-01T00:00:00Z", "What if fixture assistant?"),
                            ("user", "2023-01-01T00:00:00Z", "Plain statement"),
                        ])]
            self.insert(provider, messages)

    def insert(self, provider, messages, title="fixture"):
        raw = capture.canonical([{"id": "fixture-conversation", "title": title, "messages": messages}])
        _, approval = capture.prepare(raw, provider, "fixture", "generic")
        return self.vault.import_source(raw, provider=provider, account="fixture", fmt="generic", approval=approval)

    def test_balanced_oldest_unknown_dates_and_counts(self):
        result = rediscovery.rediscover(self.vault, limit=1)
        self.assertEqual([p["provider"] for p in result["providers"]], ["grok", "kimi"])
        for p in result["providers"]:
            self.assertEqual(p["counts"], dict(matching_unique=4, excluded_by_queue=0, dated=2, unplaced=2))
            self.assertEqual(p["omitted"], dict(dated=1, unplaced=1))
            self.assertEqual(p["dated"][0]["timestamp_utc"], "2025-01-01T00:00:00.000000Z")
            self.assertIsNone(p["unplaced"][0]["timestamp_utc"])
            self.assertEqual(p["dated"][0]["implementation_status"], "unknown")
        raw = json.dumps(result)
        self.assertNotIn("fixture oldest", raw)
        self.assertNotIn("fixture-conversation", raw)
        self.assertNotIn('"excerpt"', raw)

    def test_excerpts_explicit_bounded_and_read_only(self):
        before = self.vault.path.read_bytes()
        result = rediscovery.rediscover(self.vault, include_excerpts=True)
        for p in result["providers"]:
            self.assertEqual(len(p["dated"][0]["excerpt"]), 240)
            self.assertTrue(p["dated"][0]["excerpt_truncated"])
            self.assertTrue(p["dated"][0]["excerpt"].startswith("Could we fixture oldest?"))
        self.assertEqual(self.vault.path.read_bytes(), before)

    def test_pinned_queue_excludes_all_selected_ids_without_claiming_completion(self):
        oldest = rediscovery.rediscover(self.vault, limit=1)["providers"][0]["dated"][0]["id"]
        path = self.root / "review.bin"
        plan = review_queue.preview_queue(self.vault, None, oldest, "dismiss")
        receipt = review_queue.apply_queue(self.vault, None, path, oldest, "dismiss", plan["approval_sha256"])
        digest = receipt["ciphertext_sha256"]
        result = rediscovery.rediscover(self.vault, path, digest, limit=1)
        self.assertEqual(result["providers"][0]["counts"]["excluded_by_queue"], 1)
        self.assertNotEqual(result["providers"][0]["dated"][0]["id"], oldest)
        self.assertEqual(result["providers"][0]["dated"][0]["review_status"], "not_in_selected_queue")
        self.assertEqual(result["implementation_status"], "unknown")
        for kwargs in (dict(queue_path=path), dict(expected_queue_sha256=digest),
                       dict(queue_path=path, expected_queue_sha256="0"*64), dict(limit=0)):
            with self.assertRaises(ValueError):
                rediscovery.rediscover(self.vault, **kwargs)

    def test_linked_queue_refused(self):
        oldest = rediscovery.rediscover(self.vault, limit=1)["providers"][0]["dated"][0]["id"]
        path = self.root / "review.bin"
        plan = review_queue.preview_queue(self.vault, None, oldest, "shortlist")
        receipt = review_queue.apply_queue(self.vault, None, path, oldest, "shortlist", plan["approval_sha256"])
        try:
            os.link(path, self.root / "link.bin")
        except OSError:
            self.skipTest("hard links unavailable")
        with self.assertRaises(ValueError):
            rediscovery.rediscover(self.vault, self.root / "link.bin", receipt["ciphertext_sha256"])

    def test_duplicate_source_references_preserved(self):
        record = next(r for _, r in self.vault.records() if r["provider"] == "kimi")
        # Reconstruct exact source bytes with a different title; message ID is unchanged.
        raw = next(self.vault.source(bid) for bid, r in self.vault.records() if r == record)
        original = json.loads(raw)
        self.insert("kimi", original[0]["messages"], "alternative fixture title")
        result = rediscovery.rediscover(self.vault, limit=1)
        self.assertEqual(result["providers"][1]["counts"]["matching_unique"], 4)
        self.assertEqual(len(result["providers"][1]["dated"][0]["sources"]), 2)

    def test_cli_attestation(self):
        from app.remember.__main__ import arguments, main
        args = ["remember", "rediscover", "--vault", str(self.vault.path), "--per-provider", "1"]
        with patch("sys.argv", args), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            arguments()
        with patch("sys.argv", args + ["--fixture-only"]), patch("getpass.getpass", return_value=self.pw), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(), 0)
        self.assertEqual(json.loads(out.getvalue())["per_provider_per_lane"], 1)
