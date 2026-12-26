"""Closed continuity ledger probe: ephemeral keys and invented archive only."""
from __future__ import annotations
import os
from pathlib import Path
import secrets
import shutil
import tempfile

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from . import VERSION,bridge,capture,discovery,inbox,integrity,ledger,trust
from .integrity_fixtures import add,refused
from .pilot import fresh_file
from .repo_collect import check_directory_chain
from .vault import Vault


def run_cases(root):
    path=root/"archive.sqlite"
    password=secrets.token_urlsafe(32)
    vault=Vault(path,password,create=True)
    add(vault,"continuity observatory")
    ids=[x["id"] for x in discovery.search(vault,"observatory")]
    cp=integrity.checkpoint(path,password)
    archive=path,password,cp
    owner=Ed25519PrivateKey.generate()
    public=trust.public_hex(owner)
    pin=trust.fingerprint(public)
    now=1_800_000_000
    current=None;rows=[]
    for n,recipient in enumerate(("Vessie","Relay","Heli"),1):
        capsule=root/(recipient+".capsule")
        p=bridge.preview(*archive,recipient,ids,capsule)
        bridge.pack(*archive,recipient,ids,capsule,p["approval_sha256"])
        for action in ("register","shortlist"):
            target=root/f"{n}-{action}.bin"
            opts=dict(capsule=capsule,recipient=recipient)
            p=inbox.preview(*archive,current,target,action,**opts)
            inbox.apply(*archive,current,target,action,approval=p["approval_sha256"],**opts)
            current=target
        rows.append((recipient,capsule))
    before={p:capture.sha(p.read_bytes()) for p in [path,current,*[r[1] for r in rows]]}
    ledger_path=root/"ledger.sqlite"
    args=(*archive,ledger_path,pin)
    initial=ledger.init(*args)["tip"]
    tip=initial["tip_sha256"]
    old=root/"old.sqlite"
    shutil.copyfile(ledger_path,old)
    checks=[]
    for recipient,capsule in rows:
        scope=trust.scope_for(*archive,current,capsule,recipient)
        recipient_key=Ed25519PrivateKey.generate()
        challenge=secrets.token_hex(32)
        grant=trust.issue_fixture_grant(owner,trust.public_hex(recipient_key),scope,challenge,now,now+120)
        proof=trust.prove_fixture_grant(recipient_key,grant,challenge)
        def consume(t):
            return ledger.consume(*args,t,current,capsule,recipient,grant,proof,public,challenge,
                                  scope["inbox_ciphertext_sha256"],fixture_now=now)
        if recipient=="Heli":
            doc=ledger.issue_fixture_revocation(owner,initial["ledger_id"],capture.sha(capture.canonical(grant)))
            revoked=ledger.revoke(*args,tip,public,doc,fixture_now=now)
            tip=revoked["tip"]["tip_sha256"]
            capture.require(refused(lambda:consume(tip)),"revoked grant consumed")
            checks.append({"recipient_label":recipient,"revoked_before_consumption":True})
        else:
            used=consume(tip)
            previous=tip;tip=used["tip"]["tip_sha256"]
            capture.require(refused(lambda:consume(tip)) and refused(lambda:consume(previous)),
                            "replay or stale tip accepted")
            checks.append({"recipient_label":recipient,"consumed_once":True,"replay_refused":True,"stale_tip_refused":True})
    history=ledger.view(*args,tip)
    capture.require(history["consumed_grants"]==2 and history["revoked_grants"]==1
                    and history["tip"]["event_count"]==3,"ledger oracle mismatch")
    oldargs=(*archive,old,pin)
    capture.require(refused(lambda:ledger.view(*oldargs,tip)) and
                    ledger.view(*oldargs,initial["tip_sha256"])["tip"]["event_count"]==0,
                    "rollback boundary mismatch")
    capture.require(all(capture.sha(p.read_bytes())==d for p,d in before.items()),"source file changed")
    return {"schema":"phi.remember.ledger-fixture-receipt.v1","candidate_version":VERSION,
            "status":"synthetic_ledger_pass","platform":os.name,"authority":"none",
            "cases_passed":len(checks),"cases":checks,"authenticated_events":3,"consumed_grants":2,
            "revoked_grants":1,"old_ledger_new_tip_refused":True,"co_rollback_limitation_observed":True,
            "archive_inbox_capsules_unchanged":True,"private_keys_serialized":False,
            "delivery":"not_attempted","real_data_authorization":"held","independent_review":"pending"}


def run_ledger_fixture_check(scratch_parent,out):
    parent=integrity.local_path(scratch_parent)
    check_directory_chain(parent)
    target=integrity.new_target(out)
    capture.require(target.parent==parent,"fresh receipt directly under existing scratch parent required")
    with tempfile.TemporaryDirectory(prefix="phiremember-ledger-fixture-",dir=parent) as tmp:
        receipt=run_cases(Path(tmp).resolve())
    receipt["temporary_fixture_cleanup"]="completed_not_physical_erasure"
    receipt["receipt_payload_sha256"]=capture.sha(capture.canonical(receipt))
    fresh_file(target,capture.canonical(receipt))
    return receipt
