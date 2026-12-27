# R07.2 — ΦConstellation Observatory (0.27.0)

Baseline: merged R07.1, main `e603a15108253428505fd44c7b1fbc91511ab16f`. A standalone private offline HTML view of one explicitly reviewed ΦConvergence selection. Not a native Infinite Home room or new inference engine.

| Requirement | Implementation |
|---|---|
| CO01 exact scope | Recomputes R07.1 convergence from an independently pinned encrypted queue and 2–9 selected eligible message IDs. Requires exact convergence preview approval digest; no held nodes exported. |
| CO02 truthful map | Deterministic circular layout per connected neighborhood, only direct lexical edges; unlinked pairs, provider membership, isolated nodes and counts visible. Layout distance and orientation imply no relationship strength, chronology or causation. |
| CO03 accessible navigation | Each numbered graph node links to a unique evidence card, direct edge list provides text alternative, members and isolated ideas have local anchors, expandable original evidence references and keyboard focus. |
| CO04 private metadata | Exact IDs, text/evidence hashes, source references, queue and preview pins. No transcript, shared term text, title or repository contents. |
| CO05 inert local file | Self-contained responsive HTML/CSS, restrictive CSP, no scripts, external assets, browser storage, network or mutation. No user-provided HTML. Exclusive fresh local output with SHA-256 receipt. |
| CO06 preserved authority | No automatic task, review, repository action, agent delivery, production integration or real-data approval. |

## Operator workflow — synthetic fixtures only

Use existing private fixture archive and queue, independently retain the selected queue ciphertext digest, and select exact shortlisted/revisit message IDs. First run R07.1 `convergence-preview` with the same IDs under this candidate version. Review the direct relationships and scope. No output permitted if any node is held. Then:

```powershell
python -m app.remember constellation-report --vault D:\Fixture\archive.sqlite --queue D:\Fixture\queue.bin --expected-queue-sha256 QUEUE_PIN --message-id ID_A --message-id ID_B --out D:\Fixture\constellation.html --approve-sha256 PREVIEW_DIGEST --fixture-only
```

Use absolute fixed-local paths and an existing private directory with restricted ACLs. Repeat message ID up to nine times. Open the fresh file locally. The graph contains only selected, current source-claimed user messages; no inference about unselected ideas. A family is not pairwise equivalence; isolated nodes may still have unobserved relationships. Approval binds canonical convergence content, not the output filename. The report rechecks evidence at export; later source drift cannot be detected by this static file.

Individual idea numbers identify nodes only within this selection. Exact persistent message IDs remain visible. No transcript or terms are exported, but metadata is private plaintext; do not publish or commit. Deleting the archive/queue cannot revoke copies. No migration, new dependencies or actual WaveLab integration. Independent Wayne review remains pending. Rollback reverts code; operator-owned private files remain.

## Verification

`python -m unittest discover -s tests -p test_remember_constellation.py -v` checks edge parity, no fabricated transitive links, unique anchors, isolated visibility, metadata-only and restrictive HTML, held/approval/source drift refusal, deterministic rendering, unchanged inputs, exclusive output and CLI fixture guard. Browser rendering requires separately available local browser; static structural tests do not claim visual qualification. Hosted results recorded on PR.
