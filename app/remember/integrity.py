"""Fixture-only authenticated checkpoints and verified SQLite backups.

An independently retained expected checkpoint detects logical state differences.
It is not a trusted clock, monotonic counter, signature, or rollback-proof ledger.
"""
from __future__ import annotations

from contextlib import contextmanager, closing
import hmac
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import time

from . import capture, reconnect, repo_collect, repo_inventory
from .bulk import _check_ancestors, _identity, _ordinary_file
from .export_review import read_fixture
from .pilot import fresh_file
from .review_queue import digest_field
from .vault import Vault, VERSION, MAX_BATCHES, MAX_VAULT_BYTES

CHECKPOINT = "phi.remember.vault-checkpoint.v1"
BACKUP_PREVIEW = "phi.remember.vault-backup-preview.v1"
MAX_DB_BYTES = MAX_VAULT_BYTES + 64 * 1024 * 1024
MAX_CHECKPOINT = 64 * 1024
SIDECARS = ("-journal", "-wal", "-shm")
SCHEMA_ROWS = {
    ("table", "meta", "meta", "CREATE TABLE meta (version BLOB NOT NULL, salt BLOB NOT NULL, check_value BLOB NOT NULL)"),
    ("table", "batches", "batches", "CREATE TABLE batches (id TEXT PRIMARY KEY, record BLOB NOT NULL, source BLOB NOT NULL)"),
    ("index", "sqlite_autoindex_batches_1", "batches", None),
}


def local_path(path):
    p = repo_collect.local_absolute(str(path))
    repo_inventory.local_label(str(p))
    if os.name == "nt":
        import ctypes
        capture.require(ctypes.windll.kernel32.GetDriveTypeW(str(p.anchor)) == 3,
                        "only fixed local Windows drives qualified")
    return p


def quiet_source(path):
    _check_ancestors(path.parent)
    info = path.lstat()
    _ordinary_file(info)
    capture.require(0 < info.st_size <= MAX_DB_BYTES, "vault file byte budget exceeded")
    capture.require(not any(os.path.lexists(str(path)+x) for x in SIDECARS),
                    "quiescent vault required; journal or WAL sidecar present")
    return info


def new_target(path):
    p = local_path(path)
    _check_ancestors(p.parent)
    capture.require(not p.name.casefold().endswith(SIDECARS)
                    and not os.path.lexists(p)
                    and not any(os.path.lexists(str(p)+x) for x in SIDECARS),
                    "fresh non-sidecar output required")
    return p


@contextmanager
def readonly_snapshot(path):
    """Trusted local quiescent rollback-journal vault; no recovery or write authority."""
    p = local_path(path)
    before = quiet_source(p)
    uri = p.as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=2.0)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA temp_store=MEMORY")
        db.execute("BEGIN")
        capture.require(db.execute("PRAGMA journal_mode").fetchone()[0].lower() == "delete",
                        "only quiescent DELETE journal mode qualified")
        yield db
        db.rollback()
    after = quiet_source(p)
    capture.require(_identity(before) == _identity(after), "vault path identity or metadata changed")


class _VerificationVault(Vault):
    """Reuse the existing authenticated record verification without opening a writable Vault."""
    def __init__(self, db, password):
        capture.require(isinstance(password, str) and len(password) >= 12, "invalid vault passphrase")
        capture.require(set(db.execute("SELECT type,name,tbl_name,sql FROM sqlite_schema")) == SCHEMA_ROWS,
                        "unexpected archive schema")
        page_count = db.execute("PRAGMA page_count").fetchone()[0]
        page_size = db.execute("PRAGMA page_size").fetchone()[0]
        capture.require(0 < page_count * page_size <= MAX_DB_BYTES, "vault page budget exceeded")
        capture.require(db.execute("PRAGMA integrity_check(1)").fetchall() == [("ok",)],
                        "SQLite integrity check failed")
        meta = db.execute("SELECT count(*), min(typeof(version)), min(typeof(salt)), min(typeof(check_value)), "
                          "min(length(version)), min(length(salt)), min(length(check_value)) FROM meta").fetchone()
        capture.require(meta == (1, "blob", "blob", "blob", len(VERSION), 32, len(VERSION)+28),
                        "invalid vault metadata")
        version, salt, check = db.execute("SELECT version,salt,check_value FROM meta").fetchone()
        capture.require(version == VERSION, "unsupported vault format")
        self._keys(password, salt)
        capture.require(self._open(check, b"check") == VERSION, "vault authentication failed")
        self.archive_identity = capture.sha(capture.canonical([version.hex(),salt.hex(),capture.sha(check)]))

    def connect(self):
        raise ValueError("verification view cannot open a writable vault connection")


