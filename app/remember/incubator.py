"""Explicit local idea planning packets; never a task, action or project claim."""
from __future__ import annotations

import hmac

from . import VERSION, capture, integrity, reconnect, review_queue
from .export_review import read_fixture
from .pilot import fresh_file

SCHEMA = "phi.remember.idea-incubator.v1"


def pinned(path, digest, limit):
    capture.require(review_queue.digest_field(digest), "independent digest required")
    raw = read_fixture(integrity.local_path(path), limit=limit)
    capture.require(hmac.compare_digest(capture.sha(raw), digest), "selected input digest mismatch")
    return raw


def preview(vault, queue_path, queue_pin, catalog_path, catalog_pin, ids, *, limit=3):
    capture.require(isinstance(ids, (list, tuple)) and 1 <= len(ids) <= reconnect.MAX_SELECTED
                    and all(review_queue.digest_field(mid) for mid in ids)
                    and len(set(ids)) == len(ids), "select 1–9 distinct explicit message IDs")
    state, digest = review_queue.decode_queue(vault, pinned(queue_path, queue_pin, review_queue.MAX_BYTES))
    catalog = reconnect.parse_catalog(pinned(catalog_path, catalog_pin, reconnect.MAX_CATALOG_BYTES))
    with vault.snapshot() as view:
        result = reconnect.reconnect(view, catalog, sorted(ids), queue=(state, digest), limit=limit)
    cards = []
    for row in result["messages"]:
        evidence = row["message_evidence"]
        if row["status"] != "candidate_matching":
            stage, next_review = "held", "recheck_source_and_review_queue"
        elif evidence["role"] != "user":
            stage, next_review = "held", "source_role_not_user"
        elif row["candidates"]:
            stage, next_review = "review_repository_clues", "human_verify_repository_evidence"
        else:
            stage, next_review = "research_needed", "human_research_scope_without_assuming_new_repo"
        held = stage == "held"
        cards.append({"message_id": row["message_id"], "message_evidence": evidence,
                      "queue_disposition": row["queue_disposition"], "source_status": row["status"],
                      "stage": stage, "next_review": next_review,
                      "repository_candidates": [] if held else row["candidates"],
                      "matching_repositories": None if held else row["matching_repositories"],
                      "omitted": None if held else row["omitted"],
                      "implementation_status": "unknown", "authority": "none"})
    plan = {"schema": SCHEMA, "candidate_version": VERSION, "authority": "none",
            "status": "fixture_planning_only", "real_data_authorization": "held",
            "queue_revision": state["revision"], "queue_ciphertext_sha256": digest,
            "queue_freshness": "operator_selected_not_independent_latest",
            "catalog": result["catalog"], "limit_per_message": limit,
            "export_eligible": all(c["stage"] != "held" for c in cards),
            "cards": cards, "implementation_status": "unknown"}
    return dict(plan, approval_sha256=capture.sha(capture.canonical(plan)))


def export(vault, queue_path, queue_pin, catalog_path, catalog_pin, ids, out, approval, *, limit=3):
    target = integrity.new_target(out)
    plan = preview(vault, queue_path, queue_pin, catalog_path, catalog_pin, ids, limit=limit)
    capture.require(plan["export_eligible"], "held evidence cannot be exported")
    capture.require(review_queue.digest_field(approval) and
                    hmac.compare_digest(approval, plan["approval_sha256"]), "planning approval mismatch")
    raw = capture.canonical(plan)
    integrity.new_target(target)
    fresh_file(target, raw)
    return {"status": "private_metadata_planning_packet_created", "authority": "none",
            "card_count": len(plan["cards"]), "packet_sha256": capture.sha(raw)}
