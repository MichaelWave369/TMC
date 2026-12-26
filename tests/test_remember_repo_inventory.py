"""Synthetic inventory planning; no real repository metadata or paths."""
import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from app.remember.capture import canonical, sha
from app.remember.repo_collect import load_selection, preview_collection, collect
from app.remember.repo_inventory import (INVENTORY_SCHEMA, BINDINGS_SCHEMA,
    inspect_inventory, preview_selection, build_selection, local_label)


class InventoryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.inv = self.root / "inventory.json"
        self.bind = self.root / "bindings.json"
        self.out = self.root / "selection.json"
        self.rows = [{"id": str(i+1), "repository": f"fixtures/Project{i+1:03}",
                      "visibility": "public" if i < 334 else "private",
                      "default_branch": "main", "archived": False} for i in range(369)]
        self.obj = {"schema": INVENTORY_SCHEMA, "owner": "fixtures",
                    "snapshot_date": "2026-12-25", "source": "synthetic_fixture",
                    "repositories": self.rows}
        self.bindings = [{"id": r["id"], "repository": r["repository"],
                          "git_dir": str(self.root / r["id"] / ".git"),
                          "commit": "a"*40, "paths": ["docs/README.md", "README.md"]}
                         for r in reversed(self.rows[:7])]
        self.write()

    def write(self):
        self.inv.write_bytes(canonical(self.obj))
        self.bind.write_bytes(canonical({"schema": BINDINGS_SCHEMA,
            "inventory_sha256": sha(self.inv.read_bytes()), "bindings": self.bindings}))

    def preview(self, **kwargs):
        return preview_selection(self.inv, self.bind, **kwargs)

    def build(self, approval, **kwargs):
        return build_selection(self.inv, self.bind, self.out, approval, **kwargs)

    def test_counts_and_deterministic_batch_without_git_or_repository_reads(self):
        with patch("subprocess.Popen", side_effect=AssertionError("Git started")):
            counts = inspect_inventory(self.inv)
            first = self.preview()
            third = self.preview(batch_index=3)
            result = self.build(first["approval_sha256"])
        self.assertEqual(counts["repositories"], 369)
        self.assertEqual(counts["visibility"], {"public": 334, "private": 35,
                                                "internal": 0, "unknown": 0})
        self.assertNotIn("Project", json.dumps(counts))
        self.assertEqual(first["bound_repositories"], 7)
        self.assertEqual(first["unbound_repositories"], 362)
        self.assertEqual(first["batch_count"], 3)
        self.assertEqual([r["repository"] for r in first["repositories"]],
                         [r["repository"] for r in self.rows[:3]])
        self.assertEqual(len(third["repositories"]), 1)
        self.assertEqual(first["selection_sha256"], sha(self.out.read_bytes()))
        self.assertEqual(result["authority"], "none")
        self.assertNotIn(str(self.root), json.dumps(first))
        self.assertEqual(json.loads(self.out.read_bytes())["repositories"][0]["paths"],
                         ["README.md", "docs/README.md"])
        self.assertFalse((self.root / "1").exists())
        if os.name != "nt":
            self.assertEqual(self.out.stat().st_mode & 0o777, 0o600)

    def test_approval_binds_metadata_bytes_and_scope(self):
        p = self.preview()
        for scope in ({"batch_index": 2}, {"batch_size": 2}, {"include_private": True}):
            with self.subTest(scope=scope), self.assertRaises(ValueError):
                self.build(p["approval_sha256"], **scope)
        self.assertFalse(self.out.exists())
        raw = self.bind.read_bytes()
        self.bind.write_bytes(raw+b"\n")
        with self.assertRaises(ValueError):
            self.build(p["approval_sha256"])
        self.bind.write_bytes(raw)
        self.inv.write_bytes(self.inv.read_bytes()+b"\n")
        with self.assertRaises(ValueError):
            self.build(p["approval_sha256"])
        self.write()
        self.build(p["approval_sha256"])
        before = self.out.read_bytes()
        with self.assertRaises(FileExistsError):
            self.build(p["approval_sha256"])
        self.assertEqual(self.out.read_bytes(), before)

    def test_visibility_and_archived_gate(self):
        self.rows[0]["visibility"] = "private"
        self.write()
        with self.assertRaises(ValueError):
            self.preview()
        self.assertTrue(self.preview(include_private=True)["include_private"])
        self.rows[0]["archived"] = True
        self.write()
        with self.assertRaises(ValueError):
            self.preview(include_private=True)

    def test_bad_inventory_identities_and_schema(self):
        original = copy.deepcopy(self.obj)
        for k, v in (("id", "2"), ("id", 10), ("repository", "fixtures/project002"),
                     ("repository", "other/Project001"), ("archived", 0),
                     ("visibility", "secret"), ("default_branch", "bad\nbranch")):
            with self.subTest(key=k, value=v):
                self.obj = copy.deepcopy(original)
                self.obj["repositories"][0][k] = v
                self.write()
                with self.assertRaises(ValueError):
                    inspect_inventory(self.inv)
        self.obj = original
        self.obj["snapshot_date"] = "2026-02-30"
        self.write()
        with self.assertRaises(ValueError):
            inspect_inventory(self.inv)
        self.inv.write_bytes(b'{"schema":1,"schema":2}')
        with self.assertRaises(ValueError):
            inspect_inventory(self.inv)

    def test_bad_bindings_and_batch_limits(self):
        baseline = copy.deepcopy(self.bindings)
        for k, v in (("id", "1"), ("repository", "fixtures/NoSuchRepo"),
                     ("commit", "HEAD"), ("paths", ["../private"]),
                     ("paths", ["README.md"]*2), ("paths", [f"file{i}" for i in range(10)]),
                     ("git_dir", baseline[1]["git_dir"]), ("git_dir", "C:relative")):
            with self.subTest(key=k, value=v):
                self.bindings = copy.deepcopy(baseline)
                self.bindings[0][k] = v
                self.write()
                with self.assertRaises(ValueError):
                    self.preview()
        self.bindings = baseline
        self.write()
        for scope in ({"batch_size": 10}, {"batch_index": 4}, {"batch_index": 0}):
            with self.subTest(scope=scope), self.assertRaises(ValueError):
                self.preview(**scope)

    def test_path_labels_and_bound_output_guard(self):
        for good in (r"D:\WaveLab\Example\.git", "/tmp/example/.git"):
            self.assertTrue(local_label(good).is_absolute())
        for bad in (r"C:relative", r"\\server\share\.git", r"D:\x\..\y",
                    r"D:\device:stream", "/tmp/../example", "//server/share", "/"):
            with self.subTest(path=bad), self.assertRaises(ValueError):
                local_label(bad)
        # The last binding is NOT in batch one; protect its root anyway.
        root = Path(self.bindings[0]["git_dir"]).parent
        root.mkdir()
        self.out = root/"selection.json"
        with self.assertRaises(ValueError):
            self.build(self.preview()["approval_sha256"])
        self.assertFalse(self.out.exists())

    @unittest.skipUnless(shutil.which("git"), "local Git runner unavailable")
    def test_planner_to_real_synthetic_git_collector(self):
        self.bindings = self.bindings[-1:]
        binding = self.bindings[0]
        repo = Path(binding["git_dir"]).parent
        repo.mkdir()
        env = {k:v for k,v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0")
        def git(*args):
            return subprocess.run([shutil.which("git"), "-C", str(repo), *args],
                                  env=env, check=True, capture_output=True, timeout=15).stdout
        git("init", "-q")
        git("config", "user.name", "Fixture")
        git("config", "user.email", "fixture@example.invalid")
        git("config", "commit.gpgsign", "false")
        git("config", "core.autocrlf", "false")
        (repo/"README.md").write_bytes(b"Invented telescope alignment\n")
        git("add", "README.md")
        git("commit", "-qm", "synthetic")
        binding["commit"] = git("rev-parse", "HEAD").decode().strip()
        binding["paths"] = ["README.md"]
        self.write()
        self.build(self.preview()["approval_sha256"])
        selection, _ = load_selection(self.out)
        self.assertEqual(selection[0].commit, binding["commit"])
        receipt = preview_collection(self.out)
        catalog = self.root/"catalog.json"
        collect(self.out, catalog, receipt["approval_sha256"])
        self.assertEqual(json.loads(catalog.read_bytes())["documents"][0]["content"],
                         "Invented telescope alignment\n")


if __name__ == "__main__":
    unittest.main()
