"""Offline rediscovery board qualification using generated fixtures only."""
import contextlib
from html.parser import HTMLParser
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from app.remember import capture, rediscovery, rediscovery_report, review_queue
from app.remember.vault import Vault


class Tags(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.tags = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


class RediscoveryReportTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.pw = "board-fixture-passphrase"
        self.vault = Vault(self.root / "archive.sqlite", self.pw, create=True)
        for provider in ("grok", "kimi"):
            raw = capture.canonical([{"id": "fixture", "title": "PRIVATE_TITLE", "messages": [
                {"id": "1", "role": "user", "timestamp": "2026-02-01T00:00:00Z",
                 "content": "What if NEWER_PRIVATE"},
                {"id": "2", "role": "user", "timestamp": "2025-01-01T00:00:00Z",
                 "content": "What if <script>alert('PRIVATE')</script>" + "z"*300 + "TAIL_PRIVATE"},
                {"id": "3", "role": "user", "timestamp": None, "content": "Idea UNDATED_PRIVATE"},
            ]}])
            _, approval = capture.prepare(raw, provider, "fixture", "generic")
            self.vault.import_source(raw, provider=provider, account="fixture", fmt="generic", approval=approval)
        self.out = self.root / "board.html"

    def test_metadata_board_evidence_and_no_active_content(self):
        before = self.vault.path.read_bytes()
        feed = rediscovery.rediscover(self.vault, limit=1)
        receipt = rediscovery_report.report(self.vault, self.out, limit=1)
        raw = self.out.read_bytes()
        html = raw.decode("utf-8")
        self.assertEqual(receipt["report_sha256"], capture.sha(raw))
        self.assertEqual(receipt["provider_count"], 2)
        self.assertFalse(receipt["include_excerpts"])
        self.assertEqual(self.vault.path.read_bytes(), before)
        self.assertIn("1 shown · 1 omitted", html)
        self.assertIn("Undated · not chronological", html)
        for token in ("PRIVATE", "NEWER_PRIVATE", "UNDATED_PRIVATE"):
            self.assertNotIn(token, html)
        for p in feed["providers"]:
            for lane in ("dated", "unplaced"):
                clue = p[lane][0]
                self.assertIn(clue["id"], html)
                self.assertIn(clue["sources"][0]["source_sha256"], html)
        tags = Tags(html).tags
        self.assertFalse({tag for tag, _ in tags} & {"script", "iframe", "img", "form", "link", "object"})
        self.assertTrue(all(not any(key.startswith("on") or key == "src" for key in attrs)
                            for _, attrs in tags))
        self.assertTrue(all(attrs["href"].startswith("#") for tag, attrs in tags if tag == "a"))
        self.assertIn("default-src 'none'", html)

    def test_explicit_excerpts_are_escaped_and_bounded(self):
        rediscovery_report.report(self.vault, self.out, limit=1, include_excerpts=True)
        html = self.out.read_text(encoding="utf-8")
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("<script>", html)
        self.assertIn("Excerpt truncated.", html)
        self.assertNotIn("TAIL_PRIVATE", html)
        self.assertNotIn("NEWER_PRIVATE", html)
        self.assertIn("Private plaintext excerpts explicitly enabled", html)

    def test_pinned_queue_selection_read_only(self):
        mid = rediscovery.rediscover(self.vault, limit=1)["providers"][0]["dated"][0]["id"]
        queue = self.root / "queue.bin"
        plan = review_queue.preview_queue(self.vault, None, mid, "dismiss")
        receipt = review_queue.apply_queue(self.vault, None, queue, mid, "dismiss", plan["approval_sha256"])
        pin = receipt["ciphertext_sha256"]
        before = queue.read_bytes()
        with self.assertRaises(ValueError):
            rediscovery_report.report(self.vault, self.out, queue, "0"*64)
        self.assertFalse(self.out.exists())
        rediscovery_report.report(self.vault, self.out, queue, pin, limit=1)
        html = self.out.read_text(encoding="utf-8")
        self.assertNotIn(mid, html)
        self.assertIn(pin, html)
        self.assertIn("1 excluded by selected queue", html)
        self.assertIn("not independently verified as latest", html)
        self.assertEqual(queue.read_bytes(), before)

    def test_exclusive_output_and_sidecar_refusal(self):
        self.out.write_bytes(b"preserve")
        with self.assertRaises(ValueError):
            rediscovery_report.report(self.vault, self.out)
        self.assertEqual(self.out.read_bytes(), b"preserve")
        with self.assertRaises(ValueError):
            rediscovery_report.report(self.vault, self.root / "board-wal")

    def test_empty_board(self):
        empty = Vault(self.root / "empty.sqlite", self.pw, create=True)
        receipt = rediscovery_report.report(empty, self.out)
        self.assertEqual(receipt["provider_count"], 0)
        self.assertIn("No matching idea clues found.", self.out.read_text(encoding="utf-8"))

    def test_cli_fixture_required_and_redacted_receipt(self):
        from app.remember.__main__ import arguments, main
        args = ["remember", "rediscover-report", "--vault", str(self.vault.path), "--out", str(self.out)]
        with patch("sys.argv", args), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            arguments()
        with patch("sys.argv", args+["--fixture-only"]), patch("getpass.getpass", return_value=self.pw), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(), 0)
        self.assertNotIn(str(self.out), out.getvalue())
        self.assertEqual(json.loads(out.getvalue())["report_sha256"], capture.sha(self.out.read_bytes()))
