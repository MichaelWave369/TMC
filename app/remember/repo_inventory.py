"""Offline metadata inventory and explicit, approval-bound selection planning.

No Git commands, repository reads, network calls, or vault access.
Local paths and commit IDs are operator-supplied labels, not verified evidence.
"""
from __future__ import annotations

from collections import Counter
from datetime import date
import hmac
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re

from . import reconnect, repo_collect
from .capture import canonical, require, sha
from .review_queue import digest_field

INVENTORY_SCHEMA = "phi.remember.repository-inventory.v1"
BINDINGS_SCHEMA = "phi.remember.repository-bindings.v1"
PREVIEW_SCHEMA = "phi.remember.repository-selection-preview.v1"
VISIBILITIES = ("public", "private", "internal", "unknown")
SOURCES = ("github_metadata_snapshot", "synthetic_fixture")
IDENTITY = re.compile(r"[1-9][0-9]{0,19}")
OWNER = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,99}")
MAX_BATCH = 9
MAX_BYTES = 1024 * 1024


def read_json(path):
    # Explicit metadata inputs only. Refuse links and non-regular files.
    p = Path(path).absolute()
    repo_collect.check_directory_chain(p.parent)
    repo_collect.no_link(p)
    with p.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    require(0 < len(raw) <= MAX_BYTES, "metadata byte budget exceeded")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=reconnect.unique_pairs,
                      parse_constant=reconnect.bad_constant), sha(raw)


def keys(obj, expected):
    return isinstance(obj, dict) and set(obj) == set(expected)


def label(value, limit):
    return (isinstance(value, str) and 0 < len(value) <= limit and
            all(ord(c) >= 32 and ord(c) != 127 for c in value) and
            bool(value.encode("utf-8")))


