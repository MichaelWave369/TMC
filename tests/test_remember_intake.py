import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from app.remember import capture, intake
from app.remember.export_fixtures import authored_cases

FIXTURES = Path(__file__).resolve().parents[1] / "docs" / "remember" / "fixtures"


class IntakeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.manifest = self.root / "intake.json"
        self.rows = []
        for name, provider, fmt in (("generic.json", "kimi", "generic"),
                                    ("portable-grok.json", "grok", "portable"),
                                    ("gemini-activity.json", "gemini", "gemini-activity")):
            (self.root / name).write_bytes((FIXTURES / name).read_bytes())
            self.rows.append(dict(file=name, provider=provider, account="private-fixture-alias",
                                  format=fmt, member=None))
        for label, provider, fmt, raw, member, _, _ in authored_cases()[:2]:
            name = label + ".json"
            (self.root / name).write_bytes(raw)
            self.rows.append(dict(file=name, provider=provider, account="private-fixture-alias",
                                  format=fmt, member=member))
        (self.root / "unselected.json").write_bytes(b"invalid unselected")

    def write(self, rows):
        self.manifest.write_bytes(capture.canonical(dict(schema=intake.SCHEMA, entries=rows)))

    def test_mixed_review_metadata_and_no_mutation(self):
        self.write(self.rows)
        before = {p.name: p.read_bytes() for p in self.root.iterdir()}
        result = intake.review_manifest(self.manifest)
        self.assertEqual(result["entries_reviewed"], 5)
        self.assertEqual([x["review"]["provider"] for x in result["entries"]], ["kimi", "grok", "gemini", "chatgpt", "claude"])
        self.assertEqual(result["authority"], "none")
        self.assertEqual(result["import"], "not_attempted")
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.root.iterdir()})
        raw = capture.canonical(result)
        self.assertNotIn(b"private-fixture-alias", raw)
        self.assertNotIn(b"generic.json", raw)
        digest = result.pop("receipt_payload_sha256")
        self.assertEqual(digest, capture.sha(capture.canonical(result)))

    def test_duplicate_bytes_visible_not_silently_dropped(self):
        (self.root / "copy.json").write_bytes((self.root / "generic.json").read_bytes())
        self.write([self.rows[0], dict(self.rows[0], file="copy.json")])
        result = intake.review_manifest(self.manifest)
        self.assertEqual(result["distinct_source_digests"], 1)
        self.assertTrue(result["entries"][1]["duplicate_source_bytes"])

    def test_invalid_manifest_rejected_before_source_read(self):
        for rows in ([dict(self.rows[0], file="../outside.json")],
                     [self.rows[0], dict(self.rows[0], file="GENERIC.JSON")],
                     [dict(self.rows[0], file="NUL.txt")],
                     [dict(self.rows[0], file="intake.json")],
                     [dict(self.rows[0], provider="unknown")],
                     [dict(self.rows[0], extra=True)], []):
            self.write(rows)
            with self.assertRaises(ValueError):
                intake.review_manifest(self.manifest)

    def test_wrong_format_and_budget_fail_closed(self):
        self.write([dict(self.rows[0], format="chatgpt")])
        with self.assertRaises(ValueError):
            intake.review_manifest(self.manifest)
        self.write(self.rows)
        with patch.object(intake, "MAX_TOTAL_BYTES", 10), self.assertRaises(ValueError):
            intake.review_manifest(self.manifest)

    def test_explicit_zip_member(self):
        _, provider, fmt, raw, member, _, _ = authored_cases()[-1]
        (self.root / "selected.zip").write_bytes(raw)
        self.write([dict(file="selected.zip", provider=provider, account="fixture",
                         format=fmt, member=member)])
        result = intake.review_manifest(self.manifest)
        self.assertEqual(result["entries"][0]["review"]["unselected_zip_entries"], 1)
        self.write([dict(file="selected.zip", provider=provider, account="fixture",
                         format=fmt, member=None)])
        with self.assertRaises(ValueError):
            intake.review_manifest(self.manifest)

    def test_stream_blocks_preserve_exact_bytes(self):
        from app.remember.stream import segments
        path = self.root / "stream.json"
        raw = b" [ " + b", ".join(capture.canonical({"id": str(i)}) for i in range(8)) + b" ]\n"
        path.write_bytes(raw)
        with patch("app.remember.stream.BLOCK", 7), patch("app.remember.stream.TARGET_SEGMENT", 20):
            rows = list(segments(path))
        self.assertGreater(len(rows), 1)
        self.assertEqual(b"".join(row[0] for row in rows), raw)
        self.assertEqual(path.read_bytes(), raw)

    def test_cli_requires_attestation(self):
        from app.remember.__main__ import arguments, main
        self.write(self.rows)
        argv = ["remember", "intake-review", str(self.manifest)]
        with patch("sys.argv", argv), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            arguments()
        with patch("sys.argv", argv + ["--fixture-only"]), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(), 0)
        self.assertEqual(json.loads(out.getvalue())["entries_reviewed"], 5)
