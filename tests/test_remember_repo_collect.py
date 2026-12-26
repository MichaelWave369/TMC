"""Actual local synthetic Git repositories: pinned objects, no source writes or live network."""
from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zlib
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from unittest.mock import patch

from app.remember.__main__ import main
from app.remember.capture import canonical, prepare, sha
from app.remember.discovery import search
from app.remember.reconnect import load_catalog, reconnect
from app.remember.repo_collect import (SELECTION_SCHEMA, collect, preview_collection,
                                       prepare_collection, bounded_command, Budget)
from app.remember.vault import Vault


@unittest.skipUnless(shutil.which("git"),"local Git runner unavailable")
class CollectorTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve()
        self.repo=self.root/"fixture-checkout"
        self.repo.mkdir()
        self.git("init","-q")
        self.git("config","user.name","Synthetic Fixture")
        self.git("config","user.email","fixture@example.invalid")
        self.git("config","commit.gpgsign","false")
        self.git("config","core.autocrlf","false")
        (self.repo/"docs").mkdir()
        self.original=b"Invented telescope mirror alignment.\r\nSECOND LINE\r\n"
        (self.repo/"docs"/"README.md").write_bytes(self.original)
        (self.repo/"other.txt").write_bytes(b"UNSELECTED PRIVATE FIXTURE MARKER\n")
        self.git("add","docs/README.md","other.txt")
        self.git("commit","-qm","invented root")
        self.commit=self.git("rev-parse","HEAD").decode().strip()
        self.blob=self.git("rev-parse",self.commit+":docs/README.md").decode().strip()
        self.selection=self.root/"selection.json"
        self.select()

    def git(self,*args,repo=None,data=None):
        env={k:v for k,v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_NOSYSTEM="1",GIT_CONFIG_GLOBAL=os.devnull,GIT_TERMINAL_PROMPT="0")
        return subprocess.run([shutil.which("git"),"-C",str(repo or self.repo),*args], input=data,
                              env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True,timeout=15).stdout

    def select(self,*,commit=None,paths=None,git_dir=None,repo="fixtures/OpticsBench"):
        self.selection.write_bytes(canonical({"schema":SELECTION_SCHEMA,"repositories":[{
            "repository":repo,"git_dir":str(git_dir or self.repo/".git"),
            "commit":commit or self.commit,"paths":paths or ["docs/README.md"]}]}))

    def snapshot_files(self,repo=None):
        return {str(p.relative_to(repo or self.repo)):sha(p.read_bytes())
                for p in (repo or self.repo).rglob("*") if p.is_file()}

    def test_pinned_exact_bytes_ignore_dirty_head_config_and_chain(self):
        (self.repo/"docs"/"README.md").write_text("LATER HEAD",encoding="utf-8")
        self.git("add","docs/README.md")
        self.git("commit","-qm","later fixture")
        (self.repo/"docs"/"README.md").write_text("DIRTY WORKTREE",encoding="utf-8")
        # The collector must never read the source's config, even when it is invalid.
        (self.repo/".git"/"config").write_bytes(b"this is not Git config\n")
        before=self.snapshot_files()
        preview=preview_collection(self.selection)
        self.assertEqual(preview["status"],"local_git_object_chain_verified")
        self.assertEqual(preview["document_receipts"][0]["blob"],self.blob)
        self.assertEqual(preview["document_receipts"][0]["content_sha256"],sha(self.original))
        self.assertEqual(len(preview["document_receipts"][0]["tree_chain"]),2)
        self.assertNotIn("Invented telescope",json.dumps(preview))
        self.assertNotIn(str(self.repo),json.dumps(preview))
        out=self.root/"catalog.json"
        result=collect(self.selection,out,preview["approval_sha256"])
        self.assertEqual(result["catalog_sha256"],sha(out.read_bytes()))
        doc=json.loads(out.read_bytes())["documents"][0]
        self.assertEqual(doc["content"].encode(),self.original)
        self.assertEqual(doc["commit"],self.commit)
        self.assertNotIn(b"UNSELECTED PRIVATE FIXTURE MARKER",out.read_bytes())
        self.assertEqual(self.snapshot_files(),before)
        self.assertEqual(load_catalog(out).repositories,1)

    def test_packed_objects_and_replacement_ignored(self):
        new_blob=self.git("hash-object","-w","--stdin",data=b"replacement text\n").decode().strip()
        self.git("replace",self.blob,new_blob)
        self.git("repack","-ad")
        self.git("prune-packed")
        self.assertTrue(list((self.repo/".git"/"objects"/"pack").glob("*.pack")))
        self.assertFalse((self.repo/".git"/"objects"/self.blob[:2]/self.blob[2:]).exists())
        before=self.snapshot_files()
        _,raw,preview,_=prepare_collection(self.selection)
        self.assertEqual(json.loads(raw)["documents"][0]["content"].encode(),self.original)
        self.assertEqual(preview["document_receipts"][0]["blob"],self.blob)
        self.assertEqual(self.snapshot_files(),before)

    def test_approval_and_output_refusals(self):
        preview=preview_collection(self.selection)
        out=self.root/"catalog.json"
        with self.assertRaises(ValueError):
            collect(self.selection,out,"0"*64)
        self.assertFalse(out.exists())
        original=self.selection.read_bytes()
        self.selection.write_bytes(original+b"\n")
        with self.assertRaises(ValueError):
            collect(self.selection,out,preview["approval_sha256"])
        self.selection.write_bytes(original)
        with self.assertRaises(ValueError):
            collect(self.selection,self.repo/"catalog.json",preview["approval_sha256"])
        self.assertFalse((self.repo/"catalog.json").exists())
        collect(self.selection,out,preview["approval_sha256"])
        before=out.read_bytes()
        with self.assertRaises(FileExistsError):
            collect(self.selection,out,preview["approval_sha256"])
        self.assertEqual(out.read_bytes(),before)

    def test_bad_objects_paths_and_alternate_stores(self):
        for commit,paths in [("HEAD",["docs/README.md"]),("0"*40,["docs/README.md"]),
                              (self.blob,["docs/README.md"]),(self.commit,["../other.txt"]),
                              (self.commit,["docs/missing.txt"]),(self.commit,["docs"])]:
            self.select(commit=commit,paths=paths)
            with self.subTest(commit=commit,paths=paths),self.assertRaises(ValueError):
                preview_collection(self.selection)
        self.select()
        info=self.repo/".git"/"objects"/"info"
        alt=info/"alternates"
        alt.write_text(str(self.root/"not-selected"),encoding="utf-8")
        with self.assertRaises(ValueError):
            preview_collection(self.selection)
        alt.unlink()
        marker=self.repo/".git"/"objects"/"pack"/"invented.promisor"
        marker.touch()
        with self.assertRaises(ValueError):
            preview_collection(self.selection)
        marker.unlink()
        # Corrupt a loose object while keeping its original filename.
        loose=self.repo/".git"/"objects"/self.blob[:2]/self.blob[2:]
        loose.chmod(0o600)  # corrupt only this disposable fixture object
        loose.write_bytes(zlib.compress(b"blob 8\0changed!"))
        with self.assertRaises(ValueError):
            preview_collection(self.selection)

    def test_nonregular_git_entries_and_budgets(self):
        link=self.git("hash-object","-w","--stdin",data=b"../outside.txt").decode().strip()
        self.git("update-index","--add","--cacheinfo","120000,"+link+",link.txt")
        self.git("update-index","--add","--cacheinfo","160000,"+self.commit+",submodule")
        self.git("commit","-qm","fixture nonregular entries")
        head=self.git("rev-parse","HEAD").decode().strip()
        for path in ("link.txt","submodule","submodule/README.md"):
            self.select(commit=head,paths=[path])
            with self.assertRaises(ValueError):
                preview_collection(self.selection)
        self.select()
        for name,value in (("MAX_SELECTION_BYTES",1),("MAX_OBJECTS",1),("MAX_OBJECT_BYTES",1),
                           ("MAX_COMMIT_BYTES",1),("MAX_TREE_BYTES",1),("COLLECTION_TIMEOUT",0)):
            with patch("app.remember.repo_collect."+name,value),self.assertRaises(ValueError):
                preview_collection(self.selection)

    def test_bounded_subprocess_and_local_path_guards(self):
        with self.assertRaises(ValueError):
            bounded_command([sys.executable,"-c","print('x'*4096)"],dict(os.environ),
                            self.root,64,Budget())
        with patch("app.remember.repo_collect.COMMAND_TIMEOUT",0.02):
            with self.assertRaises(ValueError):
                bounded_command([sys.executable,"-c","import time;time.sleep(1)"],
                                dict(os.environ),self.root,64,Budget())
        for path in ("relative/.git","//server/share/.git"):
            self.select(git_dir=path)
            with self.assertRaises(ValueError):
                preview_collection(self.selection)
        self.select()
        # Actual symlink path is refused where the fixture platform permits creation.
        alias=self.root/"alias"
        try:
            alias.symlink_to(self.repo/".git",target_is_directory=True)
        except OSError:
            return
        self.select(git_dir=alias)
        with self.assertRaises(ValueError):
            preview_collection(self.selection)

    def test_multiple_explicit_repositories_and_bare_store(self):
        bare=self.root/"bare-fixture.git"
        self.git("clone","--bare","--no-hardlinks",str(self.repo),str(bare))
        spec={"schema":SELECTION_SCHEMA,"repositories":[
            {"repository":"fixtures/Zeta","git_dir":str(bare),"commit":self.commit,"paths":["other.txt"]},
            {"repository":"fixtures/Alpha","git_dir":str(self.repo/".git"),"commit":self.commit,
             "paths":["other.txt","docs/README.md"]}]}
        self.selection.write_bytes(canonical(spec))
        before=self.snapshot_files()
        bare_before=self.snapshot_files(bare)
        preview=preview_collection(self.selection)
        self.assertEqual(preview["repositories"],2)
        self.assertEqual(preview["documents"],3)
        with self.assertRaises(ValueError):
            collect(self.selection,bare/"catalog.json",preview["approval_sha256"])
        out=self.root/"multi.json"
        collect(self.selection,out,preview["approval_sha256"])
        docs=json.loads(out.read_bytes())["documents"]
        self.assertEqual([(d["repository"],d["path"]) for d in docs],
                         [("fixtures/Alpha","docs/README.md"),("fixtures/Alpha","other.txt"),
                          ("fixtures/Zeta","other.txt")])
        self.assertEqual(self.snapshot_files(),before)
        self.assertEqual(self.snapshot_files(bare),bare_before)
        spec["repositories"][0]["paths"]=["missing.txt"]
        self.selection.write_bytes(canonical(spec))
        failed=self.root/"failed.json"
        with self.assertRaises(ValueError):
            collect(self.selection,failed,preview["approval_sha256"])
        self.assertFalse(failed.exists())

    def test_sha256_repository_and_cli_correspondence(self):
        sha_repo=self.root/"sha256-repo"
        sha_repo.mkdir()
        try:
            self.git("init","-q","--object-format=sha256",repo=sha_repo)
        except subprocess.CalledProcessError:
            self.skipTest("installed Git lacks SHA-256 repository support")
        for key,value in (("user.name","Synthetic Fixture"),("user.email","fixture@example.invalid"),
                          ("commit.gpgsign","false"),("core.autocrlf","false")):
            self.git("config",key,value,repo=sha_repo)
        (sha_repo/"README.md").write_bytes(self.original)
        self.git("add","README.md",repo=sha_repo)
        self.git("commit","-qm","synthetic SHA-256",repo=sha_repo)
        commit=self.git("rev-parse","HEAD",repo=sha_repo).decode().strip()
        self.select(commit=commit,paths=["README.md"],git_dir=sha_repo/".git")
        def cli(*args):
            out=io.StringIO()
            with patch.object(sys,"argv",["remember",*args]),redirect_stdout(out),redirect_stderr(io.StringIO()):
                code=main()
            return code,json.loads(out.getvalue()) if out.getvalue() else None
        base=("--selection",str(self.selection),"--fixture-only")
        code,preview=cli("repo-collect-preview",*base)
        self.assertEqual(code,0)
        self.assertEqual(preview["document_receipts"][0]["object_format"],"sha256")
        expected=hashlib.sha256(f"blob {len(self.original)}\0".encode()+self.original).hexdigest()
        self.assertEqual(preview["document_receipts"][0]["blob"],expected)
        out=self.root/"catalog.json"
        self.assertEqual(cli("repo-collect",*base,"--out",str(out),"--approve-sha256",preview["approval_sha256"])[0],0)
        self.assertEqual(cli("repo-catalog-inspect","--catalog",str(out),"--fixture-only")[0],0)
        vault=Vault(self.root/"archive.sqlite","synthetic-collector-fixture-passphrase",create=True)
        raw=canonical([{"id":"c","messages":[{"id":"m","role":"user","content":"What if telescope mirror alignment?"}]}])
        _,digest=prepare(raw,"kimi","fixture","generic")
        vault.import_source(raw,provider="kimi",account="fixture",fmt="generic",approval=digest)
        mid=search(vault,"telescope")[0]["id"]
        with vault.snapshot() as view:
            result=reconnect(view,load_catalog(out),[mid])
        self.assertEqual(result["messages"][0]["candidates"][0]["commit_claim"],commit)
        self.assertEqual(result["messages"][0]["candidates"][0]["document_sha256"],sha(self.original))


if __name__=="__main__":
    unittest.main()
