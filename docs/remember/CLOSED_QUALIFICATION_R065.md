# R06.5 — Closed qualification runner (0.20.0)

Controlling baseline: merged R06.4, main `8733f083813c642ef3f63739b16400b5bc352b0c`. Continued fixture-only preparation under human merge authority. This adds orchestration, not a new security or delivery protocol.

| Requirement | Implementation and evidence |
|---|---|
| CQ01 single closed command | qualification-check runs seven existing probes in a new temporary child directory, no external input |
| CQ02 fail closed | each canonical bounded stage receipt must match its schema, expected status, version, platform, held authority and payload digest; return must match saved bytes |
| CQ03 no partial success | target checked before run; exclusive write only after seven stages and cleanup; failure leaves no new success receipt |
| CQ04 metadata only | aggregate contains stage labels, status and hashes, not individual raw contents; no credentials, excerpts or source paths |
| CQ05 qualification, not release | explicit fixture-only CLI flag, no live integrations, no independent review claim |

## Run on WaveLab only when owner elects to start fixture evaluation
Use a trusted checkout, Python and already documented optional cryptography dependency, local Git, and an existing fixed local scratch directory outside Git:
```powershell
python -m app.remember qualification-check --scratch-parent D:\PhiRememberFixture --out D:\PhiRememberFixture\qualification.json --fixture-only
```
Output must not exist. Seven independent fixture probes exercise capture/repository discovery, export recovery, integrity/backup, bridge, inbox, trust and ledger. They are separate fabricated archives, not one continuous real-data integration. Expect seven stages, authority none. A failure yields no new success receipt; inspect individual existing probe commands to isolate it. Temporary cleanup is not physical erasure. Receipt hashes are not signatures or provenance; stage receipts are removed with scratch files, hashes are run identifiers, not independently re-verifiable evidence without separately retained originals. No claim of native export compatibility, production deployment, cross-ledger replay prevention, secure custody, physical durability or live agent authentication. Real data and delivery remain held. Independent Wayne review remains pending; verify the fail-closed aggregation, unchanged underlying probes and OS qualification. Rollback: revert this candidate; no data migrations, settings or dependencies.
