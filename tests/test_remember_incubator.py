"""Synthetic Idea Incubator qualification; no real archives or repository access."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from app.remember import capture, discovery, incubator, reconnect, review_queue
from app.remember.vault import Vault


class IncubatorTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.pw = "incubator-fixture-passphrase"
        self.vault = Vault(self.root / "archive.sqlite", self.pw, create=True)
        self.batch = self.insert("PRIVATE_TITLE")
        rows = list(discovery.occurrences(self.vault))
        self.ids = {row["role"] + str("telescope" in row["text"]): row["id"] for row in rows}
        self.mid = self.ids["userTrue"]
        self.nomatch = self.ids["userFalse"]
        self.assistant = self.ids["assistantTrue"]
        self.queue = None
        for n, mid in enumerate((self.mid, self.nomatch, self.assistant)):
            prior = self.queue
            self.queue = self.root / ("queue%d.bin" % n)
            plan = review_queue.preview_queue(self.vault, prior, mid, "shortlist")
            self.pin = review_queue.apply_queue(self.vault, prior, self.queue, mid, "shortlist",
                                                plan["approval_sha256"])["ciphertext_sha256"]
        self.catalog = self.root / "catalog.json"
        content = "telescope mirror calibration PRIVATE_REPOSITORY_BODY\n"
        raw = capture.canonical({"schema": reconnect.CATALOG_SCHEMA, "documents": [{
            "repository": "fixture/OpticsBench", "commit": "1"*40, "path": "README.md",
            "content": content, "content_sha256": capture.sha(content.encode())}]})
        self.catalog.write_bytes(raw)
        self.catpin = capture.sha(raw)
        self.out = self.root / "packet.json"

    def insert(self, title):
        raw = capture.canonical([{"id": "fixture", "title": title, "messages": [
            {"id": "1", "role": "user", "content": "What if telescope mirror calibration PRIVATE_MESSAGE"},
            {"id": "2", "role": "user", "content": "Idea garden orchids PRIVATE_OTHER"},
            {"id": "3", "role": "assistant", "content": "telescope mirror calibration PRIVATE_ASSISTANT"}
        ]}])
        _, approval = capture.prepare(raw, "kimi", "fixture", "generic")
        return self.vault.import_source(raw, provider="kimi", account="fixture",
                                        fmt="generic", approval=approval)["batch_id"]

    def scope(self, ids):
        return (self.vault, self.queue, self.pin, self.catalog, self.catpin, ids)

    def test_candidate_no_match_and_metadata_only_determinism(self):
        plan = incubator.preview(*self.scope([self.mid, self.nomatch]))
        self.assertEqual(plan, incubator.preview(*self.scope([self.nomatch, self.mid])))
        self.assertTrue(plan["export_eligible"])
        rows = {row["message_id"]: row for row in plan["cards"]}
        match = rows[self.mid]
        self.assertEqual(match["stage"], "review_repository_clues")
        self.assertEqual(match["repository_candidates"][0]["repository"], "fixture/OpticsBench")
        self.assertEqual(match["repository_candidates"][0]["commit_claim"], "1"*40)
        self.assertEqual(match["message_evidence"]["sources"][0]["batch_id"], self.batch)
        self.assertEqual(rows[self.nomatch]["stage"], "research_needed")
        self.assertEqual(rows[self.nomatch]["repository_candidates"], [])
        self.assertNotIn("PRIVATE_", json.dumps(plan))
        self.assertEqual(plan["authority"], "none")
        self.assertEqual(plan["implementation_status"], "unknown")

    def test_pins_selection_and_disposition_refusals(self):
        for scope in ([self.vault, self.queue, "0"*64, self.catalog, self.catpin, [self.mid]],
                      [self.vault, self.queue, self.pin, self.catalog, "0"*64, [self.mid]],
                      self.scope([]), self.scope([self.mid, self.mid]), self.scope(["1"*64])):
            with self.subTest(scope=scope[-1]), self.assertRaises(ValueError):
                incubator.preview(*scope)
        prior = self.queue
        self.queue = self.root / "dismiss.bin"
        plan = review_queue.preview_queue(self.vault, prior, self.mid, "dismiss")
        self.pin = review_queue.apply_queue(self.vault, prior, self.queue, self.mid, "dismiss",
                                            plan["approval_sha256"])["ciphertext_sha256"]
        with self.assertRaises(ValueError):
            incubator.preview(*self.scope([self.mid]))

    def test_nonuser_held_and_export_refused(self):
        plan = incubator.preview(*self.scope([self.assistant, self.mid]))
        row = next(row for row in plan["cards"] if row["message_id"] == self.assistant)
        self.assertEqual(row["stage"], "held")
        self.assertEqual(row["next_review"], "source_role_not_user")
        self.assertEqual(row["repository_candidates"], [])
        self.assertFalse(plan["export_eligible"])
        with self.assertRaises(ValueError):
            incubator.export(*self.scope([self.assistant, self.mid]), self.out, plan["approval_sha256"])
        self.assertFalse(self.out.exists())

    def test_source_drift_and_missing_hold(self):
        prior = incubator.preview(*self.scope([self.mid]))
        other = self.insert("ALTERNATE_PRIVATE_TITLE")
        changed = incubator.preview(*self.scope([self.mid]))
        self.assertFalse(changed["export_eligible"])
        self.assertEqual(changed["cards"][0]["source_status"], "queue_source_set_changed")
        with self.assertRaises(ValueError):
            incubator.export(*self.scope([self.mid]), self.out, prior["approval_sha256"])
        self.vault.delete(other, other)
        self.vault.delete(self.batch, self.batch)
        missing = incubator.preview(*self.scope([self.mid]))
        self.assertEqual(missing["cards"][0]["source_status"], "source_unavailable")
        self.assertIsNone(missing["cards"][0]["message_evidence"])
        self.assertFalse(self.out.exists())

    def test_export_approval_exclusive_readonly(self):
        inputs = [self.vault.path, self.queue, self.catalog]
        before = [p.read_bytes() for p in inputs]
        plan = incubator.preview(*self.scope([self.mid]))
        for approval, limit in (("0"*64, 3), (plan["approval_sha256"], 2)):
            with self.assertRaises(ValueError):
                incubator.export(*self.scope([self.mid]), self.out, approval, limit=limit)
        self.assertFalse(self.out.exists())
        receipt = incubator.export(*self.scope([self.mid]), self.out, plan["approval_sha256"])
        raw = self.out.read_bytes()
        self.assertEqual(json.loads(raw), plan)
        self.assertEqual(receipt["packet_sha256"], capture.sha(raw))
        with self.assertRaises(ValueError):
            incubator.export(*self.scope([self.mid]), self.out, plan["approval_sha256"])
        self.assertEqual(self.out.read_bytes(), raw)
        self.assertEqual([p.read_bytes() for p in inputs], before)

    def test_cli_fixture_attestation_and_export(self):
        from app.remember.__main__ import arguments, main
        scope = ["--vault", str(self.vault.path), "--queue", str(self.queue),
                 "--expected-queue-sha256", self.pin, "--catalog", str(self.catalog),
                 "--expected-catalog-sha256", self.catpin, "--message-id", self.mid]
        args = ["remember", "incubator-preview"] + scope
        with patch("sys.argv", args), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            arguments()
        with patch("sys.argv", args+["--fixture-only"]), patch("getpass.getpass", return_value=self.pw), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(), 0)
        plan = json.loads(out.getvalue())
        args = ["remember", "incubator-export"] + scope + ["--fixture-only", "--out", str(self.out),
                                                         "--approve-sha256", plan["approval_sha256"]]
        with patch("sys.argv", args), patch("getpass.getpass", return_value=self.pw), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(), 0)
        self.assertNotIn(str(self.out), out.getvalue())
        self.assertEqual(json.loads(out.getvalue())["packet_sha256"], capture.sha(self.out.read_bytes()))
