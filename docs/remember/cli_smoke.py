"""End-to-end smoke against invented fixtures only. Run from TMC root."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path


def main():
    with tempfile.TemporaryDirectory() as d:
        vault = str(Path(d) / "archive.sqlite3")
        fixture = "docs/remember/fixtures/generic.json"
        fixture2 = "docs/remember/fixtures/generic-alternative.json"
        pw = "synthetic-fixture-passphrase"  # test data only, not a real credential

        def run(args, inp=pw + "\n"):
            p = subprocess.run([sys.executable, "-m", "app.remember", *args],
                               input=inp, text=True, capture_output=True)
            if p.returncode != 0:
                raise RuntimeError((args[0], p.returncode, p.stderr))
            return json.loads(p.stdout)

        assert run(["init", "--vault", vault], inp=pw + "\n" + pw + "\n")["status"] == "initialized"
        for f, provider in [(fixture, "kimi"), (fixture2, "grok")]:
            args = [f, "--provider", provider, "--account", "fixture", "--format", "generic"]
            preview = run(["preview", *args])
            result = run(["import", *args, "--vault", vault, "--fixture-only",
                          "--approve-sha256", preview["approval_sha256"]])
            assert result["status"] == "imported"
        batch = run(["list", "--vault", vault])[0]["batch_id"]
        assert run(["verify", "--vault", vault])["batches"] == 2
        seeds = run(["seeds", "--vault", vault, "--query", "optical"])
        assert seeds and not any("text" in row for row in seeds)
        assert run(["connections", "--vault", vault, "--query", "optical"])
        report = Path(d) / "observatory.html"
        assert run(["report", "--vault", vault, "--query", "optical", "--out", str(report)])["status"] == "private_metadata_report_created"
        assert report.is_file() and "ΦRemember369 Observatory" in report.read_text(encoding="utf-8")
        args = ["context", "--recipient", "Vessie", "--message-id", seeds[0]["id"], "--vault", vault]
        digest = run(args)["approval_sha256"]
        assert run(args + ["--show-text", "--approve-sha256", digest])["authority"] == "none"
        source = Path(d) / "restored.json"
        assert run(["restore-source", "--vault", vault, "--batch-id", batch, "--approve-batch-id", batch,
                    "--out", str(source)])["status"] == "private_plaintext_source_restored"
        assert source.read_bytes() in (Path(fixture).read_bytes(), Path(fixture2).read_bytes())
        assert run(["delete", "--vault", vault, "--batch-id", batch, "--approve-batch-id", batch])["deleted"]
        assert run(["verify", "--vault", vault])["batches"] == 1
        print("PASS: CLI two-provider import, rediscovery, report, context, exact restore, delete, verify; synthetic only.")


if __name__ == "__main__":
    main()
