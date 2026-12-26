"""Closed recovery exercises. All databases, messages and mutations are invented."""
from __future__ import annotations

import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile

from cryptography.exceptions import InvalidTag
from . import VERSION, capture, integrity, repo_collect
from .pilot import fresh_file
from .stream import preview_stream
from .vault import Vault

SCOPE = dict(provider="other",account="integrity-fixture",fmt="generic")
SCHEMA = "phi.remember.integrity-fixture-receipt.v1"
CHILD = """
import os, sys
from app.remember import capture
from app.remember.vault import Vault
v = Vault(sys.argv[1], sys.stdin.buffer.read().decode('utf-8'))
def entries():
    raw = capture.canonical([{'id':'crash-fixture','messages':[{'role':'user','content':'Invented interrupted batch'}]}])
    record, digest = capture.prepare(raw,'other','integrity-fixture','generic')
    yield raw, capture.canonical(record), digest
    os._exit(73)
v._commit_prepared(entries())
"""


def prepared(label):
    raw = capture.canonical([{"id":label,"messages":[{"role":"user","content":"Invented "+label}]}])
    record,digest = capture.prepare(raw,**SCOPE)
    return raw,capture.canonical(record),digest


def add(vault,label):
    raw,_,digest = prepared(label)
    result = vault.import_source(raw,**SCOPE,approval=digest)
    capture.require(result["status"]=="imported","fixture import failed")
    return result["batch_id"],raw


def refused(fn, exceptions=(ValueError,)):
    try:
        fn()
    except exceptions:
        return True
    raise ValueError("expected fixture refusal did not occur")


