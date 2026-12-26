"""Read-only fixture export review: observable normalization coverage, not completeness."""
from __future__ import annotations

from collections import Counter
import io
import json
import os
from pathlib import Path
import zipfile

from . import capture, reconnect, timeline
from .bulk import _check_ancestors, _identity, _ordinary_file
from .adapters import EVIDENCE

SCHEMA = "phi.remember.export-review.v1"
MAX_REVIEW_BYTES = 8 * 1024 * 1024


def read_fixture(path, *, limit=MAX_REVIEW_BYTES):
    """One explicitly selected ordinary file, bounded and checked for read drift."""
    capture.require(type(limit) is int and 0 < limit <= MAX_REVIEW_BYTES, "invalid review byte limit")
    p = Path(path)
    capture.require(".." not in p.parts and not str(p).startswith(("//", "\\\\")),
                    "parent traversal or UNC source refused")
    p = p.absolute()
    _check_ancestors(p.parent)
    before = p.lstat()
    _ordinary_file(before)
    capture.require(0 < before.st_size <= limit, "review source byte budget exceeded")
    if os.name == "nt":
        from .windows_source import read_windows_fixture
        return read_windows_fixture(p, before, limit)
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(p, flags), "rb") as f:
        opened = os.fstat(f.fileno())
        _ordinary_file(opened)
        capture.require(_identity(opened) == _identity(before), "review source changed during open")
        raw = f.read(limit + 1)
        after = os.fstat(f.fileno())
        _ordinary_file(after)
    _check_ancestors(p.parent)
    final = p.lstat()
    _ordinary_file(final)
    capture.require(_identity(opened) == _identity(after) == _identity(final)
                    and len(raw) == final.st_size <= limit, "review source changed")
    return raw


def payload_of(raw, fmt, member):
    capture.require(isinstance(raw, bytes) and 0 < len(raw) <= MAX_REVIEW_BYTES,
                    "review source byte budget exceeded")
    if not raw.startswith(b"PK\x03\x04"):
        capture.require(member is None, "member requires ZIP")
        return raw, 0, False
    capture.require(fmt in capture.JSON_FORMATS and isinstance(member, str) and bool(member),
                    "review requires explicit exact ZIP member")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        infos = z.infolist()
        capture.require(len(infos) <= 10000, "ZIP entry budget exceeded")
        selected = [i for i in infos if not i.is_dir() and i.filename == member]
        capture.require(len(selected) == 1, "select exact unique ZIP JSON member")
        info = selected[0]
        capture.require(not info.flag_bits & 1 and 0 < info.file_size <= MAX_REVIEW_BYTES,
                        "review member byte budget exceeded")
        with z.open(info) as f:
            payload = f.read(MAX_REVIEW_BYTES + 1)
        capture.require(len(payload) == info.file_size <= MAX_REVIEW_BYTES, "review member byte mismatch")
        return payload, len(infos)-1, True


def rows_of(payload, fmt):
    if fmt == "text":
        return None, "whole_transcript"
    value = json.loads(payload.decode("utf-8-sig"), object_pairs_hook=reconnect.unique_pairs,
                       parse_constant=reconnect.bad_constant)
    if isinstance(value, list):
        return value, "top_level_array"
    if isinstance(value, dict) and "conversations" in value:
        return value["conversations"], "conversations_wrapper"
    capture.require(isinstance(value, dict), "unsupported source layout")
    return [value], "single_object"