def state(db, password):
    verifier = _VerificationVault(db, password)
    batch_count, cipher_bytes, bad_types = db.execute(
        "SELECT count(*),coalesce(sum(length(record)+length(source)),0),"
        "coalesce(sum(CASE WHEN typeof(id)!='text' OR typeof(record)!='blob' OR typeof(source)!='blob' "
        "OR length(id)!=64 OR length(record)<28 OR length(source)<28 THEN 1 ELSE 0 END),0) FROM batches"
    ).fetchone()
    capture.require(0 <= batch_count <= MAX_BATCHES and 0 <= cipher_bytes <= MAX_VAULT_BYTES
                    and bad_types == 0, "invalid batch metadata or budget")
    rows, groups = [], {}
    for bid, enc, raw in db.execute("SELECT id,record,source FROM batches ORDER BY id"):
        capture.require(digest_field(bid), "invalid batch identity")
        record, _ = verifier._checked(bid, enc, raw)
        if "stream" in record:
            info = record["stream"]
            groups.setdefault(info["id"], []).append((bid,info,{"provider":record["provider"],
                "account":record["account"],"fmt":record["format"]}))
        rows.append([bid,len(enc),capture.sha(enc),len(raw),capture.sha(raw)])
    for group in groups.values():
        verifier._validated_group(db,group)
    payload = {"schema":CHECKPOINT,"archive_identity_sha256":verifier.archive_identity,
               "state_sha256":capture.sha(capture.canonical(rows)),"batches":batch_count,
               "ciphertext_bytes":cipher_bytes,"stream_groups":len(groups),
               "authority":"none","rollback_resistance":"external_expected_checkpoint_required"}
    key = hmac.digest(verifier._id_key,b"phi.remember.checkpoint.key.v1","sha256")
    return dict(payload, checkpoint_hmac_sha256=hmac.digest(key,capture.canonical(payload),"sha256").hex())


def checkpoint(path, password, out=None):
    target = new_target(out) if out is not None else None
    with readonly_snapshot(path) as db:
        result = state(db,password)
    if target is not None:
        fresh_file(target,capture.canonical(result))
    return result


def read_checkpoint(path):
    raw = read_fixture(local_path(path), limit=MAX_CHECKPOINT)
    capture.require(0 < len(raw) <= MAX_CHECKPOINT, "checkpoint byte budget exceeded")
    obj = json.loads(raw.decode("utf-8"),object_pairs_hook=reconnect.unique_pairs,
                     parse_constant=reconnect.bad_constant)
    capture.require(isinstance(obj,dict) and obj.get("schema")==CHECKPOINT, "invalid checkpoint schema")
    return obj


def match_checkpoint(actual, expected):
    capture.require(isinstance(expected, dict) and set(actual)==set(expected),
                    "invalid checkpoint fields")
    # Comparison covers the HMAC, exact state digest, archive identity and every claim.
    # Recompute over the currently authenticated snapshot; never accept a caller's
    # unattested state or an old checkpoint as a proof of currentness.
    capture.require(hmac.compare_digest(capture.canonical(actual),capture.canonical(expected)),
                    "expected checkpoint differs; state, identity or authentication mismatch")


def verify_checkpoint(path, password, expected):
    actual = checkpoint(path,password)
    match_checkpoint(actual,expected)
    return {"status":"expected_checkpoint_match","checkpoint":actual,
            "authority":"none","freshness":"depends_on_independent_expected_checkpoint"}


def plan_for(source, target, cp):
    payload = {"schema":BACKUP_PREVIEW,"status":"backup_preview_only","authority":"none",
               "source_label_sha256":capture.sha(str(source).encode("utf-8")),
               "destination_label_sha256":capture.sha(str(target).encode("utf-8")),
               "checkpoint":cp}
    return dict(payload,approval_sha256=capture.sha(capture.canonical(payload)))


def backup_preview(path,password,out):
    source,target = local_path(path),new_target(out)
    cp = checkpoint(source,password)
    return plan_for(source,target,cp)


def backup(path,password,out,approval):
    source,target = local_path(path),new_target(out)
    # Candidate is staged on the output volume; original remains read-only.
    # A complete validated database is published without replacing an existing path.
    with tempfile.TemporaryDirectory(prefix="phi-backup-",dir=target.parent) as temp:
        staged = Path(temp)/"candidate.sqlite"
        with readonly_snapshot(source) as db:
            expected = state(db,password)
            plan = plan_for(source,target,expected)
            capture.require(digest_field(approval) and hmac.compare_digest(approval,plan["approval_sha256"]),
                            "backup approval mismatch")
            fd = os.open(staged,os.O_CREAT|os.O_EXCL|os.O_WRONLY|getattr(os,"O_BINARY",0),0o600)
            os.close(fd)
            with closing(sqlite3.connect(staged,timeout=2.0)) as dest:
                dest.execute("PRAGMA journal_mode=DELETE")
                dest.execute("PRAGMA synchronous=FULL")
                deadline = time.monotonic()+60
                def progress(status,remaining,total):
                    capture.require(time.monotonic()<deadline,"SQLite backup deadline exceeded")
                db.backup(dest,pages=128,progress=progress,sleep=0.02)
        # Reopen and authenticate the staged database independently of the source connection.
        restored = checkpoint(staged,password)
        match_checkpoint(restored,expected)
        with staged.open("r+b") as f:
            os.fsync(f.fileno())
        new_target(target)
        if os.name == "nt":
            # Windows rename does not overwrite an existing destination.
            os.rename(staged,target)
        else:
            # POSIX rename would overwrite, so publish by atomic exclusive link.
            os.link(staged,target)
            staged.unlink()
    return {"status":"verified_backup_created","checkpoint":expected,
            "approval_sha256":approval,"backup_equivalence":"authenticated_logical_state",
            "authority":"none","power_loss_durability":"not_qualified"}