def run_cases(root):
    p = root/"archive.sqlite"
    pw = secrets.token_urlsafe(32)
    v = Vault(p,pw,create=True)
    a,raw_a = add(v,"alpha")
    b,raw_b = add(v,"beta")
    stream_raw = capture.canonical([{"id":f"stream-{i}","messages":[
        {"role":"user","content":"Invented stream"}]} for i in range(257)])
    stream_file = root/"stream.json"
    fresh_file(stream_file,stream_raw)
    preview = preview_stream(stream_file,**SCOPE)
    stream = v.import_stream(stream_file,**SCOPE,approval=preview["approval_sha256"])
    sid = stream["stream_id"]
    capture.require(stream["imported"]==2 and v.verify()==4,"fixture group size mismatch")
    cp_file = root/"checkpoint.json"
    initial_bytes = capture.sha(p.read_bytes())
    cp = integrity.checkpoint(p,pw,cp_file)
    capture.require(cp["batches"]==4 and cp["stream_groups"]==1,"checkpoint counts mismatch")
    capture.require(integrity.read_checkpoint(cp_file)==cp,"checkpoint serialization mismatch")
    target = root/"backup.sqlite"
    plan = integrity.backup_preview(p,pw,target)
    checks = {}
    checks["wrong_approval_refused"] = refused(lambda: integrity.backup(p,pw,target,"0"*64))
    capture.require(not target.exists(),"refused backup published output")
    receipt = integrity.backup(p,pw,target,plan["approval_sha256"])
    checks["backup_checkpoint_match"] = receipt["checkpoint"]==cp and integrity.checkpoint(target,pw)==cp
    checks["source_unchanged_after_backup"] = capture.sha(p.read_bytes())==initial_bytes
    backup_v = Vault(target,pw)
    restored_stream = root/"restored.json"
    checks["original_bytes_restored"] = (backup_v.source(a)==raw_a and backup_v.source(b)==raw_b
        and backup_v.restore_stream(sid,sid,restored_stream)==2 and restored_stream.read_bytes()==stream_raw)
    target_hash = capture.sha(target.read_bytes())
    checks["existing_backup_refused"] = refused(lambda: integrity.backup(p,pw,target,plan["approval_sha256"]))
    capture.require(capture.sha(target.read_bytes())==target_hash,"existing backup changed")
    def interrupted():
        yield prepared("interrupted")
        raise RuntimeError("synthetic exception")
    checks["exception_rollback"] = refused(lambda: v._commit_prepared(interrupted()),(RuntimeError,))
    capture.require(integrity.checkpoint(p,pw)==cp,"exception rollback mismatch")
    # New process exits inside the transaction after the first SQL INSERT, not after commit.
    crashed = root/"crashed.sqlite"
    shutil.copyfile(target,crashed)
    child = subprocess.run([sys.executable,"-c",CHILD,str(crashed)],input=pw.encode("utf-8"),
        stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30)
    capture.require(child.returncode==73,"fixture child did not reach interruption point")
    journal_present = any(os.path.lexists(str(crashed)+s) for s in integrity.SIDECARS)
    checks["interrupted_process_exit"] = True
    if journal_present:
        checks["actual_crash_sidecar_refused"] = refused(lambda: integrity.checkpoint(crashed,pw))
    # Ordinary SQLite recovery is deliberately confined to this disposable copy.
    # A valid writable transaction also clears a possible non-hot zero-header journal.
    recovered = Vault(crashed,pw)
    capture.require(recovered.verify()==4,"uncommitted fixture batch survived")
    if any(os.path.lexists(str(crashed)+s) for s in integrity.SIDECARS):
        cleanup_id,_ = add(recovered,"journal-cleanup")
        capture.require(recovered.delete(cleanup_id,cleanup_id),"fixture journal cleanup transaction failed")
    checks["interrupted_transaction_recovered"] = integrity.checkpoint(crashed,pw)==cp
    fake = dict(cp,checkpoint_hmac_sha256="0"*64)
    checks["checkpoint_mac_tamper_refused"] = refused(lambda: integrity.verify_checkpoint(p,pw,fake))
    checks["wrong_passphrase_refused"] = refused(lambda: integrity.checkpoint(p,secrets.token_urlsafe(32)),(InvalidTag,))
    def copy(name):
        out = root/(name+".sqlite")
        shutil.copyfile(target,out)
        return out,Vault(out,pw)
    omitted,omitted_v = copy("omitted")
    capture.require(omitted_v.delete(a,a) and omitted_v.verify()==3,"ordinary omission oracle failed")
    checks["whole_batch_omission_detected"] = refused(lambda: integrity.verify_checkpoint(omitted,pw,cp))
    whole,whole_v = copy("whole-stream")
    capture.require(whole_v.delete_stream(sid,sid)==2 and whole_v.verify()==2,"whole stream omission oracle failed")
    checks["whole_stream_omission_detected"] = refused(lambda: integrity.verify_checkpoint(whole,pw,cp))
    partial,partial_v = copy("partial-stream")
    with partial_v.connect() as db:
        db.execute("DELETE FROM batches WHERE id=?",(stream["segments"][0]["batch_id"],))
    checks["partial_stream_refused"] = refused(lambda: integrity.checkpoint(partial,pw))
    corrupt,corrupt_v = copy("corrupt")
    with corrupt_v.connect() as db:
        payload, = db.execute("SELECT record FROM batches WHERE id=?",(a,)).fetchone()
        db.execute("UPDATE batches SET record=? WHERE id=?",(payload[:-1]+bytes([payload[-1]^1]),a))
    checks["ciphertext_corruption_refused"] = refused(lambda: integrity.checkpoint(corrupt,pw),(InvalidTag,))
    sidecar = Path(str(p)+"-journal")
    fresh_file(sidecar,b"synthetic sidecar guard")
    checks["sidecar_refused"] = refused(lambda: integrity.checkpoint(p,pw))
    sidecar.unlink()  # This is our invented marker, not a SQLite recovery file.
    stale_target = root/"stale.sqlite"
    stale = integrity.backup_preview(p,pw,stale_target)
    add(v,"later")
    latest = integrity.checkpoint(p,pw)
    checks["stale_approval_refused"] = refused(lambda: integrity.backup(p,pw,stale_target,stale["approval_sha256"]))
    capture.require(not stale_target.exists(),"stale backup published output")
    checks["old_backup_detected_by_latest_checkpoint"] = refused(lambda: integrity.verify_checkpoint(target,pw,latest))
    checks["old_backup_matches_old_checkpoint_limitation"] = integrity.checkpoint(target,pw)==cp
    capture.require(all(checks.values()),"integrity fixture oracle failed")
    return {"schema":SCHEMA,"candidate_version":VERSION,"status":"synthetic_integrity_pass",
            "authority":"none","platform":os.name,"checks":checks,"checks_passed":len(checks),
            "baseline_batches":cp["batches"],"baseline_stream_groups":cp["stream_groups"],
            "latest_batches":latest["batches"],"crash_journal_observed":journal_present,
            "rollback_resistance":"independent_latest_expected_checkpoint_required",
            "power_loss_durability":"not_qualified","real_data_authorization":"held",
            "independent_review":"pending"}


def run_integrity_fixture_check(scratch_parent,out):
    parent = integrity.local_path(scratch_parent)
    repo_collect.check_directory_chain(parent)
    target = integrity.new_target(out)
    capture.require(target.parent==parent,"fresh receipt directly under existing scratch parent required")
    with tempfile.TemporaryDirectory(prefix="phiremember-integrity-fixture-",dir=parent) as tmp:
        receipt = run_cases(Path(tmp).resolve())
    receipt["temporary_fixture_cleanup"]="completed_not_physical_erasure"
    receipt["receipt_payload_sha256"]=capture.sha(capture.canonical(receipt))
    fresh_file(target,capture.canonical(receipt))
    return receipt
