"""Fixture-only static graph, anchor navigation and export qualification."""
import contextlib
from html.parser import HTMLParser
import io
import json
import unittest
from unittest.mock import patch

from app.remember import capture, constellation, convergence
import test_remember_convergence as fixtures


class Markup(HTMLParser):
    def __init__(self, raw):
        super().__init__()
        self.tags = []
        self.feed(raw)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


class ConstellationTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.ConvergenceTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.out = self.fixture.root / "constellation.html"

    def scope(self, *keys):
        return self.fixture.scope(*keys)

    def generate(self, *keys):
        scope = self.scope(*keys)
        plan = convergence.preview(*scope)
        receipt = constellation.report(*scope, self.out, plan["approval_sha256"])
        raw = self.out.read_bytes()
        self.assertEqual(receipt["report_sha256"], capture.sha(raw))
        return plan, raw.decode("utf-8")

    def test_direct_edges_only_and_anchor_targets(self):
        plan, html = self.generate("a", "b", "c", "d")
        labels = {n["message_id"]: str(i) for i, n in enumerate(plan["nodes"], 1)}
        tags = Markup(html).tags
        lines = {(a["data-a"], a["data-b"]) for t, a in tags if t == "span" and a.get("class") == "edge"}
        expected = {(labels[e["a"]], labels[e["b"]]) for e in plan["edges"]}
        self.assertEqual(lines, expected)
        self.assertEqual(len(lines), 2)
        self.assertIn("1 unlinked pairs", html)
        self.assertIn("Connected neighborhood, not equivalence.", html)
        ids = [a["id"] for _, a in tags if "id" in a]
        self.assertEqual(len(ids), len(set(ids)))
        for tag, attrs in tags:
            if "href" in attrs:
                self.assertEqual(tag, "a")
                self.assertTrue(attrs["href"].startswith("#"))
                self.assertIn(attrs["href"][1:], ids)
        stars = [a for t, a in tags if t == "a" and a.get("class") == "star"]
        self.assertEqual(len(stars), 3)
        self.assertNotIn("#node-" + labels[self.fixture.ids["d"]], [a["href"] for a in stars])
        self.assertIn("Isolated ideas", html)

    def test_static_private_evidence_and_no_active_content(self):
        plan, html = self.generate("a", "b", "c")
        self.assertIn("default-src 'none'", html)
        self.assertNotIn("telescope", html)
        self.assertNotIn("PRIVATE_TITLE", html)
        self.assertNotIn("greenhouse", html)
        self.assertIn(plan["approval_sha256"], html)
        self.assertIn(plan["queue_ciphertext_sha256"], html)
        for node in plan["nodes"]:
            self.assertIn(node["message_id"], html)
            for ref in node["message_evidence"]["sources"]:
                self.assertIn(ref["source_sha256"], html)
        tags = Markup(html).tags
        self.assertFalse({tag for tag, _ in tags} & {"script", "iframe", "img", "form", "link", "object", "svg"})
        self.assertTrue(all(not any(key.startswith("on") or key == "src" for key in attrs)
                            for _, attrs in tags))

    def test_no_links_and_same_provider(self):
        plan, html = self.generate("a", "same", "d")
        self.assertEqual(plan["edges"], [])
        self.assertIn("No direct links in this selection.", html)
        self.assertNotIn('class="star"', html)
        self.assertIn("Isolated ideas", html)

    def test_held_and_approval_refusals(self):
        scope = self.scope("a", "b", "nonuser")
        plan = convergence.preview(*scope)
        with self.assertRaises(ValueError):
            constellation.report(*scope, self.out, plan["approval_sha256"])
        scope = self.scope("a", "b", "c")
        plan = convergence.preview(*scope)
        with self.assertRaises(ValueError):
            constellation.report(*scope, self.out, "0"*64)
        with self.assertRaises(ValueError):
            constellation.report(*self.scope("a", "b"), self.out, plan["approval_sha256"])
        self.fixture.insert("kimi", "CHANGED_TITLE")
        with self.assertRaises(ValueError):
            constellation.report(*scope, self.out, plan["approval_sha256"])
        self.assertFalse(self.out.exists())

    def test_exclusive_readonly_and_deterministic_render(self):
        paths = [self.fixture.vault.path, self.fixture.queue]
        before = [p.read_bytes() for p in paths]
        plan, html = self.generate("c", "b", "a")
        self.assertEqual(html, constellation.render(convergence.preview(*self.scope("a", "b", "c"))))
        with self.assertRaises(ValueError):
            constellation.report(*self.scope("a", "b", "c"), self.out, plan["approval_sha256"])
        self.assertEqual(self.out.read_bytes(), html.encode("utf-8"))
        self.assertEqual([p.read_bytes() for p in paths], before)

    def test_cli_fixture_guard_and_receipt(self):
        from app.remember.__main__ import arguments, main
        fx = self.fixture
        scope = self.scope("a", "b")
        plan = convergence.preview(*scope)
        args = ["remember", "constellation-report", "--vault", str(fx.vault.path),
                "--queue", str(fx.queue), "--expected-queue-sha256", fx.pin,
                "--message-id", fx.ids["a"], "--message-id", fx.ids["b"],
                "--out", str(self.out), "--approve-sha256", plan["approval_sha256"]]
        with patch("sys.argv", args), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            arguments()
        with patch("sys.argv", args+["--fixture-only"]), patch("getpass.getpass", return_value=fx.pw), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(), 0)
        self.assertNotIn(str(self.out), out.getvalue())
        self.assertEqual(json.loads(out.getvalue())["report_sha256"], capture.sha(self.out.read_bytes()))
