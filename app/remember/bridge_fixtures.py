"""Closed, portable Memory Bridge exercise; no input corpus or agent."""
from __future__ import annotations

import os
from pathlib import Path
import secrets
import tempfile

from . import VERSION, bridge, capture, discovery, integrity
from .integrity_fixtures import refused
from .pilot import fresh_file
from .repo_collect import check_directory_chain
from .vault import Vault

PROVIDERS = ("chatgpt","claude","gemini","grok","kimi")
RECIPIENTS = ("Vessie","Relay","Heli")


def run_cases(root):
    path = root/"synthetic.sqlite"
    password = secrets.token_urlsafe(32)
    vault = Vault(path,password,create=True)
    oracle = {}
    for provider in PROVIDERS:
        text = f"Invented observatory proposal from {provider}."
        raw = capture.canonical([{"id":provider,"messages":[{"id":"a","role":"user","content":text}]}])
        scope = dict(provider=provider,account="bridge-fixture",fmt="generic")
        _,digest = capture.prepare(raw,**scope)
        vault.import_source(raw,**scope,approval=digest)
        oracle[provider] = text
    ids = [x["id"] for x in discovery.search(vault,"observatory")]
    capture.require(len(ids)==len(PROVIDERS),"fixture selection mismatch")
    expected = integrity.checkpoint(path,password)
    original = capture.sha(path.read_bytes())
    checks = []
    for recipient in RECIPIENTS:
        out = root/(recipient+".capsule")
        scope = path,password,expected,recipient
        preview = bridge.preview(*scope,ids,out)
        capture.require(not out.exists(),"preview wrote an output")
        capture.require(refused(lambda: bridge.pack(*scope,ids,out,"0"*64)) and not out.exists(),
                        "unapproved capsule published")
        made = bridge.pack(*scope,ids,out,preview["approval_sha256"])
        raw = out.read_bytes()
        review = bridge.inspect(*scope,out)
        capture.require(all(text.encode() not in raw and text.encode() not in capture.canonical(review)
                            for text in oracle.values()),"fixture plaintext leak")
        capture.require(made["packet_sha256"]==review["packet_sha256"]
                        and review["message_count"]==len(ids),"packet binding mismatch")
        capture.require(refused(lambda: bridge.inspect(path,password,expected,"Unselected",out)),
                        "label mismatch accepted")
        capture.require(refused(lambda: bridge.reveal(*scope,out,"0"*64)),"unapproved reveal accepted")
        result = bridge.reveal(*scope,out,review["approval_sha256"])
        entries = result["packet"]["entries"]
        capture.require({e["provider"]:e["excerpt"] for e in entries}==oracle
                        and [e["id"] for e in entries]==ids
                        and all(e["sources"] for e in entries)
                        and result["authority"]=="none","fixture message oracle mismatch")
        checks.append({"recipient_label":recipient,"messages":len(entries),"providers":len(oracle),
                       "metadata_only_inspection":True,"encrypted_capsule":True,
                       "wrong_recipient_refused":True,"unapproved_pack_and_reveal_refused":True,
                       "ordered_exact_excerpt_oracle":True,"source_pointers_preserved":True})
    capture.require(capture.sha(path.read_bytes())==original,"source archive changed")
    return {"schema":"phi.remember.bridge-fixture-receipt.v1","candidate_version":VERSION,
            "status":"synthetic_bridge_pass","platform":os.name,"authority":"none",
            "recipient_authentication":"not_implemented","source_archive_unchanged":True,
            "provider_labels":list(PROVIDERS),"recipient_cases":checks,"cases_passed":len(checks),
            "native_provider_qualification":"not_established","real_data_authorization":"held",
            "live_agent_integration":"not_attempted","independent_review":"pending"}


def run_bridge_fixture_check(scratch_parent,out):
    parent = integrity.local_path(scratch_parent)
    check_directory_chain(parent)
    target = integrity.new_target(out)
    capture.require(target.parent==parent,"fresh receipt directly under existing scratch parent required")
    with tempfile.TemporaryDirectory(prefix="phiremember-bridge-fixture-",dir=parent) as tmp:
        receipt = run_cases(Path(tmp).resolve())
    receipt["temporary_fixture_cleanup"]="completed_not_physical_erasure"
    receipt["receipt_payload_sha256"]=capture.sha(capture.canonical(receipt))
    fresh_file(target,capture.canonical(receipt))
    return receipt
