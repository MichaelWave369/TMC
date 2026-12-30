"""Construct R2 opt-in, synthetic-only receipt preview. No memory writes."""
from __future__ import annotations

import json

_CATALOG_SHA256 = "71d8bea91e82b21473b6216dbaff3cf286fdec6547adb32bf31271692c7c6c89"
_EXPECTED = {
    "format": "phi.construct.review-receipt/1",
    "capability": "audio.funk-sync.describe",
    "producer": "focusbridge21",
    "catalogSha256": _CATALOG_SHA256,
    "evidence": "synthetic-unverified",
    "result": "schema-reviewed",
    "authority": "none",
    "execution": "blocked",
    "persistence": "not-authorized",
}


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate field")
        result[key] = value
    return result


def preview_construct_receipt(text: str, *, explicit_preview: bool = False) -> dict:
    """Returns an inert, unverified preview; never an ApprovalItem or capsule.

    The boolean is a local call-site opt-in, not authenticated consent or
    authorization to persist, export or invoke the TMC API.
    """
    if explicit_preview is not True:
        raise PermissionError("explicit preview required")
    if not isinstance(text, str) or len(text) > 4096:
        raise ValueError("invalid review receipt")
    try:
        if len(text.encode("utf-8")) > 4096:
            raise ValueError("receipt too long")
        data = json.loads(text, object_pairs_hook=_unique)
    except (ValueError, RecursionError) as error:
        raise ValueError("invalid review receipt") from error
    if not isinstance(data, dict) or data != _EXPECTED:
        raise ValueError("unsupported review receipt")
    return {"classification": "synthetic-unverified", "storage": "blocked",
            "authority": "none", "receipt": dict(_EXPECTED)}
