"""Two-pass, bounded, byte-preserving import for plain JSON conversation arrays."""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import os
from pathlib import Path

from .bulk import _check_ancestors, _identity, _ordinary_file
from .capture import JSON_FORMATS, canonical, prepare, require, sha

SCHEMA = "phi.remember.stream-plan.v1"
MAX_SOURCE = 128 * 1024 * 1024
TARGET_SEGMENT = 4 * 1024 * 1024
MAX_SEGMENT = 12 * 1024 * 1024
MAX_NORMALIZED_SEGMENT = 32 * 1024 * 1024
MAX_NORMALIZED = 128 * 1024 * 1024
MAX_SEGMENTS = 128
MAX_CONVERSATIONS = 50000
MAX_STREAM_MESSAGES = 250000
MAX_DEPTH = 128
BLOCK = 64 * 1024
WS = b" \r\n\t"


@contextmanager
def source_blocks(path, before):
    """Compare like-for-like file identity while streaming; never buffer the full source."""
    if os.name == "nt":
        from .windows_source import windows_blocks
        with windows_blocks(path, before, MAX_SOURCE, BLOCK) as blocks:
            yield blocks
        return
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as f:
        opened = os.fstat(f.fileno())
        _ordinary_file(opened)
        require(_identity(opened) == _identity(before), "source changed during open")
        yield iter(lambda: f.read(BLOCK), b"")
        after = os.fstat(f.fileno())
        _ordinary_file(after)
        require(_identity(opened) == _identity(after), "source changed during read")
    _check_ancestors(path.parent)
    final = path.lstat()
    _ordinary_file(final)
    require(_identity(after) == _identity(final), "source changed after read")


def segments(path):
    """Yield exact contiguous byte spans and the inclusive/exclusive object region."""
    require(".." not in Path(path).parts, "parent traversal refused")
    path = Path(os.path.abspath(path))
    require(path.suffix.lower() == ".json", "stream requires a plain JSON file")
    _check_ancestors(path.parent)
    before = path.lstat()
    _ordinary_file(before)
    require(0 < before.st_size <= MAX_SOURCE, "stream source size budget exceeded")
    offset, index, total = 0, 0, 0
    buf = bytearray()
    first, end, objects = None, None, 0
    state, stack, quoted, escaped = "start", [], False, False
    with source_blocks(path, before) as blocks:
        for block in blocks:
            total += len(block)
            require(total <= MAX_SOURCE, "stream source budget exceeded")
            for b in block:
                # The separator belongs to the next segment; restore concatenates exactly.
                if state == "after" and b == 44 and (len(buf) >= TARGET_SEGMENT or objects >= 256):
                    require(index < MAX_SEGMENTS - 1, "segment count budget exceeded")
                    raw = bytes(buf)
                    yield raw, offset, first, end, index
                    offset += len(raw)
                    index += 1
                    buf = bytearray()
                    first, end, objects = None, None, 0
                buf.append(b)
                require(len(buf) <= MAX_SEGMENT, "oversized conversation or segment")
                if state == "object":
                    if quoted:
                        if escaped:
                            escaped = False
                        elif b == 92:
                            escaped = True
                        elif b == 34:
                            quoted = False
                    elif b == 34:
                        quoted = True
                    elif b in (123, 91):
                        stack.append(b)
                        require(len(stack) <= MAX_DEPTH, "JSON nesting budget exceeded")
                    elif b in (125, 93):
                        require(stack and stack.pop() == (123 if b == 125 else 91), "unbalanced JSON")
                        if not stack:
                            end = len(buf)
                            objects += 1
                            state = "after"
                    continue
                if b in WS:
                    continue
                if state == "start":
                    require(b == 91, "expected top-level JSON array")
                    state = "expect"
                elif state == "expect":
                    require(b == 123, "expected conversation object")
                    if first is None:
                        first = len(buf) - 1
                    stack = [123]
                    state = "object"
                elif state == "after":
                    require(b in (44, 93), "expected array separator or end")
                    state = "expect" if b == 44 else "done"
                else:
                    raise ValueError("unexpected data after array")
    require(total == before.st_size, "source byte count changed")
    require(state == "done" and first is not None, "incomplete or empty array")
    yield bytes(buf), offset, first, end, index


def normalize(raw, first, end, provider, account, fmt, *, _legacy_rebuild=False):
    require(type(first) is int and type(end) is int and 0 <= first < end <= len(raw),
            "invalid segment object bounds")
    require(raw[first:first+1] == b"{" and raw[end-1:end] == b"}", "invalid object region")
    require(fmt in JSON_FORMATS, "unsupported stream adapter")
    return prepare(b"[" + raw[first:end] + b"]", provider, account, fmt,
                   _legacy_rebuild=_legacy_rebuild)


