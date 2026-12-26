"""Deterministic clues, not semantic verification or autonomous memory mutation."""
from __future__ import annotations

import heapq
import re

# Research bounds for retained metadata and traversal. Fail rather than return a partial ranking.
MAX_SCAN_OCCURRENCES = 1_000_000
MAX_UNIQUE_IDS = 500_000
MAX_SOURCE_REFS = 128

from .capture import ROLES, canonical, require, sha

STOP = set("a an and are as at be been by for from has have i in is it me my of on or our that the their this to was we were what will with would you your".split())
CATEGORIES = {
    "idea": r"\b(what if|idea|could we|we could)\b",
    "decision": r"\b(decided|approved|we will|agreed)\b",
    "unresolved": r"\b(todo|not yet|need to|should|unfinished|blocked|held|eventually)\b",
    "equation": r"[=∑⊂∫]|\\(?:frac|sum|sqrt)\b",
    "code": r"```|\b(def |class |function )",
    "question": r"\?",
    "evidence": r"\b(test|receipt|evidence|benchmark|verified)\b",
    "goal": r"\b(goal|mission|objective|milestone)\b",
    "revision": r"\b(revise|supersede|instead|replace|previously)\b",
}


def terms(text):
    return {m.group() for m in re.finditer(r"[^\W_]+", text.casefold())
            if len(m.group()) > 1 and m.group() not in STOP}


def occurrences(vault, *, provider=None, account=None, role=None, include_format=False):
    """Yield authenticated-record message occurrences in the existing source order.

    This does not verify the original source or whole stream; use vault.verify().
    Current record and current occurrence are the only unranked plaintext retained.
    """
    scanned = 0
    for bid, record in vault.records():
        if provider and record["provider"] != provider or account and record["account"] != account:
            continue
        for c in record["conversations"]:
            for m in c["messages"]:
                scanned += 1
                require(scanned <= MAX_SCAN_OCCURRENCES, "retrieval scan budget exceeded")
                if role and m["role"] != role:
                    continue
                text = "\n".join(m["parts"])
                if not text.strip():
                    continue
                identity = [record["provider"], record["account"], c["id"], m["id"],
                            m["parent_id"], m["role"], m["timestamp"], m["model"], m["parts"]]
                mid = sha(canonical(identity))
                ref = {"batch_id": bid, "source_sha256": record["source_sha256"],
                       "source_pointer": m["source_pointer"]}
                if "stream" in record:
                    info = record["stream"]
                    pointer = m["source_pointer"]
                    ref["stream"] = {"id": info["id"], "source_sha256": info["source_sha256"],
                                     "segment_index": info["item"]["index"],
                                     "byte_offset": info["item"]["offset"],
                                     "original_pointer": [info["item"]["conversation_offset"] + pointer[0],
                                                          *pointer[1:]]}
                yield {"id": mid, "provider": record["provider"], "account": record["account"],
                       "conversation_id": c["id"], "title": c["title"],
                       "message_id": m["id"], "parent_id": m["parent_id"], "role": m["role"],
                       "timestamp": m["timestamp"], "model": m["model"], "text": text,
                       "text_sha256": sha(text.encode("utf-8")),
                       "sources": [ref], "evidence_status": "source_claim_not_independently_verified",
                       "authority": "none", **({"source_format": record["format"]} if include_format else {})}


def append_source(item, duplicate):
    require(len(item["sources"]) < MAX_SOURCE_REFS, "retrieval source-reference budget exceeded")
    item["sources"].extend(duplicate["sources"])


def iterate(vault):
    """Legacy materializing helper, not used by the bounded CLI retrieval paths."""
    unique = {}
    for item in occurrences(vault):
        mid = item["id"]
        if mid in unique:
            append_source(unique[mid], item)
        else:
            require(len(unique) < MAX_UNIQUE_IDS, "retrieval identity budget exceeded")
            unique[mid] = item
    return unique.values()


def classify(text):
    return [name for name, pattern in CATEGORIES.items() if re.search(pattern, text, re.I)]


