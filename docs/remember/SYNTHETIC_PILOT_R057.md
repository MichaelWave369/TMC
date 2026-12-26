# R05.7 — Closed synthetic pilot and qualification receipt

Candidate 0.13.0. No existing repository, personal archive, provider account,
Relay seat, Vessie instance, native desktop or network service is selected.
The portable fixture contract is tested, not the completeness of native exports.

## Specification freeze and boundary

Controlling authority: the user-approved ΦRemember369 conversation design and
[original Forge receipt](FORGE_RECEIPT.md), implemented through
[R05.6](REPOSITORY_INVENTORY_R056.md). Prior merged main
`30874804daced7f03845eed62e1ccde0698ac70f` (R05.6 candidate 0.12.0).
Current instruction: finish what can be done independently while Relay is busy.
R05.7 adds a closed synthetic qualification run and CI matrix; no new collection
or sharing authority, runtime services, dependencies, migrations or real-data
activation. The fixture-only command accepts **no input corpus or repository**.
Automatically carrying preview hashes to the matching operation is allowed
only inside this closed, freshly generated fixture harness; the normal human
approval workflow is unchanged.

## Run one command

Use a trusted Python and Git executable, with the existing Remember optional
dependency installed. Create a new private scratch directory outside all
existing checkouts and vaults (Windows ACLs remain the operator's responsibility).
For example, on WaveLab when it becomes available:

```powershell
New-Item -ItemType Directory -Path D:\PhiRememberPilotR057
python -m app.remember synthetic-pilot --scratch-parent D:\PhiRememberPilotR057 --out D:\PhiRememberPilotR057\receipt.json --fixture-only
```

The parent must already exist, be an absolute local directory with no symlink
or reparse point in its ancestor chain, and the receipt must be a fresh direct
child of it. No elevation is required. Never choose an existing project folder.
Do not run the command in an untrusted process environment or on a hostile
filesystem. The collector may use its ordinary separately controlled system
temporary directory. A Linux run uses the same command with absolute POSIX paths.
No interactive password prompt, provider login, browser, or API token is needed.

The harness creates three temporary bare Git repositories and pins invented
README blobs via commit/tree/blob IDs. Each also has a nonselected document.
It then creates a temporary encrypted vault with one authored portable
two-turn conversation per supported provider label (13 at this version).
It validates inventory, bindings and selection, collects the three pinned
documents, checks their hashes against known fixture bytes, and checks the
fixture stores are unchanged. Imports are approved, repeated to test idempotency,
restored byte for byte, checked in the vault, searched and placed on the dated
or unplaced timeline. Twelve messages have exactly one expected lexical match;
the unrelated `other` message has none. Four messages are reviewed in successive
encrypted queue snapshots, a bounded Vessie context preview is checked without
transmitting it, an offline Observatory is rendered in memory, and withdrawal
of one fixture source removes its correspondence. Wrong approval hashes are
also exercised at selection, collection, import and queue stages.

Only the receipt remains after normal temporary cleanup. It includes fixture
provider labels, counts, checks, pinned synthetic document receipts, a subset
of evidence digests, and a self-contained SHA-256 of the canonical receipt
payload excluding `receipt_payload_sha256`. This is not a signature or
attestation against a malicious runtime. Commit and catalog digests should
be stable for the same fixture definitions; selection and queue digests may
change with paths and encryption randomness. No raw conversations, local path
labels, passphrases, actual repository metadata or plaintext catalog appear.
The receipt does not prove the absence of plaintext in all process memory,
filesystem journals, backups or crash artifacts. Temporary cleanup does not
establish physical erasure. On failure, no success receipt is written; already
existing files are never overwritten. A process crash could leave partial
new artifacts under the scratch parent or collector temp area.

## Requirements and implementation receipt

| ID | Requirement and authority | Implementation / checks |
|---|---|---|
| R057-01 | Closed synthetic scope, no real inputs | `pilot.py`, fixed fixture definitions, explicit CLI attestation, fresh temporary directories |
| R057-02 | Three pinned repositories and selected bytes only | Git object construction, R05.6 planner and R05.5 collector, document hashes and unchanged-store check |
| R057-03 | Universal portable lane and exact restoration | All 13 provider labels, encrypted vault import, duplicate refusal/idempotency and restoration, dated/unplaced timeline |
| R057-04 | Verified fixture expectations, not semantic claims | 12 positive and 1 negative lexical controls, explicit four-item queue, withdrawal and context preview |
| R057-05 | Evidence without personal data or authority | 20 successful check flags, receipt hash, no plaintext transcript in report/receipt, exclusive output and normal cleanup |
| R057-06 | Repeatable POSIX/Windows qualification | CLI and failure/guard tests, bounded Ubuntu/Windows CI jobs; actual WaveLab remains a separate gate |

Local candidate run (Python 3.12.16, Git 2.56.1, POSIX): receipt reported all
20 checks true, 13 imports, 12 expected positive matches, one negative control,
three pinned documents, four queue entries, 12 remaining batches after withdrawal.
The local run receipt digest was
`92d709ae6b02cdd2982e2b375ee36aace8ed796c105cd112c7e7c68bda9a1b1a`.
Exact CI results and candidate SHA are recorded on the pull request when available.
The matrix tests platform portability on hosted runners, not WaveLab's user
identity, permissions, filesystem, installed toolchain, security controls,
browser, or live Vessie/Relay.

## Wayne Rider handoff

Candidate prepared for independent proving-ground verification; Forge checks
are not independent review or release approval. Prior code preserved except
additive CLI/parser integration, version and docs. No requirement scope reduction,
no runtime dependency expansion, no remote or desktop access. The CI job is
read-only as to repository permissions and installs the already-declared crypto
dependency; no user secrets supplied or artifacts from real data. Rollback:
close or revert the candidate PR; only new disposable fixture output is created
during pilot execution. Retain the original receipt and failing logs separately
if a proving-ground check fails.

Requested Wayne scope: read-only specimen review plus independent synthetic
execution, malformed input/failure/drift checks, platform and ACL/reparse/alias
review, provider-specific export qualification with explicitly authorized test
data, interrupted write/rollback tests, and review of authority and revocation.
Native WaveLab, actual provider histories, private repository contents, Vessie,
Relay and collective transfer remain held; a green hosted matrix cannot release
those gates. Human owns final release.
