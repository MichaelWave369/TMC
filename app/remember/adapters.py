"""Offline adapter inventory and explicit, metadata-only format inspection."""
from __future__ import annotations

import zipfile

from .capture import JSON_FORMATS, MAX_FILE, PROVIDERS, PROVIDER_FORMATS, prepare, require, sha, string


# Shape checks are not provider authentication or native export qualification.
EVIDENCE = {
    "chatgpt": ("native_shape_fixture", "conversation_mapping"),
    "claude": ("native_shape_fixture", "conversation_messages"),
    "generic": ("operator_interchange", "conversation_messages"),
    "portable": ("strict_portable_contract", "explicit_conversation_messages"),
    "gemini-activity": ("narrow_activity_fixture", "prompt_only"),
    "text": ("operator_transcript", "unattributed_text"),
}


def available(provider):
    require(provider in PROVIDERS, "unsupported provider label")
    return [{"format": fmt, "qualification": evidence, "coverage": coverage,
             "native_export_verified": False,
             "lanes": ["single", "folder", "stream"] if fmt in JSON_FORMATS else ["single", "folder"]}
            for fmt, (evidence, coverage) in EVIDENCE.items()
            if fmt not in PROVIDER_FORMATS or PROVIDER_FORMATS[fmt] == provider]


def inspect(raw, *, provider, account, member=None):
    """Run all eligible JSON adapters; never auto-select or import a format.

    Text is a deliberate fallback, not a guessed parse. No source text, paths,
    conversation IDs or account labels are emitted. Reuses all import validation.
    """
    require(isinstance(raw, bytes) and 0 < len(raw) <= MAX_FILE, "invalid inspection size")
    string(account, 128)
    inventory = available(provider)
    is_zip = raw.startswith(b"PK\x03\x04")
    require((is_zip and isinstance(member, str) and bool(member)) or
            (not is_zip and member is None), "ZIP inspection needs an exact member")
    matches = []
    for adapter in inventory:
        fmt = adapter["format"]
        if fmt == "text":
            continue
        try:
            record, digest = prepare(raw, provider, account, fmt, member)
        except (ValueError, KeyError, TypeError, RecursionError, OverflowError,
                zipfile.BadZipFile, NotImplementedError, RuntimeError):
            continue
        matches.append({**adapter, "conversations": len(record["conversations"]),
                        "messages": sum(len(c["messages"]) for c in record["conversations"]),
                        "unsupported_parts": sum(m["unsupported_parts"] for c in record["conversations"]
                                                 for m in c["messages"]),
                        "approval_sha256": digest})
    return {"status": "inspection_only", "provider": provider, "source_sha256": sha(raw),
            "source_bytes": len(raw), "matches": matches,
            "decision": "review_matches_explicitly" if matches else "no_json_adapter_matched",
            "text_fallback": not is_zip, "native_export_verified": False}
