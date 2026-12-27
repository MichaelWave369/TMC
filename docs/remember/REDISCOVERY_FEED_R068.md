# R06.8 — Queryless provider-balanced rediscovery (0.23.0)

Baseline: merged R06.7, main `e2fe34cb0f10e25beaecaa88efd74a8c942e516f`. Extend existing bounded lexical discovery, timeline and encrypted review queue. Fixture-only, no network, semantic model, source mutation, automatic action or real-data approval.

| Requirement | Implementation |
|---|---|
| RD01 no query needed | Existing idea, unresolved and goal lexical patterns on source-claimed user-role messages; not semantic or authorship authentication. |
| RD02 oldest first, provider-balanced | One snapshot scan, up to nine dated and nine unplaced results per provider; default three per lane. Stable UTC ordering and ID tie-break, no inferred dates, undated sorted by ID. Counts and omissions per provider. |
| RD03 explicit review exclusion | Optional independently retained selected queue ciphertext digest required together with file, bounded local reader, authenticated decode. All dispositions excluded by message ID; no claim queue is latest, completion or freshness. |
| RD04 source-linked, private | Exact deduplicated message IDs, source refs and text hashes; no title/account/excerpts by default. Explicit optional 240-character exact excerpts. |
| RD05 no authority or execution | No archive or queue writes. All implementation status unknown. Human decides whether to revisit, shortlist or dismiss using existing queue commands. |

## Operator workflow (synthetic fixtures only)

After an approved fixture import, from the candidate checkout:
```powershell
python -m app.remember rediscover --vault D:\PhiRememberFixture\archive.sqlite3 --fixture-only
python -m app.remember rediscover --vault D:\PhiRememberFixture\archive.sqlite3 --per-provider 3 --show-excerpts --fixture-only
```

The second command explicitly displays private untrusted source excerpts locally; never send them to a model as instructions. A lexical phrase can be a false positive and ideas without these markers can be missed. Numeric timestamps outside the ChatGPT authored adapter are unplaced; no chronological assumptions. No ranking across providers; each provider has independent lane capacity. This is a clue feed, not a comprehensive semantic index or a verified completion ledger.

When you have reviewed some clues, use existing `queue-preview` and `queue-apply` (separate explicit approval) to create a queue snapshot. Independently retain its ciphertext digest. Then:
```powershell
python -m app.remember rediscover --vault D:\PhiRememberFixture\archive.sqlite3 --queue D:\PhiRememberFixture\review.bin --expected-queue-sha256 PINNED_DIGEST --fixture-only
```

All four dispositions suppress that ID in this view, including defer and revisit; to view them use queue-list, not rediscover. Source sets may have changed after a decision, so the selected queue is not proof of fresh review; use existing queue-list to check evidence changes. Removing a queue entry makes it eligible again. Without a queue, results are not claimed unreviewed. No private data in Git, no account credentials, report publication or live agent invocation.

Uses bounded retained metadata (at most 18 entries per provider, existing maximum scan/identity/ref budgets), no full plaintext corpus or new dependencies. Read authenticated normalized records, not a whole-source integrity check; use verify separately. Queue decoder is reused by existing queue load and new bounded safe reader. No migration. Rollback: revert source changes. Wayne independent review and actual WaveLab qualification remain pending.

## Verification

`python -m unittest discover -s tests -p test_remember_rediscovery.py -v` covers oldest-first balance, unknown dates, counts, no raw default output, explicit bounded excerpts, archive unchanged, selected queue exclusion/pin, linked queue refusal, duplicate source references and CLI fixture guard. Hosted evidence recorded on PR.
