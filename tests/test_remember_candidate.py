from __future__ import annotations

import io
import json
import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path

from cryptography.exceptions import InvalidTag

from app.remember.capture import canonical, prepare
from app.remember.discovery import connections, context_preview, search
from app.remember.vault import Vault
from app.remember.report import render, save_new

PASSWORD = "fixture-passphrase-not-a-secret"


def generic(text, mid="1"):
    return canonical([{"id": "fixture-chat", "title": "Invented project",
                       "messages": [{"id": mid, "role": "user", "content": text}]}])


class CaptureTests(unittest.TestCase):
    def test_chatgpt_branches(self):
        raw = canonical([{"id":"c","current_node":"b","title":"Synthetic",
                          "mapping":{"root":{"parent":None,"message":None},
                                     "a":{"parent":"root","message":{"author":{"role":"user"},"content":{"parts":["Question",{"asset":"missing"}]}}},
                                     "b":{"parent":"a","message":{"author":{"role":"assistant"},"content":{"parts":["Answer"]}}},
                                     "c":{"parent":"a","message":{"author":{"role":"assistant"},"content":{"parts":["Alternate"]}}}}}])
        r, d = prepare(raw, "chatgpt", "fixture", "chatgpt")
        c = r["conversations"][0]
        self.assertEqual(c["active_leaf"], "b")
        self.assertEqual({m["id"] for m in c["messages"]}, {"root","a","b","c"})
        self.assertEqual(next(m for m in c["messages"] if m["id"] == "a")["unsupported_parts"], 1)
        self.assertNotEqual(d, prepare(raw, "chatgpt", "different", "chatgpt")[1])

    def test_claude_and_generic_providers(self):
        raw = canonical([{"uuid":"c","name":"Demo","chat_messages":[
            {"uuid":"1","sender":"human","text":"Idea"},
            {"uuid":"2","sender":"assistant","content":[{"type":"text","text":"Answer"}]}]}])
        messages = prepare(raw, "claude", "fixture", "claude")[0]["conversations"][0]["messages"]
        self.assertEqual(messages[0]["role"], "user")
        self.assertEqual(messages[1]["parent_id"], "1")
        self.assertEqual(messages[1]["parts"], ["Answer"])
        for p in ("gemini","grok","kimi","deepseek","copilot","perplexity","ollama","vessie","relay","other"):
            self.assertEqual(prepare(generic("Invented"), p, "fixture", "generic")[0]["provider"], p)

    def test_zip_and_malformed(self):
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as z:
            z.writestr("transcripts.json", generic("What if telescopes?"))
            z.writestr("../never-extract", "fixture")
        r, _ = prepare(data.getvalue(), "grok", "fixture", "generic", "transcripts.json")
        self.assertEqual(r["member"], "transcripts.json")
        with self.assertRaises(ValueError):
            prepare(data.getvalue(), "grok", "fixture", "generic")
        bad = canonical([{"id":"c","messages":[{"id":"1","parent_id":"1","content":"bad"}]}])
        with self.assertRaises(ValueError):
            prepare(bad, "kimi", "fixture", "generic")
        with self.assertRaises(ValueError):
            prepare(b'{"id":"one","id":"two"}', "kimi", "fixture", "generic")

    def test_capture_label_and_invalid_unicode(self):
        payload = canonical({"capture_provider":"kimi","conversations":json.loads(generic("fixture"))})
        self.assertEqual(prepare(payload,"kimi","fixture","generic")[0]["provider"],"kimi")
        with self.assertRaises(ValueError):
            prepare(payload,"grok","fixture","generic")
        with self.assertRaises(UnicodeError):
            prepare(generic("\ud800"),"grok","fixture","generic")

    def test_text_and_unknown_role(self):
        r, _ = prepare(b"Exact fixture\nunchanged", "other", "fixture", "text")
        m = r["conversations"][0]["messages"][0]
        self.assertEqual(m["role"], "unknown")
        self.assertEqual(m["parts"], ["Exact fixture\nunchanged"])


class VaultTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "test.sqlite3"
        self.v = Vault(self.path, PASSWORD, create=True)

    def add(self, raw, provider="grok", account="fixture"):
        _, digest = prepare(raw, provider, account, "generic")
        return self.v.import_source(raw, provider=provider, account=account, fmt="generic", approval=digest)

    def test_approval_encryption_duplicate_and_reopen(self):
        raw = generic("unique-fixture-plaintext-12345")
        with self.assertRaises(ValueError):
            self.v.import_source(raw, provider="grok", account="fixture", fmt="generic", approval="bad")
        self.assertEqual(self.v.verify(), 0)
        a = self.add(raw)
        self.assertEqual(self.add(raw)["status"], "duplicate")
        self.assertNotIn(b"unique-fixture-plaintext-12345", self.path.read_bytes())
        self.assertNotIn(b"fixture-chat", self.path.read_bytes())
        with self.assertRaises(InvalidTag):
            Vault(self.path, "another-fixture-passphrase")
        reopened = Vault(self.path, PASSWORD)
        self.assertEqual(reopened.source(a["batch_id"]), raw)
        self.assertEqual(reopened.verify(), 1)
        with self.assertRaises(FileExistsError):
            Vault(self.path, PASSWORD, create=True)

    def test_search_connections_context_and_delete(self):
        a = self.add(generic("What if we build telescope mirror? Need to test optical alignment."))
        self.add(generic("We could test telescope mirror optical alignment."), "kimi")
        self.add(generic("No unrelated result."), "claude")
        self.assertEqual(search(self.v, "unicorn"), [])
        results = search(self.v, "telescope", seeds=True)
        self.assertEqual(len(results), 2)
        self.assertNotIn("text", results[0])
        self.assertTrue(all(r["authority"] == "none" and r["implementation_status"] == "unknown" for r in results))
        self.assertEqual(len(connections(self.v, "telescope")), 1)
        mid = next(r["id"] for r in results if r["provider"] == "grok")
        packet, digest = context_preview(self.v, [mid], recipient="Vessie")
        self.assertEqual(packet["authority"], "none")
        self.assertEqual(len(digest), 64)
        with self.assertRaises(ValueError):
            self.v.delete(a["batch_id"], "wrong")
        self.assertTrue(self.v.delete(a["batch_id"], a["batch_id"]))
        self.assertEqual(len(search(self.v, "telescope")), 1)
        with self.assertRaises(ValueError):
            context_preview(self.v, [mid], recipient="Vessie")

    def test_report_escapes_metadata_and_excludes_text(self):
        self.add(generic("What if private fixture text?"), account="<script>bad</script>")
        board = render(self.v, "fixture")
        self.assertIn("&lt;script&gt;bad&lt;/script&gt;", board)
        self.assertNotIn("What if private fixture text?", board)
        self.assertNotIn("<script>", board)
        path = Path(self.tmp.name) / "report.html"
        save_new(path, board)
        self.assertEqual(path.read_text(), board)
        with self.assertRaises(FileExistsError):
            save_new(path, "overwrite")

    def test_tamper_and_version_preservation(self):
        a = self.add(generic("original idea"))
        self.add(generic("revised idea"))
        self.assertEqual(len(search(self.v, "idea")), 2)
        with sqlite3.connect(self.path) as db:
            db.execute("UPDATE batches SET record=? WHERE id=?", (b"invalid ciphertext", a["batch_id"]))
        with self.assertRaises(InvalidTag):
            self.v.verify()

    def test_duplicate_message_across_different_batches(self):
        self.add(generic("What if optical test?"))
        raw = json.dumps(json.loads(generic("What if optical test?")), indent=2).encode()
        a = self.add(raw)
        matches = search(self.v, "optical")
        self.assertEqual(len(matches), 1)
        self.assertEqual(len(matches[0]["sources"]), 2)
        self.v.delete(a["batch_id"], a["batch_id"])
        self.assertEqual(len(search(self.v, "optical")[0]["sources"]), 1)


if __name__ == "__main__":
    unittest.main()