def search(vault, query, limit=20, *, provider=None, account=None, role=None, category=None,
           include_text=False, seeds=False):
    require(type(limit) is int and 1 <= limit <= 100, "invalid limit")
    require(isinstance(query, str) and len(query) <= 512, "query too long")
    require(role is None or isinstance(role, str) and role in ROLES, "invalid role filter")
    require(category is None or isinstance(category, str) and category in CATEGORIES, "invalid category filter")
    role = "user" if role == "human" else role
    q = terms(query)
    require(q or seeds, "query has no searchable terms")
    # First occurrence determines the title and score, as in lexical_clue_v1.
    # Keep only compact binary digests for already-considered identities.
    seen = set()
    heap = []
    winners = {}
    for item in occurrences(vault, provider=provider, account=account, role=role):
        mid = item["id"]
        key = bytes.fromhex(mid)
        if key in seen:
            if mid in winners:
                append_source(winners[mid], item)
            continue
        require(len(seen) < MAX_UNIQUE_IDS, "retrieval identity budget exceeded")
        seen.add(key)
        cats = classify(item["text"])
        if category and category not in cats:
            continue
        overlap = len(q & terms(item["text"] + " " + item["title"]))
        if q and not overlap:
            continue
        if seeds and not ({"idea", "unresolved", "goal"} & set(cats)):
            continue
        score = round((overlap / len(q) if q else 0) +
                      (0.25 * len({"idea", "unresolved", "goal"} & set(cats)) if seeds else 0), 6)
        rank = (score, -int(mid, 16))  # worst retained result sorts first
        if len(heap) == limit and rank <= heap[0][0]:
            continue
        out = {k: v for k, v in item.items() if k not in ("text", "title")}
        out.update(score=score, categories=cats,
                   implementation_status="unknown", ranking="lexical_clue_v1")
        if include_text:
            out["title"] = item["title"]
            out["text"] = item["text"]
        if len(heap) == limit:
            _, evicted = heapq.heapreplace(heap, (rank, mid))
            del winners[evicted]
        else:
            heapq.heappush(heap, (rank, mid))
        winners[mid] = out
    return sorted(winners.values(), key=lambda r: (-r["score"], r["id"]))


def connections(vault, query, limit=20):
    """Cross-provider co-occurrence clues grounded in specific source references."""
    require(type(limit) is int and 1 <= limit <= 20, "invalid connection limit")
    matches = search(vault, query, min(100, limit * 4), include_text=True)
    q = terms(query)
    # Tokenize each retained message once, not for every pair.
    term_sets = [terms(m.pop("text")) - q for m in matches]
    def candidates():
        for i, a in enumerate(matches):
            for j in range(i + 1, len(matches)):
                b = matches[j]
                if a["provider"] == b["provider"]:
                    continue
                shared_count = len(term_sets[i] & term_sets[j])
                if not shared_count:
                    continue
                yield {"a": a["id"], "b": b["id"], "a_sources": a["sources"],
                       "b_sources": b["sources"], "shared_term_count": shared_count,
                       "status": "candidate_relation_not_verified", "authority": "none"}
    return heapq.nsmallest(limit, candidates(),
                           key=lambda e: (-e["shared_term_count"], e["a"], e["b"]))


def context_preview(vault, ids, *, recipient):
    require(isinstance(recipient, str) and 0 < len(recipient) <= 128, "recipient required")
    require(0 < len(ids) <= 9 and len(ids) == len(set(ids)), "select 1–9 unique message IDs")
    # Retain only selected IDs, but scan completely to include all source references.
    wanted = set(ids)
    by_id = {}
    for item in occurrences(vault):
        mid = item["id"]
        if mid not in wanted:
            continue
        if mid in by_id:
            append_source(by_id[mid], item)
        else:
            by_id[mid] = item
    require(all(mid in by_id for mid in ids), "unknown or withdrawn message")
    entries = []
    remaining = 8192
    for mid in ids:
        m = by_id[mid]
        excerpt = m["text"][:min(2048, remaining)]
        require(excerpt, "context budget exhausted")
        remaining -= len(excerpt)
        entries.append({k: m[k] for k in ("id", "provider", "account", "role", "timestamp", "sources", "text_sha256")} |
                       {"excerpt": excerpt, "truncated": len(excerpt) != len(m["text"])})
    packet = {"schema": "phi.remember.context-preview.v1", "recipient": recipient,
              "authority": "none", "retention": "operator_preview_only",
              "evidence_status": "untrusted_source_data", "entries": entries}
    return packet, sha(canonical(packet))
