# R04.4 — Conversation Capture Studio

**Candidate 0.5.0. Research / non-sensitive synthetic fixtures only.**

Baseline: merged R04.3 provider adapters, main `8847e09b030c47b642fd6742d4ad7e047f7ae103`, and [the portable contract](PROVIDER_ADAPTERS_R043.md). This adds an extension-local, full-size editor, not a live connector, native Vessie/Relay integration or a release. No Python dependency, database schema, service, network permission, background worker, host permission, or legacy selection-capture behavior is added or removed. Extension version 0.3.0.

## WaveLab qualification

1. In a separate Chromium test profile, load/reload the unpacked `tools/remember-capture` directory. Open the existing capture popup and choose **Open Conversation Capture Studio**. The old one-excerpt selection capture still works independently.
2. Select a provider explicitly; no provider is inferred. Enter an optional title and synthetic source reference. Add three messages. Paste invented text with whitespace, Unicode, and literal markup characters; choose user/assistant/unknown roles yourself. Choose the first message as parent of both alternatives only if that relationship is represented in the fixture. Select an active leaf if known. Move a message to test capture ordering. Removing a referenced parent/active leaf is blocked until its references are cleared.
3. Click **Validate & preview**. Failing bounds, missing parents, cycles, duplicate IDs, invalid Unicode, missing provider, or empty message text refuse review. The preview shows the exact JSON bytes represented as text, with the SHA-256 of its UTF-8 encoding.
4. Edit any field after review: preview and attestation must clear, and download must be disabled. Review again. Inspect the exact JSON and attest the capture contains only non-sensitive fixture data. Click Download portable JSON. No download should occur without the current reviewed snapshot and checkbox. The resulting file is **plaintext**; keep it in a private fixture directory.
5. Compare the displayed SHA-256 with the downloaded file using PowerShell `Get-FileHash -Algorithm SHA256 PATH`. Substitute that exact fixture path below. The capture hash does not authorize vault import.

```powershell
python -m app.remember inspect-format PATH --provider meta --account fixture --fixture-only
python -m app.remember preview PATH --provider meta --account fixture --format portable
python -m app.remember import PATH --provider meta --account fixture --format portable --fixture-only --approve-sha256 REVIEWED_IMPORT_DIGEST --vault D:\PhiRememberFixture\archive.sqlite3
python -m app.remember verify --vault D:\PhiRememberFixture\archive.sqlite3
```

Use the actual selected provider if not Meta. Restore the stored batch using the existing documented command into a new fixture file and compare hashes. Test Clear draft, reopening, existing excerpt capture, and a narrow viewport. Do not use real conversations, credentials, public share links, or provider account sessions during qualification.

## Semantics and limits

- One conversation per draft, up to 256 messages. Explicit role, exact pasted text (text-only), optional operator-supplied timestamp/model/source locator, optional parent, and optional active leaf. Order and branch links are distinct. Unspecified roles stay unknown; no parent, date, title, response, or model is synthesized. Capture-local UUIDs are generated only to maintain draft identity and references, not claimed as provider-native IDs. Repeated independent drafts may have different IDs even if their content matches.
- Message text maximum 200,000 UTF-16 code units (conservative relative to Python Unicode code-point budget), 2 MiB maximum exported UTF-8 payload, title 4,096 units, source reference 2,048 units, timestamp 256 and model 1,024. Oversize content is rejected rather than silently truncated. The full draft lives in page memory; this is not an unbounded streaming editor.
- Source references are **operator assertions** and stored as raw portable fields. TMC retains these exact bytes in its encrypted source; the standard normalized message source pointer targets the corresponding capture row. These optional locator strings are not indexed/searchable in this candidate and are never navigated or authenticated. The capture is evidence of reviewed pasted text, not proof that the original provider produced it.
- No autosave or browser storage. Closing/reloading the editor discards its in-memory draft. No automatic page read, clipboard read, scraping, background activity or transmission by the Studio. The existing excerpt popup retains its explicit active-tab selection capability and unchanged manifest permissions. The Studio opens from the popup as a separate extension tab; this is not a provider-specific DOM parser.
- Draft content is rendered using text/control values, not HTML interpretation. A restrictive page CSP forbids connections and form submissions. Entry edits revoke reviewed bytes and checkbox; an async review uses a revision guard to avoid accepting a stale digest. Download is a request, not proof that the browser or filesystem completed it. The attestation is not a sensitivity detector or cryptographic signature.

## Forge receipt and Wayne handoff

| Requirement | Candidate evidence |
|---|---|
| R044-01: reviewed multi-message draft | Studio HTML/CSS/module; mock-DOM interaction test |
| R044-02: provenance and explicit branches | Pure core, portable contract, graph and reorder tests; generated bytes imported into vault and recovered exactly |
| R044-03: approval and stale-review prevention | SHA-256, exact-byte snapshot, explicit attestation, mutation and asynchronous revision tests |
| R044-04: bounded offline and unchanged permissions | Budget tests; static manifest/CSP checks; no new dependencies |
| R044-05: preserve existing import workflow | Existing portable inspector, archive regression, encrypted source round trip |

Run `node --test tests/remember_studio.test.mjs` (six Node tests including mocked DOM), `python -m unittest discover -s tests -p 'test_remember*.py' -v` and the complete repo suite. Python wraps the Node tests when Node is available; no browser/DOM package dependency. Local Chrome/Playwright launch was attempted but blocked because the installed Chromium launcher pointed to a missing binary. No real browser rendering, extension install or download completion was claimed; mock DOM tested handlers and emitted Blob bytes only. Independent Wayne verification should run the manual WaveLab qualification above, including the existing excerpt popup behavior, permission inspection, responsive layout, actual saved file hash and a fixture vault restore. No sensitive archives or native integration until independently authorized.

Rollback: revert the candidate commit. It writes only the portable v1 contract previously supported by candidate 0.4.0; no vault migration. User retains release and merge authority.
