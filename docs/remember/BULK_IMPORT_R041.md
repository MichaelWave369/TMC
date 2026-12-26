# ΦRemember369 R04.1 — bounded folder import

**Candidate 0.2.0 | fixture-only | no automatic provider access.**

One preview, one explicit approval, one atomic transaction for a dedicated folder of non-sensitive exports. This extends R04 capture; no vault schema change, network route, background service, TMC legacy store write, or Vessie/Relay native integration is introduced.

## WaveLab qualification (PowerShell)

Use a separate checkout, a dedicated fixture directory, and an existing **fixture-only** archive created using `init` in a different directory. Never aim this at Downloads, home, browser profiles, application directories or mixed private data.

```powershell
New-Item -ItemType Directory -Path D:\PhiRememberFixtures\Bulk
Copy-Item docs/remember/fixtures/generic.json D:\PhiRememberFixtures\Bulk\a.json
Copy-Item docs/remember/fixtures/generic-alternative.json D:\PhiRememberFixtures\Bulk\b.json
python -m app.remember folder-preview D:\PhiRememberFixtures\Bulk --provider kimi --account fixture --format generic --fixture-only
```

Review the JSON metadata: provider/account alias, selected relative paths, bytes, original and normalized SHA-256, message counts, unsupported-part counts, depth, and exact approval digest. No conversation content is printed. The next command uses the **same folder, provider, account, format, depth and ZIP member selection**:

```powershell
python -m app.remember folder-import D:\PhiRememberFixtures\Bulk --provider kimi --account fixture --format generic --fixture-only --vault D:\PhiRememberFixture\archive.sqlite3 --approve-sha256 REVIEWED_DIGEST
python -m app.remember verify --vault D:\PhiRememberFixture\archive.sqlite3
python -m app.remember seeds --vault D:\PhiRememberFixture\archive.sqlite3 --query optical
```

Expected fixture result in an empty archive: two imported source batches; repeat the same approved command without changing the folder and expect zero new imports and two authenticated duplicates. A distinct provider/account needs its own fixture folder and explicit preview. The source bytes can be restored using the original explicit per-batch restore command. No manifest is automatically saved to disk.

Use `--depth 1`, `2`, or `3` only for explicitly intended subdirectories. The default is 0 (top-level only). JSON adapters select case-insensitive .json and .zip file extensions; text mode selects .txt and .md. Dot-prefixed entries and unselected suffixes are ignored. Unselected subdirectories are not entered. Non-hidden links and reparse points in scanned directories are refused, even if their suffix is not selected. Hard-linked and nonregular selected files are refused. ZIPs are read in memory, never expanded on disk; the optional `--member` applies to each ZIP only, defaulting to conversations.json, not plain JSON. A ZIP is retained in full, including unselected entries. Use only fixture ZIPs and do not assume a provider-native format not yet tested.

## Integrity and operational boundary

- Preview is read-only and never opens a vault. A root path fingerprint, provider/account, format, depth, requested ZIP member, deterministic selected relative paths, per-file source and normalized hashes, and exact counts are bound into the SHA-256 approval. Local absolute path is not printed or stored in the archive; relative names are shown only in the preview/result and may themselves be sensitive.
- Import re-plans the folder after the local passphrase prompt. Stale approval, changed selected path or bytes, malformed selected file, invalid scope, or size/entry budget mismatch rejects the whole run. The exact in-memory approved bytes are encrypted, not reread inside the transaction.
- Transaction starts only after all selected files are prepared and approval matches; existing and in-batch duplicates are authenticated and reported without reinsertion. Count/size limits are computed in the transaction. If insertion/encryption/duplicate authentication fails, new rows roll back together. Existing tampered records are not repaired or silently overwritten.
- One encrypted vault batch per unique source, using the existing canonical record and keyed identity. No plaintext relative filenames are added to the vault. Current record layout and integrity verification are unchanged. A folder approval is not a one-use transport authorization; an intentional re-import after deletion is possible, as in the single-file workflow.
- Limits: 2,048 inspected entries, 32 selected files, up to 3 subdirectory levels, 32 MiB per original file/selected ZIP member, 64 MiB aggregate original bytes, 128 MiB aggregate canonical record bytes. Existing 128-batch / 256 MiB encrypted-vault limits still apply, so large histories will need sharding/streaming and independent resource qualification. Refuse over-budget input rather than silently truncate. Memory usage can exceed payload sizes during JSON parsing and encryption.
- Root and ancestor directory links/reparse points are refused, parent traversal is refused, ordinary files are checked before/open/after read, and eligible paths are re-enumerated before approval. These are trusted-local safeguards, not protection against a hostile concurrent filesystem actor, hard-to-detect platform races, or a full atomic filesystem snapshot. POSIX no-follow is used where available; Windows ACL/junction behavior needs physical qualification.
- Both folder commands require `--fixture-only`, an operator attestation, not a detector of sensitive data. Recheck the preview privately. No real conversations, credentials, user browser history or personal files should enter this lane yet. Never put archive files, previews, receipts or exports into Git.

## Verification

From a clean checkout:

```sh
python -m pip install -e '.[remember,dev,polyglot]'
python -m unittest discover -s tests -p 'test_remember*.py' -v
python docs/remember/cli_smoke.py
python -m pytest -q
```

Run the first WaveLab folder import with the two invented fixtures only. Confirm deterministic approval, repeat/dedup, source restoration, rollback of count/size budget, and no real secrets in source/input/output. Symlink/hardlink and Windows reparse tests require the actual platform. Independent security and live export qualification remain held.

## Forge receipt

- Base: TMC main `590ff8de6ce33bf529899c6d1af7571cf83bfcab` (merged #14 and #15). Controlling intent: advance universal capture without granting new authority.
- Scope: bounded R04.1 folder preview/import; no provider scraping, native runtime, real data migration, or deployment. Optional dependencies unchanged.
- Implemented: `app/remember/bulk.py`, transactional vault import refactor, two operator CLI commands, version bump; added `tests/test_remember_bulk.py`. Docs only beyond these paths.
- Local Python 3.12.16/cryptography 50.0.0: 18 new folder fixture tests plus 10 prior candidate tests passed. Original CLI smoke passed. The first corruption test supplied a ciphertext shorter than a valid nonce; the library correctly refused it with ValueError instead of InvalidTag. Adjusted the test to flip a byte of valid-length authenticated ciphertext; rollback then passed. No unsafe retry or successful prior-test claim.
- Local execution uses a scratch subset fetched at the exact merged SHA, not a full checkout; GitHub CI and WaveLab acceptance are separate evidence. No real provider data or personal folders accessed.
- Release gate: Wayne independent qualification, explicit human decision; no production/private-data claim. Rollback: close draft branch without merging; existing vault format and single-file interfaces remain intact.
