# R05.2 — source-claimed idea timeline

**Candidate 0.8.0. Synthetic/non-sensitive fixtures only; no verified history or automatic implementation-state inference.**

Controlling baseline: merged R05.1 on main `56b6200b5c3efb01526c4becf260ce0225067246` (same tree as tested PR #21 head `e8dde8d601faa1f03ee2be80603c6806d79612ea`). Prior capture, archive, permissions, encryption, context disclosure and retrieval contracts remain unchanged. R05.2 advances the previously envisioned Timeline surface; it does not supersede the repository's research limits. No new dependency, persistence, API, model call, external service, real archive access or native Vessie/Relay integration.

## Discover candidates in chronological order

Use the existing local **fixture** vault. Example PowerShell commands:

```powershell
python -m app.remember timeline --vault D:\PhiRememberFixture\archive.sqlite3
python -m app.remember timeline --vault D:\PhiRememberFixture\archive.sqlite3 --query telescope --order oldest --limit 30
python -m app.remember timeline --vault D:\PhiRememberFixture\archive.sqlite3 --category unresolved --since 2026-01-01 --until 2026-12-31
python -m app.remember timeline --vault D:\PhiRememberFixture\archive.sqlite3 --provider kimi --account fixture --role all --category any
python -m app.remember report --vault D:\PhiRememberFixture\archive.sqlite3 --query telescope --out D:\PhiRememberFixture\timeline-observatory.html
```

Default is user-role messages with at least one existing idea, unresolved or goal lexical clue. "Human" is normalized to user; `--role all` removes the role filter. `--category any` removes the lexical category filter. A nonempty query requires at least one searchable token and at least one overlapping term in the message or first title. Optional provider/account filters operate on normalized scope. No novelty, forgotten status, ownership, chronology authenticity, active-branch membership, implementation status or semantic relationship is established by this classification. Alternate branches and distinct revisions can both appear.

The JSON result is `phi.remember.timeline.v1`, with scoped counts and separate dated/unplaced arrays. Counts cover matching unique identities, in-range dated matches, out-of-range dated matches and unplaced matches. Both arrays report omitted counts when their independent display limits are reached. Dates are inclusive UTC calendar days; the unknown-date group remains separate and counted even when a date filter is set. Dated results are newest or oldest first, with stable ascending message-hash ties. Unplaced results are stable ascending message-hash order, explicitly not time order. The result includes normalized source claims, IDs, message timestamps as originally stored, timestamp interpretation basis, categories, exact source references (including stream pointers), text hash and unknown implementation status. No transcript body/title or raw query text is emitted by this command. **Timestamp strings, source pointers and other metadata may themselves contain private or adversarial data.** Output is local private metadata, not suitable for publication or execution. For text, select exact IDs through the existing separate `context` digest approval flow.

## Timestamp policy

| Stored message timestamp | Placement |
|---|---|
| Strict ISO/RFC3339-like YYYY-MM-DDTHH:MM:SS with Z or explicit ±HH:MM, optional 1–6 fractional digits | UTC conversion, basis `explicit_offset` |
| Numeric timestamp from authored ChatGPT native-format fixture adapter | Treat as Unix epoch seconds; basis `chatgpt_fixture_epoch_seconds` |
| Numeric generic, portable, or other provider/format | Unplaced: unit unknown |
| Missing, date-only, local/naive, unsupported, malformed, overflow or special -00:00 unknown offset | Unplaced with reason |

The native-format numeric interpretation is an adapter fixture convention, not validation of live ChatGPT export semantics. Numeric precision is rounded to Python datetime microseconds. No numeric-unit guessing, implicit timezone, conversation creation timestamp, import time, fallback order, or current clock is used. Leap seconds, higher-precision string fractions and unsupported date formats remain unplaced rather than being silently downgraded. Source timestamps remain unverified claims; equal timestamps or precision limits do not imply causal ordering.

As in R05.1, the first occurrence of an identity determines title and ranking metadata. It also determines the timestamp interpretation format here. If identical numeric messages were first encountered in a generic export and later in a native-format fixture, they remain unplaced even though the later source is kept. Distinct raw timestamp claims create distinct identities; no reconciliation is asserted. This deliberate conservative rule avoids assigning time based on arbitrary later duplicates.

## Bounded behavior and report

The timeline scans authenticated normalized records once and applies filters to each first-seen identity. A compact 32-byte digest set and two bounded heaps retain only the selected dated/unplaced results; it does **not** reorder an already truncated search result. A later duplicate adds its references if the identity is still retained. Evicted identities cannot regain selection under fixed rank and monotonically improving thresholds. It uses the R05.1 limits of 1,000,000 scoped scanned message occurrences, 500,000 unique identity digests, 128 references per retained result. Each result group has an independent limit 1–100 (default 30). Caps refuse the operation rather than return an incomplete scan; display omission is explicitly counted. Identity metadata still grows up to the cap; no latency or RSS guarantee.

The existing metadata-only HTML Observatory adds a Timeline section (12 newest user-role seed clues and 12 unplaced, same report query). It uses the same read-only SQLite snapshot as the existing archive/search/connection views. The view shows normalized UTC or reason labels, categories, stable IDs and batch IDs; it does not display raw timestamp strings, titles, source text or active links to external providers. CSP and no-overwrite private report creation remain unchanged. This is not a persistent review ledger or a native UI.

## Forge receipt and Wayne handoff

| Requirement | Candidate implementation / verification hook |
|---|---|
| R052-01: source-claimed chronology without fabricated dates | Strict conversion, unplaced reasons; timezone boundary, invalid dates, offset, precision and numeric-format regressions |
| R052-02: chronology across whole scoped archive | Separate bounded heaps and identity set, exact sorting parity with materialized reference, stable ties and both orders |
| R052-03: preserved evidence, account/role/category scope | Duplicate and first-format policy, counts, source references, targeted context handoff |
| R052-04: private metadata-only read path | Encrypted fixture CLI and HTML report tests check unchanged vault bytes, no transcript/title, no injected raw timestamp in HTML |
| R052-05: explicit omission and cap refusals | Independent limits, UTC range counts and patched traversal/identity/reference caps |

Local checks: `python -m unittest discover -s tests -p 'test_remember*.py' -v` plus complete repository CI. Independent Wayne should test native-format fixture variants and timestamp claims, large synthetic vault cap/RSS behavior, report snapshot consistency, Windows ACLs and user review semantics. No independent qualification or real-data authorization is made here. Rollback: revert the candidate commit, no storage migration or key changes. Human retains merge/release authority. Next milestone: a separately reviewed evidence-linked candidate queue with explicit human disposition; no inferred or automatic completion.
