"""Explicit local review decisions in immutable encrypted queue snapshots.

Never executes, schedules, or asserts completion of a captured idea.
"""
from __future__ import annotations

import hmac
import json
import os
import re
from pathlib import Path

from . import discovery
from .capture import canonical, require, sha

SCHEMA = "phi.remember.review-queue.v1"
MAGIC = b"PHIREMEMBER-QUEUE-V1\n"
AAD = b"review-queue:v1"
DISPOSITIONS = frozenset({"shortlist", "revisit", "defer", "dismiss"})
ACTIONS = DISPOSITIONS | {"remove"}
MAX_ITEMS = 100
MAX_BYTES = 256 * 1024
MAX_REVISION = 1_000_000
HEX = re.compile(r"[0-9a-f]{64}")


def digest_field(value):
    return isinstance(value, str) and HEX.fullmatch(value) is not None


def empty_state():
    return {"schema": SCHEMA, "revision": 0, "previous_ciphertext_sha256": None, "items": []}


def validate(state, *, allow_empty_root=False):
    require(isinstance(state, dict) and set(state) == {"schema", "revision",
            "previous_ciphertext_sha256", "items"} and state["schema"] == SCHEMA,
            "invalid queue schema")
    revision, parent, items = state["revision"], state["previous_ciphertext_sha256"], state["items"]
    require(type(revision) is int and (0 if allow_empty_root else 1) <= revision <= MAX_REVISION,
            "invalid queue revision")
    require((revision <= 1 and parent is None) or (revision > 1 and digest_field(parent)),
            "invalid queue parent")
    require(isinstance(items, list) and len(items) <= MAX_ITEMS and (revision > 0 or not items),
            "invalid queue size")
    previous = ""
    for item in items:
        require(isinstance(item, dict) and set(item) == {"message_id", "disposition",
                "evidence_sha256", "decision_revision"}, "invalid queue entry")
        mid = item["message_id"]
        require(digest_field(mid) and previous < mid and digest_field(item["evidence_sha256"]),
                "invalid or duplicate message identity")
        require(isinstance(item["disposition"], str) and item["disposition"] in DISPOSITIONS,
                "invalid disposition")
        require(type(item["decision_revision"]) is int and 1 <= item["decision_revision"] <= revision,
                "invalid decision revision")
        previous = mid
    return state


def load(vault, path=None):
    """Read one explicitly selected bounded immutable snapshot, bound to this vault key."""
    if path is None:
        return empty_state(), None
    with Path(path).open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    return decode_queue(vault, raw)


def decode_queue(vault, raw):
    """Authenticate and decode bounded queue bytes selected by the caller."""
    require(len(MAGIC) + 28 < len(raw) <= MAX_BYTES and raw.startswith(MAGIC), "invalid queue file")
    plain = vault._open(raw[len(MAGIC):], AAD)
    state = validate(json.loads(plain))
    require(plain == canonical(state), "noncanonical queue state")
    return state, sha(raw)


def evidence(vault, ids):
    """One bounded scan of authenticated normalized records; retain only selected metadata."""
    require(len(ids) <= MAX_ITEMS and all(digest_field(mid) for mid in ids), "invalid queue selection")
    wanted = set(ids)
    rows = {}
    if not wanted:
        return rows
    for item in discovery.occurrences(vault):
        mid = item["id"]
        if mid not in wanted:
            continue
        if mid in rows:
            discovery.append_source(rows[mid], item)
        else:
            rows[mid] = {k: item[k] for k in ("id", "provider", "role", "text_sha256", "sources")}
    for item in rows.values():
        item["evidence_sha256"] = sha(canonical({k: item[k] for k in ("id", "text_sha256", "sources")}))
    return rows


