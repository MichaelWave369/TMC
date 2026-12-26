"""Offline, fixture-only memory handoff. Labels are not recipient authentication."""
from __future__ import annotations

from contextlib import contextmanager
import hmac
import json
import re

from . import capture, discovery, integrity, reconnect
from .export_review import read_fixture
from .pilot import fresh_file
from .review_queue import digest_field

SCHEMA = "phi.remember.memory-capsule.v1"
MAGIC = b"PHIREMEMBER-BRIDGE-V1\n"
AAD = b"memory-bridge:capsule:v1"
MAX_CAPSULE = 1024 * 1024
RECIPIENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")


def checked_recipient(recipient):
    capture.require(isinstance(recipient,str) and RECIPIENT.fullmatch(recipient),
                    "explicit portable recipient label required")
    return recipient


def checked_ids(ids):
    capture.require(isinstance(ids,(list,tuple)) and 1 <= len(ids) <= 9
                    and all(digest_field(x) for x in ids) and len(set(ids)) == len(ids),
                    "select 1-9 unique message digests")
    return list(ids)


@contextmanager
def verified_view(path,password,expected):
    """Pin checkpoint and retrieval to one read-only authenticated archive snapshot."""
    with integrity.readonly_snapshot(path) as db:
        cp = integrity.state(db,password)
        integrity.match_checkpoint(cp,expected)
        verifier = integrity._VerificationVault(db,password)

        class View:
            def records(self):
                for bid, encrypted in db.execute("SELECT id,record FROM batches ORDER BY id"):
                    yield bid,json.loads(verifier._open(encrypted,f"{bid}:record".encode()))

        yield cp,verifier,View()


def packet_for(view,cp,recipient,ids):
    context,_ = discovery.context_preview(view,checked_ids(ids),recipient=checked_recipient(recipient))
    packet = {"schema":SCHEMA,"recipient":recipient,"checkpoint_sha256":capture.sha(capture.canonical(cp)),
              "authority":"none","evidence_status":"untrusted_source_data",
              "purpose":"manual_local_fixture_review","entries":context["entries"]}
    encoded = capture.canonical(packet)
    capture.require(len(MAGIC)+28+len(encoded) <= MAX_CAPSULE,"capsule byte budget exceeded")
    return packet,encoded


def metadata(packet,encoded):
    return {"schema":"phi.remember.memory-bridge-review.v1","recipient":packet["recipient"],
            "checkpoint_sha256":packet["checkpoint_sha256"],"packet_sha256":capture.sha(encoded),
            "message_count":len(packet["entries"]),
            "excerpt_characters":sum(len(x["excerpt"]) for x in packet["entries"]),
            "truncated_messages":sum(x["truncated"] for x in packet["entries"]),
            "authority":"none","recipient_authentication":"not_implemented",
            "evidence_status":"untrusted_source_data","real_data_authorization":"held"}


def pack_plan(packet,encoded,target):
    plan = dict(metadata(packet,encoded),status="capsule_preview_only",
                destination_label_sha256=capture.sha(str(target).encode("utf-8")))
    return dict(plan,approval_sha256=capture.sha(capture.canonical(plan)))


def approve(given,expected):
    capture.require(digest_field(given) and hmac.compare_digest(given,expected),
                    "exact reviewed approval digest required")


def preview(path,password,expected,recipient,ids,out):
    target = integrity.new_target(out)
    with verified_view(path,password,expected) as (cp,_,view):
        packet,encoded = packet_for(view,cp,recipient,ids)
        result = pack_plan(packet,encoded,target)
    return result


def pack(path,password,expected,recipient,ids,out,approval):
    target = integrity.new_target(out)
    with verified_view(path,password,expected) as (cp,verifier,view):
        packet,encoded = packet_for(view,cp,recipient,ids)
        result = pack_plan(packet,encoded,target)
        approve(approval,result["approval_sha256"])
        raw = MAGIC+verifier._seal(encoded,AAD)
        capture.require(len(raw)<=MAX_CAPSULE,"capsule byte budget exceeded")
    # Nothing is published until the read-only source identity checks complete.
    integrity.new_target(target)
    fresh_file(target,raw)
    return dict(result,status="encrypted_capsule_created",capsule_sha256=capture.sha(raw))


def inspect_raw(raw,cp,verifier,view,recipient):
    """Verify one already-read capsule inside the caller's verified snapshot."""
    checked_recipient(recipient)
    capture.require(isinstance(raw,bytes) and len(raw)<=MAX_CAPSULE and raw.startswith(MAGIC)
                    and len(raw)>len(MAGIC)+28,"invalid capsule")
    plain = verifier._open(raw[len(MAGIC):],AAD)
    obj = json.loads(plain.decode("utf-8"),object_pairs_hook=reconnect.unique_pairs,
                     parse_constant=reconnect.bad_constant)
    capture.require(isinstance(obj,dict) and obj.get("schema")==SCHEMA
                    and obj.get("recipient")==recipient and isinstance(obj.get("entries"),list),
                    "capsule recipient or schema mismatch")
    ids = checked_ids([x.get("id") if isinstance(x,dict) else None for x in obj["entries"]])
    packet,encoded = packet_for(view,cp,recipient,ids)
    capture.require(hmac.compare_digest(plain,encoded),"capsule no longer matches authenticated evidence")
    review = dict(metadata(packet,encoded),status="capsule_inspection_only",
                  capsule_sha256=capture.sha(raw))
    review["approval_sha256"] = capture.sha(capture.canonical(review))
    return review,packet


def open_plan(path,password,expected,recipient,capsule):
    checked_recipient(recipient)
    raw = read_fixture(integrity.local_path(capsule),limit=MAX_CAPSULE)
    with verified_view(path,password,expected) as (cp,verifier,view):
        review,packet = inspect_raw(raw,cp,verifier,view,recipient)
    return review,packet


def inspect(path,password,expected,recipient,capsule):
    review,_ = open_plan(path,password,expected,recipient,capsule)
    return review


def reveal(path,password,expected,recipient,capsule,approval):
    review,packet = open_plan(path,password,expected,recipient,capsule)
    approve(approval,review["approval_sha256"])
    return {"status":"local_plaintext_review_only","authority":"none","packet":packet,
            "approval_sha256":approval,"recipient_authentication":"not_implemented"}
