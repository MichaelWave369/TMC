"""Only invented data; exercise real authenticated local queues and source changes."""
from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from unittest.mock import patch

from cryptography.exceptions import InvalidTag

from app.remember.__main__ import main
from app.remember.capture import canonical, prepare, sha
from app.remember.discovery import search, context_preview
from app.remember.report import render
from app.remember.review_queue import (AAD, MAGIC, apply_queue, evidence, list_queue,
                                       load, preview_queue, validate)
from app.remember.vault import Vault


class ReviewQueueTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.password = "synthetic-review-fixture-passphrase"
        self.vault = Vault(self.root/"archive.sqlite", self.password, create=True)
        self.batch = self.import_fixture("INVENTED TITLE ONE")
        self.mid = search(self.vault, "optics")[0]["id"]

    def import_fixture(self, title):
        raw = canonical([{"id":"c","title":title,"messages":[{"id":"m","role":"user",
            "timestamp":"2026-01-01T00:00:00Z","content":"What if synthetic optics PRIVATE INVISIBLE MARKER?"}]}])
        _, digest = prepare(raw,"kimi","fixture","generic")
        return self.vault.import_source(raw,provider="kimi",account="fixture",
                                        fmt="generic",approval=digest)["batch_id"]

    def create(self, parent=None, name="q1.bin", action="shortlist", mid=None):
        mid = mid or self.mid
        preview = preview_queue(self.vault,parent,mid,action)
        path = self.root/name
        result = apply_queue(self.vault,parent,path,mid,action,preview["approval_sha256"])
        self.assertEqual(result["ciphertext_sha256"],sha(path.read_bytes()))
        return path

    def test_encrypted_immutable_decisions_and_chain(self):
        before = self.vault.path.read_bytes()
        first = self.create()
        raw = first.read_bytes()
        state, digest = load(self.vault,first)
        self.assertEqual(state["items"][0]["disposition"],"shortlist")
        self.assertEqual(digest,sha(raw))
        for value in (b"PRIVATE INVISIBLE MARKER", b"INVENTED TITLE", self.mid.encode(), b"shortlist"):
            self.assertNotIn(value,raw)
        second = self.create(first,"q2.bin","revisit")
        state2,_ = load(self.vault,second)
        self.assertEqual(state2["previous_ciphertext_sha256"],digest)
        self.assertEqual(state2["revision"],2)
        self.assertEqual(state2["items"][0]["disposition"],"revisit")
        self.assertEqual(first.read_bytes(),raw)
        third = self.create(second,"q3.bin","defer")
        fourth = self.create(third,"q4.bin","dismiss")
        self.assertEqual(list_queue(self.vault,fourth)["items"][0]["disposition"],"dismiss")
        fifth = self.create(fourth,"q5.bin","remove")
        self.assertEqual(list_queue(self.vault,fifth)["items"],[])
        self.assertEqual(self.vault.path.read_bytes(),before)
        self.assertEqual(self.vault.verify(),1)

    def test_approval_binds_action_target_parent_and_output_exclusivity(self):
        preview = preview_queue(self.vault,None,self.mid,"shortlist")
        out = self.root/"not-created.bin"
        for action, approval in [("revisit",preview["approval_sha256"]),("shortlist","0"*64)]:
            with self.assertRaises(ValueError):
                apply_queue(self.vault,None,out,self.mid,action,approval)
            self.assertFalse(out.exists())
        first = self.create()
        with self.assertRaises(ValueError):
            apply_queue(self.vault,first,out,self.mid,"shortlist",preview["approval_sha256"])
        self.assertFalse(out.exists())
        prev = preview_queue(self.vault,first,self.mid,"defer")
        data = first.read_bytes()
        with self.assertRaises(FileExistsError):
            apply_queue(self.vault,first,first,self.mid,"defer",prev["approval_sha256"])
        self.assertEqual(first.read_bytes(),data)
        with self.assertRaises(ValueError):
            preview_queue(self.vault,None,"f"*64,"shortlist")
        with self.assertRaises(ValueError):
            preview_queue(self.vault,None,self.mid,"remove")

    def test_source_change_revokes_preview_and_deleted_source_removable(self):
        first = self.create()
        prev = preview_queue(self.vault,first,self.mid,"revisit")
        dup = self.import_fixture("INVENTED TITLE TWO")
        output = self.root/"refused.bin"
        with self.assertRaises(ValueError):
            apply_queue(self.vault,first,output,self.mid,"revisit",prev["approval_sha256"])
        self.assertFalse(output.exists())
        row = list_queue(self.vault,first)["items"][0]
        self.assertEqual(row["evidence_status"],"source_set_changed")
        self.assertEqual(row["current_source_count"],2)
        revised = self.create(first,"q2.bin","revisit")
        self.assertEqual(list_queue(self.vault,revised)["counts"]["current"],1)
        self.vault.delete(self.batch,self.batch)
        self.assertEqual(list_queue(self.vault,revised)["counts"]["source_set_changed"],1)
        self.vault.delete(dup,dup)
        self.assertEqual(list_queue(self.vault,revised)["counts"]["source_unavailable"],1)
        with self.assertRaises(ValueError):
            preview_queue(self.vault,revised,self.mid,"defer")
        removed = self.create(revised,"q3.bin","remove")
        self.assertEqual(list_queue(self.vault,removed)["items"],[])

    def test_cross_vault_tamper_and_strict_validation(self):
        first = self.create()
        another = Vault(self.root/"other.sqlite",self.password,create=True)
        with self.assertRaises(InvalidTag):
            load(another,first)
        raw = first.read_bytes()
        tamper = self.root/"tamper.bin"
        tamper.write_bytes(raw[:-1]+bytes([raw[-1]^1]))
        with self.assertRaises(InvalidTag):
            load(self.vault,tamper)
        state,_ = load(self.vault,first)
        malformed = self.root/"malformed.bin"
        malformed.write_bytes(MAGIC+self.vault._seal(json.dumps(state).encode(),AAD))
        with self.assertRaises(ValueError):
            load(self.vault,malformed)
        with self.assertRaises(ValueError):
            validate(dict(state,items=state["items"]*2))
        with self.assertRaises(ValueError):
            validate(dict(state,revision=True))
        oversized = self.root/"oversized.bin"
        with patch("app.remember.review_queue.MAX_BYTES",64):
            oversized.write_bytes(b"x"*65)
            with self.assertRaises(ValueError):
                load(self.vault,oversized)

    def test_multiple_ids_budget_and_context_evidence(self):
        raw = canonical([{"id":"another","messages":[{"id":"m","role":"user",
                         "content":"What if invented mirror?"}]}])
        _,digest=prepare(raw,"grok","fixture","generic")
        self.vault.import_source(raw,provider="grok",account="fixture",fmt="generic",approval=digest)
        other = search(self.vault,"mirror")[0]["id"]
        first = self.create()
        with patch("app.remember.review_queue.MAX_ITEMS",1), self.assertRaises(ValueError):
            preview_queue(self.vault,first,other,"shortlist")
        second = self.create(first,"q2.bin","shortlist",other)
        self.assertEqual(len(list_queue(self.vault,second)["items"]),2)
        with self.vault.snapshot() as view:
            refs=evidence(view,[self.mid])[self.mid]["sources"]
        packet,_=context_preview(self.vault,[self.mid],recipient="Relay")
        self.assertEqual(refs,packet["entries"][0]["sources"])
        with patch("app.remember.discovery.MAX_SCAN_OCCURRENCES",1), self.assertRaises(ValueError):
            list_queue(self.vault,second)

    def test_cli_and_optional_observatory(self):
        def cli(*args):
            out=io.StringIO()
            with patch.object(sys,"argv",["remember",*args]), patch("getpass.getpass",
                      return_value=self.password), redirect_stdout(out), redirect_stderr(io.StringIO()):
                code=main()
            return code,json.loads(out.getvalue()) if out.getvalue() else None
        base=["--vault",str(self.vault.path)]
        flags=["--message-id",self.mid,"--action","shortlist","--fixture-only"]
        code, preview = cli("queue-preview",*base,*flags)
        self.assertEqual(code,0)
        self.assertNotIn("PRIVATE INVISIBLE MARKER",json.dumps(preview))
        out=self.root/"q.bin"
        self.assertEqual(cli("queue-apply",*base,*flags,"--out",str(out),
                             "--approve-sha256",preview["approval_sha256"])[0],0)
        code, result=cli("queue-list",*base,"--queue",str(out))
        self.assertEqual(code,0)
        self.assertEqual(result["counts"]["current"],1)
        report=self.root/"board.html"
        self.assertEqual(cli("report",*base,"--query","optics","--queue",str(out),"--out",str(report))[0],0)
        board=report.read_text()
        self.assertIn("Rediscovery queue",board)
        self.assertIn("shortlist",board)
        self.assertNotIn("PRIVATE INVISIBLE MARKER",board)
        self.assertNotIn("INVENTED TITLE",board)
        self.assertNotIn("Rediscovery queue",render(self.vault,"optics"))


if __name__ == "__main__":
    unittest.main()
