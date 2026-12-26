# R05.1 — bounded lexical excavation

**Candidate 0.7.0. Synthetic/non-sensitive fixtures only. No semantic or completion verification.**

Baseline: R04.5 merged at main `dd3972451b2c3227932d3fdb976c5376fd28523f`. The capture pipeline, normalized schema, source retention, encryption, approval gates and vault budgets are unchanged. No dependency, database schema migration, embeddings, model calls, plaintext search index, background worker or service. This is a local retrieval improvement, not production or native Vessie/Relay integration.

## Find your own sparks

Use the existing local fixture vault on WaveLab; all results remain candidate lexical clues. No automatic reading or transfer of private text.

```powershell
python -m app.remember seeds --vault D:\PhiRememberFixture\archive.sqlite3 --role user --category idea --limit 30
python -m app.remember seeds --vault D:\PhiRememberFixture\archive.sqlite3 --role user --category unresolved --limit 30
python -m app.remember search --vault D:\PhiRememberFixture\archive.sqlite3 --query telescope --provider meta --role user
python -m app.remember search --vault D:\PhiRememberFixture\archive.sqlite3 --query telescope --category evidence --show-text
python -m app.remember context --vault D:\PhiRememberFixture\archive.sqlite3 --recipient Vessie --message-id REVIEWED_ID
```

The role filter uses normalized roles (human aliases user); category filter uses the existing categories `idea`, `decision`, `unresolved`, `equation`, `code`, `question`, `evidence`, `goal`, `revision`. Seed mode continues to require at least one idea/unresolved/goal clue. Filter selections do not alter the existing score or authority. `--show-text` explicitly exposes private text locally; context disclosure still requires the separate reviewed packet digest. A phrase like "What if" suggests an idea, not proof of novelty, forgotten status, feasibility, ownership, or incomplete implementation. Cross-provider coincident terms are unverified links. Actual status and human review remain outside the search.

## Ranking, provenance and bounded retention

- Existing lexical_clue_v1 score and ordering remain exact: descending rounded score, ascending message ID. Each unique message's first occurrence sets its title and ranking, as in the old code; ID excludes title and includes provider/account/IDs/role/timestamp/model/parent/parts. Conflicting revisions remain distinct. Filter scope is safe because provider/account/normalized role participate in identity.
- Occurrence iteration reads one authenticated normalized record at a time. Instead of retaining all joined message strings, search keeps a set of compact 32-byte identity digests and a heap of at most the requested number of winners (1–100). Subsequent duplicate occurrences add their exact references **only** if the identity is still retained. An evicted/rejected identity cannot become a winner later because its first score is fixed and the heap threshold never decreases. Identical first-title behavior, ties, categories, output fields, context approval packet structure and source references are preserved. No full plaintext corpus or persistent index is created.
- Context lookup scans records for only the requested 1–9 IDs, retaining their references and text for the existing bounded 8,192-character preview. It scans the entire vault view so later duplicate references are not lost; unknown or deleted IDs refuse the packet.
- Connections reuse token sets across the bounded top-80 candidate messages and select top edges without accumulating every edge. Reports collect only escaped archive-row metadata, ranked clues and edges. A repeatable **read-only SQLite transaction** keeps all report scans on one record snapshot; no journal-mode change. A read transaction can contend with concurrent local writes under the existing SQLite journal settings.
- Retrieval authenticates encrypted normalized record blobs as before; it does not replace `verify` (rebuild and whole-source/group verification). It cannot detect rollback or every deleted record; no new claim of integrity or completeness.

| Research bound | Limit |
|---|---:|
| Traversed scoped message rows per scan (includes blank or role-filtered rows) | 1,000,000 |
| Distinct identity digests retained by search | 500,000 |
| Top ranked results | 100 |
| Source references retained per result | 128 |
| Context IDs / excerpt character budget | 9 / 8,192 |
| Cross-provider candidate matches / result edges | 80 / 20 |

If a limit is exceeded, refuse the operation instead of silently returning a partial ranking. These are research safeguards and may reject a large otherwise valid vault. They are not a fixed RSS or latency guarantee: current normalized record, Python/SQLite/cryptography buffers, saved result text (if explicitly requested), term sets and identity metadata still consume memory. Identity storage grows with distinct messages up to the cap. The legacy materializing `iterate()` compatibility helper remains available with traversal caps, but is not used by search/context/connections/report.

## Reproducible synthetic comparison

Run from the repository root: `python -m docs.remember.benchmark_excavation`. This generates 4,000 invented normalized messages, each about 4,040 characters, in 40 batches and compares the old materialize/sort algorithm with bounded top-K on the same query (10 results). No files with real data or actual encrypted SQLite I/O are involved in the benchmark; the regression suite independently tests real fixture vault encryption, source references and the read-only snapshot.

Observed in the implementation environment with Python 3.12 and tracemalloc:

| Method | Peak traced Python allocations | Elapsed |
|---|---:|---:|
| Full materialization + sort | 23,169,067 bytes | 2.634 s |
| Bounded top-K | 3,038,978 bytes | 2.961 s |

Identical top ten (including metadata and sources); approximately 86.9% lower traced Python allocation peak on this synthetic workload. Not total process RSS, not a speed improvement, not a production benchmark, and not a guarantee at maximum capacity. The benchmark is optional and not a performance threshold in CI.

## Forge receipt / Wayne handoff

| Requirement | Evidence |
|---|---|
| R051-01: exact bounded ranking | Heap and compact seen IDs; parity on ties, filters, duplicates, first-title identity and revisions |
| R051-02: preserve every retained source | Existing source and stream pointers, duplicate reference checks, bounded source collections |
| R051-03: bounded context and connections | Targeted ID scan, reuse token sets/top edges, comparison with materialized reference |
| R051-04: metadata report snapshot | Read-only transaction and WAL fixture concurrent-writer test; no transcript embedded |
| R051-05: explicit role/category filtering | CLI regression and normalized roles, no new status claim |
| R051-06: executable memory comparison | Synthetic benchmark above; actual encrypted-vault regression separate |

Run `python -m unittest discover -s tests -p 'test_remember*.py' -v` plus complete repository CI. Independent Wayne qualification should measure RSS and end-to-end time on WaveLab with synthetic large vaults, verify cap refusals and concurrent reader/writer behavior in its normal journal mode, then review real-data permission boundaries before any real archive use. Rollback: revert candidate commit; no persistent format or schema changes. Human retains merge and release authority.
