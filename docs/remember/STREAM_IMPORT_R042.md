# R04.2 — bounded, byte-preserving streamed arrays

**Candidate 0.3.0. Synthetic/non-sensitive fixtures only. No production approval.**

The stream lane accepts explicitly selected plain UTF-8 JSON files whose top level is a nonempty array of conversation objects. ChatGPT, Claude and generic adapters reuse the existing strict JSON and graph validation. Object wrappers, ZIPs, BOMs, JSONL and text are not accepted by this lane; the existing single-file and folder commands are unchanged. Native provider export compatibility has not been independently qualified.

## WaveLab fixture commands

Use the private fixture directory and existing initialized fixture vault as described in the README. Generate a small synthetic array without touching any real conversations:

```powershell
python -c "import json,pathlib; pathlib.Path(r'D:\PhiRememberFixture\stream.json').write_text(json.dumps([{'id':str(i),'title':'Invented fixture','messages':[{'id':'m','role':'user','content':'What if we test synthetic optics?'}]} for i in range(600)]),encoding='utf-8')"
python -m app.remember stream-preview D:\PhiRememberFixture\stream.json --provider kimi --account fixture --format generic --fixture-only
python -m app.remember stream-import D:\PhiRememberFixture\stream.json --provider kimi --account fixture --format generic --fixture-only --vault D:\PhiRememberFixture\archive.sqlite3 --approve-sha256 REVIEWED_DIGEST
python -m app.remember verify --vault D:\PhiRememberFixture\archive.sqlite3
python -m app.remember list --vault D:\PhiRememberFixture\archive.sqlite3
python -m app.remember stream-restore --vault D:\PhiRememberFixture\archive.sqlite3 --stream-id STREAM_ID --approve-stream-id STREAM_ID --out D:\PhiRememberFixture\stream-restored.json
Get-FileHash D:\PhiRememberFixture\stream.json,D:\PhiRememberFixture\stream-restored.json
python -m app.remember stream-delete --vault D:\PhiRememberFixture\archive.sqlite3 --stream-id STREAM_ID --approve-stream-id STREAM_ID
```

Use the exact preview SHA-256 as approval and returned stream ID. Restoration creates a **new plaintext file**, never overwrites an existing file and verifies the complete group first. The single-batch restoration command returns the exact source fragment, not necessarily a standalone JSON file. Whole-stream deletion is atomic; individual stream segment deletion is refused. Physical erasure is not claimed.

## How it works

- A bounded incremental reader splits only between complete objects, retaining every original byte, including opening/closing brackets, separators, whitespace and Unicode bytes. Each fragment is internally wrapped into a temporary JSON array in memory to reuse the strict adapter.
- The metadata-only preview binds the exact full-file hash, normalized segment hashes, provider/account/format, byte ranges, object ordinal offsets and counts into one manifest digest. It stores no archive.
- Import re-plans and compares approval, then scans again inside one SQLite transaction. Any late mismatch, parse error or budget failure rolls back the entire transaction. Duplicate exact streams in the same scope are idempotent. Different partitions or capture lanes are distinct imports.
- Source fragments and normalized records are individually authenticated and encrypted with the established vault scheme. Group verification checks the normalized records, keyed batch identities, manifest sequence, counts and concatenated source SHA-256. Deletion of a single remaining fragment is detectable; deletion of every group row or rollback to an older valid vault is not detectable without a separate trusted ledger.
- Discovery refs keep the segment-relative pointer and add stream ID, source SHA-256, segment index, byte offset and original top-level array pointer. Generic fallback IDs for missing conversation IDs depend on the normalized fragment, not the entire source; use explicit stable IDs for cross-capture deduplication.

## Budgets and limitations

| Budget | Maximum |
|---|---:|
| Plain source | 128 MiB |
| Segment target | 4 MiB or 256 objects |
| Exact fragment | 12 MiB |
| Normalized single fragment | 32 MiB |
| Normalized stream total | 128 MiB |
| Stream segments | 128 |
| Conversations / messages across stream | 50,000 / 250,000 |
| JSON object nesting | 128 |
| Read block | 64 KiB |
| Vault aggregate | existing 128 batches / 256 MiB encrypted payload |

The source cap is not guaranteed capacity: normalization expansion, per-adapter limits, encryption overhead, existing vault contents and segment boundaries can cause rejection. No maximum RSS or wall-time target is asserted. Import does not retain the full raw array; it holds current segment data, bounded identifiers/manifest metadata and cryptographic buffers. Discovery/reporting still collect in-process results and are not memory-streamed. This is a trusted local filesystem workflow, not a hostile-filesystem containment boundary. A crash during explicitly requested plaintext restore may leave a partial output; compare hashes before using it. No autonomous browser crawl, credentials, remote write, native integration or sensitive data use is authorized.

## Qualification

Run `python -m unittest discover -s tests -p 'test_remember*.py' -v`. Tests exercise synthetic >32 MiB source, exact full hash restoration, tiny read boundaries, Unicode/escape handling, cross-segment duplicate rejection, changed approval, late transactional rollback, missing segment detection, hardlinks and capacity limits. Larger source cap and native provider formats still need WaveLab qualification.
