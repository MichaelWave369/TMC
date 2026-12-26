# R05.3 — explicit rediscovery queue

**Candidate 0.9.0. Non-sensitive synthetic fixtures only. This is a local disposition list, not an agent task scheduler or project completion ledger.**

Controlling baseline: merged R05.2 on main `7ca8d55e6275c44eadbbaa3ac7eaeaf3d3f167f3` (same tree as tested PR #22 `d0990a82eab26cfc07c186adfe0d8f57edcd9bcf`). R05.3 advances the previously proposed human-reviewed candidate queue. Existing capture, encrypted archive, search/timeline, context disclosure, source retention and deletion behavior are preserved. No database schema change, external dependency, model call, provider/service access, automated work, actual repository matching or native Vessie/Relay integration. Human release authority remains intact.

## Select, inspect, disposition

Use only an existing **synthetic fixture** vault on WaveLab. Store queue snapshots in a private local directory outside Git. No auto-population or automatic completion claims. First find a clue and, if necessary, explicitly review its source text through the existing content-bound context workflow:

```powershell
python -m app.remember timeline --vault D:\PhiRememberFixture\archive.sqlite3
python -m app.remember context --vault D:\PhiRememberFixture\archive.sqlite3 --recipient Relay --message-id REVIEWED_MESSAGE_ID
# If appropriate, repeat with --show-text --approve-sha256 CONTEXT_DIGEST.
python -m app.remember queue-preview --vault D:\PhiRememberFixture\archive.sqlite3 --message-id REVIEWED_MESSAGE_ID --action shortlist --fixture-only
python -m app.remember queue-apply --vault D:\PhiRememberFixture\archive.sqlite3 --message-id REVIEWED_MESSAGE_ID --action shortlist --fixture-only --approve-sha256 REVIEWED_QUEUE_DIGEST --out D:\PhiRememberFixture\queue-v001.bin
python -m app.remember queue-list --vault D:\PhiRememberFixture\archive.sqlite3 --queue D:\PhiRememberFixture\queue-v001.bin
```

A queue preview exposes a message ID, current evidence references (when necessary), prior disposition, new action, next state digest, prior encrypted snapshot hash and approval digest. The command does not display raw transcript text, write decisions, authorize further action or prove the operator has viewed the conversation. The apply command rebuilds the preview from the same explicitly selected queue snapshot and a new authenticated-record view; it refuses a mismatched approval, source change, unknown target or existing output path. Omit `--queue` only when starting a new, independent queue.

To change the decision, pass the existing snapshot and choose a new output filename:

```powershell
python -m app.remember queue-preview --vault D:\PhiRememberFixture\archive.sqlite3 --queue D:\PhiRememberFixture\queue-v001.bin --message-id REVIEWED_MESSAGE_ID --action revisit --fixture-only
python -m app.remember queue-apply --vault D:\PhiRememberFixture\archive.sqlite3 --queue D:\PhiRememberFixture\queue-v001.bin --message-id REVIEWED_MESSAGE_ID --action revisit --fixture-only --approve-sha256 NEW_REVIEWED_DIGEST --out D:\PhiRememberFixture\queue-v002.bin
python -m app.remember report --vault D:\PhiRememberFixture\archive.sqlite3 --query telescope --queue D:\PhiRememberFixture\queue-v002.bin --out D:\PhiRememberFixture\queue-observatory.html
```

| Action | Meaning (operator disposition only) |
|---|---|
| shortlist | Worth keeping on a candidate shortlist |
| revisit | Intend to investigate further; no work scheduled |
| defer | Leave for later; no reminder created |
| dismiss | Not pursuing in this queue; source remains intact |
| remove | Remove the entry from the new queue snapshot, even if its source is unavailable |

The optional metadata-only Observatory section lists all retained dispositions and current evidence statuses for the **explicitly selected queue**, independently of the report query, and shares the same read-only SQLite archive snapshot as the other views. No interactive edits or source text in HTML. Private metadata must not be published. No automatic link to a repository, task, agent, project, or claim of novelty, priority, correctness, forgotten status or completion.

## Evidence binding and stale-source behavior

For each selected message ID, one bounded authenticated normalized-record scan retains the existing exact source references (including stream pointers) and text SHA-256, without retaining plaintext in the selected evidence map. The evidence digest binds ID, text hash, and the complete ordered source-reference list. Source references are reconstructed on demand; the queue does not persist them or any excerpt/title/account alias. The existing first-occurrence identity and duplicate source order apply. It uses the R05.1 scan and retained-source reference caps. A newly added duplicate reference or removed source reference changes the digest, conservatively requiring another preview/approval even if message text is unchanged.

List and report show `current` (same digest as approved), `source_set_changed` (message still present but reference digest differs), or `source_unavailable` (no matching retained message). These describe a selected read snapshot only, not independent source verification. Neither stale nor unavailable rows are auto-updated or interpreted as new dispositions. A source-unavailable row refuses new dispositions other than explicit removal; removal binds the prior snapshot and entry, deliberately not requiring source availability. A concurrent writer may change the archive after the read snapshot; list again to detect changes. Vault `verify` remains a separate whole-source integrity operation.

## Encrypted snapshot format and limitations

- Each file contains a fixed queue-format marker followed by AES-GCM ciphertext (existing vault key and random nonce; distinct `review-queue:v1` associated-data domain). Another vault using the same passphrase has an independently derived key, so cannot read the queue. No new key material or dependency.
- Strict canonical JSON state: schema, positive revision, preceding ciphertext SHA-256 (null at revision 1), sorted unique message IDs, explicit disposition, evidence digest and last decision revision. No transcript, titles, notes, provider account or raw sources persisted. State is limited to 100 entries, 256 KiB encrypted file, revision at most 1,000,000. Existing archive traversal caps apply; refusals do not return partial list results.
- Apply writes only a fresh exclusive-create output, flushes and fsyncs that file; existing inputs and vault remain unchanged. No overwrite, migration, automatic latest-pointer or directory scan. An interrupted process can leave an incomplete new output; the preceding snapshot is still available. Crash durability of directory entries, Windows ACLs and hostile filesystem behavior have not been established. Use a trusted local private directory.
- Snapshot parent hashes permit manual lineage checking when prior files are retained. They do not establish an append-only ledger, enforce monotonic latest revision, prevent forks or rollback, authenticate a human signer, or automatically verify the whole history. The operator chooses the current snapshot. A keyholder can decrypt or construct snapshots; approval digests are not independent signatures.
- Queue deletion/removal does not erase the source conversation. Archive deletion does not erase old queue files or exported reports (though queue entries contain no source text). Immutable prior copies can retain private message IDs, dispositions, and hashes; explicitly manage/dispose of them under local retention policy. No physical erasure or revocation guarantee.

## Forge receipt / Wayne handoff

| Requirement | Candidate evidence |
|---|---|
| R053-01 explicit human disposition and exact approval | CLI preview/apply, action/parent/evidence binding; wrong approval, stale source, unknown target and output-exists negatives |
| R053-02 isolated encrypted bounded snapshot | Distinct AEAD domain, strict canonical schema and exact byte digest; other-vault, tamper, malformed and limit negatives |
| R053-03 nonmutating source evidence checks | Current/changed/unavailable tests across duplicate import and source deletion; context reference parity; removal without source |
| R053-04 reversible workflow without archive changes | New snapshots, parent hash, revision and disposition chain; exact unchanged vault and prior file bytes |
| R053-05 local metadata-only queue interface | Encrypted real fixture CLI and optional escaped Observatory section; no source text/title; existing report without queue unchanged |

Local command: `python -m unittest discover -s tests -p 'test_remember*.py' -v`. Complete GitHub CI is a separate receipt. Independent Wayne review should cover filesystem/crash cases, queue fork/rollback semantics, AEAD domain/key lifecycle, large synthetic evidence scans, Windows ACLs and human review semantics. Rollback: revert candidate code; prior archive needs no migration. Encrypted sidecars remain separate and may be preserved or disposed of explicitly. No native, real-data or production release authorization. Next milestone: read-only repository correspondence candidates supported by explicit repository evidence; no automatic task creation or completion claim.
