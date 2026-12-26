# R05.5 — explicit local Git evidence collector

**Candidate 0.11.0. Trusted local non-sensitive synthetic Git fixtures only. No remote network activity, real repository inventory capture, real conversation data, or native integration.**

Controlling baseline: merged R05.4 on main `42b46bb07a31158e122a659c7d6b53837fde49d4` (same tree as tested PR #24 head `8bcc4947b61e5cef029894cf83f56214978a0057`). R05.5 creates the explicit catalog used by the previous correspondence engine from local Git object evidence. Existing vault, queue and R05.4 catalog contracts are unchanged. No new Python dependency, database migration, persistent index, service, credential access, automatic crawl, repository mutation, or task creation. Git executable on a trusted PATH is required for this new optional lane; it is not required to use existing archive or catalog commands.

## Build and inspect a disposable fixture

The following PowerShell example creates an **invented test repository**, not a checkout of a PHI369 project. Use a new private directory outside all real repositories. Do not reuse an existing directory for this fixture.

```powershell
$root = 'D:\PhiRememberGitFixture'
New-Item -ItemType Directory -Path $root -ErrorAction Stop
$checkout = Join-Path $root 'invented-optics'
git init $checkout
git -C $checkout config user.name 'Synthetic Fixture'
git -C $checkout config user.email 'fixture@example.invalid'
git -C $checkout config commit.gpgsign false
git -C $checkout config core.autocrlf false
'Invented telescope mirror alignment fixture.' | Set-Content -Encoding utf8 (Join-Path $checkout 'README.md')
git -C $checkout add README.md
git -C $checkout commit -m 'Invented fixture'
$pin = git -C $checkout rev-parse HEAD
@{
  schema = 'phi.remember.repository-selection.v1'
  repositories = @(@{
    repository = 'fixture-labs/OpticsBench'
    git_dir = (Join-Path $checkout '.git')
    commit = $pin
    paths = @('README.md')
  })
} | ConvertTo-Json -Depth 6 | Set-Content -Encoding utf8 (Join-Path $root 'selection.json')
```

Use PowerShell 7 UTF-8 without BOM for selection JSON (strict input is ordinary UTF-8; a BOM is refused). From the TMC candidate checkout:

```powershell
python -m app.remember repo-collect-preview --selection D:\PhiRememberGitFixture\selection.json --fixture-only
python -m app.remember repo-collect --selection D:\PhiRememberGitFixture\selection.json --fixture-only --approve-sha256 REVIEWED_DIGEST --out D:\PhiRememberGitFixture\catalog.json
python -m app.remember repo-catalog-inspect --catalog D:\PhiRememberGitFixture\catalog.json --fixture-only
python -m app.remember reconnect --vault D:\PhiRememberFixture\archive.sqlite3 --catalog D:\PhiRememberGitFixture\catalog.json --message-id REVIEWED_MESSAGE_ID --fixture-only
```

The selected repository is never opened as a working copy by the collector. The commands before the preview are fixture-building steps only; they are not part of the collector and should never be run on real/project checkouts. Preview reads the explicitly specified local objects, prints metadata receipts (not raw document content or absolute checkout paths), catalog hash and approval digest, and writes no catalog. Apply re-reads and re-verifies the selection and objects, rebuilds precisely the same bytes, refuses a stale/mismatched digest, then creates a new **plaintext** R05.4 catalog file exclusively outside the selected normal checkout or bare directory. It prints the receipt with exact catalog hash. Keep that receipt privately if desired; the v1 catalog itself is unchanged and does not embed a Git chain proof. The matching engine still treats the catalog as operator-claimed commit provenance when used in isolation. No automatic task or disposition is created.

## Selection and object-chain contract

The manifest has exactly schema `phi.remember.repository-selection.v1` and `repositories`. Each entry has exactly:

- `repository`: ASCII owner/name label, unique without case ambiguity; operator label, not verified remote identity.
- `git_dir`: explicit absolute local Git metadata/object-store directory (ordinary checkout's .git **directory**, or standalone bare directory), no automatic discovery, relative path, parent traversal, UNC path, symlink or reparse-point directory component.
- `commit`: full lowercase 40-character SHA-1 or 64-character SHA-256 Git object identifier; never a branch/ref/revision expression, label or abbreviated hash.
- `paths`: nonempty list of exact UTF-8 relative Git tree names within that commit, no duplicates, absolute paths, backslashes, colons or dot/parent components. No glob, recursive file traversal, directory export, symlink dereference or submodule traversal. Regular modes 100644 and 100755 only.

The collector uses trusted local Git `cat-file -t`, `-s` and raw object-type reads by full object ID. It constructs a controlled temporary bare directory with fixed config, no source refs/config/hooks, no inherited Git environment overrides or global/system Git config, and explicitly points to the source's object directory. Protocols are disabled, lazy fetching disabled, terminal prompts disabled, replacement objects disabled, optional locks disabled, no worktree or checkout, no Git filters or text conversion. Refuses alternate-object-store pointers, direct pack symlinks/reparse points, promisor markers, and direct loose-object symlinks/reparse points for selected object IDs. Does not run any Git command from source checkout. Packed local objects are supported. Git LFS pointer blobs, if explicitly selected, remain pointer text; no LFS backend is consulted. Linked worktree .git files, partial/promisor clones, alternate object stores, and hostile/racing filesystem layouts are out of scope. No remote URLs or credentials are read by the collector.

For every selected file:

1. Read the exact commit object by full ID, require actual object type commit, re-hash its raw bytes with Git's object header and selected SHA-1/SHA-256 algorithm.
2. Parse its tree header and walk exact tree-name components. For each tree, verify actual type, size and recomputed Git object ID, parse raw binary entries and refuse duplicates/malformed modes or unavailable paths. No revision expression interpolation. Tree metadata for unselected siblings is processed only to locate the named path, not emitted.
3. Require the final tree entry to be a regular file; verify actual blob type, bounded size, raw Git object ID and valid UTF-8.
4. Re-hash exact raw bytes with SHA-256; preserve CRLF, LF, Unicode and trailing newlines exactly. Validate the whole produced catalog against the existing R05.4 contract. Report per-document commit, ordered verified tree IDs, blob ID, mode, byte count and content hash.

This verifies local content-addressed object linkage and byte integrity under the trusted-fixture assumption. It does **not** establish remote ownership, origin, signed commits, freshness, repository existence on GitHub, object-history completeness, authorization to use real data, or cryptographic collision immunity. Repository labels are operator claims. The generated catalog has plaintext repository content and private metadata. No automatic publish, upload, program execution or persistence beyond the approved catalog. A holder can change catalog bytes and recompute its self-consistency hashes; manually re-collect and compare the receipt for independent review.

## Bounds and safety limitations

| Item | Limit |
|---|---:|
| Selection JSON | 1 MiB |
| Repositories / selected docs | 512 / 1,024 |
| Selected path depth | 16 |
| Commit / tree / blob bytes | 128 KiB / 1 MiB / 128 KiB |
| Verified object reads / total raw bytes (including repeated trees) | 4,096 / 64 MiB |
| Per Git command / overall collection elapsed budget | 5 s / 180 s |
| Direct pack or object-info directory entries | 4,096 each |
| Output catalog | existing 8 MiB / 40,000 lines / 4,096 bytes per line |

Bounded subprocess stdout uses a capped reader, timeout, and suppressed stderr; nonzero exits, wrong object type/size/hash, missing document or invalid catalog fail the entire selection. Git internal decompression memory/CPU, OS process-start/kill latency and filesystem latency are not proven bounded by these limits. Large collections can exceed time/object caps; split explicit selections for research. This rung does not claim a live 369-repository run or Windows performance result. The R05.4 matcher has separately passed a fictional 369-repository count test.

A controlled temporary directory is created outside selected normal checkouts/bare directories and removed on normal exit. Catalog output is a fresh absolute local filename outside the selected roots, with exclusive creation and file flush/fsync, no overwrite. Use trusted private directories outside **all** Git repositories. Concurrent source modification, crash durability of directory entries, remote/mapped drives, hostile Git binary, device files and nested alternate/hostile filesystem layouts are not qualified. Preflight checks are not a sandbox or a defense against concurrent path substitution. Windows ACLs, temp-directory policy, disk encryption and sensitive-file review remain operator responsibilities. No real data until independent review.

## Forge receipt / Wayne handoff

| Requirement | Candidate evidence |
|---|---|
| R055-01 explicit selection, read-only local Git chain | Synthetic real Git commit/tree/blob re-hash, pinned old commit while HEAD/working file changes, invalid source config ignored, exact unchanged source file hashes |
| R055-02 supported formats | Actual packed SHA-1 objects including ignored replacement ref; actual SHA-256 synthetic checkout, exact CRLF bytes, multiple explicit fixture repositories including a bare store |
| R055-03 bounded refusal paths | Missing/type mismatch, malformed path/object, corrupt loose object, symlink/submodule modes, alternate/promisor store, output/time/object-budget negatives |
| R055-04 preview/approval and immutable output | Selection-byte change, bad approval, output inside checkout or existing output refusals; exact generated catalog hash |
| R055-05 interoperability | Generated catalog inspected and matched against separate encrypted synthetic conversation fixture; no transcript or unselected file capture |

Local command: `python -m unittest discover -s tests -p 'test_remember*.py' -v`; full CI is a separate receipt. Tests create, modify, pack and deliberately corrupt only disposable synthetic Git repositories. Independent Wayne should verify on WaveLab Windows, normal and large synthetic object stores, Git subprocess and filesystem containment, concurrent mutation, document selection sensitivity, and commit-source provenance/remote identity boundaries. Rollback: revert candidate code; no vault or queue schema migration. Human retains merge/release authority. Next milestone: explicit read-only repo-selection inventory and small approved local fixture pilot before gathering real repository documentation.
