"""Isolated encrypted research vault. No dependency on the legacy TMC web store."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from .capture import canonical, prepare, require, sha

VERSION = b"phi.remember.vault.v1"
MAX_VAULT_BYTES = 256 * 1024 * 1024
MAX_BATCHES = 128


class Vault:
    def __init__(self, path, password, *, create=False):
        self.path = Path(path).resolve()
        require(isinstance(password, str) and len(password) >= 12, "passphrase must have at least 12 characters")
        require(self.path.parent.is_dir(), "create a private archive directory first")
        if create:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(fd)
        else:
            require(self.path.is_file(), "vault does not exist")
        with self.connect() as db:
            if create:
                salt = os.urandom(32)
                self._keys(password, salt)
                db.execute("CREATE TABLE meta (version BLOB NOT NULL, salt BLOB NOT NULL, check_value BLOB NOT NULL)")
                db.execute("CREATE TABLE batches (id TEXT PRIMARY KEY, record BLOB NOT NULL, source BLOB NOT NULL)")
                db.execute("INSERT INTO meta VALUES (?, ?, ?)", (VERSION, salt, self._seal(VERSION, b"check")))
            else:
                row = db.execute("SELECT version,salt,check_value FROM meta").fetchone()
                require(row and row[0] == VERSION and len(row[1]) == 32, "unsupported vault")
                self._keys(password, row[1])
                require(self._open(row[2], b"check") == VERSION, "vault authentication failed")

    def _keys(self, password, salt):
        key = Scrypt(salt=salt, length=64, n=2**15, r=8, p=1).derive(password.encode("utf-8"))
        self._cipher = AESGCM(key[:32])
        self._id_key = key[32:]

    def _seal(self, payload, aad):
        nonce = os.urandom(12)
        return nonce + self._cipher.encrypt(nonce, payload, VERSION + b":" + aad)

    def _open(self, value, aad):
        return self._cipher.decrypt(value[:12], value[12:], VERSION + b":" + aad)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        try:
            db.execute("PRAGMA secure_delete=ON")
            db.execute("PRAGMA busy_timeout=10000")
            with db:
                yield db
        finally:
            db.close()

    def import_source(self, raw, *, provider, account, fmt, approval, member=None):
        record, digest = prepare(raw, provider, account, fmt, member)
        require(isinstance(approval, str) and hmac.compare_digest(approval, digest), "import approval does not match preview")
        return self._commit_prepared(((raw, canonical(record), digest),))[0]

    def import_folder(self, folder, *, provider, account, fmt, approval, member=None, depth=0):
        from .bulk import prepare_folder

        plan = prepare_folder(folder, provider=provider, account=account, fmt=fmt,
                              member=member, depth=depth)
        require(isinstance(approval, str) and hmac.compare_digest(approval, plan.approval),
                "folder approval does not match preview")
        results = self._commit_prepared((f.raw, f.encoded, f.digest) for f in plan.files)
        return {"status": "folder_committed", "approval_sha256": plan.approval,
                "imported": sum(r["status"] == "imported" for r in results),
                "duplicates": sum(r["status"] == "duplicate" for r in results),
                "files": [dict(result, relative_path=f.relative_path)
                          for f, result in zip(plan.files, results)]}

    def import_intake(self, manifest, *, approval):
        from .intake import prepare_manifest

        receipt, prepared = prepare_manifest(manifest)
        digest = receipt["receipt_payload_sha256"]
        require(isinstance(approval, str) and hmac.compare_digest(approval, digest),
                "intake approval does not match review")
        results = self._commit_prepared(prepared)
        return {"status": "mixed_provider_fixture_import_committed", "authority": "none",
                "review_sha256": digest, "entries_committed": len(results),
                "imported": sum(r["status"] == "imported" for r in results),
                "duplicates": sum(r["status"] == "duplicate" for r in results),
                "entries": [dict(result, entry=i) for i, result in enumerate(results, 1)],
                "real_data_authorization": "held", "delivery": "not_attempted"}

    def import_stream(self, path, *, provider, account, fmt, approval):
        from .stream import entries, plan

        manifest, digest = plan(path, provider=provider, account=account, fmt=fmt)
        require(isinstance(approval, str) and hmac.compare_digest(digest, approval),
                "stream approval does not match preview")
        results = self._commit_prepared(entries(path, manifest, digest))
        return {"status": "stream_committed", "stream_id": digest,
                "source_bytes": manifest["source_bytes"],
                "imported": sum(r["status"] == "imported" for r in results),
                "duplicates": sum(r["status"] == "duplicate" for r in results),
                "segments": results}

    def _checked(self, bid, enc, source):
        from .stream import rebuild

        record = json.loads(self._open(enc, f"{bid}:record".encode()))
        raw = self._open(source, f"{bid}:source".encode())
        rebuilt, digest = (rebuild(raw, record) if "stream" in record else
                           prepare(raw, record["provider"], record["account"],
                                   record["format"], record["member"], _legacy_rebuild=True))
        require(rebuilt == record and hmac.compare_digest(
            bid, hmac.digest(self._id_key, digest.encode(), "sha256").hex()),
            "archive integrity mismatch")
        return record, raw

    def _groups(self, db):
        groups = {}
        for bid, enc in db.execute("SELECT id,record FROM batches"):
            record = json.loads(self._open(enc, f"{bid}:record".encode()))
            if "stream" in record:
                info = record["stream"]
                scope = {"provider": record["provider"], "account": record["account"],
                         "fmt": record["format"]}
                groups.setdefault(info["id"], []).append((bid, info, scope))
        return groups

    def _validated_group(self, db, group):
        from .stream import validate_group

        ordered, info = validate_group(group)
        digest = hashlib.sha256()
        for bid, _, _ in ordered:
            enc, source = db.execute("SELECT record,source FROM batches WHERE id=?", (bid,)).fetchone()
            _, raw = self._checked(bid, enc, source)
            digest.update(raw)
        require(digest.hexdigest() == info["source_sha256"], "whole stream hash mismatch")
        return ordered

    def restore_stream(self, stream_id, approval, out):
        require(isinstance(approval, str) and hmac.compare_digest(stream_id, approval),
                "repeat exact stream ID to approve restoration")
        with self.connect() as db:
            db.execute("BEGIN")
            ordered = self._validated_group(db, self._groups(db).get(stream_id, []))
            fd = os.open(out, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0), 0o600)
            try:
                with os.fdopen(fd, "wb") as target:
                    for bid, _, _ in ordered:
                        encrypted, = db.execute("SELECT source FROM batches WHERE id=?", (bid,)).fetchone()
                        target.write(self._open(encrypted, f"{bid}:source".encode()))
            except BaseException:
                os.unlink(out)
                raise
        return len(ordered)

    def delete_stream(self, stream_id, approval):
        require(isinstance(approval, str) and hmac.compare_digest(stream_id, approval),
                "repeat exact stream ID to approve deletion")
        from .stream import validate_group
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            ordered, _ = validate_group(self._groups(db).get(stream_id, []))
            db.executemany("DELETE FROM batches WHERE id=?", [(bid,) for bid, _, _ in ordered])
        return len(ordered)

    def _commit_prepared(self, entries):
        """Single transaction; no caller-supplied normalized records at the CLI boundary."""
        results = []
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            count, size = db.execute(
                "SELECT count(*), coalesce(sum(length(record)+length(source)),0) FROM batches"
            ).fetchone()
            for raw, encoded, digest in entries:
                require(sha(encoded) == digest, "prepared record digest mismatch")
                bid = hmac.digest(self._id_key, digest.encode(), "sha256").hex()
                record_aad = f"{bid}:record".encode()
                source_aad = f"{bid}:source".encode()
                existing = db.execute("SELECT record,source FROM batches WHERE id=?", (bid,)).fetchone()
                if existing is not None:
                    require(self._open(existing[0], record_aad) == encoded and
                            self._open(existing[1], source_aad) == raw,
                            "duplicate does not match authenticated archived bytes")
                    results.append({"batch_id": bid, "status": "duplicate"})
                    continue
                increment = len(encoded) + len(raw) + 56  # 12-byte nonce + 16-byte tag per payload
                require(count < MAX_BATCHES and size + increment <= MAX_VAULT_BYTES,
                        "vault research budget exceeded")
                db.execute("INSERT INTO batches VALUES (?,?,?)",
                           (bid, self._seal(encoded, record_aad), self._seal(raw, source_aad)))
                count += 1
                size += increment
                results.append({"batch_id": bid, "status": "imported"})
        return results

    @contextmanager
    def snapshot(self):
        """Repeatable read-only record view; the caller must not retain it after exit."""
        with self.connect() as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            # Read one SQLite snapshot across all scans by the consumer.
            class RecordView:
                def records(view):
                    for bid, encrypted in db.execute("SELECT id, record FROM batches ORDER BY id"):
                        yield bid, json.loads(self._open(encrypted, f"{bid}:record".encode()))
            yield RecordView()

    def records(self):
        # No plaintext FTS index, embeddings, files or cache are persisted.
        with self.snapshot() as view:
            yield from view.records()

    def source(self, bid):
        with self.connect() as db:
            row = db.execute("SELECT source,record FROM batches WHERE id=?", (bid,)).fetchone()
            require(row is not None, "unknown batch")
            raw = self._open(row[0], f"{bid}:source".encode())
            record = json.loads(self._open(row[1], f"{bid}:record".encode()))
            require(sha(raw) == record["source_sha256"], "source hash mismatch")
            return raw

    def verify(self):
        count = 0
        with self.connect() as db:
            db.execute("BEGIN")
            for bid, enc, source in db.execute("SELECT id,record,source FROM batches"):
                self._checked(bid, enc, source)
                count += 1
            for group in self._groups(db).values():
                self._validated_group(db, group)
        return count

    def delete(self, bid, approval):
        require(isinstance(approval, str) and hmac.compare_digest(bid, approval),
                "repeat exact batch ID to approve deletion")
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT record FROM batches WHERE id=?", (bid,)).fetchone()
            if row:
                record = json.loads(self._open(row[0], f"{bid}:record".encode()))
                require("stream" not in record, "use whole-stream deletion")
            result = db.execute("DELETE FROM batches WHERE id=?", (bid,))
            return result.rowcount == 1
