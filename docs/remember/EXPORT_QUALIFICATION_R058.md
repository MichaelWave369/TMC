# R05.8 — Export coverage review and authored fixture recovery

Candidate 0.14.0. No native provider export certification, real personal
history ingestion, provider login, crawler, service, new dependency, or
Relay/Vessie activation. The prior merged R05.7 candidate was main
`5bfdbf65e9a53c73fb9da4deca050593cadc2872`. Controlling authority:
[original ΦRemember369 Forge receipt](FORGE_RECEIPT.md),
[R04.3 provider adapter contract](PROVIDER_ADAPTERS_R043.md),
[R05.7 closed synthetic pilot](SYNTHETIC_PILOT_R057.md), and the user's
instruction to continue work independently of Relay. Scope is read-only
coverage review plus a closed fixture recovery exercise; existing parser,
storage, imports, approvals and provider-specific compatibility claims remain unchanged.

## Review before import

For an explicitly selected invented or otherwise authorized non-sensitive
fixture only:

```powershell
python -m app.remember export-review docs/remember/fixtures/generic.json --provider kimi --account fixture --format generic --fixture-only
python -m app.remember export-review docs/remember/fixtures/gemini-activity.json --provider gemini --account fixture --format gemini-activity --fixture-only
```

Choose the format explicitly. For ZIPs specify `--member EXACT_JSON_MEMBER`;
no extraction, member guessing or source crawling. The review lane deliberately
limits both the selected input and selected decompressed member to 8 MiB
(existing import limits are unchanged). It refuses hardlinks, nonregular files,
symlinks and reparse points, parent traversal, UNC paths and observable file
identity drift while reading. Trusted local filesystem and directory assumptions
remain; this is not containment against a hostile concurrent filesystem.
Windows corrective receipt: hosted Windows initially rejected the comparison
of Python path and open-handle stat identity (preserved failing CI runs
51993937961 and 51994110748). The Windows review reader now opens the final
component with `FILE_FLAG_OPEN_REPARSE_POINT`, read-only access and read-only
sharing, rejects nonlocal drives, links, reparse/offline and nonordinary files,
and compares the volume and full 128-bit ID and metadata of two simultaneous
native handles. The before/after path stat checks remain. This corrects the
comparison method without disabling drift detection, and uses only the
standard-library ctypes bridge. Unsupported handle queries fail closed.
References: [FILE_ID_INFO](https://learn.microsoft.com/en-us/windows/win32/api/winbase/ns-winbase-file_id_info),
[GetFileInformationByHandleEx](https://learn.microsoft.com/en-us/windows/desktop/api/winbase/nf-winbase-getfileinformationbyhandleex),
[CreateFileW](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-createfilew).
No adversarial containment or native WaveLab proof is claimed.

It opens no vault and emits no account alias, pathname, member name, title,
conversation ID, timestamps or transcript text. Hashes and aggregate metadata
remain potentially private. Keep real exports and reviews out of Git.

The review reports these **observed normalized** properties, not a statistical
estimate of completeness:

- Conversation and message counts, nonblank text versus absent/blank text,
  unsupported parts, affected messages, role counts and missing model metadata.
  Empty ChatGPT structural nodes count as nodes, not recovered human turns.
  Text content is not a guarantee of lexical search matches.
- Dated and unplaced nodes (including structural and blank nodes), with the
  existing timeline interpretation reasons. No inferred locale, unknown time
  zone, or generic numeric units are assigned invented dates.
- Roots, leaves, branching points (nodes with multiple children), active
  nodes, active nodes with children, explicitly declared non-null parent links,
  and inferred list-order links in Claude/generic. ChatGPT child declarations
  that disagree with normalized parent relationships are counted and flagged;
  nothing is silently rewritten by review. Portable relationships are explicit.
- Locally generated identifiers or titles, and the normalized source pointer
  slots checked. Source layout is separately reported: top-level array,
  conversation wrapper, single object or whole unattributed transcript.
  Existing pointer slots are relative to normalized input rows; they are
  **not** claimed to be absolute raw JSON pointers into wrapper/single objects.
- Selected source and payload byte hashes, ZIP entry count outside the
  selected member (including directory entries), and warnings that replies
  or conversation relationships cannot be recovered from Gemini activity
  prompts or unattributed text.

The raw source could contain supplemental fields or unindexed media not
counted by these metrics. The review does not authenticate account origin,
download attachments, measure all unindexed fields, inspect unselected ZIP
entries, know what the provider failed to export, or prove restoration.
The existing `import_preview_sha256` matches the normal import preview for
exact bytes and scope; `review_sha256` binds the review itself. Neither is
authority or an independent signature. A human must review and approve
ordinary fixture imports separately; never reuse a synthetic attestation
for real data. No parser or import behavior was modified.

## One closed qualification command

```powershell
New-Item -ItemType Directory -Path D:\PhiRememberExportR058
python -m app.remember export-fixture-check --scratch-parent D:\PhiRememberExportR058 --out D:\PhiRememberExportR058\receipt.json --fixture-only
```

The scratch parent must be an existing private local directory, outside
existing vaults/projects, with no linked ancestors. The receipt must be a
fresh direct child. No elevation, Git repository, account login, imported
input, passphrase entry or model access is needed. Built-in authored data
only; temporary vault uses a fresh random passphrase. The command binds each
fixture's exact source and normalization approval internally **only for these
fixed invented inputs**, compares observed counts to independently authored
literal expected values, checks exact normalized IDs, parents, roles, text
parts and unsupported counts, verifies raw byte restoration (including ZIP
unselected bytes and BOM/CRLF transcript), compares authenticated stored
normalized records, checks duplicate import idempotency and vault integrity.
Normal completion leaves only a metadata receipt after temporary cleanup;
crashes may leave artifacts, and cleanup is not physical erasure.

| Authored case | Key coverage checks |
|---|---|
| ChatGPT mapping | empty root, two alternatives, active node, child declarations, epoch seconds, unsupported asset |
| Claude list | human role, implicit linear edge, unsupported image, missing date |
| Gemini activity | exactly two prompts, generated IDs, prompt-only, one unplaced date |
| Grok portable | explicit alternatives, missing title and dates, unindexed image |
| Kimi generic wrapper | missing IDs/role/title, numeric unit unknown, whitespace and nontext-only node |
| Unattributed text | exact BOM/CRLF bytes, no invented speakers or dates |
| ChatGPT selected ZIP | exact selected member, one unselected entry, full original ZIP byte recovery |

The two ChatGPT cases are authored mapping-shape examples, not live account
exports. Claude and Gemini are also authored examples, not provider-origin
proof. Grok/Kimi examples are operator interoperability shapes, not native
export formats. R05.7 already exercises portable v1 under all 13 provider
labels. Real data and independent security review remain held.

## Requirements and local implementation receipt

| ID | Requirement | Evidence |
|---|---|---|
| R058-01 | Explicit file/format and bounded no-vault review | `export_review.py`, explicit ZIP scope, file identity and byte limits; CLI fixture flag tests |
| R058-02 | Surface known normalization gaps and graph warnings | Detail counts, timestamp reasons, generated IDs/titles, inferred edges, conflicting child and active node tests |
| R058-03 | Source-layout and content-bound review receipt | Raw and selected payload hashes, exact import-preview digest, account scope drift, wrapper/single/text/ZIP cases |
| R058-04 | Authored recovery across all six adapter lanes | `export_fixtures.py`: seven inputs, 19 normalized nodes, 74 literal coverage expectations, byte-exact restoration, normalized record equality, idempotency |
| R058-05 | Reproducible cross-platform qualification | Existing bounded POSIX/Windows pilot workflow extends with eight portable tests, a Windows-only writer-sharing test and closed export receipt |
| R058-06 | Preserve independent release authority | No existing parser/normalizer/vault change; fixture-only, real-data and independent Wayne held |

POSIX local candidate run passed seven authored cases, 19 normalized nodes and
seven verified batches. Receipt payload SHA-256:
`8393a880ac7e9ffb1e4212397840ef924c71cc7b27324ac613919c729869b543`.
Receipt hashes may differ across versions or environments. Exact hosted CI
evidence is recorded on the candidate PR. No new runtime dependencies;
only scripts, CLI, documentation, tests and bounded hosted CI steps.
Rollback: close or revert the PR, retain original source and receipts;
explicit fixture outputs are the operator's responsibility.

Wayne handoff: independently verify against the merged baseline and exact
candidate commit, repeat clean fixture runs, inspect loss metrics for
malformed inputs and source drift, and obtain explicitly authorized
non-sensitive provider-origin examples before making native format claims.
Qualify interrupted writes, ACLs/reparse points, real-data consent, and
recipient authority separately. Candidate is prepared for independent review;
hosted Windows is not WaveLab. Human owns release.
