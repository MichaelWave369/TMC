"""Invented repository documents, independent lexical parity and encrypted archive integration."""
from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from unittest.mock import patch

from app.remember.__main__ import main
from app.remember.capture import canonical, prepare, sha
from app.remember.discovery import search, context_preview
from app.remember.reconnect import (CATALOG_SCHEMA, best_matches, clue_terms, inspect_catalog,
                                    load_catalog, parse_catalog, reconnect)
from app.remember.report import render
from app.remember.review_queue import apply_queue, load, preview_queue
from app.remember.vault import Vault


def doc(repo, content, path="README.md", commit="1"*40):
    return {"repository":repo,"commit":commit,"path":path,
            "content":content,"content_sha256":sha(content.encode())}


def raw_catalog(rows):
    return canonical({"schema":CATALOG_SCHEMA,"documents":rows})


class ReconnectTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.password="synthetic-reconnect-fixture-passphrase"
        self.vault=Vault(self.root/"archive.sqlite",self.password,create=True)
        self.batch=self.import_fixture("FIRST INVENTED TITLE")
        self.mid=search(self.vault,"telescope")[0]["id"]
        self.rows=[doc("fixtures/OpticsBench","Intro\r\nOpticsBench telescope mirror alignment\r\nPRIVATE REPO CONTENT marker"),
                   doc("fixtures/OpticsBench","telescope mirror alignment calibration optics\n",path="docs/a.md"),
                   doc("fixtures/MirrorLab","telescope mirror calibration\noptical alignment\n"),
                   doc("fixtures/OneWord","mirror\n"),
                   doc("fixtures/Unrelated","synthetic test project need idea\n")]
        self.raw=raw_catalog(self.rows)
        self.catalog=parse_catalog(self.raw)

    def import_fixture(self,title):
        raw=canonical([{"id":"c","title":title,"messages":[{"id":"m","role":"user",
            "content":"What if OpticsBench telescope mirror alignment calibration? PRIVATE MESSAGE MARKER"}]}])
        _,digest=prepare(raw,"kimi","fixture","generic")
        return self.vault.import_source(raw,provider="kimi",account="fixture",fmt="generic",
                                        approval=digest)["batch_id"]

    def create_queue(self,action,prior=None,name="q.bin"):
        p=preview_queue(self.vault,prior,self.mid,action)
        out=self.root/name
        apply_queue(self.vault,prior,out,self.mid,action,p["approval_sha256"])
        return out

    def test_exact_rank_line_hash_and_source_evidence(self):
        with self.vault.snapshot() as view:
            result=reconnect(view,self.catalog,[self.mid],limit=1)
        m=result["messages"][0]
        self.assertEqual(m["matching_repositories"],2)
        self.assertEqual(m["omitted"],1)
        edge=m["candidates"][0]
        self.assertEqual(edge["repository"],"fixtures/OpticsBench")
        self.assertEqual(edge["path"],"README.md")
        # Tie: both OpticsBench lines have four overlaps, uppercase README sorts before docs.
        self.assertEqual(edge["line_number"],2)
        self.assertEqual(edge["line_sha256"],sha(b"OpticsBench telescope mirror alignment\r\n"))
        self.assertEqual(edge["document_sha256"],self.rows[0]["content_sha256"])
        self.assertEqual(edge["commit_claim"],"1"*40)
        self.assertEqual(edge["status"],"candidate_correspondence_not_verified")
        self.assertEqual(edge["implementation_status"],"unknown")
        self.assertEqual(result["catalog"]["catalog_sha256"],sha(self.raw))
        packet,_=context_preview(self.vault,[self.mid],recipient="Relay")
        self.assertEqual(m["message_evidence"]["sources"],packet["entries"][0]["sources"])
        self.assertNotIn("PRIVATE MESSAGE MARKER",json.dumps(result))
        self.assertNotIn("PRIVATE REPO CONTENT",json.dumps(result))
        self.assertNotIn("FIRST INVENTED TITLE",json.dumps(result))

    def test_369_repository_capacity_and_reference_parity(self):
        rows=[doc("fixture-labs/Repo"+str(i).zfill(3),
                  ("telescope mirror alignment "+str(i)+"\n") if i%2 else "garden plants water\n")
              for i in range(369)]
        catalog=parse_catalog(raw_catalog(rows))
        self.assertEqual(inspect_catalog(catalog)["repositories"],369)
        terms=clue_terms("What if telescope mirror alignment")
        # Independent materialized reference for the simple homogeneous fixture.
        expected=sorted(row["repository"] for i,row in enumerate(rows) if i%2)
        matches,count=best_matches(terms,catalog,9)
        self.assertEqual(count,len(expected))
        self.assertEqual([x["repository"] for x in matches],expected[:9])
        self.assertTrue(all(x["shared_term_count"]==3 for x in matches))
        reordered=parse_catalog(raw_catalog(list(reversed(rows))))
        self.assertEqual(best_matches(terms,reordered,9),(matches,count))

    def test_catalog_validation_and_refusals(self):
        good=self.rows[0]
        for altered in [dict(good,content_sha256="0"*64),dict(good,commit="main"),
                        dict(good,path="../README.md"),dict(good,path="C:/data"),
                        dict(good,path="/README.md"),dict(good,path="x\\a"),
                        dict(good,repository="https://example.invalid/repo"),dict(good,extra=1),
                        dict(good,content="\0")]:
            with self.subTest(altered=list(altered)),self.assertRaises(ValueError):
                parse_catalog(raw_catalog([altered]))
        for rows in [[good,good],[good,dict(good,path="other.md",commit="2"*40)],
                     [good,dict(good,path="other.md",repository="FIXTURES/opticsbench")],[]]:
            with self.assertRaises(ValueError):
                parse_catalog(raw_catalog(rows))
        with self.assertRaises(ValueError):
            parse_catalog(b'{"schema":"phi.remember.repository-catalog.v1","schema":"x","documents":[]}')
        with self.assertRaises(ValueError):
            parse_catalog(raw_catalog([doc("fixtures/a","x"*4097)]))
        for name,value in [("MAX_CATALOG_BYTES",1),("MAX_DOC_BYTES",1),("MAX_DOCS",1),
                           ("MAX_LINES",1),("MAX_REPOSITORIES",1)]:
            with patch("app.remember.reconnect."+name,value), self.assertRaises(ValueError):
                parse_catalog(self.raw)

    def test_queue_selection_and_stale_source(self):
        first=self.create_queue("shortlist")
        queue=load(self.vault,first)
        with self.vault.snapshot() as view:
            self.assertEqual(reconnect(view,self.catalog,queue=queue)["messages"][0]["matching_repositories"],2)
            with self.assertRaises(ValueError):
                reconnect(view,self.catalog,["f"*64],queue=queue)
        dismissed=self.create_queue("dismiss",first,"q2.bin")
        with self.vault.snapshot() as view:
            self.assertEqual(reconnect(view,self.catalog,queue=load(self.vault,dismissed))["messages"],[])
        duplicate=self.import_fixture("SECOND INVENTED TITLE")
        with self.vault.snapshot() as view:
            stale=reconnect(view,self.catalog,queue=queue)["messages"][0]
        self.assertEqual(stale["status"],"queue_source_set_changed")
        self.assertEqual(stale["candidates"],[])
        self.vault.delete(self.batch,self.batch)
        self.vault.delete(duplicate,duplicate)
        with self.vault.snapshot() as view:
            missing=reconnect(view,self.catalog,queue=queue)["messages"][0]
        self.assertEqual(missing["status"],"source_unavailable")
        self.assertEqual(missing["candidates"],[])

    def test_selection_limits_duplicate_refs_and_no_materialization(self):
        self.import_fixture("DUPLICATE INVENTED TITLE")
        with self.vault.snapshot() as view:
            with patch("app.remember.discovery.iterate",side_effect=AssertionError("materialization")):
                result=reconnect(view,self.catalog,[self.mid])
            self.assertEqual(len(result["messages"][0]["message_evidence"]["sources"]),2)
            for ids in ([],[self.mid]*2,["bad"],[format(i,"064x") for i in range(10)]):
                with self.assertRaises(ValueError):
                    reconnect(view,self.catalog,ids)
            with self.assertRaises(ValueError):
                reconnect(view,self.catalog,[self.mid],limit=21)
        with patch("app.remember.discovery.MAX_SOURCE_REFS",1),self.vault.snapshot() as view:
            with self.assertRaises(ValueError):
                reconnect(view,self.catalog,[self.mid])

    def test_cli_and_optional_snapshot_report(self):
        file=self.root/"catalog.json"
        file.write_bytes(self.raw)
        queue=self.create_queue("revisit")
        before=self.vault.path.read_bytes()
        prior=queue.read_bytes()
        def cli(*args):
            out=io.StringIO()
            with patch.object(sys,"argv",["remember",*args]), patch("getpass.getpass",return_value=self.password), redirect_stdout(out), redirect_stderr(io.StringIO()):
                code=main()
            return code,json.loads(out.getvalue()) if out.getvalue() else None
        self.assertEqual(cli("repo-catalog-inspect","--catalog",str(file),"--fixture-only")[1]["repositories"],4)
        base=("--vault",str(self.vault.path))
        code,result=cli("reconnect",*base,"--catalog",str(file),"--queue",str(queue),"--fixture-only")
        self.assertEqual(code,0)
        self.assertEqual(result["messages"][0]["matching_repositories"],2)
        report=self.root/"board.html"
        self.assertEqual(cli("report",*base,"--query","telescope","--queue",str(queue),
                             "--catalog",str(file),"--fixture-only","--out",str(report))[0],0)
        html=report.read_text()
        self.assertIn("Repository correspondence",html)
        self.assertIn("fixtures/OpticsBench",html)
        self.assertNotIn("PRIVATE REPO CONTENT",html)
        self.assertNotIn("PRIVATE MESSAGE MARKER",html)
        self.assertNotIn("Repository correspondence",render(self.vault,"telescope"))
        refused=self.root/"refused.html"
        self.assertEqual(cli("report",*base,"--query","telescope","--catalog",str(file),
                             "--out",str(refused))[0],2)
        self.assertFalse(refused.exists())
        self.assertEqual(self.vault.path.read_bytes(),before)
        self.assertEqual(queue.read_bytes(),prior)
        self.assertEqual(file.read_bytes(),self.raw)
        self.assertEqual(self.vault.verify(),1)


if __name__=="__main__":
    unittest.main()
