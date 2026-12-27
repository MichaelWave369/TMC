"""Fixture-only selected concept chronology and approval qualification."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from app.remember import capture, convergence, discovery, lineage, reconnect, review_queue
from app.remember.vault import Vault


class LineageTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.pw = "lineage-fixture-passphrase"
        self.vault = Vault(self.root / "archive.sqlite", self.pw, create=True)
        self.data = {
            "kimi": [("a", "user", "2025-01-01T01:00:00+01:00", "What if telescope mirror")],
            "grok": [("b", "user", "2026-01-01T00:00:00Z", "Idea telescope mirror orchid greenhouse")],
            "claude": [("c", "user", "2026-01-01T01:00:00+01:00", "Idea orchid greenhouse")],
            "gemini": [("d", "user", None, "Idea orchid greenhouse"),
                       ("e", "user", 123, "Idea garden cactus"),
                       ("nonuser", "assistant", "2024-01-01T00:00:00Z", "telescope mirror")],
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
        self.catalog = self.root / "catalog.json"
        content = "telescope mirror PRIVATE_REPO_CONTENT\n"
        raw = capture.canonical({"schema": reconnect.CATALOG_SCHEMA, "documents": [{
            "repository": "fixture/OpticsBench", "commit": "1"*40, "path": "README.md",
            "content": content, "content_sha256": capture.sha(content.encode())}]})
        self.catalog.write_bytes(raw)
        self.catpin = capture.sha(raw)
        self.out = self.root / "lineage.json"

    def insert(self, provider, title):
        raw = capture.canonical([{"id": "fixture", "title": title, "messages": [
            {"id": mid, "role": role, "timestamp": stamp, "content": content}
            for mid, role, stamp, content in self.data[provider]]}])
        _, approval = capture.prepare(raw, provider, "fixture", "generic")
        return self.vault.import_source(raw, provider=provider, account="fixture",
                                        fmt="generic", approval=approval)["batch_id"]

    def scope(self, *keys):
        return (self.vault, self.queue, self.pin, [self.ids[key] for key in keys])

    def test_selected_chronology_ties_unplaced_and_edge_order(self):
        plan = lineage.preview(*self.scope("a", "b", "c", "d", "e"))
        self.assertEqual(plan, lineage.preview(*self.scope("e", "d", "c", "b", "a")))
        self.assertEqual(plan["convergence_preview_sha256"],
                         convergence.preview(*self.scope("a", "b", "c", "d", "e"))["approval_sha256"])
        groups = plan["chronology"]["dated_groups"]
        self.assertEqual(groups[0], {"timestamp_utc": "2025-01-01T00:00:00.000000Z",
                                     "message_ids": [self.ids["a"]]})
        self.assertEqual(groups[1]["message_ids"], sorted([self.ids["b"], self.ids["c"]]))
        self.assertEqual(plan["chronology"]["unplaced_message_ids"], sorted([self.ids["d"], self.ids["e"]]))
        family = plan["families"][0]
        self.assertEqual(family["earliest_selected_dated_group"], groups[0])
        self.assertEqual(family["unplaced_message_ids"], [self.ids["d"]])
        statuses = {frozenset((e["a"], e["b"])): e for e in plan["direct_edges"]}
        ab = statuses[frozenset((self.ids["a"], self.ids["b"]))]
        self.assertEqual(ab["timestamp_order"], "a_earlier_source_claim" if ab["a"] == self.ids["a"] else "b_earlier_source_claim")
        self.assertEqual(statuses[frozenset((self.ids["b"], self.ids["c"]))]["timestamp_order"], "same_source_claimed_instant")
        self.assertEqual(statuses[frozenset((self.ids["c"], self.ids["d"]))]["timestamp_order"], "unplaced_endpoint")
        self.assertNotIn(frozenset((self.ids["a"], self.ids["c"])), statuses)
        self.assertEqual(plan["origin_status"], "unknown")
        self.assertEqual(plan["influence_status"], "unknown")
        self.assertNotIn("PRIVATE_TITLE", json.dumps(plan))
        self.assertNotIn("telescope", json.dumps(plan))

    def test_format_conflict_and_source_claim_association(self):
        place = {"source_index": 0, "timestamp_utc": "2025-01-01T00:00:00.000000Z",
                 "timestamp_basis": "explicit_offset"}
        missing = {"source_index": 1, "timestamp_utc": None, "timestamp_basis": "numeric_unit_unknown"}
        self.assertEqual(lineage.chronology([place, missing]), (None, "source_timestamp_interpretation_conflict"))
        self.assertEqual(lineage.chronology([missing]), (None, "no_placeable_source_timestamp"))
        self.assertEqual(lineage.chronology([place, dict(place, source_index=1)])[0], place["timestamp_utc"])
        self.assertEqual(lineage.chronology([place, dict(place, timestamp_utc="2026-01-01T00:00:00.000000Z")])[0], None)
        plan = lineage.preview(*self.scope("a", "e"))
        e = next(n for n in plan["nodes"] if n["message_id"] == self.ids["e"])
        self.assertEqual(e["source_timestamp_claims"][0]["timestamp_basis"], "numeric_unit_unknown")
        self.assertEqual(e["source_timestamp_claims"][0]["source_index"], 0)
        self.assertIsNone(e["timestamp_utc"])

    def test_duplicate_source_claims_after_explicit_review(self):
        extra = self.insert("kimi", "SECOND_PRIVATE_TITLE")
        prior = self.queue
        self.queue = self.root / "refreshed.bin"
        update = review_queue.preview_queue(self.vault, prior, self.ids["a"], "shortlist")
        self.pin = review_queue.apply_queue(self.vault, prior, self.queue, self.ids["a"], "shortlist",
                                            update["approval_sha256"])["ciphertext_sha256"]
        plan = lineage.preview(*self.scope("a", "b"))
        a = next(n for n in plan["nodes"] if n["message_id"] == self.ids["a"])
        refs = a["message_evidence"]["sources"]
        self.assertEqual({ref["batch_id"] for ref in refs}, {extra, self.batches["kimi"]})
        self.assertEqual([claim["source_index"] for claim in a["source_timestamp_claims"]], [0, 1])
        self.assertTrue(all(claim["timestamp_utc"] == a["timestamp_utc"] for claim in a["source_timestamp_claims"]))
        self.assertEqual(a["timestamp_status"], "all_source_interpretations_agree")

    def test_optional_pinned_repository_clues(self):
        scope = self.scope("a", "b", "c")
        self.assertIsNone(lineage.preview(*scope)["catalog"])
        plan = lineage.preview(*scope, self.catalog, self.catpin)
        self.assertEqual(plan["catalog"]["catalog_sha256"], self.catpin)
        a = next(n for n in plan["nodes"] if n["message_id"] == self.ids["a"])
        self.assertEqual(a["repository_candidates"][0]["repository"], "fixture/OpticsBench")
        self.assertEqual(a["repository_candidates"][0]["implementation_status"], "unknown")
        self.assertNotIn("PRIVATE_REPO_CONTENT", json.dumps(plan))
        for path, pin in ((self.catalog, None), (None, self.catpin), (self.catalog, "0"*64)):
            with self.assertRaises(ValueError):
                lineage.preview(*scope, path, pin)

    def test_held_and_approval_drift(self):
        scope = self.scope("a", "b", "c", "nonuser")
        original = lineage.preview(*scope)
        self.assertFalse(original["export_eligible"])
        self.insert("kimi", "CHANGED_TITLE")
        self.vault.delete(self.batches["claude"], self.batches["claude"])
        plan = lineage.preview(*scope, self.catalog, self.catpin)
        rows = {n["message_id"]: n for n in plan["nodes"]}
        for key in ("a", "c", "nonuser"):
            row = rows[self.ids[key]]
            self.assertEqual(row["timestamp_status"], "held_not_placed")
            self.assertEqual(row["source_timestamp_claims"], [])
            self.assertEqual(row["repository_candidates"], [])
        self.assertEqual(plan["direct_edges"], [])
        self.assertFalse(plan["export_eligible"])
        with self.assertRaises(ValueError):
            lineage.export(*scope, self.out, plan["approval_sha256"], self.catalog, self.catpin)
        self.assertFalse(self.out.exists())

    def test_approved_export_readonly_and_selection_bounds(self):
        scope = self.scope("a", "b", "c")
        for bad in (self.scope("a"), self.scope("a", "a"), (self.vault, self.queue, "0"*64, scope[-1])):
            with self.assertRaises(ValueError):
                lineage.preview(*bad)
        paths = [self.vault.path, self.queue, self.catalog]
        before = [p.read_bytes() for p in paths]
        plan = lineage.preview(*scope, self.catalog, self.catpin)
        with self.assertRaises(ValueError):
            lineage.export(*scope, self.out, plan["approval_sha256"])
        with self.assertRaises(ValueError):
            lineage.export(*scope, self.out, "0"*64, self.catalog, self.catpin)
        self.assertFalse(self.out.exists())
        receipt = lineage.export(*scope, self.out, plan["approval_sha256"], self.catalog, self.catpin)
        raw = self.out.read_bytes()
        self.assertEqual(json.loads(raw), plan)
        self.assertEqual(receipt["packet_sha256"], capture.sha(raw))
        with self.assertRaises(ValueError):
            lineage.export(*scope, self.out, plan["approval_sha256"], self.catalog, self.catpin)
        self.assertEqual(self.out.read_bytes(), raw)
        self.assertEqual([p.read_bytes() for p in paths], before)

    def test_cli_fixture_guard_and_receipt(self):
        from app.remember.__main__ import arguments, main
        scope = ["--vault", str(self.vault.path), "--queue", str(self.queue), "--expected-queue-sha256", self.pin,
                 "--message-id", self.ids["a"], "--message-id", self.ids["b"]]
        args = ["remember", "lineage-preview"]+scope
        with patch("sys.argv", args), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            arguments()
        with patch("sys.argv", args+["--fixture-only"]), patch("getpass.getpass", return_value=self.pw), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(), 0)
        plan = json.loads(out.getvalue())
        args = ["remember", "lineage-export"]+scope+["--fixture-only", "--out", str(self.out),
                                                      "--approve-sha256", plan["approval_sha256"]]
        with patch("sys.argv", args), patch("getpass.getpass", return_value=self.pw), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(), 0)
        self.assertNotIn(str(self.out), out.getvalue())
        self.assertEqual(json.loads(out.getvalue())["packet_sha256"], capture.sha(self.out.read_bytes()))