def load_inventory(path):
    obj, digest = read_json(path)
    require(keys(obj, ("schema", "owner", "snapshot_date", "source", "repositories"))
            and obj["schema"] == INVENTORY_SCHEMA, "invalid inventory schema")
    owner, day, source, rows = (obj[k] for k in ("owner", "snapshot_date", "source", "repositories"))
    require(isinstance(owner, str) and OWNER.fullmatch(owner)
            and isinstance(day, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", day)
            and date.fromisoformat(day).isoformat() == day and source in SOURCES,
            "invalid inventory metadata")
    require(isinstance(rows, list) and 0 < len(rows) <= reconnect.MAX_REPOSITORIES,
            "inventory count budget exceeded")
    seen, names = {}, set()
    for row in rows:
        require(keys(row, ("id", "repository", "visibility", "default_branch", "archived")),
                "invalid inventory row")
        ident, repo = row["id"], row["repository"]
        require(isinstance(ident, str) and IDENTITY.fullmatch(ident) and ident not in seen
                and isinstance(repo, str) and reconnect.REPO.fullmatch(repo)
                and repo.split("/")[0] == owner and repo.split("/")[1] not in (".", "..")
                and repo.casefold() not in names, "invalid or duplicate repository identity")
        require(row["visibility"] in VISIBILITIES and type(row["archived"]) is bool
                and (row["default_branch"] is None or label(row["default_branch"], 255)),
                "invalid repository metadata")
        seen[ident] = row
        names.add(repo.casefold())
    return obj, digest, seen


def inspect_inventory(path):
    obj, digest, rows = load_inventory(path)
    counts = Counter(r["visibility"] for r in rows.values())
    return {"schema": INVENTORY_SCHEMA, "source": obj["source"],
            "snapshot_date": obj["snapshot_date"], "inventory_sha256": digest,
            "repositories": len(rows), "visibility": {v: counts[v] for v in VISIBILITIES},
            "archived": sum(r["archived"] for r in rows.values()),
            "missing_default_branch": sum(r["default_branch"] is None for r in rows.values()),
            "status": "metadata_inventory_only", "authority": "none"}


def local_label(value):
    require(label(value, 4096) and not value.startswith(("//", "\\\\")),
            "explicit local absolute path label required")
    if re.match(r"^[A-Za-z]:[\\/]", value):
        p = PureWindowsPath(value)
        require(p.is_absolute() and all(not any(c in part for c in ':*?"<>|')
                and not part.endswith((" ", ".")) for part in p.parts[1:]),
                "invalid Windows path label")
    else:
        p = PurePosixPath(value)
        require(p.is_absolute() and "\\" not in value, "invalid POSIX path label")
    require(".." not in p.parts and len(p.parts) > 1, "invalid local path label")
    return p


def load_bindings(path, inventory_digest, rows, include_private):
    obj, digest = read_json(path)
    require(keys(obj, ("schema", "inventory_sha256", "bindings"))
            and obj["schema"] == BINDINGS_SCHEMA
            and obj["inventory_sha256"] == inventory_digest, "bindings inventory mismatch")
    require(isinstance(obj["bindings"], list) and 0 < len(obj["bindings"]) <= len(rows),
            "invalid bindings count")
    seen, dirs, selected = set(), set(), []
    for row in obj["bindings"]:
        require(keys(row, ("id", "repository", "git_dir", "commit", "paths")),
                "invalid binding row")
        ident = row["id"]
        require(isinstance(ident, str) and ident in rows and ident not in seen
                and row["repository"] == rows[ident]["repository"], "binding identity mismatch")
        meta = rows[ident]
        require(not meta["archived"] and (meta["visibility"] == "public" or include_private),
                "repository excluded by planning scope")
        path = local_label(row["git_dir"])
        require(path not in dirs, "duplicate Git directory label")
        require(isinstance(row["commit"], str) and reconnect.COMMIT.fullmatch(row["commit"]),
                "full commit identifier required")
        names = row["paths"]
        require(isinstance(names, list) and 0 < len(names) <= MAX_BATCH,
                "document path count budget exceeded")
        for name in names:
            require(reconnect.relative_path(name) and len(name.split("/")) <= repo_collect.MAX_DEPTH,
                    "invalid document path")
            name.encode("utf-8")
        require(len(set(names)) == len(names), "duplicate document selection")
        seen.add(ident)
        dirs.add(path)
        selected.append(dict(row, paths=sorted(names)))
    return sorted(selected, key=lambda r: r["repository"].casefold()), digest


def prepare_selection(inventory, bindings, *, batch_size=3, batch_index=1, include_private=False):
    require(type(batch_size) is int and 1 <= batch_size <= MAX_BATCH
            and type(batch_index) is int and batch_index >= 1 and type(include_private) is bool,
            "invalid batch scope")
    obj, inventory_digest, rows = load_inventory(inventory)
    bound, bindings_digest = load_bindings(bindings, inventory_digest, rows, include_private)
    batches = (len(bound) + batch_size - 1) // batch_size
    require(batch_index <= batches, "batch index out of range")
    chosen = bound[(batch_index - 1) * batch_size:batch_index * batch_size]
    selection = {"schema": repo_collect.SELECTION_SCHEMA, "repositories": [
        {k: r[k] for k in ("repository", "git_dir", "commit", "paths")} for r in chosen]}
    raw = canonical(selection)
    preview = {"schema": PREVIEW_SCHEMA, "source": obj["source"],
               "inventory_sha256": inventory_digest, "bindings_sha256": bindings_digest,
               "selection_sha256": sha(raw), "inventory_repositories": len(rows),
               "bound_repositories": len(bound), "unbound_repositories": len(rows) - len(bound),
               "batch_size": batch_size, "batch_index": batch_index, "batch_count": batches,
               "include_private": include_private,
               "repositories": [{"repository": r["repository"], "visibility": rows[r["id"]]["visibility"],
                                 "commit": r["commit"], "paths": r["paths"]} for r in chosen],
               "status": "selection_plan_preview_only", "authority": "none"}
    return raw, preview, sha(canonical(preview)), bound


def preview_selection(inventory, bindings, **scope):
    _, preview, approval, _ = prepare_selection(inventory, bindings, **scope)
    return dict(preview, approval_sha256=approval)


def build_selection(inventory, bindings, out, approval, **scope):
    raw, preview, expected, bound = prepare_selection(inventory, bindings, **scope)
    require(digest_field(approval) and hmac.compare_digest(approval, expected),
            "selection approval mismatch")
    target = repo_collect.local_absolute(str(out))
    repo_collect.check_directory_chain(target.parent)
    target_label = local_label(str(target))
    for row in bound:
        source = local_label(row["git_dir"])
        root = source.parent if source.name.casefold() == ".git" else source
        require(not (type(target_label) is type(root) and target_label.is_relative_to(root)),
                "output must be outside all bound repositories")
    fd = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0), 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        target.unlink()
        raise
    return dict(preview, status="private_plaintext_selection_created", approval_sha256=expected)
