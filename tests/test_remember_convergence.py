"""Fixture-only concept neighborhood tests."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from app.remember import capture, convergence, discovery, review_queue
from app.remember.vault import Vault


class ConvergenceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.pw = "fixture-convergence-passphrase"
        self.vault = Vault(self.root / "archive.sqlite", self.pw, create=True)
        self.data = {
            "kimi": [("a", "user", "What if telescope mirror"), ("same", "user", "Idea telescope mirror")],
            "grok": [("b", "user", "Could we telescope mirror orchid greenhouse")],
            "claude": [("c", "user", "Idea orchid greenhouse")],
            "gemini": [("d", "user", "Idea telescope"), ("nonuser", "assistant", "telescope mirror")],
        }
        self.batches = {provider: self.insert(provider, "PRIVATE_TITLE") for provider in self.data}
        self.ids = {row["message_id"]: row["id"] for row in discovery.occurrences(self.vault)}
        self.queue = None
        for n, mid in enumerate(self.ids.values()):
            prior = self.queue
            self.queue = self.root / ("queue%d.bin" % n)
            plan = review_queue.preview_queue(self.vault, prior, mid, "shortlist")
            self.pin = review_queue.apply_queue(self.vault, prior, self.queue, mid, "shortlist",
                                                plan["approval_sha256"])["ciphertext_sha256"]
        self.out = self.root / "review.json"

    def insert(self, provider, title):
        raw = capture.canonical([{"id": "fixture", "title": title, "messages": [
            {"id": mid, "role": role, "content": content}
            for mid, role, content in self.data[provider]]}])
        _, approval = capture.prepare(raw, provider, "fixture", "generic")
        return self.vault.import_source(raw, provider=provider, account="fixture",
                                        fmt="generic", approval=approval)["batch_id"]

    def scope(self, *keys):
        return (self.vault, self.queue, self.pin, [self.ids[key] for key in keys])

    def test_transitive_neighborhood_not_pairwise_equivalence(self):
        result = convergence.preview(*self.scope("a", "b", "c", "d"))
        self.assertEqual(result, convergence.preview(*self.scope("d", "c", "b", "a")))
        self.assertEqual(result["compared_cross_provider_pairs"], 6)
        self.assertEqual(len(result["edges"]), 2)
        family = result["families"][0]
        self.assertEqual(family["message_ids"], sorted(self.ids[k] for k in "abc"))
        self.assertEqual(family["providers"], ["claude", "grok", "kimi"])
        self.assertEqual(family["direct_edge_count"], 2)
        self.assertEqual(family["unlinked_pair_count"], 1)
        self.assertEqual(result["isolated_message_ids"], [self.ids["d"]])
        self.assertEqual(result["held_message_ids"], [])
        self.assertEqual(result["authority"], "none")
        self.assertTrue(result["export_eligible"])
        self.assertNotIn("telescope", json.dumps(result))
        self.assertNotIn("PRIVATE_TITLE", json.dumps(result))
        for node in result["nodes"]:
            self.assertTrue(node["message_evidence"]["sources"])
            self.assertEqual(node["implementation_status"], "unknown")

    def test_same_provider_and_one_term_do_not_link(self):
        result = convergence.preview(*self.scope("a", "same", "d"))
        self.assertEqual(result["compared_cross_provider_pairs"], 2)
        self.assertEqual(result["families"], [])
        self.assertEqual(result["edges"], [])
        self.assertEqual(result["isolated_message_ids"], sorted(self.ids[k] for k in ("a", "same", "d")))

    def test_queue_selection_and_pin(self):
        for scope in (self.scope("a"), self.scope("a", "a"),
                      (self.vault, self.queue, "0"*64, [self.ids["a"], self.ids["b"]]),
                      (self.vault, self.queue, self.pin, [self.ids["a"], "0"*64])):
            with self.assertRaises(ValueError):
                convergence.preview(*scope)
        prior = self.queue
        self.queue = self.root / "deferred.bin"
        plan = review_queue.preview_queue(self.vault, prior, self.ids["a"], "defer")
        self.pin = review_queue.apply_queue(self.vault, prior, self.queue, self.ids["a"], "defer",
                                            plan["approval_sha256"])["ciphertext_sha256"]
        with self.assertRaises(ValueError):
            convergence.preview(*self.scope("a", "b"))

    def test_held_nonuser_changed_and_missing_source(self):
        scope = self.scope("a", "b", "c", "nonuser")
        original = convergence.preview(*scope)
        self.assertEqual(original["held_message_ids"], [self.ids["nonuser"]])
        self.assertFalse(original["export_eligible"])
        with self.assertRaises(ValueError):
            convergence.export(*scope, self.out, original["approval_sha256"])
        extra = self.insert("kimi", "OTHER_PRIVATE_TITLE")
        self.vault.delete(self.batches["claude"], self.batches["claude"])
        changed = convergence.preview(*scope)
        rows = {n["message_id"]: n for n in changed["nodes"]}
        self.assertEqual(rows[self.ids["a"]]["source_status"], "queue_source_set_changed")
        self.assertEqual(rows[self.ids["c"]]["source_status"], "source_unavailable")
        self.assertEqual(rows[self.ids["nonuser"]]["source_status"], "source_role_not_user")
        self.assertEqual(changed["edges"], [])
        self.assertEqual(changed["isolated_message_ids"], [self.ids["b"]])
        self.assertFalse(self.out.exists())
        self.assertTrue(extra)

    def test_approved_export_no_mutation_or_overwrite(self):
        scope = self.scope("a", "b", "c")
        before = [p.read_bytes() for p in (self.vault.path, self.queue)]
        plan = convergence.preview(*scope)
        with self.assertRaises(ValueError):
            convergence.export(*scope, self.out, "0"*64)
        with self.assertRaises(ValueError):
            convergence.export(*self.scope("a", "b"), self.out, plan["approval_sha256"])
        self.assertFalse(self.out.exists())
        receipt = convergence.export(*scope, self.out, plan["approval_sha256"])
        raw = self.out.read_bytes()
        self.assertEqual(json.loads(raw), plan)
        self.assertEqual(receipt["packet_sha256"], capture.sha(raw))
        with self.assertRaises(ValueError):
            convergence.export(*scope, self.out, plan["approval_sha256"])
        self.assertEqual(self.out.read_bytes(), raw)
        self.assertEqual([p.read_bytes() for p in (self.vault.path, self.queue)], before)

    def test_cli_fixture_attestation_and_export(self):
        from app.remember.__main__ import arguments, main
        scope = ["--vault", str(self.vault.path), "--queue", str(self.queue),
                 "--expected-queue-sha256", self.pin, "--message-id", self.ids["a"],
                 "--message-id", self.ids["b"]]
        args = ["remember", "convergence-preview"] + scope
        with patch("sys.argv", args), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            arguments()
        with patch("sys.argv", args+["--fixture-only"]), patch("getpass.getpass", return_value=self.pw), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(), 0)
        plan = json.loads(out.getvalue())
        args = ["remember", "convergence-export"] + scope + ["--fixture-only", "--out", str(self.out),
                                                           "--approve-sha256", plan["approval_sha256"]]
        with patch("sys.argv", args), patch("getpass.getpass", return_value=self.pw), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(), 0)
        self.assertNotIn(str(self.out), out.getvalue())
        self.assertEqual(json.loads(out.getvalue())["packet_sha256"], capture.sha(self.out.read_bytes()))
