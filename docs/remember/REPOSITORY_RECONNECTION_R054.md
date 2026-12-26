# R05.4 — repository correspondence candidates

**Candidate 0.10.0. Invented, non-sensitive fixture evidence only. No real repository discovery, repository writes, verified commit provenance, or completion claims.**

Controlling baseline: merged R05.3 on main `75fa0c31cb1e46924fb352a81bdbd06fc68357a9` (same tree as tested PR #23 head `8ae55cfab526e43da71de774e6e520ccc6165c33`). This rung adds a bounded, explicitly supplied offline catalog and source-linked conversation-to-repository retrieval. Existing archive persistence, encryption, approvals, queue decisions, source reference semantics and disclosure limits are unchanged. No dependency, storage-schema change, network traffic, automatic repository activity, real conversation access, model calls, semantic inference, task creation, or native integration.

## Prepare and inspect an explicit fixture catalog

The tracked [invented example](fixtures/repository-catalog.json) contains three fictional repositories and exact content hashes. The repository names, commit identifiers and files are deliberately fictional; they are not GitHub claims. Use an existing local fixture vault with the generic optics fixture already imported. Example PowerShell commands from the candidate checkout:

```powershell
python -m app.remember repo-catalog-inspect --catalog docs/remember/fixtures/repository-catalog.json --fixture-only
python -m app.remember search --vault D:\PhiRememberFixture\archive.sqlite3 --query telescope
python -m app.remember reconnect --vault D:\PhiRememberFixture\archive.sqlite3 --catalog docs/remember/fixtures/repository-catalog.json --message-id REVIEWED_MESSAGE_ID --fixture-only
python -m app.remember reconnect --vault D:\PhiRememberFixture\archive.sqlite3 --catalog docs/remember/fixtures/repository-catalog.json --queue D:\PhiRememberFixture\queue-v001.bin --fixture-only
python -m app.remember report --vault D:\PhiRememberFixture\archive.sqlite3 --query telescope --queue D:\PhiRememberFixture\queue-v001.bin --catalog docs/remember/fixtures/repository-catalog.json --fixture-only --out D:\PhiRememberFixture\reconnection-observatory.html
```

Use the existing separate context digest approval to inspect actual conversation text of a selected fixture message. The reconnection command accepts 1–9 explicit message IDs, or a separately selected encrypted queue snapshot. In queue mode, only shortlist/revisit entries qualify, and their source-set digest must still equal the approved digest. If >9 are eligible, explicitly select a subset using repeated `--message-id`; otherwise refuse rather than silently truncate. If no eligible entries exist, return an empty selection. Missing sources and changed queue source sets produce labeled rows without candidates. No automatic disposition changes occur.

The optional report section requires both a selected queue and fixture attestation. It uses the existing read-only SQLite report snapshot, up to nine eligible queue entries, with at most three repository candidates per message; if more than nine are eligible, use the CLI subset path. It is independent of the report's archive search query. HTML exposes escaped metadata only (repository/path/claimed commit/line hash and candidate count), no raw repository or conversation content, no external links, and no interactive mutations.

The catalog is a private **plaintext** input, not a verified remote snapshot, encrypted queue or public artifact. Fixture-only is operator attestation, not a sensitivity detector. Use only invented inputs during qualification. A future approved catalog capture tool can collect pinned repository documents; this rung deliberately does not crawl, open Git checkouts, run Git subprocesses, access credentials, follow paths or URLs, contact GitHub, or infer any repository's current state.

### Catalog contract

The JSON root has exactly `schema: phi.remember.repository-catalog.v1` and `documents`. Each document has exactly five fields:

| Field | Contract |
|---|---|
| repository | ASCII owner/name label; one exact case spelling per case-insensitive repository identity |
| commit | Claimed full lowercase 40- or 64-hex commit identifier; one claimed commit per repository |
| path | Nonempty portable relative file path label, no absolute path, colon, backslash, dot or parent component, ASCII controls or invalid Unicode |
| content | Exact valid UTF-8 text represented as a JSON string; no NUL; preserve CRLF/LF and trailing newline |
| content_sha256 | SHA-256 of exact UTF-8 content bytes, not of JSON-escaped representation |

Paths are labels only and never dereferenced. Reject duplicate keys, unknown fields, duplicate repository path, conflicting commit claims, malformed hashes/Unicode, invalid lengths, and cap overruns. Validate exact content SHA-256 before tokenization. Catalog SHA-256 covers the complete selected JSON bytes (including formatting). The parser discards raw content from its prepared catalog and retains only metadata, line hashes and ephemeral token sets. File hashes check **self-consistency only**, not that content belonged to a particular Git commit, that a repository exists, or that the catalog is complete. For independent provenance in a future qualified workflow, compare the exact file bytes and commit to the actual authorized checkout or provider output; do not treat user-entered claims as a Git object proof.

## Candidate scoring and evidence

- Obtain messages by exact existing identities from one authenticated normalized-record read snapshot. Retain only selected message metadata, ephemeral lexical term sets, exact source references (including original stream pointers), and the R05.3 evidence digest. Duplicate source references are preserved. No full conversation corpus is materialized, no plaintext index/persistence.
- Apply existing Unicode casefolded tokenizer with a fixed additional boilerplate stop set. At least **two distinct shared terms on the same catalog line** are required. Name-only, generic boilerplate-only and one-word matches do not qualify. A whole-alphanumeric repository-name token of at least five characters appearing in the message is a ranking bonus, not enough to qualify alone. Hyphenated/underscored names still participate via lexical overlap, but earn no name bonus.
- Rank per matching line: name-token bonus first, descending shared-term count, ascending casefolded repository label, path and line number. Retain best line per repository, then select up to 1–20 repos per message (default 9); return the exact matching-repository count and omitted count. This is deterministic lexical correspondence **not** a confidence probability, semantic relation, ownership or completion evidence; a line may be unrelated despite lexical overlap. Valid links may be missed, including a name-only reference or concepts expressed with different words.
- Each result supplies exact message/source references and message hash; the repository side supplies claimed repository, commit, path, exact document SHA-256, one-based LF-delimited line number and SHA-256 of exact line bytes, including LF where present. CR is preserved for CRLF files; no newline inferred. Return only shared-term count, not words or excerpts. All candidates remain unverified, implementation status unknown, authority none. Metadata may still be private or adversarial; do not publish or execute it.

## Explicit bounds

| Item | Limit |
|---|---:|
| Catalog JSON bytes | 8 MiB |
| Distinct repositories / documents | 512 / 1,024 |
| UTF-8 bytes per document | 128 KiB |
| Total LF-delimited lines / bytes per line | 40,000 / 4,096 |
| Selected message IDs | 9 |
| Candidate repositories per selected message | 1–20 |
| Archive scoped occurrences / references per selected message | 1,000,000 / 128 |

A synthetic test verifies a catalog of 369 distinct invented repositories with deterministic top nine matching parity against a materialized reference. This is scale coverage by count, not an RSS/time benchmark, real repo scan, precision/recall validation, or evidence of the user's actual 369 repositories. Catalog tokens and selected message tokens reside in process memory; limits are not a constant-memory guarantee. Catalog line scanning is bounded by selected IDs and catalog limits, and result omission is counted. Cap violations refuse rather than return a partial scan.

## Forge receipt / Wayne handoff

| Requirement | Implementation / verification hook |
|---|---|
| R054-01 explicit bounded repository evidence contract | Strict JSON and digest checks; duplicate, conflicting commit, invalid label/path, tamper and cap refusal tests |
| R054-02 deterministic candidate evidence | Exact source pointer, document and CRLF-inclusive line SHA-256, single best line per repo, name bonus and stable ranking regression |
| R054-03 369-repository capacity | Generated fictional 369-repo catalog, top-nine reference parity independent of input order |
| R054-04 queue scope and freshness | shortlist/revisit only, stale/missing source blocks matches, explicit subset cap, duplicate references |
| R054-05 private read-only output | Actual encrypted fixture CLI, optional escaped HTML, unchanged vault and queue bytes, exact local catalog unchanged |

Local command: `python -m unittest discover -s tests -p 'test_remember*.py' -v`; complete repository CI is independent of the local archive run. Wayne should test negative lexical cases, benchmark memory/time on large synthetic catalogs, review data permissions and actual commit/file provenance verification before real catalog collection. Rollback: revert candidate code, no vault or queue schema migration. Human retains merge and release authority. Next milestone: separately qualified read-only capture of explicitly selected pinned repository documents into this catalog contract, then human evidence review; no repository writes or automatic work.
