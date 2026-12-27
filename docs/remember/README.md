# ΦRemember369 — Universal Cognitive Archaeology

**Candidate 0.28.0 | R00–R06 bounded vertical slice + R04.1 folder capture + R04.2 streamed arrays + R04.3 provider adapters + R04.4 capture studio + R04.5 visible selection + R05.1 bounded excavation + R05.2 idea timeline + R05.3 rediscovery queue + R05.4 repository correspondence + R05.5 Git evidence collector + R05.6 repository inventory planner + R05.7 closed synthetic pilot + R05.8 export coverage review + R05.9 archive integrity and backup + R06.1 offline Memory Bridge + R06.2 Memory Bridge Inbox + R06.3 fixture trust layer + R06.4 continuity ledger + R06.5 closed qualification + R06.6 mixed-provider intake review + R06.7 approved atomic intake import + R06.8 rediscovery feed + R06.9 rediscovery board + R07.0 idea incubator + R07.1 convergence + R07.2 constellation observatory + R07.3 lineage | synthetic / non-sensitive evaluation only.**

The human owns the archive, not the provider. This is an isolated addition to TMC, not a new repository, production service, or migration. It does not use TMC's unauthenticated HTTP surface, legacy XOR vault, live stores, or remotely hosted services.

## Quick start on WaveLab (PowerShell)

From the candidate branch checkout, use a fresh private directory outside Git.
These commands use only invented fixture conversations tracked in this repository. Install the archive dependency through the optional extra:

```powershell
python -m pip install -e ".[remember,dev]"
python -m unittest discover -s tests -p test_remember_candidate.py -v
New-Item -ItemType Directory -Path D:\PhiRememberFixture
python -m app.remember init --vault D:\PhiRememberFixture\archive.sqlite3
python -m app.remember preview docs/remember/fixtures/generic.json --provider kimi --account fixture --format generic
```

The CLI prompts for a local passphrase at least 12 characters; use a strong unique passphrase and a private OS directory. Copy the exact preview digest into the next command:

```powershell
python -m app.remember import docs/remember/fixtures/generic.json --provider kimi --account fixture --format generic --vault D:\PhiRememberFixture\archive.sqlite3 --fixture-only --approve-sha256 REVIEWED_DIGEST
python -m app.remember list --vault D:\PhiRememberFixture\archive.sqlite3
python -m app.remember verify --vault D:\PhiRememberFixture\archive.sqlite3
python -m app.remember seeds --vault D:\PhiRememberFixture\archive.sqlite3 --query telescope
python -m app.remember search --vault D:\PhiRememberFixture\archive.sqlite3 --query optical --show-text
python -m app.remember report --vault D:\PhiRememberFixture\archive.sqlite3 --query telescope --out D:\PhiRememberFixture\observatory.html
```

Open the local report in your browser. It is a metadata-only board for Archive, Excavation, Timeline and Connections. It contains private IDs and account aliases: never publish it. The output path must be fresh. Import the alternative fixture using another provider label and its own preview digest, then try `connections --query optical`.

`context --recipient Vessie --message-id ID --vault PATH` creates a content-bound review digest for up to nine selected messages. Repeat the same command with `--show-text --approve-sha256 DIGEST` to view the bounded packet locally. No actual transmission, prompt injection, model invocation, or reader authentication is implemented. `restore-source --batch-id ID --approve-batch-id ID --out FILE --vault PATH` explicitly restores original plaintext bytes into a new local file. `delete --batch-id ID --approve-batch-id ID --vault PATH` removes a batch; other imported copies can still retain the same material.

## Folder import (R04.1)

Preview and approve up to 32 explicitly selected fixture exports in one dedicated folder; import the whole approved set atomically. See [bounded folder import](BULK_IMPORT_R041.md) for exact WaveLab commands and safeguards. Single-file commands remain supported.

## Streamed arrays (R04.2)

Use [streamed import](STREAM_IMPORT_R042.md) for a plain UTF-8 top-level JSON array up to 128 MiB, with bounded segments, one approval, transactional import, exact group restoration and source pointers. No ZIP streaming, provider login, or real-data qualification.

## Provider adapters (R04.3)

See the [provider inventory and qualification guide](PROVIDER_ADAPTERS_R043.md) for metadata-only format inspection, strict portable conversation arrays for every provider (including Meta), and narrow Gemini prompt-only activity capture. Native export compatibility remains unqualified.

## Conversation Capture Studio (R04.4)

