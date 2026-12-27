# R06.9 — Offline rediscovery board (0.24.0)

Baseline: merged R06.8, main `cb6faf5e175a29ed51a279527c90c45cc9f3d721`. A standalone local view for human review of the existing provider-balanced queryless feed, not a native Infinite Home service or a new ranking engine.

| Requirement | Implementation |
|---|---|
| RB01 bounded review | Reuses one authenticated normalized-record snapshot, the existing fixture feed and its limits. Per-provider dated oldest-first and undated stable-ID lanes, counts and omissions; no fabricated chronology. |
| RB02 source evidence | Expandable native HTML details show exact message ID, text hash and full available source references, including stream references. No claims of implementation or author identity. |
| RB03 private by default | No text or title by default. Explicit `--show-excerpts` includes exact escaped excerpts up to 240 characters, visibly marked when truncated. HTML is private plaintext even in metadata mode. |
| RB04 no active content | Static self-contained HTML, local anchor links, restrictive CSP, no scripts, external assets, form, browser storage, network calls or write actions. No agent execution. |
| RB05 pinned review context | Optional queue file plus independently retained ciphertext digest, passed to existing bounded reader; selected revision and digest shown, not a claim of latest. No queue modification or review decisions. |
| RB06 fresh output | Absolute fixed-local path, existing ancestor checks, sidecar refusal, exclusive creation and fsync. Receipt reports output hash and scope, not output path or transcript. |

## Operator workflow (synthetic fixtures only)

After an approved fixture import, use a private existing local directory (on Windows ensure its ACLs restrict access):

```powershell
python -m app.remember rediscover-report --vault D:\PhiRememberFixture\archive.sqlite3 --out D:\PhiRememberFixture\rediscovery.html --fixture-only
```

Open the generated file locally. Expand Source evidence, copy an exact ID and use the existing context and queue preview/apply commands in a separate explicitly approved operation. The board itself does not change anything. To use a selected queue, add `--queue PATH --expected-queue-sha256 PINNED_DIGEST` together. To reveal excerpts add `--show-excerpts` and select a fresh output filename. Default cap is three per provider per lane; `--per-provider` accepts 1–9.

All inherited R06.8 lexical, timestamp, source provenance and queue freshness limitations apply. The board is a static snapshot, not live state, completion proof or a whole-source integrity verification. An empty board is not proof of no forgotten ideas. No archive/queue mutations, external data, native UI integration, service activation or new dependencies. Do not publish, commit, or transmit either mode. Archive or queue deletion cannot revoke a copied board. No secure-erasure guarantee. Independent Wayne review and actual WaveLab qualification remain pending.

Rollback: revert code only; generated boards remain operator-owned private files.

## Verification

`python -m unittest discover -s tests -p test_remember_rediscovery_report.py -v` checks metadata-only output and complete source references, restrictive HTML and escaped explicit bounded excerpts, selected queue exclusion and digest refusal, file exclusivity and sidecar refusal, unchanged vault/queue bytes, empty state and CLI fixture attestation. Existing feed tests retained. Hosted evidence is recorded on PR.
