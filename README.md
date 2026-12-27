# Total Memory Core (TMC)

**An independent, local-first memory platform for AI systems.**

[MIT License](LICENSE) · Python 3.10+ · Operator-controlled storage

TMC explores structured memory capsules, identity and project context, policy-aware retrieval, local attachments, audits, snapshots, integration interfaces, and explainable memory operations. The source is open for inspection, learning, reuse, and contributions under MIT.

## Security notice

**Source availability does not mean remote-deployment readiness.** The current HTTP API has no outer authentication/authorization middleware and its legacy XOR-based vault transformation is **not secure encryption**. TMC must be evaluated on a trusted machine, bound to `127.0.0.1` only, with **non-sensitive demo data**. Do not publish it as a network service, store secrets in its vaults, or commit private runtime files.

## Development quick start

```bash
python -m venv .venv
python -m pip install -e ".[dev]"
python -m pytest -q
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/ui` for the local operator interface, or `/docs` for the API documentation.

## Features

- Capsule-based memory and local ingestion
- Profile-scoped identity and workspace organization
- Retrieval ranking, provenance fields, and policy decisions
- Local SQLite-backed storage with operator audits
- Import/export, snapshots, plugins, connectors, and rule foundations
- Diagnostic, migration, and release-readiness utilities

## Second Brain: Circle-Back (experimental)

TMC can now generate a **local, read-only project re-entry queue** from linked memory records without claiming completion or treating stored text as independently verified. It exposes capsule IDs for operator review, not the raw memory text, and deliberately does not add a remote HTTP endpoint.

See [the Circle-Back guide](docs/SECOND_BRAIN_CIRCLE_BACK.md) and run `python -m app.tools.circle_back_preview --db data/tmc.db` after local setup.

**Circle-Back R1:** Opt-in, local operator decisions can also be recorded as proposed, approved, rejected, or operator-attested (not independently verified). See [the operator decision guide](docs/CIRCLE_BACK_OPERATOR_ACTIONS.md) for the local-only CLI and evidence requirements. R2 adds a read-only [Evidence Drift Gate](docs/CIRCLE_BACK_EVIDENCE_DRIFT.md) so previously linked evidence changes cannot quietly masquerade as unchanged.

**Circle-Back R3:** The [local review board](docs/CIRCLE_BACK_REVIEW_BOARD.md) ranks project suggestions together with operator action statuses and evidence-change warnings. Run `python -m app.tools.circle_back_actions --db data/tmc.db review`. It never independently verifies completion or triggers actions.

**Circle-Back R4:** Generate a [static, offline visual review board](docs/CIRCLE_BACK_OFFLINE_HTML.md), with no server, scripts, or external assets. Run `python -m app.tools.circle_back_html --db data/tmc.db` to create a private local HTML file. Do not publish generated reports.

**Circle-Back R5:** Save and compare two [private local review snapshots](docs/CIRCLE_BACK_SNAPSHOT_DELTA.md) with `python -m app.tools.circle_back_delta snapshot` and `python -m app.tools.circle_back_delta compare --before OLD.json --after NEW.json`. Changed records are review clues, never independent verification.

**Circle-Back R6:** Render a [private offline visual change timeline](docs/CIRCLE_BACK_TIMELINE.md) from 2–12 saved local snapshots with `python -m app.tools.circle_back_timeline --snapshot OLDEST.json --snapshot NEWEST.json`. No public server, scripts, or proof-of-completion claims.

**Circle-Back R7:** [Local Focus Sessions](docs/CIRCLE_BACK_FOCUS_SESSIONS.md) let an operator choose one project, record an intentional review and preserve a decision with `python -m app.tools.circle_back_focus --db data/tmc.db`. Sessions do not execute work or mark actions completed.

**Circle-Back R8:** The [offline Focus Session overlay](docs/CIRCLE_BACK_FOCUS_BOARD.md) shows current and recent local human reviews beside each displayed project's priority, without exporting intent or operator notes. Run `python -m app.tools.circle_back_html --db data/tmc.db` or pass `--without-focus` for the original view.

## ΦRemember369 — universal conversation archaeology (research candidate)