Open the [Studio](CAPTURE_STUDIO_R044.md) from the manual capture popup to assemble explicit multi-turn portable JSON with roles, optional branches and source references, exact-byte preview, review attestation and plaintext download. Native browser qualification is pending; no background crawl or real-data authorization.

## Explicit visible selection (R04.5)

The [visible selection collector](VISIBLE_SELECTION_R045.md) reads a single explicitly selected rendered text range using fixed role markers or an explicit unknown-speaker mode, produces a reviewed stage, and loads it in Studio with source hash provenance. Synthetic fixtures only; native DOM support and browser qualification remain pending.

## Bounded excavation (R05.1)

See [bounded lexical excavation](BOUNDED_EXCAVATION_R05.md) for memory-bounded top-K, targeted context, snapshot-consistent reports and new role/category filters. Identical legacy lexical ranking; no semantic or completion verification.

## Idea timeline (R05.2)

The [source-claimed idea timeline](IDEA_TIMELINE_R052.md) scans scoped lexical clues in chronological order with explicit UTC interpretation, a separate unplaced group, source references and omission counts. The metadata-only Observatory shows a bounded timeline; no verified history or implementation status is inferred.

## Rediscovery queue (R05.3)

The [rediscovery queue](REDISCOVERY_QUEUE_R053.md) supports explicit shortlist/revisit/defer/dismiss/remove dispositions with a content-bound preview and new encrypted local snapshot for each approved change. It rechecks source availability without mutating the archive. An explicitly selected queue can appear in the metadata-only Observatory. No automatic work or project completion claims.

## Repository correspondence (R05.4)

The [reconnection candidate](REPOSITORY_RECONNECTION_R054.md) compares explicit message IDs or current shortlist/revisit queue entries with a bounded local catalog of claimed pinned repository documents. It returns unverified lexical candidates with document/line hashes and exact conversation source references. The authored catalog is fixture-only; no Git access, verified commit provenance or completion semantics.

## Local Git evidence collector (R05.5)

The [explicit local Git collector](REPOSITORY_COLLECTOR_R055.md) builds the existing catalog contract from selected pinned documents in trusted synthetic local Git object stores, with re-hashed commit/tree/blob linkage and a separate metadata preview/approval. It uses isolated read-only cat-file commands and no remote operations; the resulting catalog remains private plaintext, and commit/remote identity claims are not independently verified by the matcher.

## Capture adapter contract

| Source | Implemented path | Qualification |
|---|---|---|
| ChatGPT | `--format chatgpt`: JSON mapping, parent IDs, active leaf, timestamp, model, non-text count | Authored fixture only; actual export variations need validation |
| Claude | `--format claude`: conversation IDs, chat_messages, sender, content blocks | Authored fixture only; linear fallback when no supplied parent |
| Gemini/Grok/Kimi/DeepSeek/Copilot/Perplexity/Meta | `--format generic`: explicit provider/account label and message array | Generic contract only, not a validated native exporter |
| Ollama/Vessie/Relay | Same generic contract or text | No live connector |
| All providers | `--format portable`: explicit schema, provider, IDs, roles and content | Strict authored portable contract; not native provider proof |
| Gemini activity | `--format gemini-activity`: explicit English prompt-only activity | Narrow authored shape; no assistant turns inferred |
| Other/manual | `--format text` (UTF-8; role unknown) | Exact text captured; no fabricated attribution |
| ZIP | Explicit unique member, default conversations.json; bounded read, no extraction to disk | JSON adapters only |

The input file is never changed. Original bytes are retained encrypted alongside normalized data, including unsupported parts; attachments are not extracted or processed. A ZIP is retained in full including unselected entries. For fixture evaluation use a minimal single-content archive. No third-party accounts, cookies, OAuth tokens, private conversations, cloud endpoints, or browser history are accessed.

Generic JSON is an array of conversations or an object with a conversations array. Each has an ID, title, optional timestamp and messages. Messages have id, role, content (text or text parts), optional parent_id, timestamp and model. Missing message IDs are local ordinal fallback; missing conversation IDs use input content hash plus ordinal. No provenance is guaranteed for operator claims. Alternate branches are not flattened into a single active narrative. Duplicate source imports are idempotent by content/scope; identical message revisions from different archives return one clue with multiple source pointers. Different versions are preserved.

### Browser selection capture

