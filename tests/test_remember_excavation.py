"""Synthetic qualification for bounded lexical retrieval and snapshot consistency."""
from __future__ import annotations

import sqlite3
import io
import json
import sys
from contextlib import redirect_stdout
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.remember.__main__ import main
from app.remember.capture import canonical, prepare, sha
from app.remember.discovery import (classify, connections, context_preview, iterate,
                                     search, terms)
from app.remember.report import render
from app.remember.vault import Vault


def record(provider, account, cid, title, messages):
    rows = [{"id":cid,"title":title,"messages":messages}]
    return prepare(canonical(rows),provider,account,"generic")[0]


class Records:
    def __init__(self, records):
        self.items=records

    def records(self):
        yield from self.items


def reference(vault, query, limit, *, provider=None, account=None, include_text=False, seeds=False,
              role=None,category=None):
    """Old full materialization + sort semantics, plus new explicit filters."""
    q=terms(query)
    out=[]
    for item in iterate(vault):
        if provider and item["provider"]!=provider or account and item["account"]!=account:
            continue
        if role and item["role"]!=role:
            continue
        cats=classify(item["text"])
        if category and category not in cats:
            continue
        overlap=len(q & terms(item["text"]+" "+item["title"]))
        if q and not overlap:
            continue
        if seeds and not ({"idea","unresolved","goal"}&set(cats)):
            continue
        score=(overlap/len(q) if q else 0)+(0.25*len({"idea","unresolved","goal"}&set(cats)) if seeds else 0)
        row={k:v for k,v in item.items() if k not in ("text","title")}
        row.update(score=round(score,6),categories=cats,implementation_status="unknown",ranking="lexical_clue_v1")
        if include_text:
            row.update(title=item["title"],text=item["text"])
        out.append(row)
    return sorted(out,key=lambda r:(-r["score"],r["id"]))[:limit]


