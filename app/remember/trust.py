"""Offline fixture trust challenge; verifies scoped evidence, never grants live access."""
from __future__ import annotations

import json
import re
import time

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from . import bridge, capture, inbox, integrity, reconnect
from .export_review import read_fixture
from .review_queue import digest_field

SCOPE = "phi.remember.trust-scope.v1"
GRANT = "phi.remember.fixture-grant.v1"
PROOF = "phi.remember.fixture-proof.v1"
GRANT_DOMAIN = b"phi.remember.trust.grant.v1\0"
PROOF_DOMAIN = b"phi.remember.trust.proof.v1\0"
PURPOSE = "metadata_review_evidence_only"
MAX_TTL = 900
MAX_DOCUMENT = 16 * 1024
SIG = re.compile(r"[0-9a-f]{128}")
SCOPE_FIELDS = {"schema","purpose","recipient","archive_checkpoint_sha256",
                "inbox_ciphertext_sha256","capsule_sha256","packet_sha256","decision_revision"}


def scope_from_snapshot(cp,verifier,view,inbox_path,raw,recipient):
    bridge.checked_recipient(recipient)
    capture.require(inbox_path is not None,"explicit inbox required")
    state,parent=inbox.load(verifier,inbox_path)
    review,_=bridge.inspect_raw(raw,cp,verifier,view,recipient)
    item=next((x for x in state["items"] if x["capsule_sha256"]==review["capsule_sha256"]),None)
    capture.require(item is not None and item["disposition"]=="shortlist","current shortlist entry required")
    capture.require(all(item[k]==review[k] for k in inbox.FIELDS-{"disposition","decision_revision"}),
                    "shortlisted evidence mismatch")
    return validate_scope({"schema":SCOPE,"purpose":PURPOSE,"recipient":recipient,
           "archive_checkpoint_sha256":capture.sha(capture.canonical(cp)),
           "inbox_ciphertext_sha256":parent,"capsule_sha256":review["capsule_sha256"],
           "packet_sha256":review["packet_sha256"],"decision_revision":item["decision_revision"]})


def scope_for(path,password,expected,inbox_path,capsule,recipient):
    raw=read_fixture(integrity.local_path(capsule),limit=bridge.MAX_CAPSULE)
    with bridge.verified_view(path,password,expected) as (cp,verifier,view):
        scope=scope_from_snapshot(cp,verifier,view,inbox_path,raw,recipient)
    return scope


def validate_scope(scope):
    capture.require(isinstance(scope,dict) and set(scope)==SCOPE_FIELDS and scope["schema"]==SCOPE
                    and scope["purpose"]==PURPOSE,"invalid trust scope")
    bridge.checked_recipient(scope["recipient"])
    capture.require(all(digest_field(scope[k]) for k in SCOPE_FIELDS if k.endswith("_sha256"))
                    and type(scope["decision_revision"]) is int
                    and 1<=scope["decision_revision"]<=inbox.MAX_REVISION,"invalid trust scope identity")
    return scope


def public_hex(private):
    return private.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw).hex()


def fingerprint(key):
    capture.require(digest_field(key),"invalid raw Ed25519 public key")
    return capture.sha(bytes.fromhex(key))


def signed(private,body,domain):
    return {"body":body,"signature":private.sign(domain+capture.canonical(body)).hex()}


def body_of(doc,fields,schema):
    capture.require(isinstance(doc,dict) and set(doc)=={"body","signature"}
                    and isinstance(doc["signature"],str) and SIG.fullmatch(doc["signature"])
                    and isinstance(doc["body"],dict) and set(doc["body"])==fields
                    and doc["body"]["schema"]==schema,"invalid signed document")
    return doc["body"]


def check_signature(doc,key,domain):
    fingerprint(key)
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(key)).verify(
            bytes.fromhex(doc["signature"]),domain+capture.canonical(doc["body"]))
    except InvalidSignature as error:
        raise ValueError("signature verification failed") from error


GRANT_FIELDS={"schema","scope","issuer_fingerprint","recipient_public_key",
              "challenge","issued_at","expires_at"}
PROOF_FIELDS={"schema","grant_sha256","challenge","purpose"}