Tools → `tools/remember-capture`. Load unpacked in a separate Chromium test profile using developer mode. Select invented text on a page, open the popup, choose provider, click Read selected page text, review the excerpt and download. The output is generic JSON; use `--format generic` with the provider you selected. The extension requests only activeTab and scripting; no all-site host permissions, accounts, background monitoring, autonomous crawling, or network transmission. It does not automatically capture full conversations, branching, model metadata or private history. Firefox port and live browser qualification are deferred. Browser downloads are plaintext; remove them when no longer needed. Only Node syntax and static permission checks were performed.

## Repository inventory and selection (R05.6)

The [offline inventory planner](REPOSITORY_INVENTORY_R056.md) validates a separately supplied metadata snapshot and explicit local bindings, previews one bounded batch and writes a new approval-bound R05.5 selection. It does not read Git or infer local paths. WaveLab synthetic pilot and independent review remain pending.

## Closed synthetic pilot (R05.7)

The [fixture-only pilot and receipt](SYNTHETIC_PILOT_R057.md) exercises the portable archive, repository planner, pinned evidence, timeline, queue, context preview and Observatory against three invented Git stores and all supported provider labels. It accepts no corpus or repository input. The hosted OS matrix is distinct from WaveLab and independent security review.

## Export coverage review and recovery (R05.8)

The [export qualification guide](EXPORT_QUALIFICATION_R058.md) adds a read-only loss/coverage review of explicitly chosen fixture files and a closed seven-case recovery run over all six adapter formats. Reports flag inferred parent edges, unindexed parts, ambiguous dates, generated identifiers, and source-layout limits; native export and real-data qualification remain held.

## Security and deletion

- AES-256-GCM authenticated encryption with random 96-bit nonces; scrypt derives separate encryption and keyed-ID material from a passphrase and independent random vault salt. Batch ID and record/source domain are authenticated as associated data. No legacy cipher fallback.
- Only encrypted payloads and keyed batch IDs persist in SQLite. Schema/version/salt, database size, record count, access patterns and file metadata are not hidden. Password and decrypted data exist in process memory. No protected process boundary, OS keychain, recovery or password rotation yet.
- No server, API, background service, network calls, shell execution from imported content, auto-activation or prompt injection. All extracted clues and packets have no authority. Source hashes check integrity, not truth.
- Import approval binds source bytes, canonical normalized data, provider, account and format. It is a local trusted-operator review mechanism, not an independently authenticated human signature. The fixture-only flag is an attestation, not a detector of sensitivity.
- Research bounds: 32 MiB source/member, 50k messages, 200k characters per message, 128 batches, 256 MiB encrypted payload aggregate. The separate R04.2 path accepts bounded plain arrays up to 128 MiB; vault aggregate limits still apply. Not suitable for arbitrary-size exports. Retrieval is lexical, decrypting records in process; no FTS/vector plaintext persistence.
- A delete transaction removes the whole batch and its derived clues (computed on demand). Duplicate retained batches, original input files, reports, restored files, backups and OS-level recovery may still contain data. Physical erasure, rollback resistance and external revocation are not established. Verify checks remaining rows and completeness of each remaining stream group, not completeness against deletion of an entire group or rollback.
- Run only on a trusted machine with non-sensitive fixtures. Never put the vault, exports, report, passphrase or logs in Git. Windows ACLs and disk encryption remain operator responsibilities. Do not use real sensitive archives until independent security review and provider-specific fixture qualification.

## Next integration sequence (held)

1. **R00**: expand repository archaeology across 369 projects, especially Browsallax, Memoria, Sovereign Memory Lattice, PhiMemory9, SuperPhiVessel; audit exact capture contracts before reuse.
2. **R01**: independent cryptography and local authority review, Windows ACL and key lifecycle, interrupted-write/rollback/recovery/restore and storage capacity tests.
3. **R02–R04**: native export fixtures for each provider, verify coverage and branches, streaming/batch limits, optional explicit capture sessions. No credential collection, hidden APIs or bypassing provider access.
4. **R05–R06**: typed evidence graph, reviewed semantic extraction, source spans, benchmark with held-out and negative cases; only propose links, never infer proof of completion.
5. **R07**: Vessie local read-only Observatory and Relay bounded import/review worker, exact destination and local permission contract. No main/sealed release changes. Reuse existing TMC Circle-Back and Polyglot R2 semantics only via qualified adapters.
6. **R08**: PhiMemory9 consent-bound lineage review, Memoria and SML integration fixtures, Commonline sharing only after per-room authorization and deletion/revocation validation.

