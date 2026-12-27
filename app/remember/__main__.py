"""Explicit operator CLI, offline. No automatic provider login or network service."""
from __future__ import annotations

import argparse
import getpass
import json
import sys
import sqlite3
import zipfile
from pathlib import Path

from cryptography.exceptions import InvalidTag

from .capture import FORMATS, JSON_FORMATS, PROVIDERS, ROLES, prepare, read_source
from .adapters import available, inspect
from .bulk import MAX_DEPTH, preview_folder
from .discovery import CATEGORIES, connections, context_preview, search
from .vault import Vault
from .stream import preview_stream
from .report import render, save_new
from .timeline import timeline
from .rediscovery import rediscover
from .rediscovery_report import report as rediscovery_report
from .review_queue import ACTIONS, apply_queue, list_queue, load as load_queue, preview_queue
from .reconnect import inspect_catalog, load_catalog, reconnect
from .repo_collect import collect, preview_collection
from .repo_inventory import inspect_inventory, preview_selection, build_selection
from .pilot import run_pilot
from .export_review import read_fixture, review as review_export
from .export_fixtures import run_export_fixture_check
from .integrity_fixtures import run_integrity_fixture_check
from . import integrity, bridge, inbox, trust, ledger, incubator, convergence, constellation, lineage
from .bridge_fixtures import run_bridge_fixture_check
from .inbox_fixtures import run_inbox_fixture_check
from .trust_fixtures import run_trust_fixture_check
from .ledger_fixtures import run_ledger_fixture_check
from .qualification import run_qualification
from .intake import review_manifest


def emit(value):
    print(json.dumps(value, ensure_ascii=True, indent=2))


