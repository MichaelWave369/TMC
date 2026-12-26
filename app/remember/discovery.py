"""Deterministic clues, not semantic verification or autonomous memory mutation."""
from __future__ import annotations

import re
from collections import defaultdict

from .capture import canonical, require, sha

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
    return {x for x in re.findall(r"[^\W_]+", text.casefold()) if len(x) > 1 and x not in STOP}


def iterate(vault):
    """Deduplicate identical normalized messages; keep conflicting revisions and sources."""
    unique = {}
    for bid, record in vault.records():
        for c in record["conversations"]:
            for m in c["messages"]:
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
                if mid in unique:
                    unique[mid]["sources"].append(ref)
                    continue
                unique[mid] = {"id": mid, "provider": record["provider"], "account": record["account"],
                               "conversation_id": c["id"], "title": c["title"],
                               "message_id": m["id"], "parent_id": m["parent_id"], "role": m["role"],
                               "timestamp": m["timestamp"], "model": m["model"], "text": text,
                               "text_sha256": sha(text.encode("utf-8")),
                               "sources": [ref], "evidence_status": "source_claim_not_independently_verified",
                               "authority": "none"}
    return unique.values()


def classify(text):
    return [name for name, pattern in CATEGORIES.items() if re.search(pattern, text, re.I)]


def search(vault, query, limit=20, *, provider=None, account=None, include_text=False, seeds=False):
    require(type(limit) is int and 1 <= limit <= 100, "invalid limit")
    require(isinstance(query, str) and len(query) <= 512, "query too long")
    q = terms(query)
    require(q or seeds, "query has no searchable terms")
    candidates = []
    for item in iterate(vault):
        if provider and item["provider"] != provider or account and item["account"] != account:
            continue
        cats = classify(item["text"])
        overlap = len(q & terms(item["text"] + " " + item["title"]))
        if q and not overlap:
            continue
        if seeds and not ({"idea", "unresolved", "goal"} & set(cats)):
            continue
        score = (overlap / len(q) if q else 0) + (0.25 * len({"idea", "unresolved", "goal"} & set(cats)) if seeds else 0)
        # No claim of forgotten, completed or unfinished work: these are textual clues.
        out = {k: v for k, v in item.items() if k not in ("text", "title")}
        out.update(score=round(score, 6), categories=cats,
                   implementation_status="unknown", ranking="lexical_clue_v1")
        if include_text:
            out["title"] = item["title"]
            out["text"] = item["text"]
        candidates.append(out)
    return sorted(candidates, key=lambda r: (-r["score"], r["id"]))[:limit]


def connections(vault, query, limit=20):
    """Cross-provider co-occurrence clues grounded in specific source references."""
    require(type(limit) is int and 1 <= limit <= 20, "invalid connection limit")
    matches = search(vault, query, min(100, limit * 4), include_text=True)
    edges = []
    q = terms(query)
    for i, a in enumerate(matches):
        for b in matches[i + 1:]:
            if a["provider"] == b["provider"]:
                continue
            shared = (terms(a["text"]) & terms(b["text"])) - q
            if not shared:
                continue
            edges.append({"a": a["id"], "b": b["id"], "a_sources": a["sources"],
                          "b_sources": b["sources"], "shared_term_count": len(shared),
                          "status": "candidate_relation_not_verified", "authority": "none"})
    return sorted(edges, key=lambda e: (-e["shared_term_count"], e["a"], e["b"]))[:limit]


def context_preview(vault, ids, *, recipient):
    require(isinstance(recipient, str) and 0 < len(recipient) <= 128, "recipient required")
    require(0 < len(ids) <= 9 and len(ids) == len(set(ids)), "select 1–9 unique message IDs")
    by_id = {m["id"]: m for m in iterate(vault)}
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
