# R07.3 — ΦLineage (0.28.0)

Baseline: merged R07.2, main `39e84f56ff8865b5f3359cb52dc42b8ccfcb7f3f`. This is selected source-claimed chronology of convergence neighborhoods, not verified origin, influence, causation, project completion or an exhaustive history.

| Requirement | Implementation |
|---|---|
| LN01 exact scope | 2–9 distinct explicit shortlisted/revisit message IDs, independently pinned encrypted queue and one authenticated normalized-record snapshot. Same convergence evidence/edges and digest. |
| LN02 timestamp provenance | Per-occurrence UTC interpretation and basis mapped to zero-based index in that node's exact source-reference list. Inherited timeline interpreter, no timezone/unit guessing. A node is dated only when every occurrence agrees on a placeable instant; otherwise unplaced. |
| LN03 chronological groups | Oldest-to-newest distinct UTC groups with simultaneous IDs grouped, unknown dates separate. Earliest *selected dated* group per scope/family, never origin or complete history. Held source evidence not placed or linked. |
| LN04 direct edge chronology | Only existing convergence direct edges labelled earlier/later source claim, same instant or unplaced endpoint; no additional links, inferred influence or dependency. |
| LN05 optional repository clues | Explicit local catalog and independent digest together, bounded reader and existing lexical matches, up to three per current user idea; no repository access or implementation claims. |
| LN06 approval-bound export | Recompute canonical preview, require exact approval digest, refuse held sources or existing/unsafe output, exclusive private metadata JSON and SHA-256 receipt. No source/queue mutations or new dependencies. |

## Operator workflow — synthetic fixtures only

After approved import/review, use absolute fixed-local paths and independently retained queue digest:

```powershell
python -m app.remember lineage-preview --vault D:\Fixture\archive.sqlite --queue D:\Fixture\queue.bin --expected-queue-sha256 QUEUE_PIN --message-id ID_A --message-id ID_B --fixture-only
```

Repeat message ID up to nine times. Optionally add `--catalog D:\Fixture\catalog.json --expected-catalog-sha256 CATALOG_PIN` together. Review all timestamp bases, unplaced and held nodes, direct lexical edges and optional repository hints. To export an eligible plan, replace `lineage-preview` with `lineage-export` and add `--out D:\Fixture\lineage.json --approve-sha256 PREVIEW_DIGEST`. The approval binds canonical content, not the separately selected fresh target filename.

All timestamps, provider identities, roles, repository commit labels and contents remain source/operator claims; no independent verification of authorship, actual chronology or implementation. UTC ties are not ordered by ID except for stable display. Mixed date interpretations are not reconciled by guessing; ChatGPT numeric seconds are qualified only for native fixture format. Direct lexical links are not causal and nonmatches are not proof of novelty. Static metadata export captures reviewed snapshot only; no future drift detection. Do not publish or commit private metadata; deleting inputs cannot revoke copied packets. No live agent delivery, native integration or real-data authority. Independent Wayne and actual WaveLab qualification remain held. Rollback reverts code; operator-owned outputs remain.

## Verification

`python -m unittest discover -s tests -p test_remember_lineage.py -v` covers exact convergence parity, UTC tie groups, unknown dates, direct edge chronology, source claim conflict policy and duplicate source indices, optional pinned repository clues, stale/missing/non-user holds, approval/selection refusal, unchanged inputs/exclusive output and CLI fixture guard. Hosted evidence on PR.
