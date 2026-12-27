"""Bounded mixed-provider fixture review and approved import preparation."""
from __future__ import annotations

import json
import re

from . import VERSION, capture, integrity, reconnect, export_review
from .repo_collect import check_directory_chain

SCHEMA = "phi.remember.intake-manifest.v1"
RECEIPT = "phi.remember.intake-review.v1"
MAX_ENTRIES = 8
MAX_TOTAL_BYTES = 32 * 1024 * 1024
MAX_PREPARED = 64 * 1024 * 1024
MAX_MANIFEST_BYTES = 32 * 1024
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)),
            *(f"LPT{i}" for i in range(1, 10))}
FIELDS = {"file", "provider", "account", "format", "member"}


def manifest_entries(raw):
    doc = json.loads(raw.decode("utf-8"), object_pairs_hook=reconnect.unique_pairs,
                     parse_constant=reconnect.bad_constant)
    capture.require(isinstance(doc, dict) and set(doc) == {"schema", "entries"}
                    and doc["schema"] == SCHEMA and isinstance(doc["entries"], list)
                    and 1 <= len(doc["entries"]) <= MAX_ENTRIES, "invalid intake manifest")
    names = set()
    for row in doc["entries"]:
        capture.require(isinstance(row, dict) and set(row) == FIELDS, "invalid intake entry")
        name = row["file"]
        capture.require(isinstance(name, str) and NAME.fullmatch(name) is not None
                        and not name.endswith(".") and name.split(".")[0].upper() not in RESERVED
                        and name.casefold() not in names, "invalid or duplicate direct filename")
        names.add(name.casefold())
        capture.require(isinstance(row["provider"], str) and row["provider"] in capture.PROVIDERS
                        and isinstance(row["format"], str) and row["format"] in capture.FORMATS
                        and isinstance(row["account"], str)
                        and 0 < len(row["account"]) <= 128
                        and (row["member"] is None or
                             isinstance(row["member"], str) and 0 < len(row["member"]) <= 1024),
                        "invalid explicit intake scope")
    return doc["entries"]


def _plan(manifest, *, retain_prepared=False):
    path = integrity.local_path(manifest)
    check_directory_chain(path.parent)
    raw = export_review.read_fixture(path, limit=MAX_MANIFEST_BYTES)
    entries = manifest_entries(raw)
    capture.require(all(row["file"].casefold() != path.name.casefold() for row in entries),
                    "manifest cannot select itself")
    results = []
    seen = set()
    total = encoded_total = 0
    prepared = []
    for index, row in enumerate(entries, 1):
        remaining = min(export_review.MAX_REVIEW_BYTES, MAX_TOTAL_BYTES - total)
        capture.require(remaining > 0, "intake source byte budget exceeded")
        source = export_review.read_fixture(path.parent / row["file"], limit=remaining)
        total += len(source)
        report = export_review.review(source, provider=row["provider"], account=row["account"],
                                      fmt=row["format"], member=row["member"])
        if retain_prepared:
            record, approval = capture.prepare(source, row["provider"], row["account"],
                                               row["format"], row["member"])
            encoded = capture.canonical(record)
            capture.require(approval == report["import_preview_sha256"],
                            "review and normalized approval mismatch")
            encoded_total += len(encoded)
            capture.require(encoded_total <= MAX_PREPARED, "intake normalized byte budget exceeded")
            prepared.append((source, encoded, approval))
        digest = report["source_sha256"]
        results.append({"entry": index, "duplicate_source_bytes": digest in seen,
                        "review": report})
        seen.add(digest)
    receipt = {"schema": RECEIPT, "candidate_version": VERSION,
               "status": "mixed_provider_fixture_review_only", "authority": "none",
               "manifest_sha256": capture.sha(raw), "entries_reviewed": len(results),
               "source_bytes": total, "distinct_source_digests": len(seen),
               "entries": results, "real_data_authorization": "held",
               "account_history_completeness": "unknown", "native_export_verified": False,
               "import": "not_attempted", "delivery": "not_attempted"}
    return dict(receipt, receipt_payload_sha256=capture.sha(capture.canonical(receipt))), tuple(prepared)


def review_manifest(manifest):
    receipt, _ = _plan(manifest)
    return receipt


def prepare_manifest(manifest):
    """Re-review exact bytes, and retain only bounded prepared records for transaction."""
    return _plan(manifest, retain_prepared=True)
