"""Closed synthetic inbox lifecycle and approval tests."""
from __future__ import annotations
import contextlib
import io
import json
from pathlib import Path
import secrets
import tempfile
import unittest
from unittest.mock import patch

from cryptography.exceptions import InvalidTag
from app.remember import bridge, capture, discovery, inbox, integrity
from app.remember.integrity_fixtures import add
from app.remember.vault import Vault


class InboxTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name).resolve()
        self.path=self.root/"archive.sqlite"
        self.password=secrets.token_urlsafe(32)
        self.vault=Vault(self.path,self.password,create=True)
        add(self.vault,"first")
        self.cp=integrity.checkpoint(self.path,self.password)
        self.scope=self.path,self.password,self.cp
        self.ids=[x["id"] for x in discovery.search(self.vault,"first")]
        self.capsule=self.root/"first.capsule"
        self.pack(self.capsule,"Vessie")
        self.opts=dict(capsule=self.capsule,recipient="Vessie")
        self.dest=self.root/"inbox1.bin"

    def pack(self,path,recipient):
        p=bridge.preview(*self.scope,recipient,self.ids,path)
        return bridge.pack(*self.scope,recipient,self.ids,path,p["approval_sha256"])

    def apply(self,prior,target,action,opts=None,scope=None):
        scope=scope or self.scope
        opts=self.opts if opts is None else opts
        p=inbox.preview(*scope,prior,target,action,**opts)
        return inbox.apply(*scope,prior,target,action,approval=p["approval_sha256"],**opts)

    def test_lifecycle_no_source_change(self):
        before=self.path.read_bytes()
        capsule_before=self.capsule.read_bytes()
        first=self.apply(None,self.dest,"register")
        old=self.dest.read_bytes()
        current=self.dest
        for i,action in enumerate(("shortlist","defer","dismiss"),2):
            next_path=self.root/f"inbox{i}.bin"
            receipt=self.apply(current,next_path,action)
            self.assertEqual(receipt["previous_ciphertext_sha256"],capture.sha(current.read_bytes()))
            state=inbox.view(*self.scope,next_path)
            self.assertEqual(state["revision"],i)
            self.assertEqual(state["items"][0]["disposition"],action)
            self.assertEqual(state["items"][0]["checkpoint_status"],"checkpoint_matches_capsule_not_rechecked")
            current=next_path
        self.assertEqual(self.dest.read_bytes(),old)
        self.assertEqual(self.path.read_bytes(),before)
        self.assertEqual(self.capsule.read_bytes(),capsule_before)
        self.assertNotIn(b"Invented first",current.read_bytes())
        self.assertEqual(first["next_disposition"],"pending")

    def test_preview_and_wrong_approval_no_write(self):
        p=inbox.preview(*self.scope,None,self.dest,"register",**self.opts)
        self.assertFalse(self.dest.exists())
        self.assertNotIn("Invented first",json.dumps(p))
        with self.assertRaises(ValueError):
            inbox.apply(*self.scope,None,self.dest,"register",approval="0"*64,**self.opts)
        self.assertFalse(self.dest.exists())

    def test_destination_and_parent_bound(self):
        p=inbox.preview(*self.scope,None,self.dest,"register",**self.opts)
        with self.assertRaises(ValueError):
            inbox.apply(*self.scope,None,self.root/"other.bin","register",approval=p["approval_sha256"],**self.opts)
        self.apply(None,self.dest,"register")
        alt=self.root/"branch.bin"
        self.apply(None,alt,"register")
        nxt=self.root/"next.bin"
        p=inbox.preview(*self.scope,self.dest,nxt,"shortlist",**self.opts)
        with self.assertRaises(ValueError):
            inbox.apply(*self.scope,alt,nxt,"shortlist",approval=p["approval_sha256"],**self.opts)
        self.assertFalse(nxt.exists())

    def test_duplicate_and_unregistered_refused(self):
        with self.assertRaises(ValueError):
            inbox.preview(*self.scope,None,self.dest,"defer",**self.opts)
        self.apply(None,self.dest,"register")
        with self.assertRaises(ValueError):
            inbox.preview(*self.scope,self.dest,self.root/"next.bin","register",**self.opts)

    def test_stale_items_visible_and_removable_without_capsule(self):
        receipt=self.apply(None,self.dest,"register")
        add(self.vault,"later")
        latest=integrity.checkpoint(self.path,self.password)
        scope=self.path,self.password,latest
        state=inbox.view(*scope,self.dest)
        self.assertEqual(state["stale_count"],1)
        self.assertEqual(state["items"][0]["checkpoint_status"],"checkpoint_changed")
        with self.assertRaises(ValueError):
            inbox.preview(*scope,self.dest,self.root/"failed.bin","shortlist",**self.opts)
        self.capsule.unlink()  # disposable fixture only
        nxt=self.root/"removed.bin"
        self.apply(self.dest,nxt,"remove",dict(capsule_sha256=receipt["capsule_sha256"]),scope)
        self.assertEqual(inbox.view(*scope,nxt)["items"],[])
        self.assertEqual(inbox.view(*scope,self.dest)["stale_count"],1)

    def test_duplicate_packet_distinct_envelopes_and_recipient_labels(self):
        self.apply(None,self.dest,"register")
        another=self.root/"other.capsule"
        self.pack(another,"Relay")
        nxt=self.root/"inbox2.bin"
        self.apply(self.dest,nxt,"register",dict(recipient="Relay",capsule=another))
        result=inbox.view(*self.scope,nxt)
        self.assertEqual({x["recipient"] for x in result["items"]},{"Vessie","Relay"})
        self.assertEqual(result["counts"]["pending"],2)
        self.assertEqual(result["capsule_availability"],"not_checked")
        self.assertEqual(result["recipient_authentication"],"not_implemented")

    def test_wrong_label_tampered_capsule_refused(self):
        with self.assertRaises(ValueError):
            inbox.preview(*self.scope,None,self.dest,"register",recipient="Relay",capsule=self.capsule)
        raw=self.capsule.read_bytes()
        self.capsule.write_bytes(raw[:-1]+bytes([raw[-1]^1]))
        with self.assertRaises(InvalidTag):
            inbox.preview(*self.scope,None,self.dest,"register",**self.opts)
        self.assertFalse(self.dest.exists())

    def test_tampered_inbox_wrong_vault_and_oversize_refused(self):
        self.apply(None,self.dest,"register")
        other=self.root/"other.sqlite"
        Vault(other,self.password,create=True)
        othercp=integrity.checkpoint(other,self.password)
        with self.assertRaises(InvalidTag):
            inbox.view(other,self.password,othercp,self.dest)
        raw=self.dest.read_bytes()
        self.dest.write_bytes(raw[:-1]+bytes([raw[-1]^1]))
        with self.assertRaises(InvalidTag):
            inbox.view(*self.scope,self.dest)
        self.dest.write_bytes(b"x"*(inbox.MAX_BYTES+1))
        with self.assertRaises(ValueError):
            inbox.view(*self.scope,self.dest)

    def test_output_existing_and_invalid_remove_refused(self):
        self.dest.write_bytes(b"fixture sentinel")
        with self.assertRaises(ValueError):
            inbox.preview(*self.scope,None,self.dest,"register",**self.opts)
        self.assertEqual(self.dest.read_bytes(),b"fixture sentinel")
        with self.assertRaises(ValueError):
            inbox.preview(*self.scope,None,self.root/"next.bin","remove",**self.opts)

    def test_static_board_metadata_only(self):
        self.apply(None,self.dest,"register")
        board=self.root/"board.html"
        result=inbox.report(*self.scope,self.dest,board)
        html=board.read_text(encoding="utf-8")
        self.assertIn("Vessie",html)
        self.assertIn("Checkpoint matches; file not rechecked",html)
        self.assertIn("Content-Security-Policy",html)
        self.assertNotIn("Invented first",html)
        self.assertNotIn("<script",html)
        self.assertNotIn("<form",html)
        self.assertNotIn("http://",html)
        self.assertNotIn("https://",html)
        self.assertEqual(result["report_sha256"],capture.sha(board.read_bytes()))
        with self.assertRaises(ValueError):
            inbox.report(*self.scope,self.dest,board)

    def test_invalid_snapshot_structure_refused(self):
        self.apply(None,self.dest,"register")
        state,_=inbox.load(self.vault,self.dest)
        state["items"][0]["authority"]="execute"
        raw=inbox.MAGIC+self.vault._seal(capture.canonical(state),inbox.AAD)
        self.dest.write_bytes(raw)
        with self.assertRaises(ValueError):
            inbox.view(*self.scope,self.dest)

    def test_closed_inbox_receipt(self):
        from app.remember.inbox_fixtures import run_inbox_fixture_check
        out=self.root/"receipt.json"
        r=run_inbox_fixture_check(self.root,out)
        self.assertEqual(r["recipient_cases"],3)
        self.assertEqual(r["stale_registrations_detected"],3)
        self.assertEqual(r["final_items"],2)
        self.assertEqual(json.loads(out.read_bytes()),r)
        digest=r.pop("receipt_payload_sha256")
        self.assertEqual(capture.sha(capture.canonical(r)),digest)
        self.assertEqual(list(self.root.glob("phiremember-inbox-fixture-*")),[])

    def test_cli_requires_attestation(self):
        from app.remember.__main__ import arguments,main
        cp_file=self.root/"checkpoint.json"
        integrity.checkpoint(self.path,self.password,cp_file)
        self.apply(None,self.dest,"register")
        args=["remember","inbox-list","--vault",str(self.path),"--checkpoint",str(cp_file),"--inbox",str(self.dest)]
        with patch("sys.argv",args),contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):
            arguments()
        with patch("sys.argv",args+["--fixture-only"]),patch("getpass.getpass",return_value=self.password),contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(),0)
            self.assertEqual(json.loads(output.getvalue())["counts"]["pending"],1)


if __name__=="__main__":
    unittest.main()
