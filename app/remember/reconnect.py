"""Offline, deterministic repository correspondence clues; never a task or proof."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from . import discovery
from .capture import canonical, require, sha
from .review_queue import digest_field, validate as validate_queue

CATALOG_SCHEMA = "phi.remember.repository-catalog.v1"
RESULT_SCHEMA = "phi.remember.repository-correspondence.v1"
MAX_CATALOG_BYTES = 8 * 1024 * 1024
MAX_DOC_BYTES = 128 * 1024
MAX_DOCS = 1024
MAX_REPOSITORIES = 512
MAX_LINES = 40_000
MAX_LINE_BYTES = 4096
MAX_SELECTED = 9
MAX_MATCHES = 20
REPO = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,99}/[A-Za-z0-9_.-]{1,100}")
COMMIT = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
# Reduce common conversation boilerplate; this is not a semantic model or calibrated confidence.
BOILERPLATE = frozenset("if idea ideas build building could should need want make made new project projects "
                        "test tests testing goal goals objective system systems repo repository repositories "
                        "code work working thing things use using create created possible synthetic fixture "
                        "invented example examples can please just also now then how why when".split())
ELIGIBLE = frozenset({"shortlist", "revisit"})


@dataclass(frozen=True)
class EvidenceLine:
    number: int
    sha256: str
    terms: frozenset


@dataclass(frozen=True)
class Document:
    repository: str
    commit: str
    path: str
    content_sha256: str
    lines: tuple


@dataclass(frozen=True)
class Catalog:
    sha256: str
    documents: tuple
    repositories: int
    lines: int


def clue_terms(text):
    return frozenset(discovery.terms(text) - BOILERPLATE)


def unique_pairs(pairs):
    out = {}
    for key, value in pairs:
        require(key not in out, "duplicate catalog key")
        out[key] = value
    return out


def bad_constant(_):
    raise ValueError("nonfinite catalog number")


def relative_path(value):
    # Labels only; never used to open a filesystem path or URL.
    return (isinstance(value, str) and 0 < len(value) <= 512 and
            not any(ord(c) < 32 or ord(c) == 127 or c in "\\:" for c in value) and
            not any(p in ("", ".", "..") for p in value.split("/")))


def parse_catalog(raw):
    require(isinstance(raw, bytes) and 0 < len(raw) <= MAX_CATALOG_BYTES, "invalid catalog byte size")
    obj = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_pairs, parse_constant=bad_constant)
    require(isinstance(obj, dict) and set(obj) == {"schema", "documents"} and
            obj["schema"] == CATALOG_SCHEMA, "invalid repository catalog schema")
    rows = obj["documents"]
    require(isinstance(rows, list) and 0 < len(rows) <= MAX_DOCS, "invalid document count")
    docs, repositories, keys = [], {}, set()
    count = 0
    for row in rows:
        require(isinstance(row, dict) and set(row) == {"repository", "commit", "path",
                "content", "content_sha256"}, "invalid repository evidence document")
        repo, commit, path, content = (row[k] for k in ("repository", "commit", "path", "content"))
        require(isinstance(repo, str) and REPO.fullmatch(repo) and repo.split("/")[1] not in (".", ".."),
                "invalid repository label")
        require(isinstance(commit, str) and COMMIT.fullmatch(commit), "full commit identifier required")
        require(relative_path(path), "invalid repository-relative path label")
        path.encode("utf-8")  # reject lone surrogates in evidence labels
        require(isinstance(content, str) and "\x00" not in content, "invalid document text")
        raw_text = content.encode("utf-8")
        require(0 < len(raw_text) <= MAX_DOC_BYTES, "document byte budget exceeded")
        require(digest_field(row["content_sha256"]) and sha(raw_text) == row["content_sha256"],
                "document content digest mismatch")
        key = repo.casefold()
        require(key not in repositories or repositories[key] == (repo, commit),
                "catalog must select one exact label and commit per repository")
        repositories[key] = (repo, commit)
        require(len(repositories) <= MAX_REPOSITORIES, "repository count budget exceeded")
        require((key, path) not in keys, "duplicate repository path")
        keys.add((key, path))
        # LF-delimited exact byte spans, including terminating LF when present.
        parts = raw_text.split(b"\n")
        lines = []
        for i, part in enumerate(parts, 1):
            if i == len(parts) and not part:
                break
            exact = part + (b"\n" if i < len(parts) else b"")
            count += 1
            require(count <= MAX_LINES and len(exact) <= MAX_LINE_BYTES, "catalog line budget exceeded")
            terms = clue_terms(part.decode("utf-8"))
            if terms:
                lines.append(EvidenceLine(i, sha(exact), terms))
        docs.append(Document(repo, commit, path, row["content_sha256"], tuple(lines)))
    docs.sort(key=lambda d: (d.repository.casefold(), d.path))
    return Catalog(sha(raw), tuple(docs), len(repositories), count)


def load_catalog(path):
    # Exactly one explicitly selected local JSON file; no filesystem walk or repository command.
    with Path(path).open("rb") as stream:
        raw = stream.read(MAX_CATALOG_BYTES + 1)
    return parse_catalog(raw)


def inspect_catalog(catalog):
    return {"schema": CATALOG_SCHEMA, "catalog_sha256": catalog.sha256,
            "repositories": catalog.repositories, "documents": len(catalog.documents),
            "lines": catalog.lines, "status": "local_hash_consistency_only",
            "commit_provenance": "operator_claim_not_verified", "authority": "none"}


def selection(ids, queue):
    ids = list(ids or [])
    require(len(ids) == len(set(ids)) and all(digest_field(mid) for mid in ids), "invalid message selection")
    if queue is None:
        require(0 < len(ids) <= MAX_SELECTED, "select 1–9 explicit message IDs")
        return ids, {}, None
    state, queue_digest = queue
    validate_queue(state)
    require(digest_field(queue_digest), "invalid queue snapshot hash")
    eligible = {x["message_id"]: x for x in state["items"] if x["disposition"] in ELIGIBLE}
    if not ids:
        ids = sorted(eligible)
    require(len(ids) <= MAX_SELECTED and all(mid in eligible for mid in ids),
            "select up to nine shortlisted or revisit queue entries")
    return ids, eligible, queue_digest


def selected_messages(view, ids, *, include_chronology=False):
    wanted, rows = set(ids), {}
    if not wanted:
        return rows
    for row in discovery.occurrences(view, include_format=include_chronology):
        mid = row["id"]
        if mid not in wanted:
            continue
        if mid in rows:
            discovery.append_source(rows[mid], row)
        else:
            rows[mid] = {k: row[k] for k in ("id", "provider", "role", "text_sha256", "sources")}
            rows[mid]["terms"] = clue_terms(row["text"])
        if include_chronology:
            from .timeline import interpret_timestamp
            instant, basis = interpret_timestamp(row["timestamp"], row["source_format"])
            rows[mid].setdefault("chronology", []).append({
                "source_index": len(rows[mid]["sources"]) - 1,
                "timestamp_basis": basis,
                "timestamp_utc": instant.isoformat(timespec="microseconds").replace("+00:00", "Z")
                if instant is not None else None})
    for row in rows.values():
        row["evidence_sha256"] = sha(canonical({k: row[k] for k in ("id", "text_sha256", "sources")}))
    return rows


def best_matches(terms, catalog, limit):
    best = {}
    for doc in catalog.documents:
        name = doc.repository.split("/")[1].casefold()
        # Only whole alphanumeric name tokens give a bonus, never a name-only match.
        mentioned = len(name) >= 5 and name.isalnum() and name in terms
        for line in doc.lines:
            overlap = len(terms & line.terms)
            if overlap < 2:
                continue
            rank = (-int(mentioned), -overlap, doc.repository.casefold(), doc.path, line.number)
            key = doc.repository.casefold()
            if key in best and rank >= best[key][0]:
                continue
            best[key] = (rank, {"repository": doc.repository, "commit_claim": doc.commit,
                "path": doc.path, "document_sha256": doc.content_sha256,
                "line_number": line.number, "line_sha256": line.sha256,
                "shared_term_count": overlap, "repository_name_token_match": bool(mentioned),
                "status": "candidate_correspondence_not_verified", "implementation_status": "unknown",
                "authority": "none"})
    ordered = sorted(best.values(), key=lambda v: v[0])
    return [item for _, item in ordered[:limit]], len(ordered)


def reconnect(view, catalog, ids=None, *, queue=None, limit=9):
    require(type(limit) is int and 1 <= limit <= MAX_MATCHES, "invalid correspondence limit")
    ids, eligible, queue_digest = selection(ids, queue)
    found = selected_messages(view, ids)
    results = []
    for mid in ids:
        row, entry = found.get(mid), eligible.get(mid)
        status = ("source_unavailable" if row is None else
                  "queue_source_set_changed" if entry and entry["evidence_sha256"] != row["evidence_sha256"]
                  else "candidate_matching")
        matches, count = best_matches(row["terms"], catalog, limit) if status == "candidate_matching" else ([], 0)
        evidence = {k: v for k, v in row.items() if k != "terms"} if row else None
        results.append({"message_id": mid, "message_evidence": evidence,
                        "queue_disposition": entry["disposition"] if entry else None,
                        "status": status, "matching_repositories": count, "omitted": count - len(matches),
                        "candidates": matches, "implementation_status": "unknown", "authority": "none"})
    return {"schema": RESULT_SCHEMA, "status": "candidate_correspondences_only", "authority": "none",
            "catalog": inspect_catalog(catalog), "queue_ciphertext_sha256": queue_digest,
            "limit_per_message": limit, "messages": results}
