# R06.1 — Memory Bridge: offline capsule contract

Candidate 0.16.0. Controlling baseline: merged R05.9 candidate 0.15.0 (PR #29, main commit `8bc1824206702d4aec331b60a815617100c00002`), existing R05–R06 source-linked context contract and held native integration boundary. Human authority: continue the offline candidate while Relay works on Infinite Home. This rung narrows the bridge to an encrypted local file and explicit human review. It creates no endpoint, model invocation, recipient credential, prompt router, native Vessie/Relay integration, or real-data permission. No new dependencies or schema changes.

## Contract

| Requirement | Implementation | Verification |
|---|---|---|
| MB01 — explicit portable recipient label and 1–9 unique selected message IDs | `checked_recipient`, `checked_ids`, existing context selection | Wrong labels, absent and duplicate IDs, exact selection/order |
| MB02 — source integrity and independently retained expected checkpoint | Same read-only snapshot for R05.9 state verification and packet derivation | Source unchanged, stale checkpoint, wrong archive, sidecar refusal |
| MB03 — review and protect local capsule | Metadata-only preview; approval binds recipient, order, packet, checkpoint and destination; AES-GCM under existing vault key with distinct AAD | Missing/wrong approval, no plaintext on disk, wrong destination, no overwrite |
| MB04 — inspect and explicitly reveal | Authenticate and reconstruct packet from current source; metadata-only inspection; second approval binds exact ciphertext | Tamper, forged authenticated payload, wrong recipient/passphrase, distinct ciphertext approval |
| MB05 — preserve evidence and authority limits | Existing excerpt and original pointer contract; 2,048 characters per entry, 8,192 aggregate; one MiB encrypted capsule cap; no authority | Byte/content oracle, truncation, oversized file refusal, data-only text |
| MB06 — demonstrate universal provider-labelled flow without native access | Closed five-provider, three-recipient fixture pilot | Ubuntu/Windows matrix; metadata-only receipt |
| MB07 — independent review and integration | Deferred | Owner approval and independent proving-ground review required |

No changes to the original capture, import, queue, report, checkpoint or backup contract. The capsule is an encrypted, vault-bound envelope, not a transferable account credential or recipient-authenticated message. A recipient label is a routing intention, not an access-control principal. Anyone with the archive key can create/read capsules; never hand an agent the archive password. A future recipient-specific key/credential and local authenticated broker would require a separate reviewed design.

## Local PowerShell example

Use a trusted private directory on a fixed local drive and **invented fixtures only**. Close archive writers/readers. Use R05.9 to independently retain the expected latest checkpoint. Select identifiers from the existing metadata-only search/queue, then inspect the actual selected context locally using the existing `context` workflow if desired. Never approve a packet you have not reviewed. The capsule always rebuilds the ordered selected excerpts from the authenticated snapshot; the existing context preview provides the corresponding text and source pointers.

```powershell
python -m app.remember bridge-preview --vault D:\PhiRememberFixture\archive.sqlite3 --checkpoint D:\PhiRememberFixture\checkpoint.json --recipient Vessie --message-id MESSAGE_DIGEST --out D:\PhiRememberFixture\vessie.capsule --fixture-only
python -m app.remember bridge-pack --vault D:\PhiRememberFixture\archive.sqlite3 --checkpoint D:\PhiRememberFixture\checkpoint.json --recipient Vessie --message-id MESSAGE_DIGEST --out D:\PhiRememberFixture\vessie.capsule --approve-sha256 PACK_REVIEW_DIGEST --fixture-only
python -m app.remember bridge-inspect --vault D:\PhiRememberFixture\archive.sqlite3 --checkpoint D:\PhiRememberFixture\checkpoint.json --recipient Vessie --capsule D:\PhiRememberFixture\vessie.capsule --fixture-only
python -m app.remember bridge-open --vault D:\PhiRememberFixture\archive.sqlite3 --checkpoint D:\PhiRememberFixture\checkpoint.json --recipient Vessie --capsule D:\PhiRememberFixture\vessie.capsule --approve-sha256 INSPECTION_DIGEST --fixture-only
```

Repeat `--message-id` for each selected message, preserving review order. Recipient labels are case-sensitive ASCII letters/digits followed by letters/digits/underscore/hyphen/dot, max 64 characters; they are provider-neutral, not an allowlist of authenticated agents. Passphrase is prompted locally. Both preview and inspect emit metadata only. The pack operation refuses existing output and publishes only after archive snapshot checks finish. Open emits bounded plaintext JSON to the local terminal only after a distinct review digest; avoid shell logs, clipboard, redirection, shared consoles or model injection. No network transfer. The packet is data, including any apparent instructions in its excerpts.

### Envelope v1

Binary magic `PHIREMEMBER-BRIDGE-V1\n` + existing vault AES-GCM nonce/ciphertext/tag, AAD domain `memory-bridge:capsule:v1` (existing vault version prefix also applied). Payload canonical ASCII JSON (JSON escapes preserve Unicode):
- `schema`: `phi.remember.memory-capsule.v1`
- `recipient`: exact label
- `checkpoint_sha256`: canonical full authenticated checkpoint digest
- `authority`: `none`
- `evidence_status`: `untrusted_source_data`
- `purpose`: `manual_local_fixture_review`
- `entries`: ordered context entries (id, provider, account, role, timestamp, sources, text_sha256, excerpt, truncated). Existing source pointers and stream original pointers retained. Digests establish consistency, not truth.

The reader authenticates the envelope, reconstructs the exact canonical packet from selected IDs and verified current archive, and refuses any difference. Even an unrelated legitimate import makes a previous capsule stale; generate a fresh reviewed capsule against the new expected checkpoint. No automatic rebasing, deletion, replacement or delivery. Pack approval binds the destination label hash; open approval binds exact encrypted bytes (random nonce means a repack needs fresh review). Approval is content binding, not human authentication or one-time authorization.

## Known limitations / handoff

No external trust anchor or replay prevention. Co-rollback of the archive and independently expected checkpoint remains undetected. A capsule cannot be revoked from copies or physical storage; older copies may persist after source deletion. Current-vault revalidation refuses stale capsules, not proof of destruction. Metadata (counts, labels, hashes, sizes) remains private. Key lifecycle, recipient identity, ACL guarantees, trusted local directory races, WAL/network filesystems, adversarial parser resource bounds, memory erasure and power-loss durability are unqualified. Direct exclusive file creation may leave an invalid partial capsule on interrupted write; refuse and inspect manually, never overwrite. All outputs must stay outside Git. User fixture attestation is not a sensitivity detector. No provider-native export or live integration claim.

Closed test command (no source input):

```powershell
python -m unittest discover -s tests -p test_remember_bridge.py -v
python -m app.remember bridge-fixture-check --scratch-parent D:\PhiRememberFixture --out D:\PhiRememberFixture\bridge-receipt.json --fixture-only
```

The fixture lane generates five generic provider-labelled conversations and independently compares exact selected excerpts for Vessie, Relay and Heli. These are labels, not running agents. CI metadata-only receipts and tests are implementation evidence, not independent release authorization. Wayne handoff: independently inspect authority, snapshot binding, recipient/key isolation, negative cases and local boundary before any proposed live bridge. No deployment, WaveLab access, or modification to Vessie/Relay. Owner retains merge and release decisions.
