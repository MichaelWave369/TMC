# R04.5 — explicit visible conversation selection

**Candidate 0.6.0. Non-sensitive synthetic fixtures only. Not a crawler or native provider qualification.**

Baseline: merged R04.4 at main `1068c7a854b119271d7465598f4c4f7292556898` ([Studio](CAPTURE_STUDIO_R044.md)). Adds a user-triggered, bounded top-frame selection collector inside the existing capture popup, a separate reviewed stage file and an explicit Studio file-load handoff. Extension v0.4.0. Existing excerpt and manual Studio entry remain available. No new browser permissions, dependencies, storage schema, automatic import, background process, or network service.

## What is captured

- The user explicitly selects **one nonempty range**, selects the provider label and mode, and confirms non-sensitive fixture scope **before** the extension reads the active tab. Only a one-shot script in frame 0 is requested, via the existing activeTab/scripting permission. There is no frame enumeration, history reading, scrolling, page traversal across conversations, URL/title extraction, cookie/storage reading, clipboard read or hidden API.
- **Structured mode** accepts only selected rendered text whose ancestor explicitly marks a message via `data-message-author-role` or `data-message-role`. Recognized roles are user, assistant, human, system, developer, tool and unknown. Unrecognized role values become unknown; conflicting or nested markers, noncontiguous marker grouping, or selected eligible nonwhitespace text without a marker refuse the entire structured capture. It never guesses from colors, position, avatar, provider, or alternating turns.
- **Unknown-speaker mode** captures one selected eligible excerpt without claiming multiple speakers. It never silently substitutes for a rejected structured request: the operator must deliberately choose it and re-read.
- Walk only the common-ancestor subtree, inspect range intersections, and read eligible selected text-node **substrings**. Skip forbidden tags (including input, textarea, button, script, style, iframe), editable ancestors, hidden/inert/ARIA-hidden ancestors, display:none/hidden visibility/zero-opacity/content-visibility and text-security indicators, and slices without nonzero range rectangles. Only exclusion counts are returned, not excluded content. This is a conservative DOM heuristic, not proof of actual on-screen visibility: a rendered range can be outside the viewport, clipped, occluded or styled unusually. No CSS/pixel, canvas, shadow-root, iframe, full transcript, attachment, citation, or provider-native DOM compatibility is established.
- Preserve selected text-node slices and DOM order. Concatenating adjacent slices does **not** reconstruct HTML/CSS paragraph separators, rich formatting or native message IDs. No timestamps, models, parent/branch links, provider URL, original conversation title, or unselected content are inferred. The marker, provider and fixture attestation are unverified operator/page assertions. Only the synthetic fixture shape is tested; actual ChatGPT, Claude, Gemini, Grok, Kimi, Meta and other platform DOM layouts may not match.

## Two explicit review gates

1. Popup shows exact UTF-8 `phi.remember.visible-selection.v1` stage JSON, count, excluded nodes, size and SHA-256. Provider/mode/fixture changes revoke preview and review checkbox; stale asynchronous results are refused. The user reviews and confirms before requesting download. The stage is **plaintext**, not a portable archive or permission to import.
2. Open Capture Studio, select the local stage JSON file and attest its fixture scope before loading. The loader refuses malformed/oversize/unexpected-schema files, unsupported fields/roles, non-producer byte formatting and duplicate keys (canonical stage reserialization and byte-length comparison). It checks the final portable export budget before replacing a draft. File-selection changes and draft edits invalidate a pending load. It creates local UUIDs, preserves message order/role/text, assigns row references and retains the exact stage SHA-256 in portable `capture_metadata.source_capture_sha256`. Studio may correct roles, add source-backed optional references, order and branch links, or edit text; derived portable bytes are **not** a claim of unchanged on-page content. A new Studio preview and attestation are required for portable download. Then the normal separate TMC import preview and approval digest apply.

The stage hash links a derived file to the input bytes, not to a verified provider or signed capture. Keep the original stage separately if needed for audit; the portable vault import preserves the exact portable file, not the separate stage itself. Stage hash and locator fields reside in encrypted raw portable data, not a newly indexed graph. Repeated independent captures create new local IDs. No automatic deduplication across different drafts is asserted.

