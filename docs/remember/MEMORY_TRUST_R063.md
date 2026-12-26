# R06.3 — Memory Bridge Trust Layer (fixture contract)

Candidate 0.18.0. Controlling baseline merged R06.2 (PR #31, main `e89239efbc5debd1419247c98295863289f8c9a5`). Human instruction: continue offline preparation while Relay builds Infinite Home. Narrow milestone: signed scope evidence and challenge proof, not production identity, authorization, key provisioning or delivery. No new dependencies (existing cryptography Ed25519), migration, changes to existing capsule/inbox format or live service.

## Requirements / evidence register

| Requirement | Implementation | Verification hook |
|---|---|---|
| TR01 exact shortlist scope | same authenticated archive snapshot; reconstruct explicit capsule, read selected inbox, check shortlisted item and metadata | pending/deferred and stale archive refusal |
| TR02 independent trust anchors | owner raw Ed25519 public key matches independently retained SHA-256 pin; current inbox ciphertext matches independently retained expected digest, expected archive checkpoint | wrong owner/key/inbox pin, old-selection limitation |
| TR03 signed bounded grant | exact scope, recipient public key, challenge, issuer fingerprint, issue/expiry, fixed purpose | signature tamper, wrong signer, max 900s, wrong scope |
| TR04 recipient proof of key possession | separate recipient key signs exact canonical grant hash + independent challenge + purpose | wrong recipient key, wrong challenge, cross-grant and cross-domain refusal |
| TR05 no implicit authority | read-only verifier emits metadata receipt, no message reveal, delivery or delegation | archive/capsule/inbox unchanged, no excerpts |
| TR06 closed fixture pilot | ephemeral generated keys in process, 3 recipient labels, positive and negative challenge tests | Ubuntu/Windows receipt and unit suite |
| TR07 replay, external identity, secure key custody, live delivery | held | independent review and explicit owner authorization |

### Design

A recipient label is not a registered identity. A pinned public key shows that the selected signature was produced with its corresponding private key, not that a specific person or running agent controls that key. The owner explicitly pins the issuer public key out-of-band; trusted owner grant binds a different recipient key to the exact capsule and label. The verifier must also independently retain the current expected archive checkpoint and latest inbox ciphertext digest. It checks that the capsule reconstructs exactly and is shortlisted in the specified inbox snapshot. A changed archive, different capsule, different inbox ciphertext (even unrelated review change), stale disposition, altered grant, wrong key or expired window fails. None of this is a live permission.

Versioned canonical JSON signed envelope: exactly `{"body":{...},"signature":"128 lowercase hex chars"}`. No floats, duplicate fields or trailing bytes accepted by canonical file reader. Public key is 32 raw bytes lowercase hex; fingerprint SHA-256 of raw bytes. Ed25519 signature input is distinct domain prefix (with NUL) plus canonical body:
- `phi.remember.trust.grant.v1\0`: body schema `phi.remember.fixture-grant.v1`, scope, issuer_fingerprint, recipient_public_key, challenge (32 random bytes hex), issued_at, expires_at (integer UTC POSIX seconds; issue inclusive, expiry exclusive; max 900 seconds).
- `phi.remember.trust.proof.v1\0`: body schema `phi.remember.fixture-proof.v1`, grant_sha256 (entire canonical signed grant), challenge, purpose.
- Scope schema `phi.remember.trust-scope.v1` includes exact recipient label, archive_checkpoint_sha256, inbox_ciphertext_sha256, capsule_sha256, packet_sha256, decision_revision and fixed purpose `metadata_review_evidence_only`.

The verifier authenticates owner pin and signature, validates grant validity and independent challenge, checks distinct recipient key signature bound to exact grant, recomputes scope using verified read-only archive/inbox/capsule, verifies independent inbox pin and rechecks expiry. Output is an evidence receipt with authority none, not token issuance or a capability. Source and prior review state remain unchanged.

## Fixture-only local operations

Use explicit absolute paths in a trusted private local directory. Select an existing invented capsule shortlisted in the independently current inbox. Obtain the exact expected checkpoint and inbox digest from independently retained records; never infer freshness from a selected file alone. Scope output has metadata only.

```powershell
python -m app.remember trust-scope --vault D:\PhiRememberFixture\archive.sqlite3 --checkpoint D:\PhiRememberFixture\checkpoint.json --inbox D:\PhiRememberFixture\inbox-2.bin --capsule D:\PhiRememberFixture\vessie.capsule --recipient Vessie --fixture-only
python -m app.remember trust-check --vault D:\PhiRememberFixture\archive.sqlite3 --checkpoint D:\PhiRememberFixture\checkpoint.json --inbox D:\PhiRememberFixture\inbox-2.bin --capsule D:\PhiRememberFixture\vessie.capsule --recipient Vessie --grant D:\PhiRememberFixture\grant.json --proof D:\PhiRememberFixture\proof.json --owner-public-key OWNER_PUBLIC_HEX --owner-fingerprint INDEPENDENT_OWNER_PIN --challenge INDEPENDENT_RANDOM_CHALLENGE_HEX --expected-inbox-sha256 INDEPENDENT_INBOX_DIGEST --fixture-only
```

Grant/proof must be externally supplied authored fixture documents in strict canonical form; there is no production signer CLI, private key import/export, keystore, enrollment, key rotation, or revocation. In-process signing helpers are for closed synthetic tests using ephemeral generated keys; never serialize or share production keys or archive passphrases. The verifier uses local wall clock, and the closed pilot uses an explicit fixture time. No trusted time source, challenge service, network calls or delivery.

## Known limits / proving-ground handoff

**Replay is not prevented.** The same valid proof with the same challenge, pinned scope and time can verify again; this is deliberately tested. Challenge must come independently from verifier context and should be unpredictable and unique, not attacker-supplied from the grant. No persistent consumption ledger, clock rollback defense or external identity binding. Even with an independent pin requirement, old archive/checkpoint/inbox/pin sets can be selected together. A key compromise permits signing; revocation not implemented. No access control over the existing explicit local plaintext review commands. No native provider export, external account login, actual agent, WaveLab access, service activation, real data, or production release. Existing filesystem assumptions and key memory limits apply. Signed documents are private metadata, not credentials or authority; keep out of Git. Read limit 16 KiB per signed document.

Closed fixture check (no corpus or private-key input):
```powershell
python -m unittest discover -s tests -p test_remember_trust.py -v
python -m app.remember trust-fixture-check --scratch-parent D:\PhiRememberFixture --out D:\PhiRememberFixture\trust-receipt.json --fixture-only
```

The closed pilot constructs an invented archive, three labelled capsules and a shortlisted inbox. It generates independent Ed25519 recipient keys and an issuer key in memory, signs scoped documents and checks valid/invalid signatures, challenge and expiry. It explicitly demonstrates that repeat verification is possible. No private key files are created. Temporary fixture cleanup is not physical erasure. CI evidence is implementation verification only; Wayne review must evaluate cryptographic protocol, key custody, independent pin storage, anti-replay and time trust before any live boundary. Human retains merge/release authority.
