"""Closed fixture proof ledger: one transactional consumption, never delivery."""
from __future__ import annotations
import concurrent.futures
import contextlib
import io
import json
from pathlib import Path
import secrets
import shutil
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from app.remember import bridge,capture,discovery,inbox,integrity,ledger,trust
from app.remember.integrity_fixtures import add
from app.remember.vault import Vault


class LedgerTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.path=self.root/"a.sqlite"
        self.pw=secrets.token_urlsafe(32)
        v=Vault(self.path,self.pw,create=True)
        add(v,"continuity fixture")
        cp=integrity.checkpoint(self.path,self.pw)
        self.archive=self.path,self.pw,cp
        self.capsule=self.root/"c.bin"
        ids=[x["id"] for x in discovery.search(v,"continuity")]
        p=bridge.preview(*self.archive,"Vessie",ids,self.capsule)
        bridge.pack(*self.archive,"Vessie",ids,self.capsule,p["approval_sha256"])
        prev=None
        for action in ("register","shortlist"):
            target=self.root/(action+".bin")
            opts=dict(capsule=self.capsule,recipient="Vessie")
            p=inbox.preview(*self.archive,prev,target,action,**opts)
            inbox.apply(*self.archive,prev,target,action,approval=p["approval_sha256"],**opts)
            prev=target
        self.inbox=prev
        self.scope=trust.scope_for(*self.archive,self.inbox,self.capsule,"Vessie")
        self.owner=Ed25519PrivateKey.generate()
        self.recipient=Ed25519PrivateKey.generate()
        self.public=trust.public_hex(self.owner)
        self.pin=trust.fingerprint(self.public)
        self.now=1_800_000_000
        self.challenge=secrets.token_hex(32)
        self.grant,self.proof=self.documents(self.challenge)
        self.path_ledger=self.root/"ledger.sqlite"
        self.args=(*self.archive,self.path_ledger,self.pin)
        self.genesis=ledger.init(*self.args)["tip"]
        self.tip=self.genesis["tip_sha256"]

    def documents(self,challenge,ttl=120):
        grant=trust.issue_fixture_grant(self.owner,trust.public_hex(self.recipient),self.scope,
                                        challenge,self.now,self.now+ttl)
        return grant,trust.prove_fixture_grant(self.recipient,grant,challenge)

    def consume(self,tip=None,grant=None,proof=None,challenge=None,now=None):
        return ledger.consume(*self.args,tip or self.tip,self.inbox,self.capsule,"Vessie",
            self.grant if grant is None else grant,self.proof if proof is None else proof,
            self.public,self.challenge if challenge is None else challenge,self.scope["inbox_ciphertext_sha256"],
            fixture_now=self.now if now is None else now)

    def revoke(self,tip=None,grant=None):
        g=capture.sha(capture.canonical(grant or self.grant))
        doc=ledger.issue_fixture_revocation(self.owner,self.genesis["ledger_id"],g)
        return ledger.revoke(*self.args,tip or self.tip,self.public,doc,fixture_now=self.now)

    def test_consume_once_and_archive_unchanged(self):
        initial=[p.read_bytes() for p in (self.path,self.inbox,self.capsule)]
        r=self.consume()
        tip=r["tip"]["tip_sha256"]
        self.assertEqual(r["authority"],"none")
        self.assertEqual(r["status"],"fixture_consume_committed")
        with self.assertRaises(ValueError): self.consume()
        with self.assertRaises(ValueError): self.consume(tip=tip)
        history=ledger.view(*self.args,tip)
        self.assertEqual(history["consumed_grants"],1)
        self.assertEqual(history["consumed_challenges"],1)
        self.assertEqual(history["events"],[r["event"]])
        self.assertNotIn("Invented continuity fixture",json.dumps(history))
        self.assertEqual(initial,[p.read_bytes() for p in (self.path,self.inbox,self.capsule)])

    def test_reused_challenge_new_grant_refused(self):
        tip=self.consume()["tip"]["tip_sha256"]
        g,p=self.documents(self.challenge,ttl=121)
        with self.assertRaises(ValueError): self.consume(tip,g,p)
        self.assertEqual(ledger.view(*self.args,tip)["consumed_grants"],1)

    def test_revocation_before_consumption(self):
        r=self.revoke()
        tip=r["tip"]["tip_sha256"]
        with self.assertRaises(ValueError): self.consume(tip)
        with self.assertRaises(ValueError): self.revoke(tip)
        self.assertEqual(ledger.view(*self.args,tip)["revoked_grants"],1)

    def test_revocation_after_consumption_preserves_history(self):
        first=self.consume()
        second=self.revoke(first["tip"]["tip_sha256"])
        state=ledger.view(*self.args,second["tip"]["tip_sha256"])
        self.assertEqual([x["action"] for x in state["events"]],["consume","revoke"])
        self.assertEqual(state["consumed_grants"],1)
        self.assertEqual(state["revoked_grants"],1)

    def test_revocation_wrong_owner_or_ledger_refused(self):
        g=capture.sha(capture.canonical(self.grant))
        for doc in (ledger.issue_fixture_revocation(self.owner,"0"*64,g),
                    ledger.issue_fixture_revocation(Ed25519PrivateKey.generate(),self.genesis["ledger_id"],g)):
            with self.assertRaises(ValueError):
                ledger.revoke(*self.args,self.tip,self.public,doc,fixture_now=self.now)
        self.assertEqual(ledger.view(*self.args,self.tip)["tip"]["event_count"],0)

    def test_wrong_pin_expired_and_bad_proof_no_event(self):
        with self.assertRaises(ValueError): self.consume(tip="0"*64)
        with self.assertRaises(ValueError): self.consume(now=self.now+120)
        bad=trust.signed(Ed25519PrivateKey.generate(),self.proof["body"],trust.PROOF_DOMAIN)
        with self.assertRaises(ValueError): self.consume(proof=bad)
        self.assertEqual(ledger.view(*self.args,self.tip)["tip"]["event_count"],0)

    def test_transaction_rollback_on_exception(self):
        original=ledger.append
        def interrupted(*args,**kwargs):
            original(*args,**kwargs)
            raise RuntimeError("synthetic interrupted transaction")
        with patch("app.remember.ledger.append",side_effect=interrupted),self.assertRaises(RuntimeError):
            self.consume()
        self.assertEqual(ledger.view(*self.args,self.tip)["tip"]["event_count"],0)
        self.assertEqual(self.consume()["tip"]["event_count"],1)

    def test_concurrent_same_tip_only_one_commit(self):
        def attempt():
            try:
                return self.consume()
            except (ValueError,sqlite3.OperationalError):
                return None
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda _:attempt(),range(2)))
        wins=[x for x in results if x is not None]
        self.assertEqual(len(wins),1)
        self.assertEqual(ledger.view(*self.args,wins[0]["tip"]["tip_sha256"])["consumed_grants"],1)

    def test_modified_event_refused(self):
        r=self.consume()
        with contextlib.closing(sqlite3.connect(self.path_ledger)) as db, db:
            e=r["event"].copy();e["observed_at"]+=1
            db.execute("UPDATE ledger_events SET body=? WHERE seq=1",(capture.canonical(e),))
        with self.assertRaises(ValueError):
            ledger.view(*self.args,r["tip"]["tip_sha256"])

    def test_rollback_needs_independent_tip(self):
        old=self.root/"old.sqlite"
        shutil.copyfile(self.path_ledger,old)
        fresh=self.consume()["tip"]["tip_sha256"]
        oldargs=(*self.archive,old,self.pin)
        with self.assertRaises(ValueError): ledger.view(*oldargs,fresh)
        self.assertEqual(ledger.view(*oldargs,self.tip)["tip"]["event_count"],0)

    def test_truncate_history_and_existing_init_refused(self):
        with self.assertRaises(ValueError): ledger.init(*self.args)
        r=self.consume()
        with contextlib.closing(sqlite3.connect(self.path_ledger)) as db, db:
            db.execute("DELETE FROM ledger_events")
        with self.assertRaises(ValueError):
            ledger.view(*self.args,r["tip"]["tip_sha256"])

    def test_closed_fixture_receipt(self):
        from app.remember.ledger_fixtures import run_ledger_fixture_check
        out=self.root/"receipt.json"
        receipt=run_ledger_fixture_check(self.root,out)
        self.assertEqual(receipt["cases_passed"],3)
        self.assertEqual(receipt["authenticated_events"],3)
        self.assertEqual(receipt["authority"],"none")
        self.assertEqual(json.loads(out.read_bytes()),receipt)
        digest=receipt.pop("receipt_payload_sha256")
        self.assertEqual(capture.sha(capture.canonical(receipt)),digest)
        self.assertEqual(list(self.root.glob("phiremember-ledger-fixture-*")),[])

    def test_cli_fixture_attestation(self):
        from app.remember.__main__ import arguments,main
        cp=self.root/"cp.json"
        integrity.checkpoint(self.path,self.pw,cp)
        args=["remember","ledger-view","--vault",str(self.path),"--checkpoint",str(cp),
              "--ledger",str(self.path_ledger),"--owner-fingerprint",self.pin,"--expected-tip-sha256",self.tip]
        with patch("sys.argv",args),contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):
            arguments()
        with patch("sys.argv",args+["--fixture-only"]),patch("getpass.getpass",return_value=self.pw),contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(),0)
            self.assertEqual(json.loads(output.getvalue())["authority"],"none")


if __name__=="__main__":
    unittest.main()