## Bounds

| Limit | Value |
|---|---:|
| Traversed DOM nodes | 24,000 |
| Ancestor depth | 128 (over-depth nodes excluded) |
| Selected messages | 256 |
| Text per message | 200,000 UTF-16 code units |
| Serialized stage / portable file | 2 MiB each |

Failures return only a bounded status code, never truncated partial rows. Import into Studio can reject a stage if the derived portable overhead exceeds its own 2 MiB limit. The stage and draft remain ephemeral until explicit plaintext downloads. No automatic writes or persistence were introduced.

## WaveLab synthetic browser qualification

1. Load/reload unpacked `tools/remember-capture` in a separate Chromium test profile. Start a **loopback-only fixture** server from the repository checkout:

```powershell
python -m http.server 8765 --bind 127.0.0.1 --directory docs/remember/fixtures
```

2. Open `http://127.0.0.1:8765/visible-selection.html` (invented fixture only). In the page, select text from the first marked message into the second and third marked messages, excluding surrounding unmarked asides. Open the capture popup, expand Capture selected conversation turns, choose a test provider and structured mode, confirm fixture scope and click Read selected turns. Verify partial first/last boundaries, order, roles, Unicode, and absence of the fixture's hidden, masked, editable, control and outside strings. Review excluded count. Do not assume whitespace equivalence to the browser's rendered copy operation.
3. Select the unmarked aside together with a marked message. Structured mode must refuse; explicitly select unknown mode and re-read if appropriate. Test no selection, missing fixture checkbox, post-review provider/mode changes, and legacy single-excerpt capture. Confirm site-specific semantics are not claimed.
4. Review the exact stage and attest. Download and compare displayed hash using `Get-FileHash -Algorithm SHA256 PATH`. Open Studio and choose the downloaded stage; ensure it will not read/replace until fixture attestation and explicit load. Verify roles/order, unknown parent/leaf, stage digest, and source references. Review, attest, and request the portable JSON export. Use the separate normal TMC workflow:

```powershell
python -m app.remember inspect-format PORTABLE_PATH --provider meta --account fixture --fixture-only
python -m app.remember preview PORTABLE_PATH --provider meta --account fixture --format portable
python -m app.remember import PORTABLE_PATH --provider meta --account fixture --format portable --fixture-only --approve-sha256 REVIEWED_IMPORT_DIGEST --vault D:\PhiRememberFixture\archive.sqlite3
python -m app.remember verify --vault D:\PhiRememberFixture\archive.sqlite3
```

Use the provider chosen in the stage. Restore the batch into a new private fixture file and verify its exact bytes; compare the raw portable capture metadata with the separate stage hash. Stop the loopback server when done. No real AI sessions or conversation exports are needed.

## Forge / Wayne handoff

| Requirement | Candidate evidence |
|---|---|
| R045-01: bounded explicit top-frame capture | `visible-selection.mjs`, injected-function VM with synthetic Range/DOM fixtures, visibility and boundary negatives |
| R045-02: explicit role evidence, unknown fallback | Role-marker/ambiguous/unmarked tests |
| R045-03: user approval and stale-result prevention | Popup review/attestation and mocked extension event tests |
| R045-04: Studio handoff and derived stage digest | Strict stage validator, mock Studio file-load event path, all 13 label tests |
| R045-05: portable encrypted round trip | Python imports generated bytes and verifies exact restoration |
| R045-06: no permission expansion or network capture | Static manifest/collector boundary tests, local fixture instructions |

Run `node --test tests/remember_visible.test.mjs tests/remember_studio.test.mjs` and `python -m unittest discover -s tests -p 'test_remember*.py' -v`. Node suite exercises synthetic DOM/Range and mocked extension UI, not actual browser rendering. Prior local Chromium launch was blocked by missing browser binary; this environment still lacks the browser executable. Actual browser interaction, saved download, native provider DOM layout qualification, independent Wayne review, real data, automatic crawling and native Vessie/Relay integration remain pending. Human retains merge and release authority. Rollback: revert candidate commit; derived portable files use the existing portable v1 schema, no vault migration.
