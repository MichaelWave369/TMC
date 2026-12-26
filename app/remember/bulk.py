"""Bounded, explicit folder import planning; no network, no background watcher."""
from __future__ import annotations

import os
import stat
from dataclasses import dataclass
from pathlib import Path

from .capture import MAX_FILE, canonical, prepare, require, sha

FOLDER_SCHEMA = "phi.remember.folder-plan.v1"
MAX_DEPTH = 3
MAX_SCAN_ENTRIES = 2048
MAX_FOLDER_FILES = 32
MAX_FOLDER_RAW = 64 * 1024 * 1024
MAX_FOLDER_PREPARED = 128 * 1024 * 1024


@dataclass(frozen=True)
class PreparedFile:
    relative_path: str
    raw: bytes
    encoded: bytes
    digest: str


@dataclass(frozen=True)
class FolderPlan:
    manifest: dict
    approval: str
    files: tuple[PreparedFile, ...]
    inspected_entries: int
    ignored_entries: int

    def preview(self):
        return {**self.manifest, "approval_sha256": self.approval,
                "inspected_entries": self.inspected_entries,
                "ignored_entries": self.ignored_entries, "status": "preview_only"}


def _is_link(info):
    # Windows directory junctions and other reparse points are refused too.
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))


def _plain_directory(path):
    info = path.lstat()
    require(not _is_link(info) and stat.S_ISDIR(info.st_mode), "folder must be an ordinary directory")


def _check_ancestors(path):
    for component in reversed((path, *path.parents)):
        _plain_directory(component)


def _identity(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _ordinary_file(info):
    require(not _is_link(info) and stat.S_ISREG(info.st_mode) and info.st_nlink == 1,
            "linked or nonregular source refused")


def _read(root, path, remaining):
    require(path.is_relative_to(root), "source outside selected folder")
    _check_ancestors(path.parent)
    before = path.lstat()
    _ordinary_file(before)
    require(0 < before.st_size <= min(MAX_FILE, remaining), "source exceeds folder/file budget or is empty")
    # O_NONBLOCK avoids waiting on a FIFO substituted between lstat/open.
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    fd = os.open(path, flags)
    with os.fdopen(fd, "rb") as stream:
        opened = os.fstat(stream.fileno())
        _ordinary_file(opened)
        require(_identity(before) == _identity(opened), "source changed during open")
        raw = stream.read(min(MAX_FILE, remaining) + 1)
        after = os.fstat(stream.fileno())
        _ordinary_file(after)
        require(_identity(opened) == _identity(after), "source changed during read")
    _check_ancestors(path.parent)
    final = path.lstat()
    _ordinary_file(final)
    require(_identity(after) == _identity(final) and len(raw) == after.st_size,
            "source changed after read")
    require(0 < len(raw) <= min(MAX_FILE, remaining), "source exceeds folder/file budget")
    return raw


def _enumerate(root, depth, extensions):
    paths, inspected, ignored = [], 0, 0

    def walk(directory, level):
        nonlocal inspected, ignored
        _check_ancestors(directory)
        with os.scandir(directory) as scan:
            for entry in scan:
                inspected += 1
                require(inspected <= MAX_SCAN_ENTRIES, "folder entry budget exceeded")
                if entry.name.startswith("."):
                    ignored += 1
                    continue
                p = directory / entry.name
                info = entry.stat(follow_symlinks=False)
                require(not _is_link(info), "linked entry refused")
                if stat.S_ISDIR(info.st_mode):
                    if level < depth:
                        walk(p, level + 1)
                    else:
                        ignored += 1
                    continue
                if p.suffix.lower() not in extensions:
                    ignored += 1
                    continue
                _ordinary_file(info)
                paths.append(p)
                require(len(paths) <= MAX_FOLDER_FILES, "folder file-count budget exceeded")

    walk(root, 0)
    require(paths, "no eligible files")
    return sorted(paths, key=lambda p: p.relative_to(root).as_posix()), inspected, ignored


def prepare_folder(folder, *, provider, account, fmt, member=None, depth=0):
    """Re-read a dedicated folder and bind all selected bytes to one approval."""
    require(type(depth) is int and 0 <= depth <= MAX_DEPTH, "invalid folder depth")
    require(fmt in ("chatgpt", "claude", "generic", "text"), "unsupported adapter")
    require(fmt != "text" or member is None, "text adapter does not select ZIP members")
    require('..' not in Path(folder).parts, 'parent traversal refused in folder path')
    root = Path(os.path.abspath(folder))
    _check_ancestors(root)
    extensions = {".txt", ".md"} if fmt == "text" else {".json", ".zip"}
    paths, inspected, ignored = _enumerate(root, depth, extensions)
    prepared, items = [], []
    raw_total = encoded_total = 0
    zip_count = 0
    for path in paths:
        raw = _read(root, path, MAX_FOLDER_RAW - raw_total)
        is_zip = path.suffix.lower() == ".zip"
        require(is_zip == raw.startswith(b"PK\x03\x04"), "file extension and ZIP signature disagree")
        zip_count += int(is_zip)
        record, digest = prepare(raw, provider, account, fmt, member if is_zip else None)
        encoded = canonical(record)
        raw_total += len(raw)
        encoded_total += len(encoded)
        require(encoded_total <= MAX_FOLDER_PREPARED, "normalized folder budget exceeded")
        relative = path.relative_to(root).as_posix()
        relative.encode("utf-8")
        items.append({"relative_path": relative, "bytes": len(raw),
                      "source_sha256": record["source_sha256"], "normalized_sha256": digest,
                      "zip_member": record["member"], "conversations": len(record["conversations"]),
                      "messages": sum(len(c["messages"]) for c in record["conversations"]),
                      "unsupported_parts": sum(m["unsupported_parts"] for c in record["conversations"]
                                               for m in c["messages"])})
        prepared.append(PreparedFile(relative, raw, encoded, digest))
    require(member is None or zip_count > 0, "ZIP member supplied but no ZIP selected")
    # Any additions/removals/renames of eligible files during planning are refused.
    # There is no atomic filesystem snapshot; the prepared bytes are the bytes imported.
    final_paths, _, _ = _enumerate(root, depth, extensions)
    require(final_paths == paths, "folder selection changed during preview")
    manifest = {"schema": FOLDER_SCHEMA, "provider": provider, "account": account, "format": fmt,
                "scope_sha256": sha(os.path.normcase(str(root)).encode("utf-8")),
                "depth": depth, "requested_zip_member": member, "files": items,
                "raw_bytes": raw_total, "normalized_bytes": encoded_total}
    return FolderPlan(manifest, sha(canonical(manifest)), tuple(prepared), inspected, ignored)


def preview_folder(folder, **kwargs):
    return prepare_folder(folder, **kwargs).preview()
