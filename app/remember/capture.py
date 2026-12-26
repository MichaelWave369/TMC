"""Bounded file adapters. Never contact a provider or execute captured text."""
from __future__ import annotations

import hashlib
import io
import json
import zipfile
from pathlib import Path

SCHEMA = "phi.remember.conversation.v1"
PROVIDERS = frozenset({"chatgpt", "claude", "gemini", "grok", "kimi", "deepseek",
                       "copilot", "perplexity", "ollama", "vessie", "relay", "meta", "other"})
PORTABLE_SCHEMA = "phi.remember.portable.v1"
JSON_FORMATS = ("chatgpt", "claude", "generic", "portable", "gemini-activity")
FORMATS = (*JSON_FORMATS, "text")
PROVIDER_FORMATS = {"chatgpt": "chatgpt", "claude": "claude", "gemini-activity": "gemini"}
MAX_FILE = 32 * 1024 * 1024
MAX_MESSAGES = 50000
MAX_TEXT = 200000
ROLES = {"user", "assistant", "system", "tool", "human", "unknown", "developer"}


def canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode("ascii")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(value, message):
    if not value:
        raise ValueError(message)


def string(value, limit=1024):
    require(isinstance(value, str) and 0 < len(value) <= limit, "invalid string field")
    value.encode("utf-8")  # refuse invalid Unicode, rather than crash during recall
    return value


def optional_string(value):
    return None if value is None else string(value)


def stamp(value):
    if value is None:
        return None
    require(type(value) in (str, int, float), "invalid timestamp")
    if isinstance(value, str):
        string(value, 256)
    canonical(value)
    return value  # preserve provider timestamp, never invent a timezone


def role(value):
    return "user" if value == "human" else value if isinstance(value, str) and value in ROLES else "unknown"


def text_parts(value):
    """Return exact text segments; preserve nontext parts in the original raw archive."""
    if isinstance(value, str):
        return [value], 0
    if value is None:
        return [], 0
    if isinstance(value, dict):
        value = value.get("parts", [value])
    require(isinstance(value, list), "invalid message content")
    parts, unsupported = [], 0
    for p in value:
        if isinstance(p, str):
            parts.append(p)
        elif isinstance(p, dict) and p.get("type") in ("text", "output_text", "input_text") and isinstance(p.get("text"), str):
            parts.append(p["text"])
        else:
            unsupported += 1
    return parts, unsupported


def message(mid, author, content, *, parent=None, time=None, model=None, pointer):
    parts, unsupported = text_parts(content)
    require(sum(map(len, parts)) <= MAX_TEXT, "message exceeds text limit")
    for part in parts:
        part.encode("utf-8")
    return {"id": string(mid), "parent_id": optional_string(parent),
            "role": role(author), "provider_role": author if isinstance(author, str) else None,
            "timestamp": stamp(time), "model": optional_string(model),
            "parts": parts, "unsupported_parts": unsupported, "source_pointer": pointer}


def validate_graph(messages):
    by_id = {m["id"]: m for m in messages}
    require(len(by_id) == len(messages), "duplicate message IDs")
    done = set()
    for mid in by_id:
        path = set()
        cursor = mid
        while cursor is not None and cursor not in done:
            require(cursor in by_id, "missing message parent")
            require(cursor not in path, "cyclic message ancestry")
            path.add(cursor)
            cursor = by_id[cursor]["parent_id"]
        done.update(path)


def conversation(cid, title, messages, *, active=None, time=None):
    require(isinstance(messages, list) and len(messages) <= MAX_MESSAGES, "invalid message count")
    validate_graph(messages)
    require(active is None or active in {m["id"] for m in messages}, "invalid active branch")
    return {"id": string(cid), "title": string(title or "Untitled", 4096),
            "timestamp": stamp(time), "active_leaf": active, "messages": messages}


