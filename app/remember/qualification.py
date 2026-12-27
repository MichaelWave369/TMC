"""One-command closed qualification. Receipt hashes detect drift, not authenticity."""
from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile

from . import VERSION, capture, integrity, reconnect
from . import pilot, export_fixtures, integrity_fixtures, bridge_fixtures
from . import inbox_fixtures, trust_fixtures, ledger_fixtures
from .export_review import read_fixture
from .repo_collect import check_directory_chain

SCHEMA = "phi.remember.qualification-receipt.v1"
STAGES = (
    ("pilot", pilot.SCHEMA, "synthetic_pilot_pass", pilot.run_pilot),
    ("export", export_fixtures.SCHEMA, "authored_export_fixture_pass", export_fixtures.run_export_fixture_check),
    ("integrity", integrity_fixtures.SCHEMA, "synthetic_integrity_pass", integrity_fixtures.run_integrity_fixture_check),
    ("bridge", "phi.remember.bridge-fixture-receipt.v1", "synthetic_bridge_pass", bridge_fixtures.run_bridge_fixture_check),
    ("inbox", "phi.remember.inbox-fixture-receipt.v1", "synthetic_inbox_pass", inbox_fixtures.run_inbox_fixture_check),
    ("trust", "phi.remember.trust-fixture-receipt.v1", "synthetic_trust_pass", trust_fixtures.run_trust_fixture_check),
    ("ledger", "phi.remember.ledger-fixture-receipt.v1", "synthetic_ledger_pass", ledger_fixtures.run_ledger_fixture_check),
)


def read_stage(path, schema, status):
    raw = read_fixture(path, limit=128 * 1024)
    doc = json.loads(raw.decode("utf-8"), object_pairs_hook=reconnect.unique_pairs,
                     parse_constant=reconnect.bad_constant)
    capture.require(isinstance(doc, dict) and raw == capture.canonical(doc),
                    "invalid canonical stage receipt")
    digest = doc.pop("receipt_payload_sha256", None)
    capture.require(digest == capture.sha(capture.canonical(doc)), "stage receipt digest mismatch")
    capture.require(doc.get("schema") == schema and doc.get("status") == status
                    and doc.get("candidate_version") == VERSION and doc.get("platform") == os.name
                    and doc.get("authority") == "none" and doc.get("real_data_authorization") == "held"
                    and doc.get("independent_review") == "pending"
                    and doc.get("temporary_fixture_cleanup") == "completed_not_physical_erasure",
                    "stage receipt contract mismatch")
    return {"schema": schema, "status": status, "receipt_sha256": capture.sha(raw)}


def run_qualification(scratch_parent, out):
    parent = integrity.local_path(scratch_parent)
    check_directory_chain(parent)
    target = integrity.new_target(out)
    capture.require(target.parent == parent, "fresh receipt directly under scratch parent required")
    stages = []
    with tempfile.TemporaryDirectory(prefix="phiremember-qualification-", dir=parent) as tmp:
        root = Path(tmp).resolve()
        for name, schema, status, runner in STAGES:
            path = root / (name + ".json")
            returned = runner(root, path)
            stage = read_stage(path, schema, status)
            capture.require(capture.sha(capture.canonical(returned)) == stage["receipt_sha256"],
                            "stage return and saved receipt differ")
            stages.append({"stage": name, **stage})
    receipt = {"schema": SCHEMA, "candidate_version": VERSION, "platform": os.name,
               "status": "closed_synthetic_qualification_pass", "stages_passed": len(stages),
               "stages": stages, "authority": "none", "real_data_authorization": "held",
               "independent_review": "pending", "native_provider_qualification": "not_established",
               "live_agent_integration": "not_attempted", "delivery": "not_attempted",
               "receipt_authenticity": "not_established_by_hashes",
               "temporary_fixture_cleanup": "completed_not_physical_erasure"}
    receipt["receipt_payload_sha256"] = capture.sha(capture.canonical(receipt))
    pilot.fresh_file(target, capture.canonical(receipt))
    return receipt
