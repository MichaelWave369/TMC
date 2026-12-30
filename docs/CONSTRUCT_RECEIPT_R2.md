# Construct R2 synthetic receipt preview

The Office [R2 candidate](https://github.com/MichaelWave369/PhiMadaPrime/tree/ec612f147a1f87ac5869b605386f5dbde638a17f) emits a deliberately minimized, unsigned review summary, with catalog bytes pinned to [PhiKeyhole369](https://github.com/MichaelWave369/PhiKeyhole369/tree/8b213939e4219a828a5ea4f6b5abfb3bedac5a9d). The checked-in fixture is synthetic, identical to the producer's expected vector.

`app.memory.construct_receipt.preview_construct_receipt(text, explicit_preview=True)` is a pure, opt-in validator/preview. It requires an exact supported receipt, rejects duplicate keys, malformed, oversized, extra or modified fields, and returns synthetic-unverified classification, blocked storage and no authority. The flag is a local call-site opt-in, not authenticated operator consent. No database, API endpoint, approval, capsule, profile, workspace, file write, real memory, signed courier, or model context is touched. Even an exact match is forgeable public metadata; no sender authentication, per-event uniqueness, replay protection, or authorization is implied. Do not use it for production audit or clinical evidence.

Run `python -m unittest discover -s tests -p test_construct_receipt.py -v` (also included in the existing pytest CI suite). Four targeted Python tests and an actual Node Office receipt → Python preview passed locally using the Keyhole catalog bytes. Full repository CI and independent review remain separate. No dependencies changed.

Next gate: explicitly authenticated operator consent and policy-checked storage through existing TMC interfaces, with redaction, provenance and retention rules. This candidate intentionally does not implement that gate. Revert the additive commit to roll back.
