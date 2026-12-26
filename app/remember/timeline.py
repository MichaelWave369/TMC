"""Source-claimed chronology, not verified history or an implementation ledger."""
from __future__ import annotations

import heapq
import re
from datetime import date, datetime, timezone, timedelta

from . import discovery
from .capture import PROVIDERS, ROLES, require

SCHEMA = "phi.remember.timeline.v1"
SEED_CATEGORIES = frozenset({"idea", "unresolved", "goal"})
# No timezone inference, local clock, locale-dependent dates, or numeric-unit guessing.
OFFSET_STAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-9]{2})")
DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


def date_bound(value):
    if value is None:
        return None
    require(isinstance(value, str) and DAY.fullmatch(value), "expected UTC date YYYY-MM-DD")
    return date.fromisoformat(value)


def interpret_timestamp(value, source_format):
    """Return a UTC instant (microsecond resolution) and the specific interpretation basis.

    Numeric ChatGPT create_time seconds are supported only for the authored native-format
    fixture adapter. Generic/portable numeric units are not defined. Preserve raw values.
    """
    if value is None:
        return None, "missing"
    try:
        if type(value) in (int, float):
            if source_format != "chatgpt":
                return None, "numeric_unit_unknown"
            return EPOCH + timedelta(seconds=value), "chatgpt_fixture_epoch_seconds"
        if not isinstance(value, str) or not OFFSET_STAMP.fullmatch(value):
            return None, "unsupported_timestamp"
        if value.endswith("-00:00"):
            return None, "unknown_offset"
        if value[-1] != "Z":
            # datetime.fromisoformat can normalize out-of-range offset minutes.
            if int(value[-5:-3]) >= 24 or int(value[-2:]) >= 60:
                return None, "invalid_timestamp"
        instant = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return instant.astimezone(timezone.utc), "explicit_offset"
    except (ValueError, OverflowError, TypeError):
        return None, "invalid_timestamp"


def micros(instant):
    delta = instant - EPOCH
    return (delta.days * 86400 + delta.seconds) * 1000000 + delta.microseconds


def retain(heap, winners, rank, item, limit):
    if len(heap) == limit and rank <= heap[0][0]:
        return
    mid = item["id"]
    if len(heap) == limit:
        _, evicted = heapq.heapreplace(heap, (rank, mid))
        del winners[evicted]
    else:
        heapq.heappush(heap, (rank, mid))
    winners[mid] = item


def timeline(vault, query="", limit=30, *, provider=None, account=None, role="user",
             category="seed", since=None, until=None, order="newest", unplaced_limit=30):
    """Scan the scoped archive for bounded chronological candidates, independently of top-K score.

    Date filters are inclusive UTC days. Unplaced matches are never assigned a date
    or silently excluded by a date filter; they have independent counts and limit.
    """
    require(type(limit) is int and 1 <= limit <= 100, "invalid timeline limit")
    require(type(unplaced_limit) is int and 1 <= unplaced_limit <= 100, "invalid unplaced limit")
    require(isinstance(query, str) and len(query) <= 512, "invalid timeline query")
    require(provider is None or isinstance(provider, str) and provider in PROVIDERS, "invalid provider")
    require(account is None or isinstance(account, str) and 0 < len(account) <= 1024, "invalid account")
    require(role is None or isinstance(role, str) and role in ROLES, "invalid role")
    require(category in ("seed", "any") or isinstance(category, str) and category in discovery.CATEGORIES,
            "invalid category")
    require(order in ("newest", "oldest"), "invalid chronology order")
    role = "user" if role == "human" else role
    start, end = date_bound(since), date_bound(until)
    require(start is None or end is None or start <= end, "reversed date range")
    q = discovery.terms(query)
    require(not query.strip() or q, "query has no searchable terms")

    seen = set()
    dated_heap, unplaced_heap = [], []
    dated, unplaced = {}, {}
    counts = {"matching_unique": 0, "dated_in_range": 0, "dated_outside_range": 0, "unplaced": 0}
    reasons = {}
    for item in discovery.occurrences(vault, provider=provider, account=account, role=role,
                                      include_format=True):
        mid = item["id"]
        digest = bytes.fromhex(mid)
        if digest in seen:
            if mid in dated:
                discovery.append_source(dated[mid], item)
            elif mid in unplaced:
                discovery.append_source(unplaced[mid], item)
            continue
        require(len(seen) < discovery.MAX_UNIQUE_IDS, "timeline identity budget exceeded")
        seen.add(digest)
        cats = discovery.classify(item["text"])
        if category == "seed" and not SEED_CATEGORIES.intersection(cats):
            continue
        if category not in ("seed", "any") and category not in cats:
            continue
        if q and not (q & discovery.terms(item["title"] + " " + item["text"])):
            continue
        counts["matching_unique"] += 1
        instant, basis = interpret_timestamp(item["timestamp"], item["source_format"])
        if instant is not None and (start and instant.date() < start or end and instant.date() > end):
            counts["dated_outside_range"] += 1
            continue
        # Never serialize raw transcript, title, or inferred implementation status.
        out = {k: v for k, v in item.items() if k not in ("text", "title")}
        out.update(categories=cats, timestamp_basis=basis,
                   timestamp_utc=instant.isoformat(timespec="microseconds").replace("+00:00", "Z")
                   if instant is not None else None,
                   implementation_status="unknown", review_status="candidate_not_reviewed")
        tie = -int(mid, 16)
        if instant is None:
            counts["unplaced"] += 1
            reasons[basis] = reasons.get(basis, 0) + 1
            retain(unplaced_heap, unplaced, (tie,), out, unplaced_limit)
        else:
            counts["dated_in_range"] += 1
            rank = micros(instant) * (1 if order == "newest" else -1)
            retain(dated_heap, dated, (rank, tie), out, limit)

    def ordered(heap, winners):
        return [winners[mid] for _, mid in sorted(heap, reverse=True)]

    return {"schema": SCHEMA, "authority": "none", "status": "source_claimed_candidate_chronology",
            "scope": {"provider": provider, "account": account, "role": role, "category": category,
                      "query_applied": bool(q), "since_utc_day": since, "until_utc_day": until,
                      "order": order, "limit": limit, "unplaced_limit": unplaced_limit},
            "counts": counts, "unplaced_reasons": reasons,
            "omitted": {"dated": counts["dated_in_range"] - len(dated),
                        "unplaced": counts["unplaced"] - len(unplaced)},
            "dated": ordered(dated_heap, dated), "unplaced": ordered(unplaced_heap, unplaced)}
