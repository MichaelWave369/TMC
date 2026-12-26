# R05.9 — authenticated archive checkpoint and verified backup

Candidate 0.15.0. Synthetic/non-sensitive fixtures only. Base: merged R05.8 (0.14.0), PR #28. No schema migration, service activation or changes to the existing archive import format.

## Purpose

Authenticating the remaining encrypted records does not establish that **all** prior records are still present. A whole valid batch or whole valid stream can vanish while ordinary verification succeeds. The new read-only checkpoint binds the archive's authenticated identity, sorted batch identities, encrypted payload digests and lengths, and counts. Each surviving record is decrypted/authenticated and rebuilt using the existing verifier; complete stream groups and their byte hashes are checked. An HMAC uses a domain-separated key derived from the existing vault ID key. The JSON checkpoint contains no message text, row IDs, credentials or source paths; its counts and hashes are still local archive metadata.

Retain the expected current checkpoint independently of the archive and its backups. Comparing to that checkpoint detects a different authenticated logical state, including an older archive or complete-record omission. It does **not** distinguish a legitimate deletion/import from tampering. A checkpoint created from an already incomplete archive cannot recover or identify the missing material. Rolling back both archive and expected checkpoint together is not detected. No trusted clock, external signing, monotonic counter, independent ledger or freshness proof.

## Explicit fixture workflow (PowerShell)

Use a dedicated trusted local directory; close all archive writers and readers. Replace paths with actual absolute fixture paths. Do not type real history or personal exports into this pilot. Never put the passphrase in arguments, logs, files or Git. Commands prompt locally.

```powershell
python -m app.remember vault-checkpoint --vault D:\PhiRememberFixture\archive.sqlite3 --out D:\PhiRememberFixture\checkpoint.json --fixture-only
python -m app.remember vault-checkpoint-verify --vault D:\PhiRememberFixture\archive.sqlite3 --checkpoint D:\PhiRememberFixture\checkpoint.json --fixture-only
python -m app.remember vault-backup-preview --vault D:\PhiRememberFixture\archive.sqlite3 --out D:\PhiRememberFixture\backup.sqlite3 --fixture-only
python -m app.remember vault-backup --vault D:\PhiRememberFixture\archive.sqlite3 --out D:\PhiRememberFixture\backup.sqlite3 --approve-sha256 REVIEWED_DIGEST --fixture-only
python -m app.remember vault-checkpoint-verify --vault D:\PhiRememberFixture\backup.sqlite3 --checkpoint D:\PhiRememberFixture\checkpoint.json --fixture-only
```

Checkpoint output is optional; stdout alone is not an independent retained checkpoint. All output paths must be fresh. The preview binds exact source/destination labels and the current authenticated state; the approved action recomputes them. Approval is content binding, not identity or authorization. The staged SQLite online backup is made from the same verified read snapshot; reopened independently, compared and fsynced before exclusive publication on the destination volume (POSIX hard link; Windows no-replace rename). It preserves authenticated logical state, not necessarily identical physical database bytes. Do not overwrite an existing vault; verify the copy using the retained checkpoint and select it explicitly as a separate vault only after owner review. There is no automated restore or rollback.

## Boundaries and known limitations

* Only ordinary local quiescent rollback-journal (DELETE mode) vaults with the exact existing schema and explicit fixture attestation are qualified. Sidecars cause refusal; checkpoint and backup never perform journal recovery or remove real sidecars. WAL, network/shared filesystems, untrusted directory races, malicious SQLite parser inputs, remote access, ACL guarantees, backup retention and concurrent writer support remain unqualified. Use an owner-controlled directory with enforced private OS permissions.
* Bound: 128 batches, 256 MiB encrypted payload, 320 MiB SQLite file/pages, 64 KiB expected-checkpoint JSON; staged copy has a 60-second callback deadline. No claim of worst-case runtime or RAM qualification at limits.
* Fsync of the staged file and exclusive publication do not qualify crash consistency of directory entries, sudden power loss, disk/controller behavior or a crash during stage publication. A crash can leave staging files or a second hard link; inspect manually, never silently adopt or erase.
* A backup retains previously archived data even after a later delete. Cleanup is not secure physical erasure. A valid old backup plus its old checkpoint cannot establish freshness. No independent checkpoint retention transport is implemented.
* No real user-data authorization, account crawling, repository scan, native Vessie/Relay handoff, WaveLab writes or deployment. Independent review remains pending.

## Closed evidence lane

```powershell
python -m unittest discover -s tests -p test_remember_integrity.py -v
python -m app.remember integrity-fixture-check --scratch-parent D:\PhiRememberFixture --out D:\PhiRememberFixture\integrity-receipt.json --fixture-only
```

The closed harness accepts no archive input. It builds two invented ordinary batches and an invented two-segment stream. It checks exact source restoration from the verified backup, source byte invariance, state-bound approval, existing-destination refusal, simulated exception rollback, and actual abrupt child-process exit after a SQL insert but before commit. Ordinary writable SQLite recovery is exercised only on a disposable copy; if a cold journal remains, an approved synthetic insert/delete transaction clears it. This is not a simulated power failure or proof of hot-journal recovery across devices. It also tests whole-batch and whole-stream omission, partial-stream loss, ciphertext corruption, wrong passphrase, checkpoint tampering, journal guard and the co-rollback limitation. Metadata-only receipts omit passphrases and fixture paths. Receipt hash is a local payload digest, not an external signature. Temporary synthetic files are cleaned, not physically erased. CI runs this fixture lane on Ubuntu and Windows, alongside existing tests.
