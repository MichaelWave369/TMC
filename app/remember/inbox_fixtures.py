"""Closed inbox pilot: generated capsule labels only, no agent or input corpus."""
from __future__ import annotations
import os
from pathlib import Path
import secrets
import tempfile

from . import VERSION, bridge, capture, discovery, inbox, integrity
from .integrity_fixtures import add, refused
from .pilot import fresh_file
from .repo_collect import check_directory_chain
from .vault import Vault


def run_cases(root):
    path=root/"archive.sqlite"
    password=secrets.token_urlsafe(32)
    vault=Vault(path,password,create=True)
    add(vault,"inbox observatory")
    ids=[x["id"] for x in discovery.search(vault,"observatory")]
    expected=integrity.checkpoint(path,password)
    scope=path,password,expected
    original=capture.sha(path.read_bytes())
    current=None
    rows=[]
    def advance(scope,prior,target,action,opts):
        preview=inbox.preview(*scope,prior,target,action,**opts)
        capture.require(not target.exists(),"preview unexpectedly wrote")
        receipt=inbox.apply(*scope,prior,target,action,approval=preview["approval_sha256"],**opts)
        return receipt
    for n,recipient in enumerate(("Vessie","Relay","Heli"),1):
        capsule=root/(recipient+".capsule")
        p=bridge.preview(*scope,recipient,ids,capsule)
        made=bridge.pack(*scope,recipient,ids,capsule,p["approval_sha256"])
        target=root/f"inbox-{n}.bin"
        receipt=advance(scope,current,target,"register",dict(capsule=capsule,recipient=recipient))
        capture.require(receipt["capsule_sha256"]==made["capsule_sha256"],"registration digest mismatch")
        rows.append((capsule,recipient,receipt["capsule_sha256"],capture.sha(capsule.read_bytes())))
        current=target
    for n,(capsule,recipient,_,_) in enumerate(rows,4):
        target=root/f"inbox-{n}.bin"
        advance(scope,current,target,("shortlist","defer","dismiss")[n-4],dict(capsule=capsule,recipient=recipient))
        current=target
    selected=inbox.view(*scope,current)
    capture.require(selected["counts"]=={"defer":1,"dismiss":1,"pending":0,"shortlist":1}
                    and selected["stale_count"]==0,"disposition oracle mismatch")
    board=root/"review.html"
    inbox.report(*scope,current,board)
    html=board.read_text(encoding="utf-8")
    capture.require("Invented inbox observatory" not in html and "<script" not in html,
                    "metadata board leak")
    capture.require(capture.sha(path.read_bytes())==original and
                    all(capture.sha(c.read_bytes())==d for c,_,_,d in rows),"source mutation")
    add(vault,"later")
    latest=integrity.checkpoint(path,password)
    scope=path,password,latest
    capture.require(inbox.view(*scope,current)["stale_count"]==3,"stale count mismatch")
    c,r,ident,_=rows[0]
    capture.require(refused(lambda: inbox.preview(*scope,current,root/"blocked.bin","defer",
                    capsule=c,recipient=r)),"stale capsule accepted")
    removed=root/"removed.bin"
    advance(scope,current,removed,"remove",dict(capsule_sha256=ident))
    capture.require(len(inbox.view(*scope,removed)["items"])==2 and c.exists()
                    and len(inbox.view(*scope,current)["items"])==3,"removal mutated copy or prior")
    return {"schema":"phi.remember.inbox-fixture-receipt.v1","candidate_version":VERSION,
            "status":"synthetic_inbox_pass","platform":os.name,"authority":"none",
            "recipient_cases":3,"registered":3,"dispositions_exercised":["shortlist","defer","dismiss","remove"],
            "initial_archive_and_capsules_unchanged":True,"metadata_board_no_excerpt":True,
            "stale_registrations_detected":3,"stale_disposition_refused":True,
            "removal_retains_prior_snapshot_and_capsule":True,"final_items":2,
            "recipient_authentication":"not_implemented","live_agent_integration":"not_attempted",
            "real_data_authorization":"held","independent_review":"pending"}


def run_inbox_fixture_check(scratch_parent,out):
    parent=integrity.local_path(scratch_parent)
    check_directory_chain(parent)
    target=integrity.new_target(out)
    capture.require(target.parent==parent,"fresh receipt directly under existing scratch parent required")
    with tempfile.TemporaryDirectory(prefix="phiremember-inbox-fixture-",dir=parent) as tmp:
        receipt=run_cases(Path(tmp).resolve())
    receipt["temporary_fixture_cleanup"]="completed_not_physical_erasure"
    receipt["receipt_payload_sha256"]=capture.sha(capture.canonical(receipt))
    fresh_file(target,capture.canonical(receipt))
    return receipt