Nine envisioned Vessie surfaces remain in scope for later rungs: archive, timeline, constellation, excavation, lineage, contradiction, convergence, incubator, and continuity. This candidate implements the core offline archive, seed, timeline, connection preview, explicit rediscovery queue and repository correspondence and local Git fixture collection, not a native Vessie integration or full nine-surface UI.

See [Forge receipt and Wayne handoff](FORGE_RECEIPT.md).

## Archive integrity and backup (R05.9)

The [authenticated checkpoint and backup lane](ARCHIVE_INTEGRITY_R059.md) verifies the local archive state against independently retained expected metadata, stages an authenticated SQLite backup without overwriting any existing file, and exercises interrupted transactions on disposable fixtures. Freshness, co-rollback prevention, power-loss durability and real-data qualification remain held.

## Offline Memory Bridge (R06.1)

The [recipient-labelled capsule contract](MEMORY_BRIDGE_R06.md) binds selected source-linked excerpts and a fresh local encrypted capsule to an independently retained expected archive checkpoint, then reauthenticates and reconstructs the packet before separate explicit local reveal approval. No recipient authentication, delivery, model invocation or native integration is implemented.

## Memory Bridge Inbox (R06.2)

The [encrypted capsule review inbox](MEMORY_INBOX_R062.md) adds immutable local registration and disposition snapshots, stale-checkpoint visibility, removal of stale registrations and a private read-only HTML metadata board. No live delivery or recipient authentication.

## Memory Bridge Trust Layer (R06.3)

The [offline signed scope contract](MEMORY_TRUST_R063.md) checks owner-pinned Ed25519 grants, recipient key possession, explicit challenge, bounded validity and independently retained archive/inbox state. Metadata receipts confer no authority; external identity, replay prevention, custody and native integration are held.

## Continuity Ledger (R06.4)

The [fixture continuity ledger](CONTINUITY_LEDGER_R064.md) adds HMAC-chained local history, transactional single-ledger proof consumption and exact owner-signed grant revocation. Independently retained current tip required; no cross-ledger replay protection, live delivery or external identity.

## Closed qualification (R06.5)

The [single-command qualification runner](CLOSED_QUALIFICATION_R065.md) runs seven existing synthetic probes and emits a metadata-only summary after cleanup. No new authority or real-data approval.

## Mixed-provider intake review (R06.6)

The [explicit intake manifest](MIXED_PROVIDER_INTAKE_R066.md) reviews up to eight selected fixture files across providers in one metadata-only result. No automatic import or account crawl.

## Approved mixed-provider intake import (R06.7)

The [approved intake import](APPROVED_INTAKE_IMPORT_R067.md) re-reviews all explicitly selected fixture bytes and commits the bounded prepared records in one existing encrypted vault transaction. No account access or real-data authority.

## Queryless rediscovery feed (R06.8)

The [rediscovery feed](REDISCOVERY_FEED_R068.md) balances oldest-first idea clues across providers, separates unknown dates and optionally excludes IDs in a selected pinned review queue. No automatic decisions or execution.

## Offline rediscovery board (R06.9)

The [rediscovery board](REDISCOVERY_BOARD_R069.md) presents the same queryless feed as a private metadata-only static HTML file, with optional explicitly enabled excerpts, exact source references and no review write authority. Fixture-only; no live Infinite Home or Relay connection.

## Idea Incubator (R07.0)

The [Idea Incubator](IDEA_INCUBATOR_R070.md) uses explicit eligible queue selections and independently pinned fixture catalog evidence to preview and optionally export private metadata-only human-review planning packets. No execution, project-state claims or real-data authority.

## ΦConvergence (R07.1)

[ΦConvergence](CONVERGENCE_R071.md) compares selected current user-source clues across providers and returns direct lexical edges, connected neighborhoods, isolated and held nodes. Explicit pinned review scope and optional approval-bound metadata export only; no semantic equivalence or execution claims.

## ΦConstellation Observatory (R07.2)

The [Constellation Observatory](CONSTELLATION_R072.md) renders a freshly reviewed convergence selection as a private static graph, with local evidence navigation and approval-bound exclusive output. No semantic or live-service authority.

## ΦLineage (R07.3)

[ΦLineage](LINEAGE_R073.md) traces selected convergence nodes by source-claimed UTC groups, keeping ties, unplaced and held evidence separate. Optional independently pinned repository clues remain unverified; no origin, influence, completion or execution claims.