def arguments():
    p = argparse.ArgumentParser(description="ΦRemember369 research candidate — approved non-sensitive fixtures only")
    sub = p.add_subparsers(dest="command", required=True)

    def command(name, *, vault=True):
        x = sub.add_parser(name)
        if vault:
            x.add_argument("--vault", required=True, type=Path)
        return x

    x = command("adapters", vault=False)
    x.add_argument("--provider", choices=sorted(PROVIDERS), required=True)
    x = command("inspect-format", vault=False)
    x.add_argument("source", type=Path)
    x.add_argument("--provider", choices=sorted(PROVIDERS), required=True)
    x.add_argument("--account", required=True)
    x.add_argument("--member", help="exact member for ZIP inspection")
    x.add_argument("--fixture-only", action="store_true", required=True)
    x = command("intake-review", vault=False)
    x.add_argument("manifest", type=Path)
    x.add_argument("--fixture-only", action="store_true", required=True)
    x = command("intake-import")
    x.add_argument("manifest", type=Path)
    x.add_argument("--approve-sha256", required=True)
    x.add_argument("--fixture-only", action="store_true", required=True)
    x = command("qualification-check", vault=False)
    x.add_argument("--scratch-parent", required=True, type=Path)
    x.add_argument("--out", required=True, type=Path)
    x.add_argument("--fixture-only", action="store_true", required=True)
    x = command("ledger-fixture-check", vault=False)
    x.add_argument("--scratch-parent", required=True, type=Path)
    x.add_argument("--out", required=True, type=Path)
    x.add_argument("--fixture-only", action="store_true", required=True)
    for name in ("ledger-init","ledger-view","ledger-consume","ledger-revoke"):
        x = command(name)
        x.add_argument("--checkpoint", required=True, type=Path)
        x.add_argument("--ledger", required=True, type=Path)
        x.add_argument("--owner-fingerprint", required=True)
        x.add_argument("--fixture-only", action="store_true", required=True)
        if name != "ledger-init":
            x.add_argument("--expected-tip-sha256", required=True)
        if name in ("ledger-consume","ledger-revoke"):
            x.add_argument("--owner-public-key", required=True)
        if name=="ledger-consume":
            x.add_argument("--inbox", required=True, type=Path)
            x.add_argument("--capsule", required=True, type=Path)
            x.add_argument("--recipient", required=True)
            x.add_argument("--grant", required=True, type=Path)
            x.add_argument("--proof", required=True, type=Path)
            x.add_argument("--challenge", required=True)
            x.add_argument("--expected-inbox-sha256", required=True)
        if name=="ledger-revoke":
            x.add_argument("--revocation", required=True, type=Path)
    x = command("trust-fixture-check", vault=False)
    x.add_argument("--scratch-parent", required=True, type=Path)
    x.add_argument("--out", required=True, type=Path)
    x.add_argument("--fixture-only", action="store_true", required=True)
    for name in ("trust-scope","trust-check"):
        x = command(name)
        x.add_argument("--checkpoint", required=True, type=Path)
        x.add_argument("--inbox", required=True, type=Path)
        x.add_argument("--capsule", required=True, type=Path)
        x.add_argument("--recipient", required=True)
        x.add_argument("--fixture-only", action="store_true", required=True)
        if name == "trust-check":
            x.add_argument("--grant", required=True, type=Path)
            x.add_argument("--proof", required=True, type=Path)
            x.add_argument("--owner-public-key", required=True)
            x.add_argument("--owner-fingerprint", required=True)
            x.add_argument("--challenge", required=True)
            x.add_argument("--expected-inbox-sha256", required=True)
    x = command("inbox-fixture-check", vault=False)
    x.add_argument("--scratch-parent", required=True, type=Path)
    x.add_argument("--out", required=True, type=Path)
    x.add_argument("--fixture-only", action="store_true", required=True)
    for name in ("inbox-list", "inbox-report", "inbox-preview", "inbox-apply"):
        x = command(name)
        x.add_argument("--checkpoint", required=True, type=Path)
        x.add_argument("--inbox", type=Path, required=name in ("inbox-list","inbox-report"))
        x.add_argument("--fixture-only", action="store_true", required=True)
        if name != "inbox-list":
            x.add_argument("--out", required=True, type=Path)
        if name in ("inbox-preview","inbox-apply"):
            x.add_argument("--action", choices=sorted(inbox.ACTIONS), required=True)
            x.add_argument("--capsule", type=Path)
            x.add_argument("--recipient")
            x.add_argument("--capsule-sha256")
        if name == "inbox-apply":
            x.add_argument("--approve-sha256", required=True)
    x = command("bridge-fixture-check", vault=False)
    x.add_argument("--scratch-parent", required=True, type=Path)
    x.add_argument("--out", required=True, type=Path)
    x.add_argument("--fixture-only", action="store_true", required=True)
    for name in ("bridge-preview", "bridge-pack", "bridge-inspect", "bridge-open"):
        x = command(name)
        x.add_argument("--checkpoint", required=True, type=Path)
        x.add_argument("--recipient", required=True)
        x.add_argument("--fixture-only", action="store_true", required=True)
        if name in ("bridge-preview", "bridge-pack"):
            x.add_argument("--message-id", action="append", required=True)
            x.add_argument("--out", type=Path, required=True)
        else:
            x.add_argument("--capsule", type=Path, required=True)
        if name in ("bridge-pack", "bridge-open"):
            x.add_argument("--approve-sha256", required=True)
    x = command("integrity-fixture-check", vault=False)
    x.add_argument("--scratch-parent", required=True, type=Path)
    x.add_argument("--out", required=True, type=Path)
    x.add_argument("--fixture-only", action="store_true", required=True)
    for name in ("vault-checkpoint", "vault-checkpoint-verify", "vault-backup-preview", "vault-backup"):
        x = command(name)
        x.add_argument("--fixture-only", action="store_true", required=True)
        if name == "vault-checkpoint-verify":
            x.add_argument("--checkpoint", type=Path, required=True)
        else:
            x.add_argument("--out", type=Path, required=name != "vault-checkpoint")
        if name == "vault-backup":
            x.add_argument("--approve-sha256", required=True)
    x = command("export-fixture-check", vault=False)
    x.add_argument("--scratch-parent", required=True, type=Path)
    x.add_argument("--out", required=True, type=Path)
    x.add_argument("--fixture-only", action="store_true", required=True)
    x = command("export-review", vault=False)
    x.add_argument("source", type=Path)
    x.add_argument("--provider", choices=sorted(PROVIDERS), required=True)
    x.add_argument("--account", required=True)
    x.add_argument("--format", choices=FORMATS, required=True)
    x.add_argument("--member", help="exact ZIP member, mandatory for ZIP")
    x.add_argument("--fixture-only", action="store_true", required=True)
    for name in ("preview", "import"):
        x = command(name, vault=name == "import")
        x.add_argument("source", type=Path)
        x.add_argument("--provider", choices=sorted(PROVIDERS), required=True)
        x.add_argument("--account", required=True, help="operator-selected account alias, not a credential")
        x.add_argument("--format", choices=FORMATS, required=True)
        x.add_argument("--member", help="exact JSON member of explicitly selected ZIP")
        if name == "import":
            x.add_argument("--approve-sha256", required=True)
            x.add_argument("--fixture-only", action="store_true", required=True,
                           help="attest that the selected input is non-sensitive test data")
    for name in ("folder-preview", "folder-import"):
        x = command(name, vault=name == "folder-import")
        x.add_argument("folder", type=Path, help="dedicated test export folder only")
        x.add_argument("--provider", choices=sorted(PROVIDERS), required=True)
        x.add_argument("--account", required=True, help="operator-selected account alias, not a credential")
        x.add_argument("--format", choices=FORMATS, required=True)
        x.add_argument("--depth", type=int, choices=range(MAX_DEPTH + 1), default=0,
                       help="subfolder scan depth; default 0 (top-level files only)")
        x.add_argument("--member", help="exact JSON member applied to each selected ZIP only")
        x.add_argument("--fixture-only", action="store_true", required=True,
                       help="attest that the dedicated folder contains only non-sensitive test data")
        if name == "folder-import":
            x.add_argument("--approve-sha256", required=True)
    for name in ("stream-preview", "stream-import"):
        x = command(name, vault=name == "stream-import")
        x.add_argument("source", type=Path, help="plain UTF-8 JSON conversation array")
        x.add_argument("--provider", choices=sorted(PROVIDERS), required=True)
        x.add_argument("--account", required=True)
        x.add_argument("--format", choices=JSON_FORMATS, required=True)
        x.add_argument("--fixture-only", action="store_true", required=True)
        if name == "stream-import":
            x.add_argument("--approve-sha256", required=True)
    for name in ("stream-restore", "stream-delete"):
        x = command(name)
        x.add_argument("--stream-id", required=True)
        x.add_argument("--approve-stream-id", required=True)
        if name == "stream-restore":
            x.add_argument("--out", required=True, type=Path)
    command("init")
    command("list")
    command("verify")
    for name in ("search", "seeds"):
        x = command(name)
        x.add_argument("--query", required=name == "search", default="")
        x.add_argument("--provider", choices=sorted(PROVIDERS))
        x.add_argument("--account")
        x.add_argument("--role", choices=sorted(ROLES))
        x.add_argument("--category", choices=sorted(CATEGORIES))
        x.add_argument("--limit", type=int, default=20)
        x.add_argument("--show-text", action="store_true", help="explicitly display private source text locally")
    for name in ("rediscover", "rediscover-report"):
        x = command(name)
        x.add_argument("--per-provider", type=int, default=3)
        x.add_argument("--queue", type=Path)
        x.add_argument("--expected-queue-sha256")
        x.add_argument("--show-excerpts", action="store_true")
        x.add_argument("--fixture-only", action="store_true", required=True)
        if name == "rediscover-report":
            x.add_argument("--out", required=True, type=Path)
    x = command("timeline")
    x.add_argument("--query", default="")
    x.add_argument("--provider", choices=sorted(PROVIDERS))
    x.add_argument("--account")
    x.add_argument("--role", choices=sorted(ROLES | {"all"}), default="user")
    x.add_argument("--category", choices=sorted(set(CATEGORIES) | {"seed", "any"}), default="seed")
    x.add_argument("--since", help="inclusive UTC day YYYY-MM-DD")
    x.add_argument("--until", help="inclusive UTC day YYYY-MM-DD")
    x.add_argument("--order", choices=("newest", "oldest"), default="newest")
    x.add_argument("--limit", type=int, default=30)
    x.add_argument("--unplaced-limit", type=int, default=30)
    x = command("connections")
    x.add_argument("--query", required=True)
    x.add_argument("--limit", type=int, choices=range(1, 21), default=20)
    x = command("context")
    x.add_argument("--recipient", required=True)
    x.add_argument("--message-id", action="append", required=True)
    x.add_argument("--show-text", action="store_true")
    x.add_argument("--approve-sha256")
    for name in ("queue-preview", "queue-apply"):
        x = command(name)
        x.add_argument("--queue", type=Path, help="omit only to start a new queue")
        x.add_argument("--message-id", required=True)
        x.add_argument("--action", choices=sorted(ACTIONS), required=True)
        x.add_argument("--fixture-only", action="store_true", required=True)
        if name == "queue-apply":
            x.add_argument("--out", required=True, type=Path)
            x.add_argument("--approve-sha256", required=True)
    x = command("queue-list")
    x.add_argument("--queue", required=True, type=Path)
    x = command("synthetic-pilot", vault=False)
    x.add_argument("--scratch-parent", required=True, type=Path)
    x.add_argument("--out", required=True, type=Path)
    x.add_argument("--fixture-only", action="store_true", required=True)
    x = command("repo-inventory-inspect", vault=False)
    x.add_argument("--inventory", required=True, type=Path)
    for name in ("repo-selection-preview", "repo-selection-build"):
        x = command(name, vault=False)
        x.add_argument("--inventory", required=True, type=Path)
        x.add_argument("--bindings", required=True, type=Path)
        x.add_argument("--batch-size", type=int, choices=range(1, 10), default=3)
        x.add_argument("--batch-index", type=int, default=1)
        x.add_argument("--include-private", action="store_true", help="planning scope only; not collection consent")
        if name == "repo-selection-build":
            x.add_argument("--out", required=True, type=Path)
            x.add_argument("--approve-sha256", required=True)
    for name in ("repo-collect-preview", "repo-collect"):
        x = command(name, vault=False)
        x.add_argument("--selection", required=True, type=Path)
        x.add_argument("--fixture-only", action="store_true", required=True)
        if name == "repo-collect":
            x.add_argument("--out", required=True, type=Path)
            x.add_argument("--approve-sha256", required=True)
    x = command("repo-catalog-inspect", vault=False)
    x.add_argument("--catalog", required=True, type=Path)
    x.add_argument("--fixture-only", action="store_true", required=True)
    x = command("reconnect")
    x.add_argument("--catalog", required=True, type=Path)
    x.add_argument("--message-id", action="append")
    x.add_argument("--queue", type=Path)
    x.add_argument("--limit", type=int, default=9)
    x.add_argument("--fixture-only", action="store_true", required=True)
    for name in ("incubator-preview", "incubator-export"):
        x = command(name)
        x.add_argument("--queue", required=True, type=Path)
        x.add_argument("--expected-queue-sha256", required=True)
        x.add_argument("--catalog", required=True, type=Path)
        x.add_argument("--expected-catalog-sha256", required=True)
        x.add_argument("--message-id", action="append", required=True)
        x.add_argument("--limit", type=int, default=3)
        x.add_argument("--fixture-only", action="store_true", required=True)
        if name == "incubator-export":
            x.add_argument("--out", type=Path, required=True)
            x.add_argument("--approve-sha256", required=True)
    for name in ("convergence-preview", "convergence-export", "constellation-report"):
        x = command(name)
        x.add_argument("--queue", required=True, type=Path)
        x.add_argument("--expected-queue-sha256", required=True)
        x.add_argument("--message-id", action="append", required=True)
        x.add_argument("--fixture-only", action="store_true", required=True)
        if name != "convergence-preview":
            x.add_argument("--out", type=Path, required=True)
            x.add_argument("--approve-sha256", required=True)
    for name in ("lineage-preview", "lineage-export"):
        x = command(name)
        x.add_argument("--queue", required=True, type=Path)
        x.add_argument("--expected-queue-sha256", required=True)
        x.add_argument("--message-id", action="append", required=True)
        x.add_argument("--catalog", type=Path)
        x.add_argument("--expected-catalog-sha256")
        x.add_argument("--fixture-only", action="store_true", required=True)
        if name == "lineage-export":
            x.add_argument("--out", type=Path, required=True)
            x.add_argument("--approve-sha256", required=True)
    x = command("report")
    x.add_argument("--catalog", type=Path, help="optional catalog; requires --queue and --fixture-only")
    x.add_argument("--fixture-only", action="store_true")
    x.add_argument("--queue", type=Path, help="optional explicit encrypted review snapshot")
    x.add_argument("--query", required=True)
    x.add_argument("--out", required=True, type=Path)
    x = command("restore-source")
    x.add_argument("--batch-id", required=True)
    x.add_argument("--approve-batch-id", required=True)
    x.add_argument("--out", required=True, type=Path)
    x = command("delete")
    x.add_argument("--batch-id", required=True)
    x.add_argument("--approve-batch-id", required=True)
    return p.parse_args()


