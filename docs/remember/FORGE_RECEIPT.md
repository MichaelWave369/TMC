# Forge candidate receipt — ΦRemember369 0.1.0

## Freeze and authority

Controlling specification: user-approved conversation design, Operation ΦRemember369 Universal Cognitive Archaeology & Sovereign Memory, 2026-12-25 (conversation, no separately versioned spec hash). Current explicit user instruction: connect and build. Candidate boundary: isolated TMC research module, no production deployment or release, no private archives. Human owns final release. Source base: MichaelWave369/TMC main ebd7f948a49b91d579efb81d5686fadf0a890a14, tree 0917c2fb9d4edcee73705ec9378705ae6f48080b. Preserve existing TMC files except additive optional/development dependency metadata.

## R00 inspected interfaces

- TMC: app/adapters/chat.py is a thin single-message wrapper; app/memory/ingestion.py chunks text and attachments; app/memory/models.py contains policy/vault/capsule types; Circle-Back is read-only project suggestions; Polyglot R1/R2 bounds approved one-use context transfers. SECURITY.md explicitly prohibits sensitive use of legacy web/vault paths.
- PhiMemory9 README: experimental recursive lineage, evidence ledger, approved mutation plans, synthetic v1 with consent/withdrawal; production held.
- Commonline README: governed room/episode/work-item semantics, selective continuity and separate authority. No automatic full transcript ingestion.
- Memoria README: R11 authenticated text encryption and scoped retrieval, fixture research, real sensitive data held.
- Sovereign Memory Lattice README: local governed packet runtime and Council evaluation.
- Browsallax chat bridge README: private Git mailbox is public-research transport only for cloud path. Never send private conversations or archives via it.
- GitHub repository inventory search pages 1–4 returned 369 unique repositories (100+100+100+69); names screened for memory, archive, browser, capture, brain, context, chronology and conversation themes. Code search for native conversations.json/chat_messages returned no matches in the searched index; index coverage is not guaranteed. PhiMadaPrime src/academy-transcript.mjs provides a private educational event ledger with validated append-only hash chain, but it is not a general chat-history exporter. SuperPhiVessel tools/classic/memory.js exports ensemble ratings only, not prompts/replies; its portable console deliberately does not persist private prompt/response data. These existing records require their own approved adapters rather than assuming they are transcripts. Browsallax tree includes limited Domistika capture, not a validated universal provider history export. This is a complete inventory census, not an exhaustive source audit of every repository. No modification to others.

## Requirement register

| ID | Requirement | Status & evidence |
|---|---|---|
| R00 | Reuse existing foundation | Partial documentation and selected source audit; above |
| R01 | Local sovereign encrypted storage | Implemented isolated AEAD + scrypt, bounded SQLite; fixture tests; security qualification held |
| R02 | Normalize provider records, ancestry, provenance | Implemented ChatGPT, Claude, generic, text; raw exact input preserved; tests |
| R03 | Historical import, loss awareness, idempotency | Implemented digest-bound fixture ingestion + recovery; tests; real exports held |
| R04 | Universal provider capture | Generic contract plus manual Chromium selection export implemented; syntax checked, live provider/browser native export qualification deferred |
| R05 | Memory decomposition | Deterministic nine-category textual clue classification implemented; semantic extraction & reviewed gene persistence deferred |
| R06 | Archaeology, search, cross-model links | Implemented lexical clues with source pointers/version preservation; report implemented; no independent semantic accuracy evidence |
| R07 | Vessie & Relay integration | CLI/report and operator-reviewed context preview implemented; native integration deferred |
| R08 | Collective continuity | Source-linked local packet preview only; recipient authentication, transfer, PhiMemory9/Commons integration and revocation deferred |

## Implementation/dependency decisions

- Isolated module instead of altering TMC's known unsafe API or vault; no migrations. This preserves the prior design's explicit security gate while making progress. A modern separate encrypted vault does not certify the legacy service. Optional `remember` extra and dev extra add cryptography >=44,<51; tested installed 50.0.0.
- Lexical ranking and transient decrypted records instead of persistent semantic/vector indexes: avoids introducing plaintext derived storage in the first candidate. No empirical superiority claim. Nine categories are heuristics, not verified memory genes. Future vector/semantic path requires independent review and tests.
- Browser selection and manual adapter formats rather than full provider crawler until official exports and page permissions are qualified. No claims of native Gemini, Grok or Kimi export support. No external account access or real data imported.
- Non-overwriting offline report and explicit plaintext restore are local-only; operator must secure files. Deletion does not establish physical erasure; no auto-share.

## Checks and handoff

Local environment Python 3.12.16, SQLite 3.55.0, cryptography 50.0.0, Node 24.24.0.
Commands: `python -m compileall -q app/remember`; `python -m unittest discover -s tests -p test_remember_candidate.py -v` passed ten authored fixture tests; `node --check tools/remember-capture/popup.js` passed. An additional synthetic CLI end-to-end smoke passed: init, preview/import two providers, list/verify, seed and connection discovery, HTML report creation, digest-bound context, byte-exact source restoration, deletion and re-verification. No dependency installation or legacy application startup. Git remote clone blocked by TLS trust error; do not disable certificate validation. Candidate tests executed in an isolated scratch module tree rather than full TMC checkout. Existing suite and CI not verified here. Actual Chromium extension execution was attempted in a disposable profile but the system Chromium launcher failed because /usr/lib/chromium/chromium was missing; Playwright-managed Chromium was also unavailable. No browser runtime pass is claimed. Native Windows/Vessie runtime is not proven.

Wayne Rider handoff: independently verify against base and candidate commit, rerun test suite in a clean checkout with optional extra, add malformed/large input and tamper/rollback failure cases, validate actual provider exports with invented test accounts, verify Windows private ACLs and browser consent, test no plaintext leakage including crash/backup artifacts, and test exact one-use authority before a real integration. No production authority. Candidate prepared for independent proving-ground verification, not independently verified or released.

Rollback: close candidate PR/branch without merging; no persistent states outside the temporary synthetic tests were touched. Any local operator fixture vault/report must be deleted separately by its owner if no longer needed.
