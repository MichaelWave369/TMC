"""Cross-provider lexical concept families, with pinned human-review scope."""
from __future__ import annotations

import hmac
from itertools import combinations

from . import VERSION, capture, incubator, integrity, reconnect, review_queue
from .pilot import fresh_file

SCHEMA = "phi.remember.convergence.v1"
MIN_SHARED_TERMS = 2


def preview(vault, queue_path, queue_pin, ids):
    capture.require(isinstance(ids, (list, tuple)) and 2 <= len(ids) <= reconnect.MAX_SELECTED
                    and all(review_queue.digest_field(mid) for mid in ids)
                    and len(set(ids)) == len(ids), "select 2–9 distinct explicit message IDs")
    raw = incubator.pinned(queue_path, queue_pin, review_queue.MAX_BYTES)
    state, digest = review_queue.decode_queue(vault, raw)
    selected, eligible, _ = reconnect.selection(sorted(ids), (state, digest))
    with vault.snapshot() as view:
        found = reconnect.selected_messages(view, selected)
    return build(state, digest, selected, eligible, found)


def build(state, digest, selected, eligible, found):
    """Internal assembly from one authenticated selected-message snapshot."""
    nodes, active = [], {}
    for mid in selected:
        evidence = found.get(mid)
        entry = eligible[mid]
        if evidence is None:
            status = "source_unavailable"
        elif not hmac.compare_digest(entry["evidence_sha256"], evidence["evidence_sha256"]):
            status = "queue_source_set_changed"
        elif evidence["role"] != "user":
            status = "source_role_not_user"
        else:
            status = "current_user_source_claim"
            active[mid] = evidence
        nodes.append({"message_id": mid, "queue_disposition": entry["disposition"],
                      "source_status": status,
                      "message_evidence": {k: v for k, v in evidence.items() if k != "terms"}
                      if evidence else None, "implementation_status": "unknown", "authority": "none"})
    # Every eligible pair is examined; not a query-ranked or model-inferred relationship.
    edges = []
    neighbors = {mid: set() for mid in active}
    compared = 0
    for a, b in combinations(sorted(active), 2):
        left, right = active[a], active[b]
        if left["provider"] == right["provider"]:
            continue
        compared += 1
        overlap = len(left["terms"] & right["terms"])
        if overlap < MIN_SHARED_TERMS:
            continue
        edges.append({"a": a, "b": b, "shared_term_count": overlap,
                      "status": "candidate_lexical_relation_not_verified", "authority": "none"})
        neighbors[a].add(b)
        neighbors[b].add(a)
    # Components are review neighborhoods, never a claim of pairwise equivalence.
    families, isolated = [], []
    unseen = set(active)
    while unseen:
        root = min(unseen)
        seen, frontier = {root}, [root]
        while frontier:
            mid = frontier.pop()
            for other in sorted(neighbors[mid] - seen):
                seen.add(other)
                frontier.append(other)
        unseen.difference_update(seen)
        members = sorted(seen)
        if len(members) == 1:
            isolated.append(root)
            continue
        direct = [edge for edge in edges if edge["a"] in seen and edge["b"] in seen]
        families.append({"family_id": capture.sha(capture.canonical(members)),
                         "message_ids": members,
                         "providers": sorted({active[mid]["provider"] for mid in members}),
                         "direct_edge_count": len(direct),
                         "unlinked_pair_count": len(members)*(len(members)-1)//2 - len(direct),
                         "status": "candidate_connected_neighborhood_not_equivalence",
                         "authority": "none"})
    held = [mid for mid in selected if mid not in active]
    result = {"schema": SCHEMA, "candidate_version": VERSION, "status": "fixture_convergence_clues",
              "authority": "none", "real_data_authorization": "held",
              "queue_revision": state["revision"], "queue_ciphertext_sha256": digest,
              "queue_freshness": "operator_selected_not_independent_latest",
              "minimum_shared_distinct_terms": MIN_SHARED_TERMS,
              "compared_cross_provider_pairs": compared, "nodes": nodes, "edges": edges,
              "families": families, "isolated_message_ids": isolated, "held_message_ids": held,
              "export_eligible": not held, "implementation_status": "unknown"}
    return dict(result, approval_sha256=capture.sha(capture.canonical(result)))


def export(vault, queue_path, queue_pin, ids, out, approval):
    target = integrity.new_target(out)
    result = preview(vault, queue_path, queue_pin, ids)
    capture.require(result["export_eligible"], "held evidence cannot be exported")
    capture.require(review_queue.digest_field(approval) and
                    hmac.compare_digest(approval, result["approval_sha256"]), "convergence approval mismatch")
    raw = capture.canonical(result)
    integrity.new_target(target)
    fresh_file(target, raw)
    return {"status": "private_metadata_convergence_packet_created", "authority": "none",
            "family_count": len(result["families"]), "edge_count": len(result["edges"]),
            "packet_sha256": capture.sha(raw)}