class ExcavationTests(unittest.TestCase):
    def setUp(self):
        self.rows=[]
        for n in range(35):
            provider=("meta","grok","chatgpt")[n%3]
            account="fixture-a" if n%2 else "fixture-b"
            cid=f"c{n}"
            messages=[
                {"id":"m1","role":"user","content":f"What if we build an invented telescope optics benchmark {n}?"},
                {"id":"m2","role":"assistant","content":"We should test synthetic alignment, objective optics." if n%3 else "Invented alternative discussion."}]
            self.rows.append((f"batch-{n:03}",record(provider,account,cid,"Invented fixture",messages)))
        self.rows.append(("batch-z-duplicate",self.rows[0][1]))
        self.v=Records(self.rows)

    def test_exact_top_k_equivalence_and_filters(self):
        for query,limit,kwargs in [
            ("telescope optics",1,{}),("optics",7,{"include_text":True}),
            ("",3,{"seeds":True}),("optics",100,{"seeds":True,"provider":"meta"}),
            ("",20,{"seeds":True,"role":"user","category":"idea"}),
            ("optics",4,{"account":"fixture-a","role":"assistant","category":"unresolved"})]:
            with self.subTest(query=query,limit=limit,kwargs=kwargs):
                self.assertEqual(search(self.v,query,limit,**kwargs),reference(self.v,query,limit,**kwargs))
        self.assertEqual(search(self.v,"optics",role="human"),search(self.v,"optics",role="user"))
        with self.assertRaises(ValueError):
            search(self.v,"optics",role="guessed")
        with self.assertRaises(ValueError):
            search(self.v,"optics",category="guessed")

    def test_first_title_semantics_and_duplicates_preserved(self):
        messages=[{"id":"m","role":"user","content":"What if we compare synthetic lenses?"}]
        first=record("meta","fixture","same","Unrelated first title",messages)
        second=record("meta","fixture","same","telescope second title",messages)
        v=Records([("first",first),("second",second)])
        self.assertEqual(search(v,"telescope"),[])
        result=search(v,"lenses",limit=1,include_text=True)[0]
        self.assertEqual(result["title"],"Unrelated first title")
        self.assertEqual([s["batch_id"] for s in result["sources"]],["first","second"])
        # Changed message text is a distinct revision, not merged.
        revision=record("meta","fixture","same","Unrelated first title",
                        [{"id":"m","role":"user","content":"What if we compare synthetic lenses again?"}])
        self.assertEqual(len(search(Records([("first",first),("revision",revision)]),"lenses")),2)

    def test_context_targeted_and_connections_match_reference(self):
        results=reference(self.v,"optics",limit=20,include_text=True)
        ids=[r["id"] for r in results[:3]][::-1]
        packet,digest=context_preview(self.v,ids,recipient="Vessie")
        self.assertEqual([e["id"] for e in packet["entries"]],ids)
        self.assertEqual(digest,sha(canonical(packet)))
        for e in packet["entries"]:
            original=next(r for r in results if r["id"]==e["id"])
            self.assertEqual(e["excerpt"],original["text"])
            self.assertEqual(e["sources"],original["sources"])
        matches=reference(self.v,"optics",limit=20,include_text=True)
        edges=[]
        q=terms("optics")
        for i,a in enumerate(matches):
            for b in matches[i+1:]:
                shared=(terms(a["text"])&terms(b["text"]))-q
                if a["provider"]!=b["provider"] and shared:
                    edges.append({"a":a["id"],"b":b["id"],"a_sources":a["sources"],"b_sources":b["sources"],
                                  "shared_term_count":len(shared),"status":"candidate_relation_not_verified","authority":"none"})
        self.assertEqual(connections(self.v,"optics",5),sorted(edges,key=lambda e:(-e["shared_term_count"],e["a"],e["b"]))[:5])
        with self.assertRaises(ValueError):
            context_preview(self.v,["missing"],recipient="Vessie")

    def test_bounds_fail_without_partial_clues_and_no_legacy_materialization(self):
        with patch("app.remember.discovery.iterate",side_effect=AssertionError("unbounded helper used")):
            result=search(self.v,"optics",limit=1)
            self.assertEqual(len(result),1)
            context_preview(self.v,[result[0]["id"]],recipient="Relay")
            self.assertTrue(connections(self.v,"optics",2))
        with patch("app.remember.discovery.MAX_UNIQUE_IDS",2),self.assertRaises(ValueError):
            search(self.v,"optics",limit=1)
        with patch("app.remember.discovery.MAX_SCAN_OCCURRENCES",2):
            with self.assertRaises(ValueError):
                search(self.v,"optics")
            with self.assertRaises(ValueError):
                context_preview(self.v,[result[0]["id"]],recipient="Relay")
        dupe=Records([("first",self.rows[0][1]),("second",self.rows[0][1])])
        with patch("app.remember.discovery.MAX_SOURCE_REFS",1),self.assertRaises(ValueError):
            search(dupe,"optics",limit=1)

    def test_snapshot_repeatable_and_report_metadata_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"archive.sqlite"
            v=Vault(path,"synthetic-excavation-fixture-passphrase",create=True)
            # WAL for this concurrent-writer test only; not a candidate journal-mode change.
            with sqlite3.connect(path) as db:
                db.execute("PRAGMA journal_mode=WAL")
            def store(n):
                raw=canonical([{"id":str(n),"messages":[{"id":"m","role":"user","content":"What if synthetic telescope "+str(n)}]}])
                _,digest=prepare(raw,"meta","fixture","generic")
                return v.import_source(raw,provider="meta",account="fixture",fmt="generic",approval=digest)
            store(1)
            with v.snapshot() as snap:
                self.assertEqual(len(list(snap.records())),1)
                store(2)
                self.assertEqual(len(list(snap.records())),1)
                self.assertEqual(len(search(snap,"telescope")),1)
            self.assertEqual(len(search(v,"telescope")),2)
            output=io.StringIO()
            with patch.object(sys,"argv",["remember","seeds","--vault",str(path),"--role","user",
                                          "--category","idea"]), patch(
                    "getpass.getpass",return_value="synthetic-excavation-fixture-passphrase"), redirect_stdout(output):
                self.assertEqual(main(),0)
            rows=json.loads(output.getvalue())
            self.assertEqual(len(rows),2)
            self.assertTrue(all(r["role"]=="user" and "idea" in r["categories"]
                                and "text" not in r for r in rows))
            board=render(v,"telescope")
            self.assertNotIn("What if synthetic telescope",board)
            self.assertIn("Implementation status: unknown",board)
            self.assertEqual(v.verify(),2)


if __name__=="__main__":
    unittest.main()
