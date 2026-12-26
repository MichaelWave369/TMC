"""Closed fixture-key signing/verification pilot. No private keys are serialized."""
from __future__ import annotations
import os
from pathlib import Path
import secrets
import tempfile

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from . import VERSION, bridge, capture, discovery, inbox, integrity, trust
from .integrity_fixtures import add, refused
from .pilot import fresh_file
from .repo_collect import check_directory_chain
from .vault import Vault


def run_cases(root):
    path=root/"archive.sqlite"
    password=secrets.token_urlsafe(32)
    vault=Vault(path,password,create=True)
    add(vault,"trust observatory")
    ids=[x["id"] for x in discovery.search(vault,"observatory")]
    expected=integrity.checkpoint(path,password)
    archive=path,password,expected
    owner=Ed25519PrivateKey.generate()
    public=trust.public_hex(owner)
    pin=trust.fingerprint(public)
    now=1_800_000_000
    original=capture.sha(path.read_bytes())
    current=None
    rows=[]
    for n,recipient in enumerate(("Vessie","Relay","Heli"),1):
        capsule=root/(recipient+".capsule")
        p=bridge.preview(*archive,recipient,ids,capsule)
        bridge.pack(*archive,recipient,ids,capsule,p["approval_sha256"])
        options=dict(capsule=capsule,recipient=recipient)
        for action in ("register","shortlist"):
            target=root/f"{n}-{action}.bin"
            prev=inbox.preview(*archive,current,target,action,**options)
            inbox.apply(*archive,current,target,action,approval=prev["approval_sha256"],**options)
            current=target
        rows.append((recipient,capsule))
    latest_inbox=capture.sha(current.read_bytes())
    cases=[]
    for recipient,capsule in rows:
        args=(*archive,current,capsule,recipient)
        scope=trust.scope_for(*args)
        key=Ed25519PrivateKey.generate()
        challenge=secrets.token_hex(32)
        grant=trust.issue_fixture_grant(owner,trust.public_hex(key),scope,challenge,now,now+120)
        proof=trust.prove_fixture_grant(key,grant,challenge)
        def check(g=grant,p=proof,c=challenge,t=now,d=latest_inbox):
            return trust.check(*args,g,p,public,pin,c,d,fixture_now=t)
        good=check()
        capture.require(good["authority"]=="none" and good["recipient_key_possession"]==
                        "verified_for_selected_challenge","valid proof oracle mismatch")
        capture.require(refused(lambda: check(c=secrets.token_hex(32))),"wrong challenge accepted")
        capture.require(refused(lambda: check(t=now+120)),"expired grant accepted")
        bad=trust.signed(Ed25519PrivateKey.generate(),proof["body"],trust.PROOF_DOMAIN)
        capture.require(refused(lambda: check(p=bad)),"wrong recipient key accepted")
        capture.require(refused(lambda: check(d="0"*64)),"wrong inbox pin accepted")
        capture.require(check()==good,"same challenge replay limitation changed")
        cases.append({"recipient_label":recipient,"signature_scope_verified":True,"wrong_challenge_refused":True,
                      "expired_grant_refused":True,"wrong_recipient_key_refused":True,
                      "wrong_inbox_pin_refused":True,"replay_limitation_observed":True})
    capture.require(capture.sha(path.read_bytes())==original,"source archive changed")
    return {"schema":"phi.remember.trust-fixture-receipt.v1","candidate_version":VERSION,
            "status":"synthetic_trust_pass","platform":os.name,"authority":"none",
            "cases_passed":len(cases),"cases":cases,"source_archive_unchanged":True,
            "fixture_keys_serialized":False,"recipient_identity":"operator_claimed_label_not_external_identity",
            "replay_prevention":"not_implemented","real_data_authorization":"held",
            "live_agent_integration":"not_attempted","independent_review":"pending"}


def run_trust_fixture_check(scratch_parent,out):
    parent=integrity.local_path(scratch_parent)
    check_directory_chain(parent)
    target=integrity.new_target(out)
    capture.require(target.parent==parent,"fresh receipt directly under existing scratch parent required")
    with tempfile.TemporaryDirectory(prefix="phiremember-trust-fixture-",dir=parent) as tmp:
        receipt=run_cases(Path(tmp).resolve())
    receipt["temporary_fixture_cleanup"]="completed_not_physical_erasure"
    receipt["receipt_payload_sha256"]=capture.sha(capture.canonical(receipt))
    fresh_file(target,capture.canonical(receipt))
    return receipt
