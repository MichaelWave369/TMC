"""Studio core/portable vault qualification using only invented content."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from app.remember.capture import PROVIDERS, prepare
from app.remember.adapters import inspect
from app.remember.discovery import search
from app.remember.vault import Vault

ROOT = Path(__file__).resolve().parents[1]
STUDIO = ROOT / "tools" / "remember-capture"


class StudioTests(unittest.TestCase):
    def test_manifest_and_offline_page_boundaries(self):
        manifest = json.loads((STUDIO / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(set(manifest["permissions"]), {"activeTab", "scripting"})
        for key in ("host_permissions", "background", "content_scripts", "externally_connectable"):
            self.assertNotIn(key, manifest)
        page = (STUDIO / "studio.html").read_text(encoding="utf-8")
        self.assertIn("connect-src 'none'", page)
        self.assertIn("form-action 'none'", page)
        self.assertIn('src="studio.mjs"', page)
        self.assertIn('href="studio.html"', (STUDIO / "popup.html").read_text(encoding="utf-8"))
        script = (STUDIO / "studio.mjs").read_text(encoding="utf-8")
        for forbidden in ("innerHTML", "fetch(", "XMLHttpRequest", "localStorage", "sessionStorage",
                          "chrome.storage", "sendBeacon", "eval("):
            self.assertNotIn(forbidden, script)

    @unittest.skipUnless(shutil.which("node"), "Node runtime not available")
    def test_node_core_and_interaction_suite(self):
        result = subprocess.run(["node", "--test", "tests/remember_studio.test.mjs"],
                                cwd=ROOT, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    @unittest.skipUnless(shutil.which("node"), "Node runtime not available")
    def test_generated_bytes_import_and_exact_restore(self):
        js = """
import {newDraft, addMessage, serialize, PROVIDERS} from './tools/remember-capture/studio-core.mjs';
const d=newDraft('synthetic-studio');
d.provider='meta'; d.title='Invented optics'; d.sourceReference='fixture://conversation';
for(const id of ['one','two','three'])addMessage(d,id);
Object.assign(d.messages[0],{content:'  What if we build an invented telescope?\\nλ 🌊\\n',role:'user',sourceReference:'fixture://one'});
Object.assign(d.messages[1],{content:'An invented assistant answer',role:'assistant',parentId:'one'});
Object.assign(d.messages[2],{content:'Unknown synthetic alternate',role:'unknown',parentId:'one'});
d.activeLeaf='three';
process.stdout.write(JSON.stringify({providers:PROVIDERS,raw:serialize(d).text}));
"""
        result = subprocess.run(["node", "--input-type=module", "-e", js], cwd=ROOT,
                                capture_output=True, check=True, timeout=15)
        fixture = json.loads(result.stdout)
        self.assertEqual(set(fixture["providers"]), PROVIDERS)
        raw = fixture["raw"].encode("utf-8")
        scope = {"provider": "meta", "account": "fixture", "fmt": "portable"}
        record, approval = prepare(raw, **scope)
        self.assertEqual(inspect(raw, provider="meta", account="fixture")["matches"][0]["approval_sha256"], approval)
        normalized = record["conversations"][0]
        self.assertEqual(normalized["active_leaf"], "three")
        self.assertEqual([m["role"] for m in normalized["messages"]], ["user", "assistant", "unknown"])
        self.assertEqual(normalized["messages"][1]["parent_id"], "one")
        self.assertEqual(normalized["messages"][2]["parent_id"], "one")
        self.assertTrue(normalized["messages"][0]["parts"][0].endswith("λ 🌊\n"))
        self.assertEqual(normalized["messages"][0]["source_pointer"], [0,"messages",0])
        with tempfile.TemporaryDirectory() as tmp:
            vault=Vault(Path(tmp)/"archive.sqlite", "synthetic-studio-fixture-passphrase",create=True)
            batch=vault.import_source(raw,**scope,approval=approval)["batch_id"]
            restored=vault.source(batch)
            self.assertEqual(restored,raw)
            self.assertEqual(json.loads(restored)[0]["messages"][0]["source_reference"],"fixture://one")
            self.assertEqual(vault.verify(),1)
            matches=search(vault,"telescope",provider="meta")
            self.assertTrue(matches)


if __name__ == "__main__":
    unittest.main()
