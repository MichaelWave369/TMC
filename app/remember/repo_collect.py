"""Bounded local Git-object collector for explicitly selected synthetic fixtures.

Uses a controlled temporary bare Git directory, not the source repo config/worktree.
Never runs Git hooks, checkout, fetch, filters, or revision expression resolution.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from . import reconnect
from .capture import canonical, require, sha
from .review_queue import digest_field

SELECTION_SCHEMA = "phi.remember.repository-selection.v1"
PREVIEW_SCHEMA = "phi.remember.repository-collection-preview.v1"
MAX_SELECTION_BYTES = 1024 * 1024
MAX_COMMIT_BYTES = 128 * 1024
MAX_TREE_BYTES = 1024 * 1024
MAX_OBJECTS = 4096
MAX_OBJECT_BYTES = 64 * 1024 * 1024
MAX_DEPTH = 16
MAX_DIRECTORY_ENTRIES = 4096
COMMAND_TIMEOUT = 5.0
COLLECTION_TIMEOUT = 180.0
MODES = {b"40000", b"100644", b"100755", b"120000", b"160000"}


@dataclass(frozen=True)
class Selection:
    repository: str
    git_dir: Path
    commit: str
    paths: tuple


def no_link(path, *, directory=False, optional=False):
    try:
        info = path.lstat()
    except FileNotFoundError:
        if optional:
            return False
        raise
    require(not stat.S_ISLNK(info.st_mode) and not
            (getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)),
            "symlink or reparse point refused")
    require(stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode),
            "unexpected filesystem object")
    return True


def local_absolute(value):
    require(isinstance(value, str) and len(value) <= 4096 and not value.startswith(("//", "\\\\")),
            "explicit local absolute path required")
    path = Path(value)
    require(path.is_absolute() and ".." not in path.parts, "explicit local absolute path required")
    return path


def check_directory_chain(path):
    for parent in reversed((path, *path.parents)):
        no_link(parent, directory=True)


def load_selection(path):
    with Path(path).open("rb") as stream:
        raw = stream.read(MAX_SELECTION_BYTES + 1)
    require(0 < len(raw) <= MAX_SELECTION_BYTES, "selection byte budget exceeded")
    obj = json.loads(raw.decode("utf-8"), object_pairs_hook=reconnect.unique_pairs,
                     parse_constant=reconnect.bad_constant)
    require(isinstance(obj, dict) and set(obj) == {"schema", "repositories"} and
            obj["schema"] == SELECTION_SCHEMA and isinstance(obj["repositories"], list) and
            0 < len(obj["repositories"]) <= reconnect.MAX_REPOSITORIES, "invalid selection schema")
    selections, seen, count = [], set(), 0
    for row in obj["repositories"]:
        require(isinstance(row, dict) and set(row) == {"repository", "git_dir", "commit", "paths"},
                "invalid repository selection")
        repo, oid, paths = row["repository"], row["commit"], row["paths"]
        require(isinstance(repo, str) and reconnect.REPO.fullmatch(repo) and
                repo.split("/")[1] not in (".", ".."), "invalid repository label")
        require(repo.casefold() not in seen, "duplicate repository selection")
        seen.add(repo.casefold())
        require(isinstance(oid, str) and reconnect.COMMIT.fullmatch(oid), "full commit identifier required")
        require(isinstance(paths, list) and bool(paths), "explicit document paths required")
        for name in paths:
            require(reconnect.relative_path(name) and len(name.split("/")) <= MAX_DEPTH,
                    "invalid selected document path")
            name.encode("utf-8")
        require(len(paths) == len(set(paths)), "duplicate document selection")
        count += len(paths)
        require(count <= reconnect.MAX_DOCS, "document count budget exceeded")
        root = local_absolute(row["git_dir"])
        check_directory_chain(root)
        selections.append(Selection(repo, root, oid, tuple(sorted(paths))))
    return tuple(sorted(selections, key=lambda x: x.repository.casefold())), sha(raw)


def check_object_store(git_dir):
    objects = git_dir / "objects"
    no_link(objects, directory=True)
    info = objects / "info"
    if no_link(info, directory=True, optional=True):
        # Never use a store that can lead to other object databases.
        for name in ("alternates", "http-alternates"):
            require(not os.path.lexists(info / name), "alternate object store refused")
        with os.scandir(info) as entries:
            for i, entry in enumerate(entries, 1):
                require(i <= MAX_DIRECTORY_ENTRIES, "object info directory budget exceeded")
                p = Path(entry.path)
                # Split commit graph is not needed by cat-file; permit local directory only.
                no_link(p, directory=entry.is_dir(follow_symlinks=False))
    packs = objects / "pack"
    if no_link(packs, directory=True, optional=True):
        with os.scandir(packs) as entries:
            for i, entry in enumerate(entries, 1):
                require(i <= MAX_DIRECTORY_ENTRIES, "pack directory budget exceeded")
                require(not entry.name.endswith(".promisor"), "promisor object store refused")
                no_link(Path(entry.path))
    return objects


class Budget:
    def __init__(self):
        self.deadline = time.monotonic() + COLLECTION_TIMEOUT
        self.objects = 0
        self.size = 0

    def timeout(self):
        remaining = self.deadline - time.monotonic()
        require(remaining > 0, "collection time budget exceeded")
        return min(COMMAND_TIMEOUT, remaining)

    def account(self, size):
        self.objects += 1
        self.size += size
        require(self.objects <= MAX_OBJECTS and self.size <= MAX_OBJECT_BYTES, "Git object budget exceeded")


def bounded_command(argv, env, cwd, cap, budget):
    """Drain at most cap+1 bytes, enforce deadline, suppress raw errors/content."""
    deadline = time.monotonic() + budget.timeout()
    proc = subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, shell=False)
    outcome = []

    def reader():
        try:
            outcome.append(proc.stdout.read(cap + 1))
        except OSError:
            outcome.append(None)

    thread = threading.Thread(target=reader, daemon=True)
    try:
        thread.start()
        thread.join(max(0, deadline - time.monotonic()))
        require(not thread.is_alive() and len(outcome) == 1 and outcome[0] is not None and
                len(outcome[0]) <= cap, "Git output or timeout budget exceeded")
        try:
            require(proc.wait(timeout=max(0, deadline - time.monotonic())) == 0, "Git object unavailable")
        except subprocess.TimeoutExpired as exc:
            raise ValueError("Git command timeout") from exc
        return outcome[0]
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait()
        # No child process is expected: Git is constrained to local cat-file operations.
        thread.join(timeout=1)
        proc.stdout.close()


class ObjectReader:
    def __init__(self, git, scratch, selection, budget):
        self.git, self.scratch, self.selection, self.budget = git, scratch, selection, budget
        self.objects = check_object_store(selection.git_dir)
        self.algorithm = "sha1" if len(selection.commit) == 40 else "sha256"
        self.oid_len = len(selection.commit)
        # Controlled, temporary bare metadata, with no source config/refs/hooks.
        (scratch / "objects").mkdir()
        (scratch / "refs").mkdir()
        (scratch / "HEAD").write_text("ref: refs/heads/unused\n", encoding="ascii")
        config = "[core]\n\trepositoryformatversion = " + ("0" if self.algorithm == "sha1" else "1") + "\n\tbare = true\n"
        if self.algorithm == "sha256":
            config += "[extensions]\n\tobjectFormat = sha256\n"
        (scratch / "config").write_text(config, encoding="ascii")
        # Drop inherited Git configuration, credential helpers, tracing and environment overrides.
        self.env = {k: v for k, v in os.environ.items()
                    if k.upper() in {"PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "TEMP", "TMP"}}
        self.env.update({"HOME": str(scratch), "USERPROFILE": str(scratch), "XDG_CONFIG_HOME": str(scratch),
                         "LC_ALL": "C", "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
                         "GIT_CONFIG_SYSTEM": os.devnull, "GIT_TERMINAL_PROMPT": "0",
                         "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": "",
                         "GIT_PROTOCOL_FROM_USER": "0", "GIT_OPTIONAL_LOCKS": "0",
                         "GIT_NO_REPLACE_OBJECTS": "1", "GIT_OBJECT_DIRECTORY": str(self.objects)})
        self.prefix = [git, "--git-dir", str(scratch), "--no-replace-objects", "--no-optional-locks",
                       "-c", "protocol.allow=never", "-c", "core.fsmonitor=false", "cat-file"]

    def oid(self, value):
        require(isinstance(value, str) and len(value) == self.oid_len and reconnect.COMMIT.fullmatch(value),
                "invalid Git object ID")
        return value

    def command(self, args, cap):
        return bounded_command(self.prefix + args, self.env, self.scratch, cap, self.budget)

    def read(self, oid, kind, cap):
        self.oid(oid)
        # Reject direct loose-object symlinks (including reparse points) before Git reads.
        loose_dir = self.objects / oid[:2]
        if no_link(loose_dir, directory=True, optional=True):
            no_link(loose_dir / oid[2:], optional=True)
        require(self.command(["-t", oid], 64) in ((kind + "\n").encode("ascii"),
                                                  (kind + "\r\n").encode("ascii")),
                "unexpected Git object type")
        value = self.command(["-s", oid], 64)
        require(re.fullmatch(rb"[0-9]{1,12}\r?\n", value), "invalid Git object size")
        size = int(value)
        require(0 < size <= cap, "Git object size budget exceeded")
        self.budget.account(size)
        content = self.command([kind, oid], size)
        require(len(content) == size, "Git object length mismatch")
        digest = hashlib.new(self.algorithm, f"{kind} {size}\0".encode("ascii") + content).hexdigest()
        require(hmac.compare_digest(digest, oid), "Git object hash mismatch")
        return content

    def root_tree(self):
        body = self.read(self.selection.commit, "commit", MAX_COMMIT_BYTES)
        first = body.split(b"\n", 1)[0]
        require(first.startswith(b"tree "), "commit tree header missing")
        return self.oid(first[5:].decode("ascii"))

    def tree_entry(self, tree, name):
        data = self.read(tree, "tree", MAX_TREE_BYTES)
        width, offset, found, seen = self.oid_len // 2, 0, None, set()
        while offset < len(data):
            space = data.find(b" ", offset)
            nul = data.find(b"\0", space + 1) if space >= 0 else -1
            require(space > offset and nul > space + 1 and nul + 1 + width <= len(data), "invalid Git tree")
            mode, entry = data[offset:space], data[space+1:nul]
            require(mode in MODES and b"/" not in entry and entry not in (b".", b"..") and
                    entry not in seen, "invalid or duplicate tree entry")
            seen.add(entry)
            oid = data[nul+1:nul+1+width].hex()
            if entry == name:
                found = (mode, oid)
            offset = nul + 1 + width
        require(found is not None, "selected repository document unavailable")
        return found

    def document(self, root, path):
        tree, chain = root, []
        pieces = path.split("/")
        for i, piece in enumerate(pieces):
            chain.append(tree)
            mode, oid = self.tree_entry(tree, piece.encode("utf-8"))
            if i < len(pieces) - 1:
                require(mode == b"40000", "selected path traverses non-tree entry")
                tree = oid
            else:
                require(mode in (b"100644", b"100755"), "selected document not a regular Git blob")
                raw = self.read(oid, "blob", reconnect.MAX_DOC_BYTES)
        return raw, oid, chain, mode.decode("ascii")


def prepare_collection(selection_path):
    selections, manifest_sha = load_selection(selection_path)
    git = shutil.which("git")
    require(git is not None, "trusted local Git executable required")
    git = str(Path(git).absolute())
    temp_root = Path(tempfile.gettempdir()).resolve()
    # Refuse a caller-configured temporary root inside any selected checkout/store.
    for item in selections:
        root = item.git_dir.parent if item.git_dir.name == ".git" else item.git_dir
        require(not temp_root.is_relative_to(root.resolve()), "temporary directory inside selected repository")
    budget = Budget()
    docs, receipts = [], []
    content_bytes = 0
    for selection in selections:
        # Temporary work area is not inside the selected source repository.
        with tempfile.TemporaryDirectory(prefix="phiremember-git-", dir=temp_root) as tmp:
            scratch = Path(tmp).resolve()
            reader = ObjectReader(git, scratch, selection, budget)
            root = reader.root_tree()
            for path in selection.paths:
                raw, blob, chain, mode = reader.document(root, path)
                content_bytes += len(raw)
                require(content_bytes <= reconnect.MAX_CATALOG_BYTES, "catalog content budget exceeded")
                content = raw.decode("utf-8")
                digest = sha(raw)
                docs.append({"repository": selection.repository, "commit": selection.commit,
                             "path": path, "content": content, "content_sha256": digest})
                receipts.append({"repository": selection.repository, "commit": selection.commit, "path": path,
                                 "object_format": reader.algorithm, "tree_chain": chain, "blob": blob,
                                 "mode": mode, "bytes": len(raw), "content_sha256": digest})
    catalog_raw = canonical({"schema": reconnect.CATALOG_SCHEMA, "documents": docs})
    catalog = reconnect.parse_catalog(catalog_raw)
    preview = {"schema": PREVIEW_SCHEMA, "status": "local_git_object_chain_verified",
               "authority": "none", "selection_sha256": manifest_sha, "catalog_sha256": catalog.sha256,
               "repositories": catalog.repositories, "documents": len(docs), "catalog_bytes": len(catalog_raw),
               "objects_read": budget.objects, "object_bytes_read": budget.size,
               "repository_identity": "operator_label_not_verified_remote_identity",
               "document_receipts": receipts}
    return selections, catalog_raw, preview, sha(canonical(preview))


def preview_collection(selection_path):
    _, _, preview, approval = prepare_collection(selection_path)
    return dict(preview, approval_sha256=approval)


def collect(selection_path, out, approval):
    selections, raw, preview, expected = prepare_collection(selection_path)
    require(digest_field(approval) and hmac.compare_digest(approval, expected), "collection approval mismatch")
    path = local_absolute(str(out))
    check_directory_chain(path.parent)
    target = path.resolve()
    for item in selections:
        # Explicit normal .git worktree or bare repository root; do not write inside either.
        root = item.git_dir.parent if item.git_dir.name == ".git" else item.git_dir
        require(not target.is_relative_to(root.resolve()), "catalog output must be outside selected repositories")
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0), 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        path.unlink()
        raise
    return dict(preview, status="private_plaintext_catalog_created", approval_sha256=expected)