def validate_grant(doc):
    body=body_of(doc,GRANT_FIELDS,GRANT)
    validate_scope(body["scope"])
    capture.require(digest_field(body["issuer_fingerprint"]) and digest_field(body["recipient_public_key"])
                    and digest_field(body["challenge"]),"invalid grant key or challenge")
    issued,expires=body["issued_at"],body["expires_at"]
    capture.require(type(issued) is int and type(expires) is int and
                    0<=issued<expires<=253402300799 and expires-issued<=MAX_TTL,
                    "invalid grant validity window")
    return body


def issue_fixture_grant(private,recipient_public,scope,challenge,issued_at,expires_at):
    """In-process fixture signing only; no private key loading or custody interface."""
    body={"schema":GRANT,"scope":validate_scope(scope),
          "issuer_fingerprint":fingerprint(public_hex(private)),"recipient_public_key":recipient_public,
          "challenge":challenge,"issued_at":issued_at,"expires_at":expires_at}
    result=signed(private,body,GRANT_DOMAIN)
    validate_grant(result)
    return result


def prove_fixture_grant(private,grant,challenge):
    body=validate_grant(grant)
    capture.require(public_hex(private)==body["recipient_public_key"] and challenge==body["challenge"],
                    "fixture recipient or challenge mismatch")
    payload={"schema":PROOF,"grant_sha256":capture.sha(capture.canonical(grant)),
             "challenge":challenge,"purpose":PURPOSE}
    return signed(private,payload,PROOF_DOMAIN)


def verify_documents(grant,proof,owner_public,owner_pin,expected_challenge,now):
    body=validate_grant(grant)
    capture.require(digest_field(owner_pin) and fingerprint(owner_public)==owner_pin
                    and body["issuer_fingerprint"]==owner_pin,"owner public key pin mismatch")
    capture.require(body["recipient_public_key"]!=owner_public,"separate recipient key required")
    check_signature(grant,owner_public,GRANT_DOMAIN)
    capture.require(digest_field(expected_challenge) and body["challenge"]==expected_challenge,
                    "independent challenge mismatch")
    capture.require(type(now) is int and body["issued_at"]<=now<body["expires_at"],
                    "grant not currently valid")
    p=body_of(proof,PROOF_FIELDS,PROOF)
    capture.require(p["purpose"]==PURPOSE and p["challenge"]==expected_challenge
                    and p["grant_sha256"]==capture.sha(capture.canonical(grant)),
                    "proof not bound to selected grant and challenge")
    check_signature(proof,body["recipient_public_key"],PROOF_DOMAIN)
    return body


def check(path,password,expected,inbox_path,capsule,recipient,grant,proof,owner_public,owner_pin,
          expected_challenge,expected_inbox_sha256,*,fixture_now=None):
    # Revalidate after potentially lengthy source verification; CLI uses local system time.
    now=int(time.time()) if fixture_now is None else fixture_now
    body=verify_documents(grant,proof,owner_public,owner_pin,expected_challenge,now)
    actual=scope_for(path,password,expected,inbox_path,capsule,recipient)
    capture.require(digest_field(expected_inbox_sha256) and actual["inbox_ciphertext_sha256"]==expected_inbox_sha256,
                    "independently retained inbox digest mismatch")
    capture.require(capture.canonical(actual)==capture.canonical(body["scope"]),"grant scope no longer matches")
    now=int(time.time()) if fixture_now is None else fixture_now
    capture.require(body["issued_at"]<=now<body["expires_at"],"grant expired during verification")
    return {"schema":"phi.remember.trust-receipt.v1","status":"fixture_signatures_and_scope_verified",
            "authority":"none","scope":actual,"owner_key_fingerprint":owner_pin,
            "recipient_key_fingerprint":fingerprint(body["recipient_public_key"]),
            "grant_sha256":capture.sha(capture.canonical(grant)),
            "proof_sha256":capture.sha(capture.canonical(proof)),"expires_at":body["expires_at"],
            "recipient_key_possession":"verified_for_selected_challenge",
            "recipient_identity":"operator_claimed_label_not_external_identity",
            "replay_prevention":"not_implemented","clock_trust":"local_operator_clock_only",
            "real_data_authorization":"held","delivery":"not_attempted"}


def read_document(path):
    raw=read_fixture(integrity.local_path(path),limit=MAX_DOCUMENT)
    obj=json.loads(raw.decode("utf-8"),object_pairs_hook=reconnect.unique_pairs,
                   parse_constant=reconnect.bad_constant)
    capture.require(raw==capture.canonical(obj),"noncanonical signed document")
    return obj
