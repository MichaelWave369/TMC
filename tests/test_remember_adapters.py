"""Synthetic multi-provider and fail-closed format qualification."""
import io
import json
import re
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from unittest.mock import patch

from app.remember.__main__ import main
from app.remember.adapters import available, inspect
from app.remember.capture import PORTABLE_SCHEMA, PROVIDERS, canonical, prepare
from app.remember.bulk import preview_folder
from app.remember.discovery import search
from app.remember.stream import preview_stream
from app.remember.vault import Vault


def portable(provider, cid="c1"):
    return {"schema": PORTABLE_SCHEMA, "provider": provider, "id": cid,
            "title": "Invented optics", "active_leaf": "m3",
            "messages": [{"id": "m1", "role": "user", "content": "Invented telescope"},
                         {"id": "m2", "role": "assistant", "content": ["Synthetic optics", {"type": "image"}],
                          "parent_id": "m1"},
                         {"id": "m3", "role": "assistant", "content": "Alternative synthetic answer",
                          "parent_id": "m1"}]}


def activity(n=1):
    return {"header": "Gemini Apps", "title": f"Prompted Invented telescope {n}",
            "time": "2026-01-01T00:00:00Z", "products": ["Gemini Apps"],
            "details": [{"name": "Synthetic non-prompt data preserved in source"}]}


class AdapterTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.vault = Vault(self.root / "vault.sqlite", "synthetic-fixture-passphrase", create=True)

    def test_every_provider_portable_and_provenance(self):
        for provider in sorted(PROVIDERS):
            with self.subTest(provider=provider):
                raw = canonical([portable(provider)])
                record, digest = prepare(raw, provider, "fixture", "portable")
                match = inspect(raw, provider=provider, account="fixture")["matches"]
                self.assertEqual([m["format"] for m in match], ["portable"])
                self.assertEqual(match[0]["approval_sha256"], digest)
                self.assertEqual(record["conversations"][0]["messages"][1]["unsupported_parts"], 1)
                result = self.vault.import_source(raw, provider=provider, account="fixture",
                                                  fmt="portable", approval=digest)
                self.assertEqual(self.vault.source(result["batch_id"]), raw)
        self.assertEqual(self.vault.verify(), len(PROVIDERS))
        self.assertEqual({r["provider"] for r in search(self.vault, "telescope", limit=100)}, PROVIDERS)

    def test_no_schema_downgrade_or_mislabelling(self):
        for fmt in ("portable", "generic"):
            with self.subTest(fmt=fmt), self.assertRaises(ValueError):
                prepare(canonical([portable("grok")]), "kimi", "fixture", fmt)
        bad = portable("grok")
        bad["schema"] = "phi.remember.portable.v99"
        self.assertFalse(inspect(canonical([bad]), provider="grok", account="fixture")["matches"])
        for edit in ("id", "role", "content", "parent"):
            c = portable("meta")
            if edit == "id":
                del c["messages"][0]["id"]
            elif edit == "role":
                c["messages"][0]["role"] = "guessed"
            elif edit == "content":
                del c["messages"][0]["content"]
            else:
                c["messages"][0]["parent_id"] = "missing"
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                prepare(canonical([c]), "meta", "fixture", "portable")

    def test_legacy_generic_marker_remains_verifiable(self):
        raw = canonical([portable("grok")])
        record, digest = prepare(raw, "kimi", "fixture", "generic", _legacy_rebuild=True)
        self.vault._commit_prepared([(raw, canonical(record), digest)])
        self.assertEqual(self.vault.verify(), 1)
        with self.assertRaises(ValueError):
            prepare(raw, "kimi", "fixture", "generic")

    def test_gemini_activity_is_prompt_only_and_exact(self):
        raw = canonical([activity(1), activity(2)])
        scope = dict(provider="gemini", account="fixture")
        record, digest = prepare(raw, **scope, fmt="gemini-activity")
        for i,c in enumerate(record["conversations"]):
            self.assertEqual(len(c["messages"]), 1)
            m = c["messages"][0]
            self.assertEqual((m["role"],m["source_pointer"],m["parent_id"]), ("user",[i,"title"],None))
            self.assertEqual(m["parts"], [f"Invented telescope {i+1}"])
        match = inspect(raw, **scope)["matches"]
        self.assertEqual([m["format"] for m in match], ["gemini-activity"])
        self.assertEqual(match[0]["coverage"], "prompt_only")
        result = self.vault.import_source(raw, **scope, fmt="gemini-activity", approval=digest)
        self.assertEqual(self.vault.source(result["batch_id"]), raw)
        self.assertEqual(self.vault.verify(), 1)
        for invalid in ([activity(), activity()], [activity() | {"header":"Search"}],
                        [activity() | {"title":"Not a prompt"}],
                        [activity() | {"products":["Search"]}], {"conversations":[activity()]}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                prepare(canonical(invalid), **scope, fmt="gemini-activity")
        with self.assertRaises(ValueError):
            prepare(raw, "grok", "fixture", "gemini-activity")

    def test_folder_stream_and_zip_lanes(self):
        for fmt, provider, rows in (("portable","grok",[portable("grok","a"),portable("grok","b")]),
                                    ("gemini-activity","gemini",[activity(1),activity(2)])):
            with self.subTest(fmt=fmt):
                scope = dict(provider=provider, account="fixture", fmt=fmt)
                folder = self.root / fmt
                folder.mkdir()
                raw = canonical(rows)
                path = folder / "source.json"
                path.write_bytes(raw)
                plan = preview_folder(folder, **scope)
                self.assertEqual(self.vault.import_folder(folder, **scope, approval=plan["approval_sha256"])["imported"], 1)
                with patch("app.remember.stream.TARGET_SEGMENT", 1):
                    preview = preview_stream(path, **scope)
                    group = self.vault.import_stream(path, **scope, approval=preview["approval_sha256"])
                    restored = folder / "restored.json"
                    self.assertEqual(self.vault.restore_stream(group["stream_id"],group["stream_id"],restored),2)
                    self.assertEqual(restored.read_bytes(), raw)
                    results = search(self.vault, "telescope", provider=provider, limit=100)
                    refs = [r["stream"]["original_pointer"][0] for m in results for r in m["sources"] if "stream" in r]
                    self.assertEqual(set(refs), {0,1})
                zipped = io.BytesIO()
                with zipfile.ZipFile(zipped,"w") as z:
                    z.writestr("selected.json",raw)
                with self.assertRaises(ValueError):
                    inspect(zipped.getvalue(), provider=provider, account="fixture")
                matches = inspect(zipped.getvalue(), provider=provider, account="fixture", member="selected.json")["matches"]
                self.assertEqual([m["format"] for m in matches], [fmt])
        self.assertEqual(self.vault.verify(), 6)

    def test_capture_menu_matches_registry_without_new_permissions(self):
        root = Path(__file__).resolve().parents[1] / "tools" / "remember-capture"
        markup = (root / "popup.html").read_text(encoding="utf-8")
        self.assertEqual(set(re.findall(r"<option>([^<]+)</option>", markup)), PROVIDERS)
        manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(set(manifest["permissions"]), {"activeTab", "scripting"})
        self.assertNotIn("host_permissions", manifest)
        self.assertNotIn("background", manifest)

    def test_inspector_only_metadata_and_cli(self):
        raw = canonical([portable("kimi")])
        source = self.root / "fixture.json"
        source.write_bytes(raw)
        output = io.StringIO()
        with patch.object(sys, "argv", ["remember","inspect-format",str(source),
                          "--provider","kimi","--account","fixture","--fixture-only"]), redirect_stdout(output):
            self.assertEqual(main(),0)
        report = json.loads(output.getvalue())
        self.assertEqual(report["status"], "inspection_only")
        for forbidden in ("Invented telescope", "Invented optics", str(source)):
            self.assertNotIn(forbidden,output.getvalue())
        self.assertNotIn("account",report)
        self.assertFalse(report["native_export_verified"])
        self.assertEqual(self.vault.verify(),0)
        with patch.object(sys, "argv", ["remember","inspect-format",str(source),
                                        "--provider","kimi","--account","fixture"]), redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                main()
        self.assertEqual(inspect(b"unrecognized text", provider="kimi", account="fixture")["matches"],[])
        self.assertNotIn("gemini-activity", [a["format"] for a in available("kimi")])
        self.assertFalse(any(a["native_export_verified"] for a in available("gemini")))


if __name__ == "__main__":
    unittest.main()
