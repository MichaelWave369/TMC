# R04.3 — offline provider adapter inventory and portable capture

**Candidate 0.4.0. Synthetic/non-sensitive fixtures only. No native export certification, live account access, or production approval.**

Controlling baseline: R00–R06 / R04.1 / R04.2 in [README](README.md), main commit `396f5375c7bd63f75a1b2cee756e3888b0f126ab`. No external dependency, database migration, API endpoint or permission expansion. New local formats are opt-in.

## Adapter availability and evidence

| Provider | Available paths | Evidence / limits |
|---|---|---|
| ChatGPT | chatgpt, generic, portable, text | Existing authored mapping fixtures; no native export validation |
| Claude | claude, generic, portable, text | Existing authored conversation fixtures; no native export validation |
| Gemini | gemini-activity, generic, portable, text | Narrow English activity prompt shape fixture, **not** full Gemini history |
| Grok, Kimi, DeepSeek, Copilot, Perplexity | generic, portable, text | Explicit operator-authored interchange, not native export schemas |
| Meta (Juno), Ollama, Vessie, Relay, other | generic, portable, text | Explicit operator-authored interchange; no live connector |

Google documents [Gemini Apps data export via Takeout](https://support.google.com/gemini/answer/16920332); specifically select Gemini Apps within My Activity for chat-related data. It does not establish a stable JSON schema or guarantee complete recovery. A [community report](https://support.google.com/gemini/thread/445018799/takeout-provides-chat-history-but-it-s-a-flat-list-of-messages-rather-than-entire-chats?hl=en-au) describes an English activity title starting with "Prompted "; this motivated a deliberately narrow authored fixture, not a native-format guarantee. OpenAI and Anthropic document their own [ChatGPT export](https://help.openai.com/en/articles/7260999-exporting-your-chatgpt-history-and-data) and [Claude export](https://support.claude.com/en/articles/9450526-export-your-claude-data). No current Grok, Kimi or Meta native account export schema was qualified. Never enable public chat sharing just to capture an archive.

## Operator flow on WaveLab

Use the [existing private fixture vault](README.md). The inspector takes an explicitly selected **non-sensitive** sample only; it does not ask for provider credentials, write files, access the vault or invoke a model:

```powershell
python -m app.remember adapters --provider grok
python -m app.remember inspect-format docs/remember/fixtures/portable-grok.json --provider grok --account fixture --fixture-only
python -m app.remember preview docs/remember/fixtures/portable-grok.json --provider grok --account fixture --format portable
python -m app.remember import docs/remember/fixtures/portable-grok.json --provider grok --account fixture --format portable --fixture-only --approve-sha256 REVIEWED_DIGEST --vault D:\PhiRememberFixture\archive.sqlite3
python -m app.remember inspect-format docs/remember/fixtures/gemini-activity.json --provider gemini --account fixture --fixture-only
python -m app.remember verify --vault D:\PhiRememberFixture\archive.sqlite3
```

The inspector attempts only compatible JSON formats, using the same validation as preview/import, returns counts, coverage, source hash and individual approval digests without conversation text, and **never selects a format automatically**. An accepted shape is not provider authentication, completeness, or proof of origin. Unknown shapes yield no matches. For ZIP inspection specify an exact member using `--member`; no guessing, extraction or automatic opening of attachments. The normal 32 MiB single-file/member bound applies to inspection. It is not a large-stream inspector. Manual text is an explicit option, not automatically guessed. Treat hashes, counts and reports as potentially private metadata.

## Portable v1 interchange (all providers)

The contract is a nonempty top-level array of explicitly labelled conversation objects. See [Grok fixture](fixtures/portable-grok.json). Each object requires `schema: "phi.remember.portable.v1"`, `provider` equal to the selected provider, a stable nonempty `id`, and a nonempty `messages` array. Each message requires a stable nonempty `id`, recognized explicit `role`, and `content` (text, parts list or content object). Optional timestamps, model, parent IDs and active leaf must pass the standard validators. Missing parent means no claimed link, not an inferred preceding turn. Missing title uses the existing Untitled fallback. Unknown/nontext parts are retained in exact encrypted source and counted by the existing normalizer; unknown fields are not indexed. The format carries operator assertions, not authenticated provider claims. Reserved portable schema markers refuse accidental downgrade to another JSON adapter, including unsupported versions. This is a new import validation boundary; existing authenticated generic/stream records with an incidental marker can still verify via a rebuild-only compatibility path, but re-import using the now-reserved marker is refused.

A producer such as Vessie or Relay can write this shape without API keys. Do not fabricate IDs, roles, timestamps, parent links or transcripts from model recollections; use source-backed values and explicitly declare unknown when appropriate. User-reviewed manual selection still produces the existing generic format with unknown role. The browser capture menu adds Meta; extension permissions are unchanged. No automatic crawler was built.

## Gemini activity lane

Accept only a nonempty top-level array of objects with `header` equal to `Gemini Apps`, `title` beginning exactly with the English prefix `Prompted `, and a nonempty `time` string. If the products list is present it must include Gemini Apps. Each entry becomes a separate one-message prompt-only record. The exact suffix of the title is captured as user text and the source pointer targets its title field; the full raw entry, including unindexed fields, remains encrypted. The event ID derives from canonical activity bytes, and identical events within one source are refused. Do not infer assistant replies, conversation titles, branches, or missing turns. Other locales, mixed activity logs, HTML, nested or revised shapes and actual native export completeness remain unqualified. Abort on unrecognized activity instead of silently dropping records.

Both new array adapters support R04.1 folder capture and R04.2 streamed arrays within existing limits, exact raw restoration, whole-stream verification and original array pointers. ZIP is supported only in the existing bounded single/folder lane. For selected ZIPs the whole original archive is retained, including unindexed members; use minimal synthetic ZIPs.

## Forge receipt / Wayne handoff

| Requirement | Implementation and evidence |
|---|---|
| R043-01: inventory, explicit inspection | `adapters.py`, CLI, metadata-only test |
| R043-02: portable schema and scope | `capture.py`, all provider and wrong-scope tests |
| R043-03: prompt-only Gemini evidence | `capture.py`, strict shape/negative tests |
| R043-04: retain exact bytes and transaction semantics | Existing vault/folder/stream, round-trip tests |
| R043-05: backward verification | Rebuild-only marker compatibility, regression suite |
| R043-06: manual Meta capture | Menu label and manifest version; unchanged privileges, node syntax/static check only |

No dependencies or existing encrypted storage schema changed. Provider-shape and local round-trip tests use invented data only. Run `python -m unittest discover -s tests -p 'test_remember*.py' -v`, `node --check tools/remember-capture/popup.js` and the repository regression suite. Independent Wayne review, Windows execution, actual export sample qualification, bounded retrieval, local integration and sensitive archive authorization remain held. Human owns merge and release authority. Rollback: revert the candidate commit before real use; earlier clients cannot interpret new record formats. Do not downgrade a vault with new-format records without a verified backup.