def queue_view(view, state, ciphertext_sha256):
    validate(state, allow_empty_root=True)
    found = evidence(view, [x["message_id"] for x in state["items"]])
    result = []
    counts = {"current": 0, "source_set_changed": 0, "source_unavailable": 0}
    for item in state["items"]:
        live = found.get(item["message_id"])
        status = ("source_unavailable" if live is None else "current" if
                  hmac.compare_digest(live["evidence_sha256"], item["evidence_sha256"])
                  else "source_set_changed")
        counts[status] += 1
        result.append(dict(item, evidence_status=status, provider=live["provider"] if live else None,
                           current_source_count=len(live["sources"]) if live else 0,
                           implementation_status="unknown", authority="none"))
    return {"schema": "phi.remember.review-queue-view.v1", "authority": "none",
            "revision": state["revision"], "ciphertext_sha256": ciphertext_sha256,
            "previous_ciphertext_sha256": state["previous_ciphertext_sha256"],
            "counts": counts, "items": result}


def list_queue(vault, path):
    state, digest = load(vault, path)
    with vault.snapshot() as view:
        return queue_view(view, state, digest)


def plan(view, state, parent_digest, mid, action):
    """Bind an explicit disposition to the exact prior snapshot and current source set."""
    validate(state, allow_empty_root=True)
    require(digest_field(mid) and isinstance(action, str) and action in ACTIONS, "invalid queue action")
    require((state["revision"] == 0 and parent_digest is None) or
            (state["revision"] > 0 and digest_field(parent_digest)), "invalid parent digest")
    entries = {x["message_id"]: x.copy() for x in state["items"]}
    prior = entries.get(mid)
    revision = state["revision"] + 1
    require(revision <= MAX_REVISION, "queue revision limit reached")
    if action == "remove":
        require(prior is not None, "message not in queue")
        del entries[mid]
        live = None  # permit revocation even after all source copies are gone
    else:
        require(prior is not None or len(entries) < MAX_ITEMS, "queue item budget exceeded")
        live = evidence(view, [mid]).get(mid)
        require(live is not None, "message source unavailable")
        entries[mid] = {"message_id": mid, "disposition": action, "evidence_sha256": live["evidence_sha256"],
                        "decision_revision": revision}
    proposed = validate({"schema": SCHEMA, "revision": revision,
                         "previous_ciphertext_sha256": parent_digest,
                         "items": [entries[k] for k in sorted(entries)]})
    preview = {"schema": "phi.remember.review-queue-preview.v1",
               "status": "preview_only", "authority": "none",
               "message_id": mid, "action": action, "previous_disposition": prior["disposition"] if prior else None,
               "previous_ciphertext_sha256": parent_digest, "next_revision": revision,
               "next_item_count": len(entries), "current_evidence": live,
               "proposed_state_sha256": sha(canonical(proposed)),
               "implementation_status": "unknown"}
    return preview, proposed, sha(canonical(preview))


def preview_queue(vault, path, mid, action):
    state, digest = load(vault, path)
    with vault.snapshot() as view:
        preview, _, approval = plan(view, state, digest, mid, action)
    return dict(preview, approval_sha256=approval)


def save_new_encrypted(vault, out, state):
    data = MAGIC + vault._seal(canonical(validate(state)), AAD)
    require(len(data) <= MAX_BYTES, "queue byte budget exceeded")
    path = Path(out)
    require(path.parent.is_dir(), "output directory must exist")
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0), 0o600)
    try:
        with os.fdopen(fd, "wb") as target:
            target.write(data)
            target.flush()
            os.fsync(target.fileno())
    except BaseException:
        # Never modify an existing input. A process crash can still leave an incomplete new file.
        path.unlink()
        raise
    return sha(data)


def apply_queue(vault, path, out, mid, action, approval):
    state, digest = load(vault, path)
    with vault.snapshot() as view:
        _, proposed, expected = plan(view, state, digest, mid, action)
        require(digest_field(approval) and hmac.compare_digest(approval, expected),
                "queue approval does not match preview")
        out_digest = save_new_encrypted(vault, out, proposed)
    return {"status": "encrypted_queue_snapshot_created", "authority": "none",
            "revision": proposed["revision"], "item_count": len(proposed["items"]),
            "ciphertext_sha256": out_digest, "previous_ciphertext_sha256": digest,
            "implementation_status": "unknown"}
