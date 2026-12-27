"""Source-claimed concept chronology, never evidence of causal influence."""
from __future__ import annotations

import hmac

from . import VERSION, capture, convergence, incubator, integrity, reconnect, review_queue
from .pilot import fresh_file

SCHEMA = "phi.remember.lineage.v1"


def chronology(claims):
    """Only unanimous placeable source-occurrence interpretations establish a time."""
    instants = {claim["timestamp_utc"] for claim in claims}
    if len(instants) == 1 and None not in instants:
        return next(iter(instants)), "all_source_interpretations_agree"
    if instants == {None}:
        return None, "no_placeable_source_timestamp"
    return None, "source_timestamp_interpretation_conflict"


def ordered(ids, dates):
    """Groups simultaneous UTC instants; stable IDs are not chronology."""
    groups, unplaced = {}, []
    for mid in sorted(ids):
        instant = dates[mid]
        if instant is None:
            unplaced.append(mid)
        else:
            groups.setdefault(instant, []).append(mid)
    dated = [{"timestamp_utc": instant, "message_ids": groups[instant]} for instant in sorted(groups)]
    return {"dated_groups": dated, "unplaced_message_ids": unplaced,
            "earliest_selected_dated_group": dated[0] if dated else None}


def preview(vault, queue_path, queue_pin, ids, catalog_path=None, catalog_pin=None):
    capture.require(isinstance(ids, (list, tuple)) and 2 <= len(ids) <= reconnect.MAX_SELECTED
                    and all(review_queue.digest_field(mid) for mid in ids)
                    and len(set(ids)) == len(ids), "select 2–9 distinct explicit message IDs")
    capture.require((catalog_path is None) == (catalog_pin is None), "catalog and pin must be selected together")
    raw = incubator.pinned(queue_path, queue_pin, review_queue.MAX_BYTES)
    state, digest = review_queue.decode_queue(vault, raw)
    catalog = (reconnect.parse_catalog(incubator.pinned(catalog_path, catalog_pin, reconnect.MAX_CATALOG_BYTES))
               if catalog_path is not None else None)
    selected, eligible, _ = reconnect.selection(sorted(ids), (state, digest))
    with vault.snapshot() as view:
        found = reconnect.selected_messages(view, selected, include_chronology=True)
    graph = convergence.build(state, digest, selected, eligible,
                              {mid: {k: v for k, v in row.items() if k != "chronology"}
                               for mid, row in found.items()})
    held = set(graph["held_message_ids"])
    dates, nodes = {}, []
    for node in graph["nodes"]:
        mid = node["message_id"]
        row = found.get(mid)
        if mid in held:
            nodes.append(dict(node, timestamp_utc=None, timestamp_status="held_not_placed",
                              source_timestamp_claims=[], repository_candidates=[], matching_repositories=None))
            continue
        instant, status = chronology(row["chronology"])
        dates[mid] = instant
        matches, count = reconnect.best_matches(row["terms"], catalog, 3) if catalog else ([], None)
        nodes.append(dict(node, timestamp_utc=instant, timestamp_status=status,
                          source_timestamp_claims=row["chronology"], repository_candidates=matches,
                          matching_repositories=count))
    edges = []
    for edge in graph["edges"]:
        a, b = edge["a"], edge["b"]
        left, right = dates[a], dates[b]
        order = ("unplaced_endpoint" if left is None or right is None else
                 "same_source_claimed_instant" if left == right else
                 "a_earlier_source_claim" if left < right else "b_earlier_source_claim")
        edges.append(dict(edge, timestamp_order=order, influence_status="unknown"))
    families = [dict(family, **ordered(family["message_ids"], dates)) for family in graph["families"]]
    result = {"schema": SCHEMA, "candidate_version": VERSION, "status": "fixture_source_claimed_lineage",
              "authority": "none", "real_data_authorization": "held",
              "queue_revision": state["revision"], "queue_ciphertext_sha256": digest,
              "queue_freshness": graph["queue_freshness"],
              "convergence_preview_sha256": graph["approval_sha256"],
              "catalog": reconnect.inspect_catalog(catalog) if catalog else None,
              "repository_limit_per_message": 3 if catalog else None,
              "nodes": nodes, "direct_edges": edges, "families": families,
              "isolated_message_ids": graph["isolated_message_ids"], "held_message_ids": graph["held_message_ids"],
              "chronology": ordered(dates, dates), "export_eligible": graph["export_eligible"],
              "origin_status": "unknown", "influence_status": "unknown", "implementation_status": "unknown"}
    return dict(result, approval_sha256=capture.sha(capture.canonical(result)))


def export(vault, queue_path, queue_pin, ids, out, approval, catalog_path=None, catalog_pin=None):
    target = integrity.new_target(out)
    result = preview(vault, queue_path, queue_pin, ids, catalog_path, catalog_pin)
    capture.require(result["export_eligible"], "held evidence cannot be exported")
    capture.require(review_queue.digest_field(approval) and
                    hmac.compare_digest(approval, result["approval_sha256"]), "lineage approval mismatch")
    raw = capture.canonical(result)
    integrity.new_target(target)
    fresh_file(target, raw)
    return {"status": "private_metadata_lineage_created", "authority": "none",
            "node_count": len(result["nodes"]), "packet_sha256": capture.sha(raw)}
