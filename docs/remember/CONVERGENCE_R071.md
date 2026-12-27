# R07.1 — ΦConvergence (0.26.0)

Baseline: merged R07.0, main `dc624d02ad4b855a4fd47d6bfc02f71294f2909c`. Fixture-only concept neighborhoods across explicitly reviewed conversations. This is not a semantic index, identity resolution, contradiction detection, project-state evidence or an agent workflow.

| Requirement | Implementation |
|---|---|
| CV01 explicit scope | Select 2–9 distinct shortlisted/revisit message IDs, independently pin queue ciphertext, use bounded local reader and authenticated queue decoding. No implicit expansion. |
| CV02 one snapshot | Reuses selected message evidence and source-set hash verification. Missing, changed or non-user source claims are held and cannot link. |
| CV03 direct edges | Compare every eligible cross-provider pair (maximum 36); reuse lexical terms minus stop/boilerplate words. At least two shared distinct terms, fixed threshold; count only, no transcript or term strings. Same-provider pairs never form edges. |
| CV04 families | Deterministic connected components of direct edges, stable membership digest, provider labels, direct edge counts and all unlinked pair counts (including same-provider pairs). Transitive connection is not pairwise equivalence. Eligible isolated and held IDs separate. |
| CV05 approved export | Canonical preview digest recomputed from pinned queue and current snapshot; refuse any held member, changed approval, existing target or unsafe output path. Fresh private metadata JSON and digest receipt only. |
| CV06 no authority | No tasks, repository or network access, source mutations, semantic model, agent delivery, native UI or live service. All implementation states unknown. |

## Operator workflow — synthetic fixtures only

After an approved fixture import and human queue review, select exact IDs from the board. Use a private existing local directory and restricted ACLs, with absolute fixed-local paths. Independently retain the selected queue digest.

```powershell
python -m app.remember convergence-preview --vault D:\Fixture\archive.sqlite --queue D:\Fixture\queue.bin --expected-queue-sha256 QUEUE_PIN --message-id ID_A --message-id ID_B --fixture-only
```

Repeat the message ID flag up to nine times. Inspect each direct edge and its endpoint evidence in the nodes list. An edge is only shared terms, not a verified concept. A family is an undirected connected neighborhood; no chronology, direction, causality or completeness is inferred. An isolated idea may still be related to another idea not selected or by different vocabulary. If a node is held, review source or queue separately.

If no nodes are held, optionally replace `convergence-preview` with `convergence-export` and add `--out D:\Fixture\convergence.json --approve-sha256 PREVIEW_DIGEST`. Approval binds canonical content, not the separately selected fresh output filename. The export is static and reflects only the rechecked snapshot; it cannot detect future source drift. It contains potentially private metadata even without transcript text; never publish or commit. Deleting inputs does not revoke copies.

Existing scan/identity/reference budgets remain. No migration or new dependencies. Independent Wayne review and actual WaveLab qualification remain held. Rollback reverts code, not operator-owned private outputs.

## Verification

`python -m unittest discover -s tests -p test_remember_convergence.py -v` checks deterministic direct edges and transitive families, same-provider and one-term refusal, isolated and held nodes, source drift and deletion, pinned queue and selection, canonical approval/exclusive output, unchanged input bytes, metadata-only output and CLI fixture guard. Hosted qualification recorded on PR.
