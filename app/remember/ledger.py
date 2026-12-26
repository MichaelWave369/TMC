"""Fixture-only serialized proof consumption and authenticated local history."""
from __future__ import annotations

from contextlib import contextmanager, closing
import hmac
import json
import os
import secrets
import sqlite3
import time

from . import bridge, capture, integrity, reconnect, trust
from .export_review import read_fixture
from .review_queue import digest_field

SCHEMA="phi.remember.continuity-ledger.v1"
REVOKE="phi.remember.fixture-revocation.v1"
REVOKE_DOMAIN=b"phi.remember.ledger.revoke.v1\0"
MAX_EVENTS=4096
MAX_DB=16*1024*1024
MAX_EVENT=4096
META_SQL="CREATE TABLE ledger_meta (body BLOB NOT NULL, tag TEXT NOT NULL)"
EVENT_SQL="CREATE TABLE ledger_events (seq INTEGER PRIMARY KEY, body BLOB NOT NULL, tag TEXT NOT NULL)"
SCHEMA_ROWS={("table","ledger_meta","ledger_meta",META_SQL),
             ("table","ledger_events","ledger_events",EVENT_SQL)}
META_FIELDS={"schema","ledger_id","archive_identity_sha256","owner_fingerprint"}
EVENT_FIELDS={"seq","previous_tag","action","grant_sha256","challenge","proof_sha256",
              "scope_sha256","revocation_sha256","observed_at"}
REVOCATION_FIELDS={"schema","ledger_id","owner_fingerprint","grant_sha256","purpose"}


def clock(value=None):
    result=int(time.time()) if value is None else value
    capture.require(type(result) is int and 0<=result<=253402300799,"invalid fixture clock")
    return result


def key_for(verifier):
    return hmac.digest(verifier._id_key,b"phi.remember.continuity-ledger.key.v1","sha256")


def tag(key,domain,body):
    return hmac.digest(key,domain+capture.canonical(body),"sha256").hex()


def decode(raw):
    capture.require(type(raw) is bytes and 0<len(raw)<=MAX_EVENT,"invalid ledger record size")
    body=json.loads(raw.decode("utf-8"),object_pairs_hook=reconnect.unique_pairs,
                    parse_constant=reconnect.bad_constant)
    capture.require(isinstance(body,dict) and raw==capture.canonical(body),"noncanonical ledger record")
    return body


def anchor(meta,seq,last):
    data={"schema":"phi.remember.continuity-tip.v1","ledger_id":meta["ledger_id"],
          "archive_identity_sha256":meta["archive_identity_sha256"],
          "owner_fingerprint":meta["owner_fingerprint"],"event_count":seq,"last_tag":last}
    return dict(data,tip_sha256=capture.sha(capture.canonical(data)))


def setup(db):
    db.execute("PRAGMA trusted_schema=OFF")
    db.execute("PRAGMA temp_store=MEMORY")
    capture.require(db.execute("PRAGMA journal_mode").fetchone()[0].lower()=="delete",
                    "only DELETE journal qualified")
    db.execute("PRAGMA synchronous=FULL")


@contextmanager
def transaction(path,*,write):
    p=integrity.local_path(path)
    before=integrity.quiet_source(p)
    capture.require(before.st_size<=MAX_DB,"ledger byte budget exceeded")
    with closing(sqlite3.connect(p.as_uri()+("?mode=rw" if write else "?mode=ro"),
                                 uri=True,timeout=2.0)) as db:
        setup(db)
        if not write:
            db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        try:
            yield db
            if write:
                db.commit()
            else:
                db.rollback()
        except BaseException:
            db.rollback()
            raise
    after=integrity.quiet_source(p)
    capture.require((before.st_dev,before.st_ino)==(after.st_dev,after.st_ino),
                    "ledger file identity changed")


