# R06.2 — Memory Bridge Inbox

Candidate 0.17.0. Controlling baseline merged R06.1 (PR #30, main `c7132b0fdc177644abf9c81fa3f9a7859f3541b7`). Human instruction: continue offline preparation while Relay works on Infinite Home. This is a local review interface (CLI and static metadata board), not a native Vessie integration or a delivery system. No new dependencies, no archive migration, no actual personal data.

## Requirement register

| Requirement | Implementation | Verification hook |
|---|---|---|
| IN01 explicit selected capsule only | `inbox-preview/apply`, one capsule path and exact recipient label | wrong label, missing registration, capsule tamper |
| IN02 bind same authenticated archive snapshot | shared `bridge.inspect_raw` within verified snapshot; latest expected checkpoint | stale capsule refusal, changed checkpoint count |
| IN03 encrypted immutable snapshots | separate AAD, exact bounded canonical schema, parent ciphertext hash, exclusive new file | tamper, wrong key, schema, previous revision preservation |
| IN04 reviewed disposition | register → pending; shortlist/defer/dismiss after current capsule verification; remove by exact registered digest | lifecycle, duplicate, unapproved action, wrong parent/destination |
| IN05 metadata review interface | list and static HTML board, no external links or executable code | no excerpt, no form or script, explicit stale/file-unchecked status |
| IN06 closed synthetic pilot | three capsule recipient labels, dispositions, stale and removal oracle | Ubuntu/Windows test and metadata receipt |
| IN07 actual agent delivery and authentication | held, no authority | independent review and explicit human authorization required |

## Lifecycle and exact local contract

The inbox is not a directory watcher or scanner. Select one existing capsule file at a time. Register verifies the selected capsule under the archive key, the exact recipient label and independently retained latest expected checkpoint, and reconstructs the packet against the current archive. It records only capsule/packet/checkpoint digests, label, message/excerpt/truncation counts, disposition and decision revision. No source paths, message IDs or excerpts are stored in the inbox. Exact ciphertext digest defines registration identity; differently randomized envelopes for the same packet are distinct. No automatic deduplication across repacks.

Each mutation previews an action bound to the exact input snapshot ciphertext hash, checkpoint digest, selected capsule identity, proposed state, recipient and fresh output label hash. Approve the exact resulting digest. Each operation writes a **new** encrypted snapshot; it never modifies the original archive, capsule, or earlier inbox snapshots. Preview and list perform no writes. One selected snapshot is authoritative only by operator choice; the parent hash is not a trusted monotonic history, full chain verification, replay prevention or freshness proof. Branching from older snapshots is possible and must not be mistaken for a current ledger.

Actions:
- `register`: explicit capsule + recipient label, creates pending registration; exact duplicate refused.
- `shortlist`, `defer`, `dismiss`: exact registered capsule file + label, current source revalidation required; same disposition refused. These are review dispositions, not authorization to deliver, proof of actual reading, or executable agent work.
- `remove`: selected registered capsule SHA-256 only, no capsule file or recipient argument; may remove a stale entry even if file missing. Does not delete a capsule or erase previous snapshot.
- `inbox-list`: metadata only. A matching checkpoint means the recorded checkpoint matches the current authenticated one, **not** that the capsule file is present, current or reverified. A changed checkpoint marks registrations stale. All subsequent non-removal actions require a newly verified capsule; generate and register a new capsule with current checkpoint rather than silently rebase.
- `inbox-report`: static HTML private metadata board, no script, form, external resource, agent connection, action, or reveal. Board is stale as soon as source or review state changes. It is plaintext metadata; do not share or commit it.

## Example PowerShell (invented local fixtures only)

Supply actual absolute paths on a trusted fixed local drive. Close archive readers/writers. Use R05.9 to retain the independent expected checkpoint and R06.1 to create a new capsule.

```powershell
python -m app.remember inbox-preview --vault D:\PhiRememberFixture\archive.sqlite3 --checkpoint D:\PhiRememberFixture\checkpoint.json --action register --recipient Vessie --capsule D:\PhiRememberFixture\vessie.capsule --out D:\PhiRememberFixture\inbox-1.bin --fixture-only
python -m app.remember inbox-apply --vault D:\PhiRememberFixture\archive.sqlite3 --checkpoint D:\PhiRememberFixture\checkpoint.json --action register --recipient Vessie --capsule D:\PhiRememberFixture\vessie.capsule --out D:\PhiRememberFixture\inbox-1.bin --approve-sha256 REVIEWED_DIGEST --fixture-only
python -m app.remember inbox-list --vault D:\PhiRememberFixture\archive.sqlite3 --checkpoint D:\PhiRememberFixture\checkpoint.json --inbox D:\PhiRememberFixture\inbox-1.bin --fixture-only
python -m app.remember inbox-report --vault D:\PhiRememberFixture\archive.sqlite3 --checkpoint D:\PhiRememberFixture\checkpoint.json --inbox D:\PhiRememberFixture\inbox-1.bin --out D:\PhiRememberFixture\inbox.html --fixture-only
```

Open the local HTML file in a browser. To change a disposition, repeat preview then apply with `--inbox` pointing at the reviewed previous snapshot, a fresh `--out` path, and the explicit registered capsule/label. For removal, supply only `--capsule-sha256` instead of capsule path/label. Use the existing bridge inspect/open flow separately if local plaintext review is necessary; the inbox cannot reveal content.

Envelope: magic `PHIREMEMBER-INBOX-V1\n` + existing vault AEAD bytes with distinct AAD `memory-bridge:inbox:v1`; canonical JSON `phi.remember.bridge-inbox.v1`, revision, previous_ciphertext_sha256, sorted items. Maximum 100 registered ciphertext digests, 256 KiB file, 1,000,000 revisions. Existing capsule and checkpoint limits apply. No secret in commands, use getpass prompt.

## Boundaries, Forge receipt and Wayne handoff

A disposition is not identity or authorization. Recipient label remains unauthenticated. No live receiver, delivery, background service, agent invocation, real export input, filesystem scan, WaveLab access, or sealed release changes. Co-rollback of archive/checkpoint and rollback of inbox snapshot remain possible; separate owner-controlled latest inbox selection is needed. Deleting a registration cannot revoke old snapshots or erase capsules. Key-holder can forge metadata; listing alone is never proof of a capsule. Local trusted filesystem assumptions, interrupted output creation, private OS ACLs, WAL, hostile filesystem races, power-loss durability and memory erasure remain unqualified. Exclusive output may leave invalid partial file after abrupt interruption; inspect manually, never overwrite. Metadata board is plaintext and contains private labels/digests; keep outside Git.

Bridge refactor extracts its existing exact packet reconstruction logic into a shared helper to avoid a second archive snapshot; its external semantics remain unchanged. New local review interface chosen as CLI + static HTML to avoid an unapproved server or native UI. Independent proving ground must verify snapshot and approval binding, archive/capsule invariance, stale indicator semantics, no implicit authority, and board isolation before any live integration. Human retains release authority. Run:
```powershell
python -m unittest discover -s tests -p test_remember_inbox.py -v
python -m app.remember inbox-fixture-check --scratch-parent D:\PhiRememberFixture --out D:\PhiRememberFixture\inbox-receipt.json --fixture-only
```
The closed fixture pilot creates its own archive and three capsules (Vessie, Relay, Heli labels only), registers and dispositions them, detects checkpoint changes, removes a stale entry without touching its capsule or prior inbox, and checks the metadata board. Cleanup is not physical erasure. Hosted matrix is implementation evidence, not independent review or live qualification.
