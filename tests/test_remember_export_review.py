"""Authored export qualification and metadata-only loss review; no account data."""
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
import warnings
import zipfile
from contextlib import redirect_stdout, redirect_stderr
from unittest.mock import patch

from app.remember.__main__ import main
from app.remember.capture import canonical, prepare, sha
from app.remember.export_review import read_fixture, review
from app.remember.export_fixtures import authored_cases, run_export_fixture_check


class ExportReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def case(self, name):
        return next(x for x in authored_cases() if x[0] == name)

    def test_all_authored_cases_expected_coverage_and_approval(self):
        for label, provider, fmt, raw, member, expected, _ in authored_cases():
            with self.subTest(case=label):
                result = review(raw, provider=provider, account="PRIVATE-FIXTURE-ALIAS", fmt=fmt, member=member)
                self.assertEqual({k:result["counts"][k] for k in expected},expected)
                self.assertEqual(result["import_preview_sha256"],
                                 prepare(raw,provider,"PRIVATE-FIXTURE-ALIAS",fmt,member)[1])
                self.assertEqual(result["source_sha256"],sha(raw))
                self.assertFalse(result["native_export_verified"])
                self.assertEqual(result["account_history_completeness"],"unknown")
                digest = result.pop("review_sha256")
                self.assertEqual(digest,sha(canonical(result)))
                self.assertNotIn("PRIVATE-FIXTURE-ALIAS",json.dumps(result))
                self.assertNotIn("Optical question",json.dumps(result))
                self.assertNotIn("selected.json",json.dumps(result))

    def test_graph_conflicts_and_active_nonleaf_reported_without_rewriting(self):
        raw = self.case("chatgpt_mapping")[3]
        data = json.loads(raw)
        data[0]["mapping"]["a"]["children"] = ["b","b","invented"]
        data[0]["current_node"] = "a"
        raw = canonical(data)
        report = review(raw,provider="chatgpt",account="fixture",fmt="chatgpt")
        self.assertEqual(report["counts"]["source_child_declaration_conflicts"],1)
        self.assertEqual(report["counts"]["active_nonleaf_nodes"],1)
        self.assertIn("source_child_declarations_disagree_with_parent_edges",report["review_flags"])
        self.assertIn("active_node_has_children",report["review_flags"])
        self.assertEqual(report["counts"]["explicit_parent_edges"],3)
        # Refuse bad ancestry through existing parser; auditing does not repair it.
        data[0]["mapping"]["a"]["parent"] = "missing"
        with self.assertRaises(ValueError):
            review(canonical(data),provider="chatgpt",account="fixture",fmt="chatgpt")

    def test_layout_timestamp_and_digest_scope(self):
        raw = self.case("kimi_generic_wrapper")[3]
        r = review(raw,provider="kimi",account="fixture",fmt="generic")
        self.assertEqual(r["source_layout"],"conversations_wrapper")
        self.assertEqual(r["pointer_basis"],"normalized_input_rows")
        self.assertEqual(r["unplaced_timestamp_reasons"],{"numeric_unit_unknown":1,"missing":2})
        different = review(raw,provider="kimi",account="other-scope",fmt="generic")
        self.assertNotEqual(r["review_sha256"],different["review_sha256"])
        self.assertNotEqual(r["import_preview_sha256"],different["import_preview_sha256"])
        single = canonical({"id":"c","messages":[{"id":"m","role":"user","content":"invented"}]})
        self.assertEqual(review(single,provider="kimi",account="fixture",fmt="generic")["source_layout"],"single_object")
        with self.assertRaises(ValueError):
            review(raw,provider="grok",account="fixture",fmt="generic")

    def test_zip_scope_size_and_malformed_inputs(self):
        raw = self.case("chatgpt_zip_member")[3]
        for member in (None,"missing.json"):
            with self.subTest(member=member),self.assertRaises(ValueError):
                review(raw,provider="chatgpt",account="fixture",fmt="chatgpt",member=member)
        buffer = io.BytesIO()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore",UserWarning)
            with zipfile.ZipFile(buffer,"w") as z:
                z.writestr("dup.json",b"[]")
                z.writestr("dup.json",b"[]")
        with self.assertRaises(ValueError):
            review(buffer.getvalue(),provider="chatgpt",account="fixture",fmt="chatgpt",member="dup.json")
        for raw in (b'{"id":"a","id":"b"}',b'[NaN]',b'[{"messages":[]}'):
            with self.subTest(raw=raw),self.assertRaises(ValueError):
                review(raw,provider="kimi",account="fixture",fmt="generic")
        with patch("app.remember.export_review.MAX_REVIEW_BYTES",3), self.assertRaises(ValueError):
            review(b"four",provider="other",account="fixture",fmt="text")
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer,"w",compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr("selected.json",b" "*4096)
        zipped = buffer.getvalue()
        self.assertLess(len(zipped),1024)
        with patch("app.remember.export_review.MAX_REVIEW_BYTES",1024),self.assertRaises(ValueError):
            review(zipped,provider="kimi",account="fixture",fmt="generic",member="selected.json")

    def test_linked_nonregular_and_budget_source_refusal(self):
        p = self.root/"source.txt"
        p.write_bytes(b"fixture bytes")
        self.assertEqual(read_fixture(p),p.read_bytes())
        with self.assertRaises(ValueError):
            read_fixture(self.root)
        with patch("app.remember.export_review.MAX_REVIEW_BYTES",2),self.assertRaises(ValueError):
            read_fixture(p)
        link = self.root/"alias.txt"
        try:
            os.link(p,link)
        except OSError:
            return  # hard-link availability is host dependent
        with self.assertRaises(ValueError):
            read_fixture(p)
        with self.assertRaises(ValueError):
            read_fixture(link)

    @unittest.skipUnless(os.name == "nt", "Windows native handle sharing check")
    def test_windows_reader_refuses_open_writer(self):
        path = self.root/"writer.txt"
        path.write_bytes(b"fixture")
        with path.open("r+b"):
            with self.assertRaises(OSError):
                read_fixture(path)
        self.assertEqual(read_fixture(path),b"fixture")

    def test_cli_review_no_passphrase_no_content_and_attestation(self):
        path = self.root/"input.json"
        path.write_bytes(self.case("gemini_prompt_only")[3])
        argv = ["remember","export-review",str(path),"--provider","gemini","--account","fixture",
                "--format","gemini-activity","--fixture-only"]
        output = io.StringIO()
        with patch.object(sys,"argv",argv),redirect_stdout(output),patch(
                "getpass.getpass",side_effect=AssertionError("vault opened")):
            self.assertEqual(main(),0)
        result = json.loads(output.getvalue())
        self.assertIn("prompt_only_no_reply_or_thread_reconstruction",result["review_flags"])
        self.assertNotIn("Orchard question",output.getvalue())
        self.assertNotIn(str(path),output.getvalue())
        with patch.object(sys,"argv",argv[:-1]),redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):
            main()

    def test_closed_recovery_direct_diagnostics(self):
        # Exercise the fixture-only API directly, so a host-specific failure
        # retains its exact synthetic traceback rather than the redacted CLI error.
        result = run_export_fixture_check(self.root,self.root/"direct.json")
        self.assertEqual(result["cases_passed"],7)

    def test_closed_recovery_run_receipt_and_refusal(self):
        out = self.root/"receipt.json"
        argv = ["remember","export-fixture-check","--scratch-parent",str(self.root),
                "--out",str(out),"--fixture-only"]
        output = io.StringIO()
        with patch.object(sys,"argv",argv),redirect_stdout(output),patch(
                "getpass.getpass",side_effect=AssertionError("passphrase requested")):
            self.assertEqual(main(),0)
        receipt = json.loads(out.read_bytes())
        self.assertEqual(receipt,json.loads(output.getvalue()))
        self.assertEqual(receipt["cases_passed"],7)
        self.assertEqual(receipt["verified_batches"],7)
        self.assertEqual(len(receipt["formats_exercised"]),6)
        self.assertEqual(sum(x["messages"] for x in receipt["cases"]),19)
        self.assertTrue(all(x["exact_byte_recovery"] and x["normalized_message_oracle"] and
                            x["duplicate_idempotent"] for x in receipt["cases"]))
        self.assertFalse(receipt["native_export_verified"])
        digest = receipt.pop("receipt_payload_sha256")
        self.assertEqual(digest,sha(canonical(receipt)))
        self.assertEqual(list(self.root.iterdir()),[out])
        before = out.read_bytes()
        with self.assertRaises(ValueError):
            run_export_fixture_check(self.root,out)
        self.assertEqual(out.read_bytes(),before)
        with self.assertRaises(ValueError):
            run_export_fixture_check(self.root,self.root.parent/"outside.json")
        self.assertNotIn("Mechanical question",output.getvalue())


if __name__ == "__main__":
    unittest.main()