def counts_for(record, rows):
    fmt = record["format"]
    roles, unplaced = Counter(), Counter()
    counts = Counter({name: 0 for name in (
        "conversations", "messages", "nonblank_text_messages", "no_text_parts", "blank_text_only",
        "unsupported_parts", "messages_with_unsupported_parts", "unknown_role_messages",
        "messages_without_model", "dated_messages", "unplaced_messages", "roots", "leaves",
        "branch_points", "active_nodes", "active_nonleaf_nodes", "explicit_parent_edges",
        "inferred_parent_edges", "generated_conversation_ids", "generated_message_ids", "generated_titles",
        "structural_nodes", "source_child_declarations", "source_child_declaration_conflicts",
        "source_pointer_slots_checked")})
    for i, c in enumerate(record["conversations"]):
        counts["conversations"] += 1
        source = rows[i] if rows is not None else None
        by_parent = Counter(m["parent_id"] for m in c["messages"] if m["parent_id"] is not None)
        children = {}
        for m in c["messages"]:
            children.setdefault(m["parent_id"], set()).add(m["id"])
        if c["active_leaf"] is not None:
            counts["active_nodes"] += 1
            counts["active_nonleaf_nodes"] += int(c["active_leaf"] in by_parent)
        counts["branch_points"] += sum(n > 1 for n in by_parent.values())
        if (fmt == "generic" and not source.get("id")) or fmt in ("gemini-activity", "text"):
            counts["generated_conversation_ids"] += 1
        if fmt in ("gemini-activity", "text") or not source.get("name" if fmt == "claude" else "title"):
            counts["generated_titles"] += 1
        for j, m in enumerate(c["messages"]):
            counts["messages"] += 1
            roles[m["role"]] += 1
            counts["unknown_role_messages"] += m["role"] == "unknown"
            counts["messages_without_model"] += m["model"] is None
            counts["no_text_parts"] += not m["parts"]
            counts["blank_text_only"] += bool(m["parts"]) and not any(p.strip() for p in m["parts"])
            counts["nonblank_text_messages"] += any(p.strip() for p in m["parts"])
            counts["unsupported_parts"] += m["unsupported_parts"]
            counts["messages_with_unsupported_parts"] += m["unsupported_parts"] > 0
            instant, basis = timeline.interpret_timestamp(m["timestamp"], fmt)
            if instant is None:
                unplaced[basis] += 1
                counts["unplaced_messages"] += 1
            else:
                counts["dated_messages"] += 1
            counts["roots"] += m["parent_id"] is None
            counts["leaves"] += m["id"] not in by_parent

            inferred = False
            if fmt == "chatgpt":
                mid = m["id"]
                node = source["mapping"][mid]
                capture.require(m["source_pointer"] == [i, "mapping", mid], "unexpected mapping pointer")
                counts["structural_nodes"] += node.get("message") is None
                if "children" in node:
                    declared = node["children"]
                    counts["source_child_declarations"] += 1
                    valid = (isinstance(declared, list) and all(isinstance(x, str) for x in declared)
                             and len(set(declared)) == len(declared) and set(declared) == children.get(mid, set()))
                    counts["source_child_declaration_conflicts"] += not valid
            elif fmt in ("generic", "portable", "claude"):
                field = "chat_messages" if fmt == "claude" else "messages"
                node = source[field][j]
                capture.require(m["source_pointer"] == [i, field, j], "unexpected array pointer")
                if fmt in ("generic", "claude"):
                    parent_field = "parent_message_uuid" if fmt == "claude" else "parent_id"
                    inferred = parent_field not in node and m["parent_id"] is not None
                if fmt == "generic" and not node.get("id"):
                    counts["generated_message_ids"] += 1
            elif fmt == "gemini-activity":
                capture.require(m["source_pointer"] == [i, "title"] and j == 0, "unexpected activity pointer")
                counts["generated_message_ids"] += 1
            elif fmt == "text":
                capture.require(i == j == 0, "unexpected transcript shape")
                counts["generated_message_ids"] += 1
            else:
                raise ValueError("unknown review format")
            # The existing pointers index normalized input rows; wrapper/single
            # layouts are identified separately rather than claimed to be raw JSON pointers.
            counts["source_pointer_slots_checked"] += fmt != "text"
            if m["parent_id"] is not None:
                counts["inferred_parent_edges" if inferred else "explicit_parent_edges"] += 1
    capture.require(rows is None or len(rows) == counts["conversations"], "source conversation count mismatch")
    return dict(counts), dict(sorted(roles.items())), dict(sorted(unplaced.items()))


def review(raw, *, provider, account, fmt, member=None):
    payload, unselected, zipped = payload_of(raw, fmt, member)
    record, approval = capture.prepare(raw, provider, account, fmt, member)
    rows, layout = rows_of(payload, fmt)
    counts, roles, reasons = counts_for(record, rows)
    qualification, coverage = EVIDENCE[fmt]
    flags = []
    for key, flag in (
        ("unsupported_parts", "nontext_parts_not_indexed"),
        ("unknown_role_messages", "unknown_roles"),
        ("unplaced_messages", "missing_or_ambiguous_message_dates"),
        ("inferred_parent_edges", "parent_edges_inferred_from_list_order"),
        ("generated_conversation_ids", "conversation_ids_generated"),
        ("generated_message_ids", "message_ids_generated"),
        ("generated_titles", "conversation_titles_generated"),
        ("active_nonleaf_nodes", "active_node_has_children"),
        ("source_child_declaration_conflicts", "source_child_declarations_disagree_with_parent_edges"),
    ):
        if counts[key]:
            flags.append(flag)
    if unselected:
        flags.append("unselected_zip_entries_not_indexed")
    if fmt == "gemini-activity":
        flags.append("prompt_only_no_reply_or_thread_reconstruction")
    if fmt == "text":
        flags.append("whole_transcript_unattributed")
    result = {"schema": SCHEMA, "status": "fixture_export_review_only",
              "provider": provider, "format": fmt, "qualification": qualification,
              "coverage_kind": coverage, "source_layout": layout,
              "pointer_basis": "whole_transcript_not_json" if fmt == "text" else "normalized_input_rows",
              "source_sha256": capture.sha(raw), "payload_sha256": capture.sha(payload),
              "source_bytes": len(raw), "payload_bytes": len(payload),
              "is_zip": zipped, "unselected_zip_entries": unselected,
              "counts": counts, "roles": roles, "unplaced_timestamp_reasons": reasons,
              "review_flags": flags, "import_preview_sha256": approval,
              "supplemental_field_coverage": "not_measured",
              "native_export_verified": False, "account_history_completeness": "unknown",
              "raw_restoration": "not_exercised_by_review",
              "authority": "none"}
    return dict(result, review_sha256=capture.sha(capture.canonical(result)))
