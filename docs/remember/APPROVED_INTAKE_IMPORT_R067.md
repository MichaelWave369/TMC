# R06.7 — Approved atomic mixed-provider intake (0.22.0)

Baseline: merged R06.6, main `0d0cb8bb29b30d9862fae2fc8995cbb0180b47ea`. Existing fixture-only import authority and existing encrypted research vault; no new format, dependency, schema, provider access, automatic crawl, real-data authorization, delivery or release authority.

| Requirement | Implementation / verification |
|---|---|
| AI01 exact reviewed scope | Re-review the same explicit manifest and file bytes; compare current review payload digest with independent user-selected digest. Different bytes, account, format, order, manifest whitespace or version refuse. |
| AI02 atomic batch | Reuse existing `Vault._commit_prepared` single SQLite transaction; no writes until all sources validate and review approval matches. Existing vault budgets and authenticated duplicate checks apply; later failures roll back all new rows. |
| AI03 bounded preparation | Prior limits: 8 entries, 32 KiB manifest, 32 MiB source total, 8 MiB per source/selected payload. Import also retains at most 64 MiB canonical normalized data. |
| AI04 discover and recover | Same stored record/byte contract as single-file import. Five authored providers tested, exact ZIP restoration, lexical queries, same-scope deduplication and distinct-scope preservation. |
| AI05 explicit authority | Existing vault must be chosen by operator, `--fixture-only` and exact approval required. No account/login, upload, live agent or corpus access. |

## Operator workflow (invented fixtures only)

Use a dedicated private scratch folder outside Git on D:, an existing separately created fixture vault, and the explicit manifest from [R06.6](MIXED_PROVIDER_INTAKE_R066.md). Do not use the legacy TMC web vault. Example:

```powershell
python -m app.remember intake-review D:\PhiRememberFixture\intake.json --fixture-only
python -m app.remember intake-import D:\PhiRememberFixture\intake.json --vault D:\PhiRememberFixture\archive.sqlite3 --approve-sha256 REVIEWED_RECEIPT_PAYLOAD_SHA256 --fixture-only
python -m app.remember verify --vault D:\PhiRememberFixture\archive.sqlite3
python -m app.remember search --vault D:\PhiRememberFixture\archive.sqlite3 --query question
```

Review the ordered coverage reports including unsupported parts, duplicate sources and role/chronology caveats. Copy the exact **receipt_payload_sha256** from a successful review at the current candidate version into the import command (not the individual per-file digests). Choose the target vault explicitly; the review hash binds manifest bytes and reviewed data, not destination vault identity or operator identity, and does not constitute a signature. The vault prompts for the passphrase locally. Never auto-approve arbitrary input. The import reads each selected source once for that run, constructs matching normalized records from those exact in-memory bytes, and writes only those prepared bytes. It does not claim a global filesystem snapshot; no rereads during transaction. Receipt hashes and encrypted batch IDs are private correlation metadata.

Result lists ordinals and batch IDs, imported and existing duplicate counts. Same exact source/scope is idempotent; identical bytes under different claimed accounts are distinct. ZIPs retain the whole original archive including unselected entries. No partial commit on ordinary validation or transaction exceptions; crash/power-loss and post-commit receipt delivery are not qualified. If interrupted after commit, re-review inputs and verify the vault before any next operation. No automated deletion or rollback of successfully committed evidence. Existing explicit per-batch restoration/deletion remains unchanged. No global freshness or cryptographic external identity. No real conversations or production migration. Independent Wayne review and actual WaveLab execution pending.

## Verification and reversal

`python -m unittest discover -s tests -p test_remember_intake_import.py -v` exercises five authored providers, byte-identical recovery, lexical rediscovery, idempotency, changed source/scope refusal, normalized budget, late transaction rollback preserving earlier batches, CLI guard and ZIP exact recovery. Prior CI retained; new tests run on both hosted OSs. Reverting source adds no storage migration; committed records remain conventional vault batches. Human owns release and merge.
