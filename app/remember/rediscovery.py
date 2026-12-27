"""Queryless, provider-balanced oldest-first fixture clues; never automatic decisions."""
from __future__ import annotations

import hmac

from . import VERSION, capture, discovery, integrity, review_queue, timeline
from .export_review import read_fixture

SCHEMA = "phi.remember.rediscovery-feed.v1"
MAX_PER_PROVIDER = 9
EXCERPT_CHARS = 240


def feed(view, state, queue_digest, *, limit=3, include_excerpts=False):
    capture.require(type(limit) is int and 1 <= limit <= MAX_PER_PROVIDER,
                    "invalid per-provider lane limit")
    capture.require(type(include_excerpts) is bool, "invalid excerpt option")
    review_queue.validate(state, allow_empty_root=True)
    capture.require((state["revision"] == 0 and queue_digest is None) or
                    (state["revision"] > 0 and review_queue.digest_field(queue_digest)),
                    "invalid queue scope")
    reviewed = {row["message_id"] for row in state["items"]}
    seen = set()
    groups = {}
    for item in discovery.occurrences(view, role="user", include_format=True):
        mid = item["id"]
        provider = item["provider"]
        key = bytes.fromhex(mid)
        if key in seen:
            group = groups.get(provider)
            if group:
                for lane in ("dated", "unplaced"):
                    if mid in group[lane][1]:
                        discovery.append_source(group[lane][1][mid], item)
            continue
        capture.require(len(seen) < discovery.MAX_UNIQUE_IDS, "rediscovery identity budget exceeded")
        seen.add(key)
        cats = discovery.classify(item["text"])
        if not timeline.SEED_CATEGORIES.intersection(cats):
            continue
        group = groups.setdefault(provider, {"counts": {"matching_unique": 0, "excluded_by_queue": 0,
                                                        "dated": 0, "unplaced": 0},
                                             "dated": ([], {}), "unplaced": ([], {})})
        group["counts"]["matching_unique"] += 1
        if mid in reviewed:
            group["counts"]["excluded_by_queue"] += 1
            continue
        instant, basis = timeline.interpret_timestamp(item["timestamp"], item["source_format"])
        lane = "dated" if instant is not None else "unplaced"
        group["counts"][lane] += 1
        out = {k: item[k] for k in ("id", "provider", "role", "text_sha256", "sources",
                                    "evidence_status", "authority")}
        out.update(categories=cats, timestamp_basis=basis,
                   timestamp_utc=instant.isoformat(timespec="microseconds").replace("+00:00", "Z")
                   if instant is not None else None, implementation_status="unknown",
                   review_status="not_in_selected_queue" if queue_digest else "queue_not_selected")
        if include_excerpts:
            out.update(excerpt=item["text"][:EXCERPT_CHARS],
                       excerpt_truncated=len(item["text"]) > EXCERPT_CHARS)
        rank = (-timeline.micros(instant), -int(mid, 16)) if instant is not None else (-int(mid, 16),)
        timeline.retain(*group[lane], rank, out, limit)
    rows = []
    for provider, group in sorted(groups.items()):
        row = {"provider": provider, "counts": group["counts"]}
        for lane in ("dated", "unplaced"):
            heap, winners = group[lane]
            row[lane] = [winners[mid] for _, mid in sorted(heap, reverse=True)]
        row["omitted"] = {lane: group["counts"][lane] - len(row[lane]) for lane in ("dated", "unplaced")}
        rows.append(row)
    return {"schema": SCHEMA, "candidate_version": VERSION, "status": "fixture_rediscovery_clues",
            "authority": "none", "real_data_authorization": "held", "role": "user",
            "selection": "oldest_source_claimed_first_per_provider_undated_separate",
            "per_provider_per_lane": limit, "include_excerpts": include_excerpts,
            "queue_ciphertext_sha256": queue_digest, "queue_revision": state["revision"],
            "queue_freshness": "operator_selected_not_independent_latest" if queue_digest else "not_selected",
            "providers": rows, "implementation_status": "unknown"}


def rediscover(vault, queue_path=None, expected_queue_sha256=None, *, limit=3, include_excerpts=False):
    capture.require((queue_path is None and expected_queue_sha256 is None) or
                    (queue_path is not None and review_queue.digest_field(expected_queue_sha256)),
                    "select queue and independently retained digest together")
    if queue_path is None:
        state, digest = review_queue.empty_state(), None
    else:
        raw = read_fixture(integrity.local_path(queue_path), limit=review_queue.MAX_BYTES)
        capture.require(hmac.compare_digest(capture.sha(raw), expected_queue_sha256), "queue digest mismatch")
        state, digest = review_queue.decode_queue(vault, raw)
    with vault.snapshot() as view:
        return feed(view, state, digest, limit=limit, include_excerpts=include_excerpts)
