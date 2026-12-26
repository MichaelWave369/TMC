"""Source-claimed date placement and bounded chronology; only invented fixtures."""
from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from app.remember.__main__ import main
from app.remember.capture import canonical, prepare
from app.remember.discovery import iterate, context_preview
from app.remember.report import render
from app.remember.timeline import interpret_timestamp, timeline
from app.remember.vault import Vault


class Records:
    def __init__(self, rows):
        self.rows = rows

    def records(self):
        yield from self.rows


def record(provider, cid, times, account="fixture", role="user", text="What if we build a synthetic optics test?"):
    return prepare(canonical([{"id": cid, "title": "INVENTED TITLE",
        "messages": [{"id": str(i), "role": role, "content": text, "timestamp": stamp}
                     for i, stamp in enumerate(times)]}]), provider, account, "generic")[0]


class TimelineTests(unittest.TestCase):
    def test_offset_instant_and_refusals(self):
        dt, basis = interpret_timestamp("2026-01-01T00:30:00+02:00", "generic")
        self.assertEqual(dt.isoformat(), "2025-12-31T22:30:00+00:00")
        self.assertEqual(basis, "explicit_offset")
        dt, basis = interpret_timestamp(1767225600, "chatgpt")
        self.assertEqual(dt.isoformat(), "2026-01-01T00:00:00+00:00")
        self.assertEqual(basis, "chatgpt_fixture_epoch_seconds")
        for value, fmt, reason in [
            (None, "generic", "missing"), (1767225600, "generic", "numeric_unit_unknown"),
            ("1767225600", "chatgpt", "unsupported_timestamp"),
            ("2026-01-01", "generic", "unsupported_timestamp"),
            ("2026-01-01T00:00:00", "claude", "unsupported_timestamp"),
            ("2026-01-01T00:00:00-00:00", "generic", "unknown_offset"),
            ("2026-01-01T00:00:00+01:60", "generic", "invalid_timestamp"),
            ("2026-02-30T00:00:00Z", "generic", "invalid_timestamp"),
            ("2026-01-01T00:00:60Z", "generic", "invalid_timestamp"),
            ("2026-01-01T00:00:00.1234567Z", "generic", "unsupported_timestamp"),
            (1767225600000, "chatgpt", "invalid_timestamp"),
            ("0001-01-01T00:00:00+01:00", "generic", "invalid_timestamp"),
        ]:
            with self.subTest(value=value, fmt=fmt):
                self.assertEqual(interpret_timestamp(value, fmt), (None, reason))

    def test_exact_chronology_ties_and_duplicates(self):
        times = ["2026-03-01T02:00:00+02:00", "2026-02-01T00:00:00Z",
                 "2026-03-01T00:00:00Z", None, 123, "2026-01-01T00:00:00Z",
                 "2026-03-01T00:00:00.001Z", "2026-03-01"]
        a = record("kimi", "a", times)
        b = record("grok", "b", times)
        vault = Records([("a", a), ("b", b), ("duplicate", a)])
        old = list(iterate(vault))
        expected = []
        unplaced = []
        for row in old:
            instant, _ = interpret_timestamp(row["timestamp"], "generic")
            (expected if instant else unplaced).append((instant, row["id"], row))
        for order in ("oldest", "newest"):
            for limit in (1, 3, 100):
                with self.subTest(order=order, limit=limit):
                    result = timeline(vault, "optics", limit, order=order, unplaced_limit=2)
                    # Stable tie ordering irrespective of direction.
                    expected.sort(key=lambda r: r[1])
                    expected.sort(key=lambda r: r[0], reverse=order == "newest")
                    self.assertEqual([r["id"] for r in result["dated"]], [r[1] for r in expected[:limit]])
                    self.assertEqual([r["id"] for r in result["unplaced"]],
                                     sorted(r[1] for r in unplaced)[:2])
                    self.assertEqual(result["counts"], {"matching_unique": 16, "dated_in_range": 10,
                        "dated_outside_range": 0, "unplaced": 6})
                    self.assertEqual(result["omitted"], {"dated": 10-min(limit,10), "unplaced": 4})
                    for row in result["dated"] + result["unplaced"]:
                        original = next(x for x in old if x["id"] == row["id"])
                        self.assertEqual(row["sources"], original["sources"])
                        self.assertEqual(row["timestamp"], original["timestamp"])
                        self.assertNotIn("text", row)
                        self.assertNotIn("title", row)
                        self.assertEqual(row["implementation_status"], "unknown")
                        self.assertEqual(row["authority"], "none")

    def test_utc_date_filters_role_scope_and_unplaced(self):
        a = record("kimi", "a", ["2026-01-01T00:30:00+02:00", "2026-01-01T00:30:00Z", None])
        b = record("claude", "b", ["2026-01-01T00:00:00Z"], role="assistant")
        c = record("kimi", "c", ["2026-01-01T00:00:00Z"], account="other", text="We decided synthetic optics.")
        vault = Records([("a", a), ("b", b), ("c", c)])
        result = timeline(vault, since="2026-01-01", until="2026-01-01")
        self.assertEqual(result["counts"], {"matching_unique": 3, "dated_in_range": 1,
                         "dated_outside_range": 1, "unplaced": 1})
        self.assertIsNone(result["unplaced"][0]["timestamp_utc"])
        self.assertEqual(timeline(vault, category="decision", account="other")["counts"]["matching_unique"], 1)
        self.assertEqual(timeline(vault, role=None, category="any")["counts"]["matching_unique"], 5)
        self.assertEqual(timeline(vault, provider="claude", role="assistant")["counts"]["matching_unique"], 1)
        self.assertEqual(timeline(vault, "absent")["counts"]["matching_unique"], 0)
        for kwargs in ({"since":"20260101"}, {"since":"2026-02-01","until":"2026-01-01"},
                       {"limit":0}, {"unplaced_limit":101}, {"role":"guessed"}, {"category":"guessed"},
                       {"order":"unsorted"}, {"provider":"guessed"}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                timeline(vault, **kwargs)

    def test_native_numeric_format_and_first_occurrence(self):
        raw = canonical([{"id":"c","title":"first","mapping":{"m":{"parent":None,
            "message":{"author":{"role":"user"},"content":{"parts":["What if synthetic optics?"]},
                       "create_time":1767225600}}}}])
        native, _ = prepare(raw, "chatgpt", "fixture", "chatgpt")
        generic, _ = prepare(canonical([{"id":"c","title":"second","messages":[{"id":"m",
             "role":"user","timestamp":1767225600,"content":"What if synthetic optics?"}]}]),
             "chatgpt", "fixture", "generic")
        v = Records([("native",native),("generic",generic)])
        result = timeline(v)
        self.assertEqual(len(result["dated"]),1)
        self.assertEqual(result["dated"][0]["timestamp_basis"],"chatgpt_fixture_epoch_seconds")
        self.assertEqual(len(result["dated"][0]["sources"]),2)
        result = timeline(Records([("generic",generic),("native",native)]))
        self.assertEqual(len(result["unplaced"]),1)
        self.assertEqual(result["unplaced"][0]["timestamp_basis"],"numeric_unit_unknown")
        self.assertEqual(len(result["unplaced"][0]["sources"]),2)

    def test_budgets_and_context(self):
        a = record("kimi","a",["2026-01-01T00:00:00Z",None])
        v = Records([("a",a),("duplicate",a)])
        with patch("app.remember.discovery.iterate", side_effect=AssertionError("unbounded helper")):
            result=timeline(v,limit=1,unplaced_limit=1)
            mid=result["dated"][0]["id"]
            packet,_=context_preview(v,[mid],recipient="Relay")
            self.assertEqual(packet["entries"][0]["sources"],result["dated"][0]["sources"])
        for name, limit in (("MAX_SCAN_OCCURRENCES",1),("MAX_UNIQUE_IDS",1),("MAX_SOURCE_REFS",1)):
            with patch("app.remember.discovery."+name,limit), self.assertRaises(ValueError):
                timeline(v,limit=1,unplaced_limit=1)

    def test_encrypted_cli_and_metadata_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"archive.sqlite"
            password="synthetic-timeline-fixture-passphrase"
            vault=Vault(path,password,create=True)
            raw=canonical([{"id":"c","title":"PRIVATE INVENTED TITLE","messages":[
                {"id":"1","role":"user","content":"What if synthetic optics secret marker?",
                 "timestamp":"2026-01-01T00:00:00Z"},
                {"id":"2","role":"user","content":"Need to test synthetic optics second marker",
                 "timestamp":"<script>unknown-fixture</script>"}]}])
            _,digest=prepare(raw,"kimi","fixture","generic")
            vault.import_source(raw,provider="kimi",account="fixture",fmt="generic",approval=digest)
            before=path.read_bytes()
            output=io.StringIO()
            with patch.object(sys,"argv",["remember","timeline","--vault",str(path),"--query","optics",
                                          "--since","2026-01-01","--until","2026-01-01"]), patch(
                    "getpass.getpass",return_value=password), redirect_stdout(output):
                self.assertEqual(main(),0)
            result=json.loads(output.getvalue())
            self.assertEqual(len(result["dated"]),1)
            self.assertEqual(len(result["unplaced"]),1)
            self.assertNotIn("secret marker",output.getvalue())
            board=render(vault,"optics")
            self.assertIn("Idea timeline",board)
            self.assertIn("1 of 1 dated",board)
            self.assertIn("1 of 1 unplaced",board)
            self.assertNotIn("unknown-fixture",board)
            self.assertNotIn("PRIVATE INVENTED TITLE",board)
            self.assertNotIn("secret marker",board)
            self.assertEqual(path.read_bytes(),before)
            self.assertEqual(vault.verify(),1)


if __name__ == "__main__":
    unittest.main()
