"""Closed authored fixtures for format review and recovery checks; no source inputs."""
from __future__ import annotations

import io
import os
from pathlib import Path
import secrets
import tempfile
import zipfile

from . import VERSION, capture, export_review, repo_collect
from .pilot import fresh_file
from .vault import Vault

SCHEMA = "phi.remember.export-fixture-receipt.v1"


def authored_cases():
    """Literal fixture expectations checked independently of the review implementation."""
    chatgpt = capture.canonical([{"id": "CG-FIXTURE", "title": "Invented mapping",
        "current_node": "b", "mapping": {
            "root": {"parent": None, "children": ["a"], "message": None},
            "a": {"parent": "root", "children": ["b","c"], "message": {"author":{"role":"user"},
                  "create_time": 1767225600, "content":{"parts":["Optical question", {"asset":"invented"}]}}},
            "b": {"parent":"a", "children":[], "message":{"author":{"role":"assistant"},
                  "content":{"parts":["Optical answer"]}, "metadata":{"model_slug":"fixture"}}},
            "c": {"parent":"a", "children":[], "message":{"author":{"role":"assistant"},
                  "content":{"parts":["Alternate answer"]}}}}}])
    chat_expected = [("a","root","user",["Optical question"],1),
                     ("b","a","assistant",["Optical answer"],0),
                     ("c","a","assistant",["Alternate answer"],0),
                     ("root",None,"unknown",[],0)]
    chat_counts = {"conversations":1,"messages":4,"nonblank_text_messages":3,"structural_nodes":1,
                   "branch_points":1,"explicit_parent_edges":3,"inferred_parent_edges":0,
                   "unsupported_parts":1,"dated_messages":1,"unplaced_messages":3,
                   "source_child_declarations":4,"source_child_declaration_conflicts":0,
                   "source_pointer_slots_checked":4}
    claude = capture.canonical([{"uuid":"CL-FIXTURE","name":"Invented list","chat_messages":[
        {"uuid":"a","sender":"human","text":"Mechanical question","created_at":"2026-01-01T00:00:00Z"},
        {"uuid":"b","sender":"assistant","content":[{"type":"text","text":"Mechanical answer"},
         {"type":"image","asset":"invented"}]}]}])
    gemini = capture.canonical([{"header":"Gemini Apps","title":"Prompted Orchard question",
                    "time":"2026-01-01T00:00:00Z","products":["Gemini Apps"]},
                   {"header":"Gemini Apps","title":"Prompted Orchard followup",
                    "time":"2026-01-02","products":["Gemini Apps"]}])
    portable = capture.canonical([{"schema":capture.PORTABLE_SCHEMA,"provider":"grok",
        "id":"PORTABLE-FIXTURE","active_leaf":"b","messages":[
        {"id":"a","role":"user","content":"Sequence question"},
        {"id":"b","role":"assistant","parent_id":"a","content":"Sequence answer"},
        {"id":"c","role":"assistant","parent_id":"a","content":["Alternate sequence",{"type":"image"}]}]}])
    generic = capture.canonical({"capture_provider":"kimi","conversations":[{"messages":[
        {"content":"Archive question","timestamp":1767225600},
        {"role":"assistant","content":"  "},
        {"id":"c","role":"assistant","parent_id":None,"content":[{"type":"asset"}]}]}]})
    raw_text = b"\xef\xbb\xbfInvented transcript\r\nexact bytes\n"
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer,"w",compression=zipfile.ZIP_DEFLATED) as z:
        # Fixed timestamps keep authored ZIP fixtures deterministic for the same zlib implementation.
        for name,data in (("selected.json",chatgpt),("not-selected.txt",b"Invented unindexed supplemental document")):
            info = zipfile.ZipInfo(name, (2026,1,1,0,0,0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info,data)
    return [
        ("chatgpt_mapping","chatgpt","chatgpt",chatgpt,None,chat_counts,chat_expected),
        ("claude_list","claude","claude",claude,None,
         {"messages":2,"nonblank_text_messages":2,"unsupported_parts":1,"inferred_parent_edges":1,
          "explicit_parent_edges":0,"dated_messages":1,"unplaced_messages":1,"source_pointer_slots_checked":2},
         [("a",None,"user",["Mechanical question"],0),("b","a","assistant",["Mechanical answer"],1)]),
        ("gemini_prompt_only","gemini","gemini-activity",gemini,None,
         {"conversations":2,"messages":2,"nonblank_text_messages":2,"generated_conversation_ids":2,
          "generated_message_ids":2,"generated_titles":2,"dated_messages":1,"unplaced_messages":1,
          "explicit_parent_edges":0,"inferred_parent_edges":0,"source_pointer_slots_checked":2},
         [("prompt",None,"user",["Orchard question"],0),("prompt",None,"user",["Orchard followup"],0)]),
        ("grok_portable","grok","portable",portable,None,
         {"messages":3,"nonblank_text_messages":3,"branch_points":1,"explicit_parent_edges":2,
          "unsupported_parts":1,"generated_titles":1,"unplaced_messages":3,"source_pointer_slots_checked":3},
         [("a",None,"user",["Sequence question"],0),("b","a","assistant",["Sequence answer"],0),
          ("c","a","assistant",["Alternate sequence"],1)]),
        ("kimi_generic_wrapper","kimi","generic",generic,None,
         {"messages":3,"nonblank_text_messages":1,"blank_text_only":1,"no_text_parts":1,
          "unknown_role_messages":1,"generated_conversation_ids":1,"generated_message_ids":2,
          "generated_titles":1,"inferred_parent_edges":1,"explicit_parent_edges":0,"unsupported_parts":1,
          "unplaced_messages":3,"source_pointer_slots_checked":3},
         [("local-0",None,"unknown",["Archive question"],0),("local-1","local-0","assistant",["  "],0),
          ("c",None,"assistant",[],1)]),
        ("unattributed_transcript","other","text",raw_text,None,
         {"messages":1,"unknown_role_messages":1,"generated_conversation_ids":1,"generated_message_ids":1,
          "generated_titles":1,"nonblank_text_messages":1,"unplaced_messages":1,"source_pointer_slots_checked":0},
         [("source",None,"unknown",["Invented transcript\r\nexact bytes\n"],0)]),
        ("chatgpt_zip_member","chatgpt","chatgpt",buffer.getvalue(),"selected.json",chat_counts,chat_expected)
    ]


def run_cases(root):
    vault = Vault(root / "export-fixture.sqlite", secrets.token_urlsafe(32), create=True)
    receipts = []
    for label, provider, fmt, raw, member, expected, messages in authored_cases():
        scope = dict(provider=provider, account="export-fixture", fmt=fmt, member=member)
        path = root / (label + ".fixture")
        fresh_file(path, raw)
        review = export_review.review(export_review.read_fixture(path), **scope)
        capture.require(all(review["counts"][k] == v for k,v in expected.items()),
                        "authored fixture coverage mismatch: " + label)
        capture.require(review["unselected_zip_entries"] == int(member is not None),
                        "authored ZIP scope mismatch")
        record, approval = capture.prepare(raw, **scope)
        actual = [(m["id"],m["parent_id"],m["role"],m["parts"],m["unsupported_parts"])
                  for c in record["conversations"] for m in c["messages"]]
        capture.require(actual == messages and review["import_preview_sha256"] == approval,
                        "authored message oracle mismatch: " + label)
        entry = vault.import_source(raw, **scope, approval=approval)
        capture.require(entry["status"] == "imported", "fixture import failed")
        capture.require(vault.source(entry["batch_id"]) == raw, "fixture byte recovery mismatch")
        # Compare the authenticated normalized record, not a second standalone parse alone.
        restored_record = next(r for bid,r in vault.records() if bid == entry["batch_id"])
        capture.require(restored_record == record, "fixture normalized recovery mismatch")
        duplicate = vault.import_source(raw, **scope, approval=approval)
        capture.require(duplicate["status"] == "duplicate", "fixture duplicate not idempotent")
        receipts.append({"case":label,"provider":provider,"format":fmt,
                         "source_sha256":review["source_sha256"],"review_sha256":review["review_sha256"],
                         "expected_coverage_fields":len(expected),"messages":len(messages),
                         "review_flags":review["review_flags"],"exact_byte_recovery":True,
                         "normalized_message_oracle":True,"duplicate_idempotent":True})
    verified = vault.verify()
    capture.require(verified == len(receipts), "fixture vault integrity count mismatch")
    return {"schema":SCHEMA,"candidate_version":VERSION,"status":"authored_export_fixture_pass",
            "platform":os.name,"authority":"none","cases":receipts,"cases_passed":len(receipts),
            "formats_exercised":sorted({x["format"] for x in receipts}),"verified_batches":verified,
            "native_export_verified":False,"account_history_completeness":"unknown",
            "real_data_authorization":"held","independent_review":"pending"}


def run_export_fixture_check(scratch_parent, out):
    parent = repo_collect.local_absolute(str(scratch_parent))
    repo_collect.check_directory_chain(parent)
    target = repo_collect.local_absolute(str(out))
    capture.require(target.parent == parent and not os.path.lexists(target),
                    "fresh receipt directly under existing scratch parent required")
    with tempfile.TemporaryDirectory(prefix="phiremember-export-fixture-",dir=parent) as tmp:
        receipt = run_cases(Path(tmp).resolve())
    receipt["temporary_fixture_cleanup"] = "completed_not_physical_erasure"
    receipt["receipt_payload_sha256"] = capture.sha(capture.canonical(receipt))
    fresh_file(target,capture.canonical(receipt))
    return receipt