def validate_event(e,seq,previous,consumed,challenges,revoked):
    capture.require(set(e)==EVENT_FIELDS and type(e["seq"]) is int and e["seq"]==seq
                    and e["previous_tag"]==previous and digest_field(e["grant_sha256"]),
                    "invalid ledger event sequence")
    clock(e["observed_at"])
    g=e["grant_sha256"]
    if e["action"]=="consume":
        capture.require(all(digest_field(e[k]) for k in ("challenge","proof_sha256","scope_sha256"))
                        and e["revocation_sha256"] is None and g not in consumed and g not in revoked
                        and e["challenge"] not in challenges,"duplicate, revoked or invalid consumption")
        consumed.add(g);challenges.add(e["challenge"])
    elif e["action"]=="revoke":
        capture.require(digest_field(e["revocation_sha256"]) and g not in revoked
                        and all(e[k] is None for k in ("challenge","proof_sha256","scope_sha256")),
                        "duplicate or invalid revocation")
        revoked.add(g)
    else:
        raise ValueError("invalid ledger action")


def scan(db,verifier,owner_pin,expected_tip):
    capture.require(digest_field(owner_pin) and digest_field(expected_tip),"independent owner and tip pins required")
    capture.require(set(db.execute("SELECT type,name,tbl_name,sql FROM sqlite_schema"))==SCHEMA_ROWS,
                    "unexpected ledger schema")
    capture.require(db.execute("PRAGMA page_count").fetchone()[0]*db.execute("PRAGMA page_size").fetchone()[0]<=MAX_DB
                    and db.execute("PRAGMA integrity_check(1)").fetchall()==[("ok",)],"ledger integrity or size failure")
    capture.require(db.execute("SELECT count(*) FROM ledger_meta").fetchone()[0]==1,"invalid ledger metadata count")
    raw,previous=db.execute("SELECT body,tag FROM ledger_meta").fetchone()
    meta=decode(raw);key=key_for(verifier)
    capture.require(set(meta)==META_FIELDS and meta["schema"]==SCHEMA and digest_field(meta["ledger_id"])
                    and meta["archive_identity_sha256"]==verifier.archive_identity
                    and meta["owner_fingerprint"]==owner_pin and digest_field(previous)
                    and hmac.compare_digest(previous,tag(key,b"meta\0",meta)),"ledger identity or authentication mismatch")
    count=db.execute("SELECT count(*) FROM ledger_events").fetchone()[0]
    capture.require(0<=count<=MAX_EVENTS,"ledger event budget exceeded")
    consumed=set();challenges=set();revoked=set();events=[]
    for seq,raw,mac in db.execute("SELECT seq,body,tag FROM ledger_events ORDER BY seq"):
        e=decode(raw)
        validate_event(e,len(events)+1,previous,consumed,challenges,revoked)
        capture.require(seq==e["seq"] and digest_field(mac) and
                        hmac.compare_digest(mac,tag(key,b"event\0",e)), "ledger event authentication mismatch")
        previous=mac;events.append(e)
    tip=anchor(meta,count,previous)
    capture.require(hmac.compare_digest(tip["tip_sha256"],expected_tip),"independent ledger tip mismatch")
    return meta,key,tip,events,consumed,challenges,revoked


def init(path,password,expected,ledger_path,owner_pin):
    capture.require(digest_field(owner_pin),"explicit owner key fingerprint required")
    target=integrity.new_target(ledger_path)
    with bridge.verified_view(path,password,expected) as (_,verifier,_):
        meta={"schema":SCHEMA,"ledger_id":secrets.token_hex(32),
              "archive_identity_sha256":verifier.archive_identity,"owner_fingerprint":owner_pin}
        mac=tag(key_for(verifier),b"meta\0",meta)
    fd=os.open(target,os.O_CREAT|os.O_EXCL|os.O_WRONLY|getattr(os,"O_BINARY",0),0o600)
    os.close(fd)
    with closing(sqlite3.connect(target,timeout=2.0)) as db:
        setup(db)
        with db:
            db.execute(META_SQL)
            db.execute(EVENT_SQL)
            db.execute("INSERT INTO ledger_meta VALUES (?,?)",(capture.canonical(meta),mac))
    return {"status":"fixture_ledger_initialized","authority":"none","tip":anchor(meta,0,mac)}