def scan(path, *, provider, account, fmt):
    """Yield one normalized segment at a time; retain only bounded identifiers."""
    seen = set()
    encoded_total = messages = 0
    for raw, offset, first, end, index in segments(path):
        record, normalized = normalize(raw, first, end, provider, account, fmt)
        encoded = canonical(record)
        encoded_total += len(encoded)
        require(len(encoded) <= MAX_NORMALIZED_SEGMENT and encoded_total <= MAX_NORMALIZED,
                "normalized stream budget exceeded")
        ids = {c["id"] for c in record["conversations"]}
        require(not seen.intersection(ids), "duplicate conversation ID across segments")
        conversation_offset = len(seen)
        seen.update(ids)
        count = sum(len(c["messages"]) for c in record["conversations"])
        messages += count
        require(len(seen) <= MAX_CONVERSATIONS and messages <= MAX_STREAM_MESSAGES,
                "stream conversation or message budget exceeded")
        item = {"index": index, "offset": offset, "bytes": len(raw), "sha256": sha(raw),
                "first": first, "end": end, "normalized_sha256": normalized,
                "conversation_offset": conversation_offset, "conversations": len(ids), "messages": count}
        yield raw, record, item


def plan(path, **scope):
    digest = hashlib.sha256()
    items = []
    for raw, _, item in scan(path, **scope):
        digest.update(raw)
        items.append(item)
    manifest = {"schema": SCHEMA, **scope, "source_sha256": digest.hexdigest(),
                "source_bytes": sum(i["bytes"] for i in items), "segments": items}
    return manifest, sha(canonical(manifest))


def preview_stream(path, **scope):
    manifest, approval = plan(path, **scope)
    return {**manifest, "approval_sha256": approval, "status": "preview_only"}


def entries(path, manifest, approval):
    scope = {k: manifest[k] for k in ("provider", "account", "fmt")}
    digest = hashlib.sha256()
    count = 0
    for raw, record, item in scan(path, **scope):
        require(count < len(manifest["segments"]) and item == manifest["segments"][count],
                "stream changed after approval")
        digest.update(raw)
        record["source_sha256"] = item["sha256"]
        record["stream"] = {"schema": SCHEMA, "id": approval,
                            "source_sha256": manifest["source_sha256"],
                            "source_bytes": manifest["source_bytes"],
                            "segment_count": len(manifest["segments"]), "item": item}
        encoded = canonical(record)
        count += 1
        yield raw, encoded, sha(encoded)
    require(count == len(manifest["segments"]) and digest.hexdigest() == manifest["source_sha256"],
            "stream changed after approval")


def rebuild(raw, record):
    info = record["stream"]
    item = info["item"]
    require(info["schema"] == SCHEMA and item["sha256"] == sha(raw) and item["bytes"] == len(raw),
            "invalid stream segment")
    baseline, digest = normalize(raw, item["first"], item["end"],
                                 record["provider"], record["account"], record["format"], _legacy_rebuild=True)
    require(digest == item["normalized_sha256"] and len(baseline["conversations"]) == item["conversations"]
            and sum(len(c["messages"]) for c in baseline["conversations"]) == item["messages"],
            "stream normalized digest mismatch")
    baseline["source_sha256"] = item["sha256"]
    baseline["stream"] = info
    return baseline, sha(canonical(baseline))


def validate_group(group):
    """Check complete ordered manifest; group holds metadata only."""
    ordered = sorted(group, key=lambda x: x[1]["item"]["index"])
    require(bool(ordered), "unknown stream")
    _, first, scope = ordered[0]
    require(len(ordered) == first["segment_count"] <= MAX_SEGMENTS, "incomplete stream")
    offset, conversation_offset, items = 0, 0, []
    for index, (_, info, actual_scope) in enumerate(ordered):
        item = info["item"]
        require(actual_scope == scope and {k:v for k,v in info.items() if k != "item"} ==
                {k:v for k,v in first.items() if k != "item"}
                and item["index"] == index and item["offset"] == offset
                and item["conversation_offset"] == conversation_offset,
                "invalid stream segment sequence")
        offset += item["bytes"]
        conversation_offset += item["conversations"]
        items.append(item)
    require(offset == first["source_bytes"], "stream byte count mismatch")
    manifest = {"schema": SCHEMA, **scope, "source_sha256": first["source_sha256"],
                "source_bytes": offset, "segments": items}
    require(sha(canonical(manifest)) == first["id"], "stream manifest digest mismatch")
    return ordered, first