def chatgpt(rows):
    result = []
    for i, c in enumerate(rows):
        require(isinstance(c, dict) and isinstance(c.get("mapping"), dict), "invalid ChatGPT mapping")
        mapping = c["mapping"]
        require(len(mapping) <= MAX_MESSAGES, "too many mapping nodes")
        messages = []
        for mid, node in mapping.items():
            require(isinstance(node, dict), "invalid ChatGPT node")
            m = node.get("message")
            require(m is None or isinstance(m, dict), "invalid ChatGPT message")
            m = m or {}
            author = m.get("author") or {}
            metadata = m.get("metadata") or {}
            require(isinstance(author, dict) and isinstance(metadata, dict), "invalid ChatGPT metadata")
            # Structural nodes are retained, including empty roots.
            messages.append(message(mid, author.get("role"), m.get("content"),
                                    parent=node.get("parent"), time=m.get("create_time"),
                                    model=metadata.get("model_slug"), pointer=[i, "mapping", mid]))
        result.append(conversation(c.get("id") or c.get("conversation_id"), c.get("title"), messages,
                                   active=c.get("current_node"), time=c.get("create_time")))
    return result


def claude(rows):
    result = []
    for i, c in enumerate(rows):
        require(isinstance(c, dict) and isinstance(c.get("chat_messages"), list), "invalid Claude messages")
        messages, previous = [], None
        for j, m in enumerate(c["chat_messages"]):
            require(isinstance(m, dict), "invalid Claude message")
            mid = m.get("uuid") or m.get("id")
            content = m.get("content")
            if content is None or content == []:
                content = m.get("text")
            messages.append(message(mid, m.get("sender"), content,
                                    parent=m.get("parent_message_uuid", previous),
                                    time=m.get("created_at"), pointer=[i, "chat_messages", j]))
            previous = mid
        # Some source exports may encode a linear list only; parent fallback documented.
        result.append(conversation(c.get("uuid") or c.get("id"), c.get("name"), messages,
                                   time=c.get("created_at")))
    return result


def generic(rows, fallback_namespace="local"):
    result = []
    for i, c in enumerate(rows):
        require(isinstance(c, dict) and isinstance(c.get("messages"), list), "expected generic messages array")
        previous, messages = None, []
        for j, m in enumerate(c["messages"]):
            require(isinstance(m, dict), "invalid generic message")
            mid = m.get("id") or f"local-{j}"
            messages.append(message(mid, m.get("role"), m.get("content"),
                                    parent=m.get("parent_id", previous), time=m.get("timestamp"),
                                    model=m.get("model"), pointer=[i, "messages", j]))
            previous = mid
        result.append(conversation(c.get("id") or f"{fallback_namespace}-{i}", c.get("title"), messages,
                                   active=c.get("active_leaf"), time=c.get("timestamp")))
    return result


def portable(rows, provider):
    """Provider-labelled interchange, not an alleged native export format."""
    result = []
    for i, c in enumerate(rows):
        require(isinstance(c, dict) and c.get("schema") == PORTABLE_SCHEMA
                and c.get("provider") == provider and isinstance(c.get("messages"), list)
                and bool(c["messages"]),
                "invalid portable conversation or provider mismatch")
        messages = []
        for j, m in enumerate(c["messages"]):
            require(isinstance(m, dict) and isinstance(m.get("role"), str)
                    and m["role"] in ROLES and "content" in m
                    and isinstance(m["content"], (str, list, dict)),
                    "portable requires explicit recognized role and content")
            messages.append(message(m.get("id"), m["role"], m["content"],
                                    parent=m.get("parent_id"), time=m.get("timestamp"),
                                    model=m.get("model"), pointer=[i, "messages", j]))
        result.append(conversation(c.get("id"), c.get("title"), messages,
                                   active=c.get("active_leaf"), time=c.get("timestamp")))
    return result


def gemini_activity(rows):
    """Narrow English My Activity prompt fixture, never reconstruct chat turns."""
    result = []
    for i, c in enumerate(rows):
        require(isinstance(c, dict) and c.get("header") == "Gemini Apps",
                "expected Gemini Apps activity entry")
        title, time = c.get("title"), c.get("time")
        require(isinstance(title, str) and title.startswith("Prompted ")
                and len(title) > len("Prompted ") and isinstance(time, str) and bool(time),
                "expected explicit prompted activity and timestamp")
        require("products" not in c or (isinstance(c["products"], list)
                and "Gemini Apps" in c["products"]), "activity product mismatch")
        cid = "activity-" + sha(canonical(c))
        # Separate events, no invented assistant message, chat title, or parent.
        messages = [message("prompt", "user", title[len("Prompted "):],
                            time=time, pointer=[i, "title"])]
        result.append(conversation(cid, "Gemini activity (prompt only)", messages, time=time))
    return result


