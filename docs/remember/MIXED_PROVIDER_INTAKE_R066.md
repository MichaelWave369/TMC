# R06.6 — Explicit mixed-provider intake review (0.21.0)

Baseline: merged R06.5, main `34ecc8e50c3b1078a3394ba1d4e77973dd5fdf0e`. A bounded extension of the existing R05.8 read-only export review, not a crawler, account connector, importer, or additional data authorization. Human merge/release decisions remain separate.

| Requirement | Implementation |
|---|---|
| MI01 mixed provider review | Up to eight explicitly named direct-child fixture exports with independent provider, account, format and exact ZIP member |
| MI02 bounded selection | 32 KiB manifest, 32 MiB total source bytes, existing 8 MiB source and selected payload review limits per file |
| MI03 read-only fail-closed | Reject duplicate casefolded names, unsafe paths, unknown fields, invalid types, wrong formats, ambiguous ZIPs and drift using existing reader; no partial result on failure |
| MI04 metadata and evidence | Ordered per-entry review, source/payload hashes, coverage flags, duplicate raw byte marker, approval preview and receipt payload hash; no account aliases or raw names emitted |
| MI05 no authority | Explicit fixture-only flag, no vault write, network, agent handoff, or real-data permission |

## Local operator workflow

Create a new private directory on D: outside Git. Copy only invented test exports to it. Save an intake.json manifest there. Example for three existing repository fixtures (copy the three files from docs/remember/fixtures first):

```json
{
  "schema": "phi.remember.intake-manifest.v1",
  "entries": [
    {"file":"generic.json","provider":"kimi","account":"fixture","format":"generic","member":null},
    {"file":"portable-grok.json","provider":"grok","account":"fixture","format":"portable","member":null},
    {"file":"gemini-activity.json","provider":"gemini","account":"fixture","format":"gemini-activity","member":null}
  ]
}
```

For authored ChatGPT or Claude fixtures use their corresponding explicit formats; never infer provider identity from a file name. For ZIPs set member to the exact JSON member; otherwise null. Direct-child ASCII filenames only (no directories, links or device names). No credentials. No directory enumeration or automatic format detection.

```powershell
python -m app.remember intake-review D:\PhiRememberFixture\intake.json --fixture-only
```

The result remains private; it correlates each review to its ordinal in the original manifest. Duplicate raw bytes are flagged, not collapsed across different claimed scopes. Coverage is observed normalization only; Gemini activity is prompt-only. An import-preview digest is not approval. Review each selected source separately before using the existing fixture import command; the manifest does not perform bulk ingestion. No global consistent snapshot across files, signature or provider authentication; per-file drift checks apply on trusted local filesystems. The raw manifest hash binds its exact formatting and labels. Never log personal exports, aliases, paths, or hashes publicly. Native exports, actual WaveLab, sensitive data, cloud account access, and live Relay/Vessie remain held. No dependencies or storage migrations. Revert candidate if needed.

## Wayne handoff

Run `python -m unittest discover -s tests -p test_remember_intake.py -v`. Real authored tests cover mixed ChatGPT/Claude/Gemini/Grok/Kimi fixtures, duplicate byte detection, invalid selection, source budget, explicit ZIP selection, operator attestation, and unchanged input files. Hosted OS matrix evidence will be recorded on the PR. Independent review pending.


## Preserved Windows corrective evidence

Original candidate head `afa9870b`, workflow 52032030078: Windows job
160880547347 failed when producing the existing integrity receipt; retry job
160881585481 reproduced the same `source changed during open` refusal within
the existing integrity test. Both failures occurred before the new intake tests.
The stream reader now uses the existing native Windows read-only handle identity
verification (full file ID, volume, metadata, size, link count, read-only sharing,
reparse refusal and second simultaneous handle). The same bounded block reader
serves existing export review and streamed import; POSIX comparison remains
unchanged. No byte budget, approval, rollback or identity check removed.
Streaming does not buffer the full source. New exact-byte multi-block regression
runs on both hosted OSs. This is a corrective implementation, not hostile
filesystem containment or evidence of actual WaveLab compatibility.
