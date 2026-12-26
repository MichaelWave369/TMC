"""Visible selection stage: synthetic JS execution, scope gates and archive round trip."""
import hashlib
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from app.remember.capture import prepare
from app.remember.discovery import search
from app.remember.vault import Vault

ROOT = Path(__file__).resolve().parents[1]
EXT = ROOT / "tools" / "remember-capture"


class VisibleCaptureTests(unittest.TestCase):
    def test_static_no_permission_expansion_and_explicit_gate(self):
        manifest = json.loads((EXT/"manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(set(manifest["permissions"]), {"activeTab","scripting"})
        for key in ("host_permissions","background","content_scripts","externally_connectable"):
            self.assertNotIn(key,manifest)
        popup=(EXT/"popup.html").read_text(encoding="utf-8")
        self.assertIn('id="visible-read" disabled',popup)
        self.assertIn('id="visible-download" disabled',popup)
        self.assertIn('src="visible-popup.mjs"',popup)
        module=(EXT/"visible-selection.mjs").read_text(encoding="utf-8")
        for forbidden in ("innerHTML","outerHTML","document.cookie","localStorage","sessionStorage",
                          "fetch(","XMLHttpRequest","sendBeacon","scrollIntoView","location.href","window.open"):
            self.assertNotIn(forbidden,module)
        fixture=(ROOT/"docs"/"remember"/"fixtures"/"visible-selection.html").read_text(encoding="utf-8")
        self.assertIn('data-message-author-role="user"',fixture)
        self.assertIn('data-message-role="assistant"',fixture)
        self.assertNotIn("<script",fixture)

    @unittest.skipUnless(shutil.which("node"), "Node runtime not available")
    def test_node_selection_stage_suite(self):
        result=subprocess.run(["node","--test","tests/remember_visible.test.mjs"],cwd=ROOT,
                              capture_output=True,text=True,timeout=30)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)

    @unittest.skipUnless(shutil.which("node"), "Node runtime not available")
    def test_derived_stage_provenance_and_exact_archive_bytes(self):
        code="""
import {webcrypto} from 'node:crypto';
import {stageFromResult,stageBytes,draftFromStage} from './tools/remember-capture/visible-stage.mjs';
import {serialize} from './tools/remember-capture/studio-core.mjs';
const stage=stageBytes(stageFromResult('meta','structured',{ok:true,excluded_nodes:2,
  messages:[{role:'user',content:'  Invented telescope 🌊\\n'},{role:'assistant',content:'Synthetic reply'}]}));
let i=0;
const {draft}=await draftFromStage(stage.bytes,()=>String(++i),webcrypto);
process.stdout.write(JSON.stringify({stage:stage.text,portable:serialize(draft).text}));
"""
        res=subprocess.run(["node","--input-type=module","-e",code],cwd=ROOT,capture_output=True,
                           check=True,timeout=15)
        obj=json.loads(res.stdout)
        stage=obj["stage"].encode("utf-8")
        raw=obj["portable"].encode("utf-8")
        portable=json.loads(raw)[0]
        self.assertEqual(portable["capture_metadata"]["source_capture_sha256"],hashlib.sha256(stage).hexdigest())
        self.assertEqual(portable["messages"][0]["source_reference"],"visible-selection:row:1")
        scope={"provider":"meta","account":"fixture","fmt":"portable"}
        record,digest=prepare(raw,**scope)
        self.assertEqual([m["role"] for m in record["conversations"][0]["messages"]],["user","assistant"])
        self.assertTrue(all(m["parent_id"] is None for m in record["conversations"][0]["messages"]))
        with tempfile.TemporaryDirectory() as tmp:
            vault=Vault(Path(tmp)/"archive.sqlite","synthetic-visible-stage-passphrase",create=True)
            batch=vault.import_source(raw,**scope,approval=digest)["batch_id"]
            restored=vault.source(batch)
            self.assertEqual(restored,raw)
            self.assertEqual(vault.verify(),1)
            self.assertTrue(search(vault,"telescope",provider="meta"))


if __name__=="__main__":
    unittest.main()
