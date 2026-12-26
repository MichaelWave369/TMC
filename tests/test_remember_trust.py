"""Synthetic keys only; no external identity, delegation, delivery or secret file."""
from __future__ import annotations

import contextlib
import copy
import io
import json
from pathlib import Path
import secrets
import tempfile
import time
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from app.remember import bridge, capture, discovery, inbox, integrity, trust
from app.remember.integrity_fixtures import add
from app.remember.vault import Vault


class TrustTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name).resolve()
        self.path=self.root/"archive.sqlite"
        self.password=secrets.token_urlsafe(32)
        self.vault=Vault(self.path,self.password,create=True)
        add(self.vault,"trust telescope")
        self.cp=integrity.checkpoint(self.path,self.password)
        self.archive=self.path,self.password,self.cp
        ids=[x["id"] for x in discovery.search(self.vault,"telescope")]
        self.capsule=self.root/"c.bin"
        p=bridge.preview(*self.archive,"Vessie",ids,self.capsule)
        bridge.pack(*self.archive,"Vessie",ids,self.capsule,p["approval_sha256"])
        self.opts=dict(capsule=self.capsule,recipient="Vessie")
        self.pending=self.root/"pending.bin"
        self.shortlist=self.root/"shortlist.bin"
        self.change(None,self.pending,"register")
        self.change(self.pending,self.shortlist,"shortlist")
        self.args=(*self.archive,self.shortlist,self.capsule,"Vessie")
        self.scope=trust.scope_for(*self.args)
        self.inbox_pin=self.scope["inbox_ciphertext_sha256"]
        self.owner=Ed25519PrivateKey.generate()
        self.recipient=Ed25519PrivateKey.generate()
        self.owner_pub=trust.public_hex(self.owner)
        self.pin=trust.fingerprint(self.owner_pub)
        self.challenge=secrets.token_hex(32)
        self.now=1_800_000_000
        self.grant=trust.issue_fixture_grant(self.owner,trust.public_hex(self.recipient),self.scope,
                                           self.challenge,self.now,self.now+120)
        self.proof=trust.prove_fixture_grant(self.recipient,self.grant,self.challenge)

    def change(self,prior,out,action):
        p=inbox.preview(*self.archive,prior,out,action,**self.opts)
        return inbox.apply(*self.archive,prior,out,action,approval=p["approval_sha256"],**self.opts)

    def check(self,**kwargs):
        values=dict(grant=self.grant,proof=self.proof,owner_public=self.owner_pub,owner_pin=self.pin,
                    expected_challenge=self.challenge,expected_inbox_sha256=self.inbox_pin,fixture_now=self.now)
        values.update(kwargs)
        return trust.check(*self.args,**values)

    def test_valid_signature_and_scope_no_authority(self):
        before=[p.read_bytes() for p in (self.path,self.shortlist,self.capsule)]
        r=self.check()
        self.assertEqual(r["status"],"fixture_signatures_and_scope_verified")
        self.assertEqual(r["authority"],"none")
        self.assertEqual(r["recipient_key_possession"],"verified_for_selected_challenge")
        self.assertEqual(r["scope"],self.scope)
        self.assertNotIn("Invented trust telescope",json.dumps(r))
        self.assertEqual(before,[p.read_bytes() for p in (self.path,self.shortlist,self.capsule)])

    def test_wrong_owner_pin_or_public_key(self):
        other=trust.public_hex(Ed25519PrivateKey.generate())
        for opts in (dict(owner_pin="0"*64),dict(owner_public=other),dict(owner_public=other,owner_pin=trust.fingerprint(other))):
            with self.subTest(opts=list(opts)),self.assertRaises(ValueError):
                self.check(**opts)

    def test_grant_tampered_or_wrong_signer(self):
        forged=copy.deepcopy(self.grant)
        forged["body"]["expires_at"]+=1
        with self.assertRaises(ValueError):
            self.check(grant=forged)
        forged=trust.signed(Ed25519PrivateKey.generate(),self.grant["body"],trust.GRANT_DOMAIN)
        with self.assertRaises(ValueError):
            self.check(grant=forged)

    def test_wrong_recipient_key_or_proof_tamper(self):
        forged=trust.signed(Ed25519PrivateKey.generate(),self.proof["body"],trust.PROOF_DOMAIN)
        with self.assertRaises(ValueError):
            self.check(proof=forged)
        tampered=copy.deepcopy(self.proof)
        tampered["body"]["purpose"]="deliver"
        with self.assertRaises(ValueError):
            self.check(proof=tampered)

    def test_independent_challenge_and_cross_grant_binding(self):
        with self.assertRaises(ValueError):
            self.check(expected_challenge=secrets.token_hex(32))
        other=trust.issue_fixture_grant(self.owner,trust.public_hex(self.recipient),self.scope,self.challenge,self.now,self.now+121)
        with self.assertRaises(ValueError):
            self.check(grant=other)

    def test_expiry_future_and_max_lifetime(self):
        for now in (self.now-1,self.now+120,self.now+121):
            with self.subTest(now=now),self.assertRaises(ValueError):
                self.check(fixture_now=now)
        with self.assertRaises(ValueError):
            trust.issue_fixture_grant(self.owner,trust.public_hex(self.recipient),self.scope,self.challenge,self.now,self.now+901)

    def test_no_self_grant(self):
        grant=trust.issue_fixture_grant(self.owner,self.owner_pub,self.scope,self.challenge,self.now,self.now+120)
        proof=trust.prove_fixture_grant(self.owner,grant,self.challenge)
        with self.assertRaises(ValueError):
            self.check(grant=grant,proof=proof)

    def test_valid_signed_but_wrong_scope_refused(self):
        scope=dict(self.scope,capsule_sha256="0"*64)
        grant=trust.issue_fixture_grant(self.owner,trust.public_hex(self.recipient),scope,self.challenge,self.now,self.now+120)
        proof=trust.prove_fixture_grant(self.recipient,grant,self.challenge)
        with self.assertRaises(ValueError):
            self.check(grant=grant,proof=proof)

    def test_current_shortlist_required_and_inbox_pin(self):
        with self.assertRaises(ValueError):
            trust.scope_for(*self.archive,self.pending,self.capsule,"Vessie")
        deferred=self.root/"deferred.bin"
        self.change(self.shortlist,deferred,"defer")
        with self.assertRaises(ValueError):
            trust.scope_for(*self.archive,deferred,self.capsule,"Vessie")
        with self.assertRaises(ValueError):
            self.check(expected_inbox_sha256=capture.sha(deferred.read_bytes()))
        # Old snapshots plus old pins still verify, a documented limitation.
        self.assertEqual(self.check()["replay_prevention"],"not_implemented")

    def test_archive_update_refuses_capsule(self):
        add(self.vault,"later")
        latest=integrity.checkpoint(self.path,self.password)
        with self.assertRaises(ValueError):
            trust.scope_for(self.path,self.password,latest,self.shortlist,self.capsule,"Vessie")
        with self.assertRaises(ValueError):
            self.check()

    def test_strict_documents_and_domains(self):
        doc=self.root/"grant.json"
        doc.write_bytes(capture.canonical(self.grant))
        self.assertEqual(trust.read_document(doc),self.grant)
        doc.write_bytes(capture.canonical(self.grant)+b" ")
        with self.assertRaises(ValueError):
            trust.read_document(doc)
        doc.write_bytes(b'{"body":{},"body":{},"signature":"x"}')
        with self.assertRaises(ValueError):
            trust.read_document(doc)
        proof=trust.signed(self.recipient,self.proof["body"],trust.GRANT_DOMAIN)
        with self.assertRaises(ValueError):
            self.check(proof=proof)

    def test_same_challenge_replay_is_not_claimed_prevented(self):
        self.assertEqual(self.check(),self.check())
        self.assertEqual(self.check()["replay_prevention"],"not_implemented")

    def test_closed_three_label_receipt(self):
        from app.remember.trust_fixtures import run_trust_fixture_check
        out=self.root/"receipt.json"
        receipt=run_trust_fixture_check(self.root,out)
        self.assertEqual(receipt["cases_passed"],3)
        self.assertFalse(receipt["fixture_keys_serialized"])
        self.assertEqual(receipt["authority"],"none")
        self.assertEqual(json.loads(out.read_bytes()),receipt)
        digest=receipt.pop("receipt_payload_sha256")
        self.assertEqual(capture.sha(capture.canonical(receipt)),digest)
        self.assertEqual(list(self.root.glob("phiremember-trust-fixture-*")),[])

    def test_cli_scope_and_verify_fixture_attestation(self):
        from app.remember.__main__ import arguments,main
        cp_file=self.root/"cp.json"
        integrity.checkpoint(self.path,self.password,cp_file)
        base=["--vault",str(self.path),"--checkpoint",str(cp_file),"--inbox",str(self.shortlist),
              "--capsule",str(self.capsule),"--recipient","Vessie"]
        with patch("sys.argv",["remember","trust-scope",*base]),contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):
            arguments()
        now=int(time.time())
        grant=trust.issue_fixture_grant(self.owner,trust.public_hex(self.recipient),self.scope,self.challenge,now,now+120)
        proof=trust.prove_fixture_grant(self.recipient,grant,self.challenge)
        gp,pp=self.root/"grant.json",self.root/"proof.json"
        gp.write_bytes(capture.canonical(grant));pp.write_bytes(capture.canonical(proof))
        extra=["--grant",str(gp),"--proof",str(pp),"--owner-public-key",self.owner_pub,
               "--owner-fingerprint",self.pin,"--challenge",self.challenge,"--expected-inbox-sha256",self.inbox_pin]
        with patch("sys.argv",["remember","trust-check",*base,*extra,"--fixture-only"]),patch("getpass.getpass",return_value=self.password),contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(),0)
            self.assertEqual(json.loads(output.getvalue())["authority"],"none")


if __name__=="__main__":
    unittest.main()