def read_source(path):
    """Read a single explicitly selected file; never unpack ZIP entries onto disk."""
    path = Path(path)
    require(path.is_file(), "source must be a file")
    with path.open("rb") as stream:
        raw = stream.read(MAX_FILE + 1)
    require(0 < len(raw) <= MAX_FILE, "source exceeds size limit or is empty")
    return raw


def decode(raw, fmt, member=None, provider=None, *, _legacy_rebuild=False):
    require(0 < len(raw) <= MAX_FILE, "invalid source size")
    payload = raw
    if raw.startswith(b"PK\x03\x04"):
        require(fmt in JSON_FORMATS, "ZIP only supported for JSON adapters")
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            infos = archive.infolist()
            require(len(infos) <= 10000, "too many ZIP entries")
            wanted = member or "conversations.json"
            matches = [i for i in infos if i.filename == wanted and not i.is_dir()]
            require(len(matches) == 1, "select exact unique ZIP JSON member")
            info = matches[0]
            require(not info.flag_bits & 1 and info.file_size <= MAX_FILE, "invalid ZIP member")
            with archive.open(info) as stream:
                payload = stream.read(MAX_FILE + 1)
            require(len(payload) <= MAX_FILE, "ZIP member exceeds size limit")
        member = wanted
    else:
        require(member is None, "member requires ZIP source")
    if fmt == "text":
        # User-selected transcript; author unknown, no fabricated dialogue.
        value = payload.decode("utf-8-sig")
        rows = [{"id": sha(payload), "title": "Imported transcript",
                 "messages": [{"id": "source", "role": "unknown", "content": value}]}]
        return generic(rows), member
    def unique(pairs):
        obj = {}
        for key, value in pairs:
            require(key not in obj, "duplicate JSON key")
            obj[key] = value
        return obj
    value = json.loads(payload.decode("utf-8-sig"), object_pairs_hook=unique,
                       parse_constant=lambda _: (_ for _ in ()).throw(ValueError("nonfinite JSON")))
    if fmt == "portable" or fmt == "gemini-activity":
        # New lanes deliberately require a top-level array so source pointers are exact.
        require(isinstance(value, list), "expected top-level array")
    if isinstance(value, dict) and "capture_provider" in value:
        require(value["capture_provider"] == provider, "capture provider label mismatch")
    if isinstance(value, dict) and "conversations" in value:
        value = value["conversations"]
    elif isinstance(value, dict):
        value = [value]
    require(isinstance(value, list) and 0 < len(value) <= MAX_MESSAGES, "invalid conversations array")
    # A portable schema marker is reserved; refuse accidental downgrade, including
    # unsupported future versions and mixed arrays. It does not authenticate origin.
    marked = any(isinstance(c, dict) and isinstance(c.get("schema"), str)
                 and c["schema"].startswith("phi.remember.portable.") for c in value)
    require(not marked or fmt == "portable" or _legacy_rebuild, "portable data requires portable adapter")
    adapters = {"chatgpt": chatgpt, "claude": claude, "generic": generic,
                "portable": portable, "gemini-activity": gemini_activity}
    require(fmt in adapters, "unsupported adapter")
    if fmt == "generic":
        conversations = generic(value, sha(payload))
    elif fmt == "portable":
        conversations = portable(value, provider)
    else:
        conversations = adapters[fmt](value)
    require(len({c["id"] for c in conversations}) == len(conversations), "duplicate conversation IDs")
    require(sum(len(c["messages"]) for c in conversations) <= MAX_MESSAGES, "too many messages")
    return conversations, member


def prepare(raw, provider, account, fmt, member=None, *, _legacy_rebuild=False):
    require(provider in PROVIDERS, "unsupported provider label")
    string(account, 128)
    require(fmt in FORMATS and (fmt not in PROVIDER_FORMATS or provider == PROVIDER_FORMATS[fmt]),
            "provider and adapter mismatch")
    conversations, member = decode(raw, fmt, member, provider, _legacy_rebuild=_legacy_rebuild)
    record = {"schema": SCHEMA, "provider": provider, "account": account, "format": fmt,
              "member": member, "source_sha256": sha(raw), "conversations": conversations}
    # The exact input, selected scope, adapter and normalized result are approved together.
    return record, sha(canonical(record))