def view(path,password,expected,ledger_path,owner_pin,expected_tip):
    with transaction(ledger_path,write=False) as db:
        with bridge.verified_view(path,password,expected) as (_,verifier,_):
            _,_,tip,events,consumed,challenges,revoked=scan(db,verifier,owner_pin,expected_tip)
    return {"status":"fixture_ledger_history_verified","authority":"none","tip":tip,
            "consumed_grants":len(consumed),"consumed_challenges":len(challenges),
            "revoked_grants":len(revoked),"events":events,
            "freshness":"depends_on_independent_latest_tip","delivery":"not_attempted"}


def append(db,meta,key,tip,events,consumed,challenges,revoked,action,grant_sha256,observed_at,**fields):
    capture.require(len(events)<MAX_EVENTS,"ledger full")
    e={"seq":len(events)+1,"previous_tag":tip["last_tag"],"action":action,"grant_sha256":grant_sha256,
       "challenge":None,"proof_sha256":None,"scope_sha256":None,"revocation_sha256":None,
       "observed_at":observed_at,**fields}
    validate_event(e,len(events)+1,tip["last_tag"],consumed,challenges,revoked)
    mac=tag(key,b"event\0",e)
    db.execute("INSERT INTO ledger_events VALUES (?,?,?)",(e["seq"],capture.canonical(e),mac))
    return {"status":"fixture_"+action+"_committed","authority":"none","event":e,
            "tip":anchor(meta,e["seq"],mac),"delivery":"not_attempted"}


def consume(path,password,expected,ledger_path,owner_pin,expected_tip,inbox_path,capsule,recipient,
            grant,proof,owner_public,challenge,inbox_pin,*,fixture_now=None):
    raw=read_fixture(integrity.local_path(capsule),limit=bridge.MAX_CAPSULE)
    body=trust.verify_documents(grant,proof,owner_public,owner_pin,challenge,clock(fixture_now))
    with transaction(ledger_path,write=True) as db:
        with bridge.verified_view(path,password,expected) as (cp,verifier,archive_view):
            meta,key,tip,events,consumed,challenges,revoked=scan(db,verifier,owner_pin,expected_tip)
            actual=trust.scope_from_snapshot(cp,verifier,archive_view,inbox_path,raw,recipient)
            capture.require(digest_field(inbox_pin) and actual["inbox_ciphertext_sha256"]==inbox_pin
                            and actual==body["scope"],"independent inbox or grant scope mismatch")
        now=clock(fixture_now)
        capture.require(body["issued_at"]<=now<body["expires_at"],"grant expired during verification")
        result=append(db,meta,key,tip,events,consumed,challenges,revoked,"consume",
                      capture.sha(capture.canonical(grant)),now,challenge=challenge,
                      proof_sha256=capture.sha(capture.canonical(proof)),scope_sha256=capture.sha(capture.canonical(actual)))
    return result


def issue_fixture_revocation(private,ledger_id,grant_sha256):
    capture.require(digest_field(ledger_id) and digest_field(grant_sha256),"invalid revocation scope")
    body={"schema":REVOKE,"ledger_id":ledger_id,"owner_fingerprint":trust.fingerprint(trust.public_hex(private)),
          "grant_sha256":grant_sha256,"purpose":"revoke_fixture_grant"}
    return trust.signed(private,body,REVOKE_DOMAIN)


def revoke(path,password,expected,ledger_path,owner_pin,expected_tip,owner_public,document,*,fixture_now=None):
    body=trust.body_of(document,REVOCATION_FIELDS,REVOKE)
    capture.require(digest_field(owner_pin) and trust.fingerprint(owner_public)==owner_pin
                    and body["owner_fingerprint"]==owner_pin and digest_field(body["ledger_id"])
                    and digest_field(body["grant_sha256"]) and body["purpose"]=="revoke_fixture_grant",
                    "invalid revocation scope")
    trust.check_signature(document,owner_public,REVOKE_DOMAIN)
    with transaction(ledger_path,write=True) as db:
        with bridge.verified_view(path,password,expected) as (_,verifier,_):
            meta,key,tip,events,consumed,challenges,revoked=scan(db,verifier,owner_pin,expected_tip)
            capture.require(body["ledger_id"]==meta["ledger_id"],"revocation ledger mismatch")
        result=append(db,meta,key,tip,events,consumed,challenges,revoked,"revoke",
                      body["grant_sha256"],clock(fixture_now),revocation_sha256=capture.sha(capture.canonical(document)))
    return result
