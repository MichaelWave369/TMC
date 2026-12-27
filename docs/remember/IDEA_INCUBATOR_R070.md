# R07.0 — Idea Incubator (0.25.0)

Baseline: merged R06.9, main `a6a1062b81d7ee4ed766ad5938c5f0b07bdd4294`. This fixture-only planning layer connects explicitly reviewed conversation ideas to repository evidence without creating tasks, projects, issues or services.

| Requirement | Implementation |
|---|---|
| IC01 explicit selection | One to nine distinct message IDs from a selected shortlist/revisit queue, independently pinned ciphertext and catalog hashes; no automatic queue expansion. |
| IC02 consistent evidence | One authenticated normalized-record snapshot, existing correspondence and source-set verification; exact message and source references, candidate commit/path/line hashes. |
| IC03 stage | Current source-claimed user messages with lexical matches: review repository clues. Without matches: research needed (not a claim that a new repository is required). Non-user, missing or changed source: held, suppress candidates. |
| IC04 metadata only | No transcript, title, repository body or arbitrary generated instructions. Repository labels/paths are operator claims and may contain private metadata. Fixed human-review suggestions; all implementation states unknown. |
| IC05 reviewed export | Canonical plan SHA-256 preview; recompute from explicitly pinned inputs and current source evidence, refuse changed approval or any held card, exclusive fresh local JSON output and digest receipt. Selection order canonicalized. |
| IC06 authority | No task execution, repository/network access, archive/queue writes, live integration, models or real-data authority. |

## Operator workflow — synthetic fixtures only

Use approved existing fixture archive, shortlist/revisit queue and repository catalog. Independently retain their digest receipts. Select exact message IDs from the rediscovery board and queue review; repeat `--message-id` up to nine times. Use absolute fixed-local paths and a private directory with restricted ACLs.

```powershell
python -m app.remember incubator-preview --vault D:\Fixture\archive.sqlite --queue D:\Fixture\queue.bin --expected-queue-sha256 QUEUE_PIN --catalog D:\Fixture\catalog.json --expected-catalog-sha256 CATALOG_PIN --message-id MESSAGE_ID --fixture-only
```

Review each card, source references and candidate correspondence. If no cards are held, optionally export the same selection using `incubator-export` in place of `incubator-preview`, with `--out D:\Fixture\plan.json --approve-sha256 PREVIEW_DIGEST`. The digest binds canonical plan content, not the output filename; the operator explicitly selects a fresh output path. Default correspondence limit three per idea, inherited 1–20 bounds. Export rechecks evidence at its snapshot; future drift is not detected by the static packet.

The catalog is hash-consistent, not independently verified against a repository; overlaps are lexical clues, not semantic or project state evidence. A selected review queue is not necessarily latest. Source role is a source claim, not authenticated authorship. A nonmatch does not establish novelty. Review suggestions are not executable instructions. Held cards require a new source/queue review; no export if any selected card is held. No actual WaveLab data, Relay or Infinite Home integration. Private metadata JSON is plaintext; do not publish or commit; deleting inputs cannot revoke copies. Independent Wayne review and actual WaveLab qualification remain pending.

Rollback: revert code; operator-owned private exports remain. No storage migration or new dependency.

## Verification

`python -m unittest discover -s tests -p test_remember_incubator.py -v` verifies deterministic mapping, exact evidence, nonmatch, no text, queue/catalog pins, explicit eligible IDs, non-user refusal, changed/missing source holds, preview approval drift, exclusive output, unchanged inputs and CLI fixture guard. Hosted receipts recorded on PR.
