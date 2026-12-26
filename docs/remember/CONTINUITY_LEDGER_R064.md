# R06.4 — Memory Bridge Continuity Ledger

Candidate 0.19.0. Controlling baseline merged R06.3 (PR #32, main `7670c4d0b3239cb234231059a0e2ca6530622702`). Human instruction: continue offline fixture preparation, no live agent activation. This is a dedicated local SQLite transaction ledger of proof-consumption and grant-revocation evidence, not a permission grant, live transport, identity registry or general distributed ledger. No new dependencies, archive migration or production installation.

## Requirements-to-build register

| Requirement | Implementation | Verification |
|---|---|---|
| CL01 authenticated local history | exact schema, archive-bound domain-separated HMAC key, genesis identity, ordered chained record MACs | event modification and truncation refused |
| CL02 independent expected tip | canonical tip digest over ledger ID, archive identity, owner pin, count and last MAC; verify under transaction | stale tip, old ledger with new tip refused |
| CL03 single-use proof | existing signature/validity/independent challenge + same-snapshot capsule/inbox reconstruction; transactional unique grant and challenge consumption | duplicate grant/challenge, expired, bad proof |
| CL04 explicit revocation | separate Ed25519 owner signature domain, exact ledger ID and grant hash | before/after consumption, wrong owner/ledger, duplicate |
| CL05 atomic append | SQLite DELETE journal, FULL synchronous, BEGIN IMMEDIATE, fail closed if sidecar exists | two same-tip concurrent attempts; exception rollback |
| CL06 metadata evidence only | digest-only body, read-only archive/inbox/capsule, inspection receipt | closed 3-label pilot, source byte invariance |
| CL07 production authority, key custody, distributed replay/freshness | held | independent review, explicit owner authorization |

## Contract

Initialize one fresh dedicated fixture ledger for an archive and independently retained owner public key fingerprint. The ledger has two exact tables: singleton authenticated metadata, and append-only event rows with integer sequence, canonical JSON body and HMAC-SHA256 tag. Key uses domain separation from the existing vault ID key; tags use separate meta/event domains. Genesis includes random ledger ID, archive identity, owner fingerprint. Each event contains sequence, previous tag, action, grant digest, observed local clock, and either challenge/proof/scope digests or revocation digest. No full signed documents, raw transcript, private keys, passphrases or source paths are stored. Metadata is plaintext and private. HMAC authenticates against the vault key, not independent public signature verification of each historical event; retain signed grant/proof/revocation documents independently if historical signature audit is required. A key holder can forge history.

Before mutation the ledger obtains a BEGIN IMMEDIATE transaction, checks strict schema/integrity/size and complete event chain, and checks the independently retained expected tip. A consume verifies the R06.3 documents, exact selected capsule, shortlist scope and independent inbox pin in one verified archive snapshot. After the archive read-only check finishes, it rechecks the expiry and inserts the event in the same ledger transaction. Both used grant digest and used challenge are rejected in that ledger even if a new grant is signed for the same challenge. Revoke accepts an owner-signed exact grant digest bound to that ledger ID, can occur before or after a consumption, and preserves earlier evidence. It prevents later consumption of that digest in that ledger; it cannot undo a prior event or revoke a capsule.
 
Signed revocation canonical envelope follows R06.3 strict JSON signature envelope: Ed25519 signature domain `phi.remember.ledger.revoke.v1\0`, body schema `phi.remember.fixture-revocation.v1`, ledger_id, owner_fingerprint, grant_sha256, purpose `revoke_fixture_grant`. No revocation signing CLI or real key provisioning; in-process fixture helper uses ephemeral keys. The revocation itself does not expire; the operator selects and applies it with the expected latest tip. No broad recipient/key revocation.

The tip is returned only after SQLite commit and path identity check. Independently retain the new tip after each success. If interrupted after commit but before receipt, stale tip must refuse; there is no automatic adoption or repair. Inspect under separate human-controlled recovery procedure. Maximum 4,096 events, 16 MiB database, 4 KiB canonical record. No truncation/pruning. Sidecars cause refusal rather than silent cleanup. A new ledger is not a continuation of an old ledger; never reinitialize a used scope to reset replay history.

## Local PowerShell fixture commands

Use an owner-controlled fixed local filesystem directory outside Git, close archive writers and retain independently the current expected checkpoint, inbox digest, owner public fingerprint and latest ledger tip. All commands require fixture attestation and prompt locally for the archive passphrase.

```powershell
python -m app.remember ledger-init --vault D:\PhiRememberFixture\archive.sqlite3 --checkpoint D:\PhiRememberFixture\checkpoint.json --ledger D:\PhiRememberFixture\ledger.sqlite --owner-fingerprint OWNER_PIN --fixture-only
python -m app.remember ledger-view --vault D:\PhiRememberFixture\archive.sqlite3 --checkpoint D:\PhiRememberFixture\checkpoint.json --ledger D:\PhiRememberFixture\ledger.sqlite --owner-fingerprint OWNER_PIN --expected-tip-sha256 INDEPENDENT_TIP --fixture-only
python -m app.remember ledger-consume --vault D:\PhiRememberFixture\archive.sqlite3 --checkpoint D:\PhiRememberFixture\checkpoint.json --ledger D:\PhiRememberFixture\ledger.sqlite --owner-fingerprint OWNER_PIN --expected-tip-sha256 INDEPENDENT_TIP --inbox D:\PhiRememberFixture\inbox.bin --capsule D:\PhiRememberFixture\vessie.capsule --recipient Vessie --grant D:\PhiRememberFixture\grant.json --proof D:\PhiRememberFixture\proof.json --owner-public-key OWNER_PUBLIC_HEX --challenge INDEPENDENT_CHALLENGE --expected-inbox-sha256 INDEPENDENT_INBOX_DIGEST --fixture-only
python -m app.remember ledger-revoke --vault D:\PhiRememberFixture\archive.sqlite3 --checkpoint D:\PhiRememberFixture\checkpoint.json --ledger D:\PhiRememberFixture\ledger.sqlite --owner-fingerprint OWNER_PIN --expected-tip-sha256 INDEPENDENT_TIP --owner-public-key OWNER_PUBLIC_HEX --revocation D:\PhiRememberFixture\revocation.json --fixture-only
```

Read-only `ledger-view` verifies the entire authenticated chain against the selected pinned tip. The receipt is metadata, authority none. Existing R06.3 trust-check remains evidence-only and does not consume or enforce this ledger. The ledger is not integrated with any live action, readout or existing local reveal.

## Limits and independent Wayne handoff

Single-use is scoped to one current trusted local ledger. Multiple ledgers, cloned databases, co-rollback with an old tip, key compromise, hostile filesystem race and untrusted clock are not prevented; external tip custody is required. This is not an external public ledger or atomic external pin publication. Concurrent SQLite same-tip test is not distribution proof. No hot-journal recovery, guaranteed power-loss durability, tamper-proof hardware, ACL guarantee, secure physical erasure or agent authentication. Existing fixture grant not bound to a ledger ID; replay across independently initialized ledgers remains possible. Only revocation binds ledger ID. Incomplete initialization or interrupted commit may leave invalid file/sidecar; refuse and inspect manually, do not overwrite. HMAC verified history is local authenticated metadata, not independent cryptographic attestation of actual delivery. No live agent, external credentials, real conversations, WaveLab writes or deployment. Do not put private metadata in Git. The trust scope helper is refactored for same-snapshot reuse; existing command semantics preserved.

Closed pilot:
```powershell
python -m unittest discover -s tests -p test_remember_ledger.py -v
python -m app.remember ledger-fixture-check --scratch-parent D:\PhiRememberFixture --out D:\PhiRememberFixture\ledger-receipt.json --fixture-only
```
Pilot generates three labelled capsules, two one-time consumptions and one signed pre-consumption revocation, checks stale-tip and replay refusal, co-rollback limitation and untouched source files. Unit tests also exercise actual concurrent same-tip attempts, exception rollback, historical tamper and signed revocation. Temporary files are cleaned, not physically erased. Hosted/local evidence is implementation verification, not independent release. Wayne review: verify serialized transaction, key/identity assumptions, externally retained tip, crash boundary, replay limitations and absence of live authority. Human retains merge/release decisions.
