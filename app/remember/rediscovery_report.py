"""Static, offline rediscovery view of one fixture feed; no review authority."""
from __future__ import annotations

from . import capture, integrity, rediscovery
from .pilot import fresh_file
from .report import esc


def clue_card(clue, excerpts):
    sources = "".join(
        "<li><code>" + esc(capture.canonical(ref).decode("utf-8")) + "</code></li>"
        for ref in clue["sources"])
    preview = ""
    if excerpts:
        preview = ("<blockquote>" + esc(clue["excerpt"]) + "</blockquote>" +
                   ("<p>Excerpt truncated.</p>" if clue["excerpt_truncated"] else ""))
    return ("<article><h4>" + esc(", ".join(clue["categories"])) + "</h4>"
            "<p>" + esc(clue["timestamp_utc"] or "Unplaced: " + clue["timestamp_basis"]) +
            "</p><p>Implementation: unknown · " + esc(clue["review_status"]) + "</p>" +
            preview + "<details><summary>Source evidence</summary><p>Message ID: <code>" +
            esc(clue["id"]) + "</code></p><p>Text SHA-256: <code>" +
            esc(clue["text_sha256"]) + "</code></p><ul>" + sources + "</ul></details></article>")


def render(result):
    """Only called with the internally generated feed, never arbitrary HTML."""
    excerpts = result["include_excerpts"]
    sections = []
    nav = []
    for index, provider in enumerate(result["providers"]):
        ident = "provider-" + str(index)
        nav.append('<a href="#' + ident + '">' + esc(provider["provider"]) + "</a>")
        counts = provider["counts"]
        lanes = []
        for key, heading in (("dated", "Dated · oldest first"), ("unplaced", "Undated · not chronological")):
            cards = "".join(clue_card(clue, excerpts) for clue in provider[key])
            lanes.append("<div><h3>" + heading + "</h3><p>" + esc(len(provider[key])) +
                         " shown · " + esc(provider["omitted"][key]) + " omitted by lane cap</p>" +
                         (cards or "<p>No eligible clues in this lane.</p>") + "</div>")
        sections.append('<section id="' + ident + '"><h2>' + esc(provider["provider"]) +
                        "</h2><p>" + esc(counts["matching_unique"]) + " matching unique · " +
                        esc(counts["excluded_by_queue"]) + " excluded by selected queue</p>" +
                        '<div class="lanes">' + "".join(lanes) + "</div></section>")
    queue = ("<p>Selected queue revision " + esc(result["queue_revision"]) +
             " · operator selected, not independently verified as latest.</p>"
             "<p>Queue ciphertext SHA-256: <code>" + esc(result["queue_ciphertext_sha256"]) +
             "</code></p>" if result["queue_ciphertext_sha256"] else
             "<p>No queue selected. Review status is unknown.</p>")
    privacy = ("Private plaintext excerpts explicitly enabled (up to 240 characters per clue)."
               if excerpts else "Metadata only; transcript excerpts not included.")
    return """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ΦRemember369 · Rediscovery</title><style>
:root{color-scheme:dark}*{box-sizing:border-box}body{margin:0;background:#101722;color:#e5edf6;font:16px/1.55 system-ui}
main{max-width:1160px;margin:auto;padding:32px 20px}h1{font-size:2rem;letter-spacing:-.03em;margin:0}h2{color:#a9e2df;text-transform:capitalize;margin:0}h3{font-size:1.05rem}h4{margin:0;color:#d0e6f1}
p{margin:8px 0}nav{display:flex;flex-wrap:wrap;gap:12px;margin:20px 0}a{color:#a9e2df}section,article{border:1px solid #354657;border-radius:12px;padding:16px;background:#172332;margin:16px 0}article{background:#101b29}
.lanes{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:16px}code{font-size:.78rem;overflow-wrap:anywhere;color:#a6d9eb}ul{padding-left:20px}blockquote{margin:12px 0;border-left:3px solid #87d8d0;padding-left:12px;white-space:pre-wrap;overflow-wrap:anywhere}summary{cursor:pointer;color:#a9e2df}
@media(max-width:720px){.lanes{grid-template-columns:1fr}main{padding:20px 12px}}
</style></head><body><main><h1>ΦRemember369 Rediscovery</h1>
<p>Fixture-only review · source-claimed lexical clues, not verified history or tasks.</p><p>""" + esc(privacy) + """</p>
<section aria-label="Review scope">""" + queue + """<p>Lane cap: """ + esc(result["per_provider_per_lane"]) + """ per provider per lane. This board cannot change the queue. Use the exact message ID in the local review CLI.</p></section>
<nav aria-label="Providers">""" + "".join(nav) + "</nav>" + ("".join(sections) or "<p>No matching idea clues found.</p>") + """
<p>Private local export. Do not publish or commit. Deleting or changing the archive or queue cannot revoke this copy. No agent delivery or execution.</p>
</main></body></html>"""


def report(vault, out, queue_path=None, expected_queue_sha256=None, *, limit=3, include_excerpts=False):
    target = integrity.new_target(out)
    result = rediscovery.rediscover(vault, queue_path, expected_queue_sha256,
                                    limit=limit, include_excerpts=include_excerpts)
    raw = render(result).encode("utf-8")
    integrity.new_target(target)
    fresh_file(target, raw)
    return {"status": "private_fixture_rediscovery_board_created", "authority": "none",
            "include_excerpts": include_excerpts, "provider_count": len(result["providers"]),
            "queue_revision": result["queue_revision"], "report_sha256": capture.sha(raw)}
