# R05.6 — Repository inventory and bounded selection planner

Candidate 0.12.0, offline planning only. Metadata is a snapshot, not a source
catalog or proof of a local clone, current branch, commit, ownership, permission,
or completed work. No Git, network, source directory, account or vault access by
the planner. It never generates a local binding from a repository name.

## Two separate inputs

1. An explicitly supplied metadata inventory (up to 512 repositories, 1 MiB).
   It contains only the provider repository ID, repository label, visibility,
   reported default branch and archived flag. The exact file SHA-256 is the
   binding anchor. The following example is invented:

   ```json
   {"schema":"phi.remember.repository-inventory.v1","owner":"fixtures","snapshot_date":"2026-12-25","source":"synthetic_fixture","repositories":[{"id":"1","repository":"fixtures/OpticsBench","visibility":"public","default_branch":"main","archived":false}]}
   ```

   `github_metadata_snapshot` is another permitted source label, not a verified
   attestation. Metadata inspection prints counts, source, date and digest only.
   Do not put an actual account inventory into Git, logs or public reports.

2. A separately reviewed bindings manifest using the exact inventory digest.
   Each binding must match the recorded ID and case-sensitive repository label.
   It specifies an explicit local absolute Git directory label, a full lowercase
   40- or 64-hex commit identifier, and 1–9 exact repository-relative paths.
   No HEAD, branch resolution, discovery, globbing or guessed paths. Example
   template (replace both placeholders with observed fixture values):

   ```json
   {"schema":"phi.remember.repository-bindings.v1","inventory_sha256":"INVENTORY_SHA256","bindings":[{"id":"1","repository":"fixtures/OpticsBench","git_dir":"D:\\PhiRememberFixture\\OpticsBench\\.git","commit":"FULL_FIXTURE_COMMIT","paths":["README.md"]}]}
   ```

   No duplicate IDs, names, local directory labels or document paths. Archived
   entries are refused. Private/internal/unknown visibility is refused unless
   `--include-private` is explicitly set for planning; this flag confers no
   collection, sharing or activation authority. Paths are lexical labels only,
   not inspected by the planner; junctions, aliases, linked worktrees, object
   stores, local commit availability and file content are not verified here.
   Actual collection still requires the separate R05.5 fixture gate.

## WaveLab synthetic pilot (Relay operator handoff)

Use a new private scratch directory on D:, outside the existing repos. Do not
touch existing Vessie, sealed release, vaults or historical conversation exports.
Create three disposable Git repositories containing invented README material
(e.g. an optics bench, a music sequencer and an archive index). Record their
exact local .git directories and commit IDs from their own `git rev-parse HEAD`
after committing those invented files. Build a three-row **synthetic_fixture**
inventory and one matching binding per fixture, selecting only the invented
README paths. Store both files outside repositories. From the candidate checkout:

```powershell
python -m app.remember repo-inventory-inspect --inventory D:\PhiRememberFixture\inventory.json
python -m app.remember repo-selection-preview --inventory D:\PhiRememberFixture\inventory.json --bindings D:\PhiRememberFixture\bindings.json --batch-size 3 --batch-index 1
python -m app.remember repo-selection-build --inventory D:\PhiRememberFixture\inventory.json --bindings D:\PhiRememberFixture\bindings.json --batch-size 3 --batch-index 1 --approve-sha256 REVIEWED_SELECTION_DIGEST --out D:\PhiRememberFixture\selection.json
python -m app.remember repo-collect-preview --selection D:\PhiRememberFixture\selection.json --fixture-only
python -m app.remember repo-collect --selection D:\PhiRememberFixture\selection.json --fixture-only --approve-sha256 REVIEWED_COLLECTION_DIGEST --out D:\PhiRememberFixture\catalog.json
python -m app.remember repo-catalog-inspect --catalog D:\PhiRememberFixture\catalog.json --fixture-only
```

The two approval digests are distinct. Review scope and digest at each stage;
never automatically forward an approval. The planner deterministically orders
bindings by case-insensitive repository name, generates one batch of at most
nine repositories (default three), and shows total, bound, unbound, batch count,
selected paths, pinned commits and digest. No names appear in inventory-inspect
counts. Selection-preview does show selected repository names and document paths,
so keep previews local. Selection-build rechecks the exact metadata and binding
bytes, batch scope, visibility flag and output selection bytes against the
reviewed digest. It writes one new R05.5 selection file (mode 0600 where supported),
never overwrites an existing file, and rejects output inside any bound repository's
lexically declared root. It does not verify path aliases or containment through
unbound source repositories. Use a trusted, private scratch directory; Windows ACLs
are the operator's responsibility.

Confirm the generated catalog has precisely the three selected documents, compare
their content hashes to the invented files at the pinned commits, record only
counts and digests, and reconnect with a separately approved synthetic conversation
using R05.4. A successful pilot is not authorization to process personal exports or
real repositories. Stop on unexpected paths, missing commits, stale digests,
private metadata, or non-fixture content. Never substitute actual history for
fixtures or use fixture attestation to bypass the production hold.

## Receipt and gates

- Implemented: bounded metadata validation, explicit local labels, deterministic
  paginated selection, approval-bound fresh output and synthetic collector handoff.
- Test qualification: synthetic 369-row inventory, 7 manually bound fixtures,
  private and archived gates, approval drift, strict input and output refusal,
  one disposable Git repository end-to-end. Native Windows pilot remains pending.
- No actual metadata inventory is included in the branch. Real metadata may be
  inspected separately but does not confer access to repository contents.
- No automatic multi-batch loop, remote fetch/clone, provider logins, repository
  modification, actual collection, native Vessie/Relay activation or writeback.
- Independent Wayne/security review, real-data authorization, Windows ACL,
  alias/reparse containment and native browser qualification all remain held.
  Suggested next rung: WaveLab synthetic pilot receipt and independent review;
  no escalation of scope based only on successful metadata validation.