An isolated [offline archive candidate](docs/remember/README.md) adds approved fixture imports, authenticated encrypted storage, provider-independent conversation records, source-linked rediscovery, local context previews, and a manual browser selection collector. The [R04.1 folder importer](docs/remember/BULK_IMPORT_R041.md) adds one reviewed approval and an atomic bounded transaction for a dedicated fixture export folder. The [R04.2 streamed importer](docs/remember/STREAM_IMPORT_R042.md) processes bounded large plain JSON arrays and supports exact whole-stream restoration. The [R04.3 provider adapters](docs/remember/PROVIDER_ADAPTERS_R043.md) add a strict portable contract, prompt-only Gemini activity fixture lane and offline format inspection. The [R04.4 Conversation Capture Studio](docs/remember/CAPTURE_STUDIO_R044.md) adds a reviewed, offline multi-message portable capture editor. The [R04.5 explicit visible selection collector](docs/remember/VISIBLE_SELECTION_R045.md) stages reviewed text selections for Studio without background crawling. The [R05.1 bounded excavation engine](docs/remember/BOUNDED_EXCAVATION_R05.md) retains ranked clues and compact identity metadata rather than a full plaintext corpus. The [R05.2 idea timeline](docs/remember/IDEA_TIMELINE_R052.md) adds bounded source-claimed chronology and a separate undated review group. The [R05.3 rediscovery queue](docs/remember/REDISCOVERY_QUEUE_R053.md) adds reviewed dispositions in separate encrypted snapshots. The [R05.4 repository correspondence](docs/remember/REPOSITORY_RECONNECTION_R054.md) adds read-only lexical matches against an explicitly selected fixture catalog. The [R05.5 local Git evidence collector](docs/remember/REPOSITORY_COLLECTOR_R055.md) creates approved fixture catalogs from pinned, re-hashed commit/tree/blob chains. The [R05.6 repository inventory planner](docs/remember/REPOSITORY_INVENTORY_R056.md) validates metadata, requires explicit local bindings and creates one reviewed, bounded selection file without accessing Git. The [R05.7 closed synthetic pilot](docs/remember/SYNTHETIC_PILOT_R057.md) exercises the archive and repository evidence path with generated fixtures and a metadata-only run receipt. The [R05.8 export review and recovery](docs/remember/EXPORT_QUALIFICATION_R058.md) adds observable normalization gap counts and authored byte-exact recovery checks across all six adapter formats. The [R05.9 archive integrity and backup](docs/remember/ARCHIVE_INTEGRITY_R059.md) adds independently retained authenticated checkpoints, exclusive verified backups and closed interrupted-transaction exercises. The [R06.1 offline Memory Bridge](docs/remember/MEMORY_BRIDGE_R06.md) creates checkpoint-bound encrypted capsules for explicit local review, with recipient labels and separate reveal approval. The [R06.2 Memory Bridge Inbox](docs/remember/MEMORY_INBOX_R062.md) adds encrypted review snapshots, explicit capsule dispositions, checkpoint-change visibility and a static metadata-only review board. The [R06.3 fixture trust layer](docs/remember/MEMORY_TRUST_R063.md) checks owner-pinned Ed25519 grants and recipient challenge proofs against an explicit shortlisted capsule and independently pinned archive/inbox state. The [R06.4 continuity ledger](docs/remember/CONTINUITY_LEDGER_R064.md) adds a fixture-only authenticated SQLite event chain, serialized single-ledger proof consumption and signed grant revocation with independently retained tip. The [R06.5 qualification runner](docs/remember/CLOSED_QUALIFICATION_R065.md) consolidates all seven synthetic probes into one metadata-only receipt. The [R06.6 intake manifest](docs/remember/MIXED_PROVIDER_INTAKE_R066.md) reviews selected mixed-provider fixture exports before any import. The [R06.7 approved intake import](docs/remember/APPROVED_INTAKE_IMPORT_R067.md) commits an explicitly reviewed mixed-provider fixture manifest atomically. The [R06.8 rediscovery feed](docs/remember/REDISCOVERY_FEED_R068.md) surfaces old, unreviewed-relative-to-selected-queue idea clues per provider without a search term. The [R06.9 rediscovery board](docs/remember/REDISCOVERY_BOARD_R069.md) renders that feed as a private, read-only local HTML review surface. The [R07.0 Idea Incubator](docs/remember/IDEA_INCUBATOR_R070.md) turns explicitly reviewed, source-linked fixture ideas into bounded human-review planning packets. The [R07.1 ΦConvergence](docs/remember/CONVERGENCE_R071.md) maps explicitly reviewed cross-provider lexical clues into bounded, source-linked concept neighborhoods. The [R07.2 ΦConstellation Observatory](docs/remember/CONSTELLATION_R072.md) renders approved convergence neighborhoods as private, navigable offline graph reports. The [R07.3 ΦLineage](docs/remember/LINEAGE_R073.md) places selected concept families into source-claimed UTC groups with optional pinned repository clues and no inferred influence. This does not secure or expose the legacy TMC API. Real personal data and native Vessie/Relay integration remain held for independent review.

## Project status

This is a **source-publication candidate**, not a security-certified or production-ready memory service. See [SECURITY.md](SECURITY.md), [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md), and [docs/RELEASE_READINESS.md](docs/RELEASE_READINESS.md) for current limitations and verification gates.

Copyright © 2026 Michael Hughes. Released under the [MIT License](LICENSE).