def stats(record):
    return {"provider": record["provider"], "account": record["account"],
            "source_sha256": record["source_sha256"], "format": record["format"],
            "conversations": len(record["conversations"]),
            "messages": sum(len(c["messages"]) for c in record["conversations"]),
            "unsupported_parts": sum(m["unsupported_parts"] for c in record["conversations"] for m in c["messages"])}


def main():
    args = arguments()
    try:
        if args.command == "adapters":
            emit({"status": "inventory_only", "provider": args.provider, "adapters": available(args.provider)})
            return 0
        if args.command == "inspect-format":
            emit(inspect(read_source(args.source), provider=args.provider, account=args.account,
                         member=args.member))
            return 0
        if args.command == "intake-review":
            emit(review_manifest(args.manifest))
            return 0
        if args.command == "qualification-check":
            emit(run_qualification(args.scratch_parent, args.out))
            return 0
        if args.command == "ledger-fixture-check":
            emit(run_ledger_fixture_check(args.scratch_parent,args.out))
            return 0
        if args.command in ("ledger-init","ledger-view","ledger-consume","ledger-revoke"):
            expected=integrity.read_checkpoint(args.checkpoint)
            password=getpass.getpass("Archive passphrase (local only): ")
            scope=(args.vault,password,expected,args.ledger,args.owner_fingerprint)
            if args.command=="ledger-init":
                emit(ledger.init(*scope))
            elif args.command=="ledger-view":
                emit(ledger.view(*scope,args.expected_tip_sha256))
            elif args.command=="ledger-consume":
                emit(ledger.consume(*scope,args.expected_tip_sha256,args.inbox,args.capsule,args.recipient,
                     trust.read_document(args.grant),trust.read_document(args.proof),args.owner_public_key,
                     args.challenge,args.expected_inbox_sha256))
            else:
                emit(ledger.revoke(*scope,args.expected_tip_sha256,args.owner_public_key,trust.read_document(args.revocation)))
            return 0
        if args.command == "trust-fixture-check":
            emit(run_trust_fixture_check(args.scratch_parent,args.out))
            return 0
        if args.command in ("trust-scope","trust-check"):
            expected=integrity.read_checkpoint(args.checkpoint)
            password=getpass.getpass("Archive passphrase (local only): ")
            scope=(args.vault,password,expected,args.inbox,args.capsule,args.recipient)
            if args.command == "trust-scope":
                emit({"status":"scope_preview_only","authority":"none","scope":trust.scope_for(*scope)})
            else:
                emit(trust.check(*scope,trust.read_document(args.grant),trust.read_document(args.proof),
                                 args.owner_public_key,args.owner_fingerprint,args.challenge,args.expected_inbox_sha256))
            return 0
        if args.command == "inbox-fixture-check":
            emit(run_inbox_fixture_check(args.scratch_parent,args.out))
            return 0
        if args.command in ("inbox-list", "inbox-report", "inbox-preview", "inbox-apply"):
            expected = integrity.read_checkpoint(args.checkpoint)
            password = getpass.getpass("Archive passphrase (local only): ")
            scope = (args.vault,password,expected,args.inbox)
            if args.command == "inbox-list":
                emit(inbox.view(*scope))
            elif args.command == "inbox-report":
                emit(inbox.report(*scope,args.out))
            else:
                options = dict(capsule=args.capsule,recipient=args.recipient,capsule_sha256=args.capsule_sha256)
                if args.command == "inbox-preview":
                    emit(inbox.preview(*scope,args.out,args.action,**options))
                else:
                    emit(inbox.apply(*scope,args.out,args.action,approval=args.approve_sha256,**options))
            return 0
        if args.command == "bridge-fixture-check":
            emit(run_bridge_fixture_check(args.scratch_parent, args.out))
            return 0
        if args.command in ("bridge-preview", "bridge-pack", "bridge-inspect", "bridge-open"):
            expected = integrity.read_checkpoint(args.checkpoint)
            password = getpass.getpass("Archive passphrase (local only): ")
            scope = (args.vault, password, expected, args.recipient)
            if args.command == "bridge-preview":
                emit(bridge.preview(*scope, args.message_id, args.out))
            elif args.command == "bridge-pack":
                emit(bridge.pack(*scope, args.message_id, args.out, args.approve_sha256))
            elif args.command == "bridge-inspect":
                emit(bridge.inspect(*scope, args.capsule))
            else:
                emit(bridge.reveal(*scope, args.capsule, args.approve_sha256))
            return 0
        if args.command == "integrity-fixture-check":
            emit(run_integrity_fixture_check(args.scratch_parent, args.out))
            return 0
        if args.command in ("vault-checkpoint", "vault-checkpoint-verify", "vault-backup-preview", "vault-backup"):
            password = getpass.getpass("Archive passphrase (local only): ")
            if args.command == "vault-checkpoint":
                emit(integrity.checkpoint(args.vault, password, args.out))
            elif args.command == "vault-checkpoint-verify":
                emit(integrity.verify_checkpoint(args.vault, password, integrity.read_checkpoint(args.checkpoint)))
            elif args.command == "vault-backup-preview":
                emit(integrity.backup_preview(args.vault, password, args.out))
            else:
                emit(integrity.backup(args.vault, password, args.out, args.approve_sha256))
            return 0
        if args.command == "export-fixture-check":
            emit(run_export_fixture_check(args.scratch_parent, args.out))
            return 0
        if args.command == "export-review":
            emit(review_export(read_fixture(args.source), provider=args.provider, account=args.account,
                               fmt=args.format, member=args.member))
            return 0
        if args.command in ("preview", "import"):
            raw = read_source(args.source)
            record, digest = prepare(raw, args.provider, args.account, args.format, args.member)
            if args.command == "preview":
                emit(dict(stats(record), approval_sha256=digest, status="preview_only"))
                return 0
        if args.command == "folder-preview":
            emit(preview_folder(args.folder, provider=args.provider, account=args.account,
                                fmt=args.format, depth=args.depth, member=args.member))
            return 0
        if args.command == "stream-preview":
            emit(preview_stream(args.source, provider=args.provider, account=args.account,
                                fmt=args.format))
            return 0
        if args.command == "synthetic-pilot":
            emit(run_pilot(args.scratch_parent, args.out))
            return 0
        if args.command == "repo-inventory-inspect":
            emit(inspect_inventory(args.inventory))
            return 0
        if args.command in ("repo-selection-preview", "repo-selection-build"):
            scope = dict(batch_size=args.batch_size, batch_index=args.batch_index,
                         include_private=args.include_private)
            if args.command == "repo-selection-preview":
                emit(preview_selection(args.inventory, args.bindings, **scope))
            else:
                emit(build_selection(args.inventory, args.bindings, args.out, args.approve_sha256, **scope))
            return 0
        if args.command == "repo-collect-preview":
            emit(preview_collection(args.selection))
            return 0
        if args.command == "repo-collect":
            emit(collect(args.selection, args.out, args.approve_sha256))
            return 0
        if args.command == "repo-catalog-inspect":
            emit(inspect_catalog(load_catalog(args.catalog)))
            return 0
        if args.command == "report" and args.catalog is not None and (args.queue is None or not args.fixture_only):
            raise ValueError("catalog report requires explicit queue and fixture attestation")
        password = getpass.getpass("Archive passphrase (local only): ")
        if args.command == "init":
            if password != getpass.getpass("Repeat passphrase: "):
                raise ValueError("passphrases do not match")
        vault = Vault(args.vault, password, create=args.command == "init")
        if args.command == "init":
            emit({"status": "initialized"})
        elif args.command == "import":
            emit(vault.import_source(raw, provider=args.provider, account=args.account,
                                     fmt=args.format, approval=args.approve_sha256, member=args.member))
        elif args.command == "intake-import":
            emit(vault.import_intake(args.manifest, approval=args.approve_sha256))
        elif args.command == "folder-import":
            emit(vault.import_folder(args.folder, provider=args.provider, account=args.account,
                                     fmt=args.format, depth=args.depth, member=args.member,
                                     approval=args.approve_sha256))
        elif args.command == "stream-import":
            emit(vault.import_stream(args.source, provider=args.provider, account=args.account,
                                     fmt=args.format, approval=args.approve_sha256))
        elif args.command == "stream-restore":
            emit({"status": "private_plaintext_stream_restored",
                  "segments": vault.restore_stream(args.stream_id, args.approve_stream_id, args.out)})
        elif args.command == "stream-delete":
            emit({"deleted_segments": vault.delete_stream(args.stream_id, args.approve_stream_id),
                  "physical_erasure": "not_verified"})
        elif args.command == "list":
            emit([dict(stats(r), batch_id=b, **({"stream": r["stream"]} if "stream" in r else {}))
                  for b, r in vault.records()])
        elif args.command == "verify":
            emit({"status": "verified_local_integrity", "batches": vault.verify()})
        elif args.command in ("search", "seeds"):
            emit(search(vault, args.query, args.limit, provider=args.provider, account=args.account,
                        role=args.role, category=args.category, include_text=args.show_text, seeds=args.command == "seeds"))
        elif args.command == "rediscover":
            emit(rediscover(vault, args.queue, args.expected_queue_sha256,
                            limit=args.per_provider, include_excerpts=args.show_excerpts))
        elif args.command == "rediscover-report":
            emit(rediscovery_report(vault, args.out, args.queue, args.expected_queue_sha256,
                                    limit=args.per_provider, include_excerpts=args.show_excerpts))
        elif args.command == "timeline":
            emit(timeline(vault, args.query, args.limit, provider=args.provider, account=args.account,
                          role=None if args.role == "all" else args.role, category=args.category,
                          since=args.since, until=args.until, order=args.order,
                          unplaced_limit=args.unplaced_limit))
        elif args.command == "connections":
            emit(connections(vault, args.query, args.limit))
        elif args.command == "context":
            packet, digest = context_preview(vault, args.message_id, recipient=args.recipient)
            if args.show_text:
                if args.approve_sha256 != digest:
                    raise ValueError("context digest does not match preview")
                emit(packet)
            else:
                emit({"recipient": args.recipient, "messages": len(packet["entries"]),
                      "approval_sha256": digest, "status": "preview_only", "authority": "none"})
        elif args.command == "queue-preview":
            emit(preview_queue(vault, args.queue, args.message_id, args.action))
        elif args.command == "queue-apply":
            emit(apply_queue(vault, args.queue, args.out, args.message_id, args.action, args.approve_sha256))
        elif args.command == "queue-list":
            emit(list_queue(vault, args.queue))
        elif args.command == "reconnect":
            catalog = load_catalog(args.catalog)
            queue = load_queue(vault, args.queue) if args.queue is not None else None
            with vault.snapshot() as view:
                emit(reconnect(view, catalog, args.message_id, queue=queue, limit=args.limit))
        elif args.command in ("incubator-preview", "incubator-export"):
            scope = (vault, args.queue, args.expected_queue_sha256, args.catalog,
                     args.expected_catalog_sha256, args.message_id)
            if args.command == "incubator-preview":
                emit(incubator.preview(*scope, limit=args.limit))
            else:
                emit(incubator.export(*scope, args.out, args.approve_sha256, limit=args.limit))
        elif args.command in ("convergence-preview", "convergence-export", "constellation-report"):
            scope = (vault, args.queue, args.expected_queue_sha256, args.message_id)
            if args.command == "convergence-preview":
                emit(convergence.preview(*scope))
            elif args.command == "convergence-export":
                emit(convergence.export(*scope, args.out, args.approve_sha256))
            else:
                emit(constellation.report(*scope, args.out, args.approve_sha256))
        elif args.command in ("lineage-preview", "lineage-export"):
            scope = (vault, args.queue, args.expected_queue_sha256, args.message_id)
            if args.command == "lineage-preview":
                emit(lineage.preview(*scope, args.catalog, args.expected_catalog_sha256))
            else:
                emit(lineage.export(*scope, args.out, args.approve_sha256,
                                    args.catalog, args.expected_catalog_sha256))
        elif args.command == "report":
            queue = load_queue(vault, args.queue) if args.queue is not None else None
            catalog = load_catalog(args.catalog) if args.catalog is not None else None
            save_new(args.out, render(vault, args.query, queue=queue, catalog=catalog))
            emit({"status": "private_metadata_report_created"})
        elif args.command == "restore-source":
            if args.batch_id != args.approve_batch_id:
                raise ValueError("restore approval mismatch")
            save_new(args.out, vault.source(args.batch_id))
            emit({"status": "private_plaintext_source_restored"})
        elif args.command == "delete":
            emit({"deleted": vault.delete(args.batch_id, args.approve_batch_id),
                  "physical_erasure": "not_verified"})
        return 0
    except (ValueError, OSError, InvalidTag, KeyError, TypeError, RecursionError, zipfile.BadZipFile, sqlite3.DatabaseError):
        # Avoid printing source content, filenames, secrets, or traceback details into logs.
        print("Operation refused: input, approval, archive access or integrity check failed.", file=sys.stderr)
        return 2
    except Exception:
        print("Operation failed; no success is claimed. Inspect local diagnostics with fixture data.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
