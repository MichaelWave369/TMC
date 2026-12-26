"""Offline, metadata-only review board. Never embeds raw transcript text."""
from __future__ import annotations

import html
import os
from pathlib import Path

from .discovery import connections, search
from .capture import require
from .timeline import timeline
from .review_queue import queue_view
from .reconnect import reconnect


def esc(value):
    return html.escape(str(value), quote=True)


def render(vault, query, *, queue=None, catalog=None):
    require(catalog is None or queue is not None, "catalog report requires explicit queue")
    # One repeatable snapshot for the archive table, seed ranking and connections.
    with vault.snapshot() as view:
        archive_rows = "".join(
            f"<tr><td>{esc(record['provider'])}</td><td>{esc(record['account'])}</td>"
            f"<td>{len(record['conversations'])}</td><td><code>{esc(bid)}</code></td></tr>"
            for bid, record in view.records())
        results = search(view, query, seeds=True)
        edges = connections(view, query) if query.strip() else []
        chronology = timeline(view, query, limit=12, unplaced_limit=12)
        review = queue_view(view, *queue) if queue is not None else None
        correspondence = reconnect(view, catalog, queue=queue, limit=3) if catalog is not None else None
    cards = "".join(
        "<article><h3>" + esc(r["provider"]) + " · " + esc(", ".join(r["categories"])) +
        "</h3><p>Lexical clue score: " + esc(r["score"]) +
        " · Implementation status: unknown</p><p>Message ID: <code>" + esc(r["id"]) +
        "</code></p><p>Source references: " + ", ".join(
            "<code>" + esc(s["batch_id"]) + "</code>" for s in r["sources"]) + "</p></article>"
        for r in results) or "<p>No matching seed clues. Try another query in the CLI.</p>"
    def chronology_cards(rows):
        return "".join(
            "<article><h3>" + esc(r["timestamp_utc"] or "Unplaced: " + r["timestamp_basis"]) +
            " · " + esc(r["provider"]) + "</h3><p>" + esc(", ".join(r["categories"])) +
            " · Implementation status: unknown</p><p>Message ID: <code>" + esc(r["id"]) +
            "</code></p><p>Source references: " + ", ".join(
                "<code>" + esc(ref["batch_id"]) + "</code>" for ref in r["sources"]) +
            "</p></article>" for r in rows) or "<p>No matching candidates in this group.</p>"

    counts = chronology["counts"]
    dated_cards = chronology_cards(chronology["dated"])
    unplaced_cards = chronology_cards(chronology["unplaced"])
    chrono_summary = (f'{len(chronology["dated"])} of {counts["dated_in_range"]} dated · '
                      f'{len(chronology["unplaced"])} of {counts["unplaced"]} unplaced')
    queue_nav = ""
    queue_section = ""
    if review is not None:
        queue_nav = '<a href="#review-queue">Rediscovery queue</a>'
        queue_rows = "".join(
            "<article><h3>" + esc(item["disposition"]) + " · " + esc(item["evidence_status"]) +
            "</h3><p>Message ID: <code>" + esc(item["message_id"]) +
            "</code></p><p>Decision revision: " + esc(item["decision_revision"]) +
            " · Current source references: " + esc(item["current_source_count"]) +
            " · Implementation status: unknown</p></article>" for item in review["items"]
        ) or "<p>No retained review decisions.</p>"
        queue_section = ('<section id="review-queue"><h2>Rediscovery queue</h2>'
                         '<p class="muted">Explicit local dispositions, not executable tasks or verified project state. '
                         'This report cannot change the queue. Changed or missing sources require review.</p>'
                         '<p>Selected queue revision: ' + esc(review["revision"]) + '</p>' + queue_rows + '</section>')
    repo_nav = ""
    repo_section = ""
    if correspondence is not None:
        repo_nav = '<a href="#repository-correspondence">Repository correspondence</a>'
        rows = []
        for message in correspondence["messages"]:
            candidates = "".join(
                "<li>" + esc(item["repository"]) + " · " + esc(item["path"]) +
                " · line " + esc(item["line_number"]) + " · " + esc(item["shared_term_count"]) +
                " shared terms<br><code>" + esc(item["commit_claim"]) + "</code><br>Line SHA-256: <code>" +
                esc(item["line_sha256"]) + "</code></li>" for item in message["candidates"])
            rows.append("<article><h3>" + esc(message["status"]) + "</h3><p>Message ID: <code>" +
                        esc(message["message_id"]) + "</code></p><p>" +
                        esc(len(message["candidates"])) + " of " + esc(message["matching_repositories"]) +
                        " candidate repositories · Implementation status: unknown</p><ul>" +
                        candidates + "</ul></article>")
        repo_section = ('<section id="repository-correspondence"><h2>Repository correspondence</h2>'
                        '<p class="muted">Local lexical clues from the explicit catalog and eligible queue selection. '
                        'Commit and path provenance is operator-claimed; no repository was opened, no task is created, '
                        'and no implementation state is verified.</p><p>Catalog SHA-256: <code>' +
                        esc(correspondence["catalog"]["catalog_sha256"]) + "</code></p>" +
                        ("".join(rows) or "<p>No eligible queue entries.</p>") + "</section>")
    links = "".join(
        f"<li><code>{esc(e['a'])}</code> ↔ <code>{esc(e['b'])}</code>"
        f" · {e['shared_term_count']} shared terms, unverified relation</li>" for e in edges
    ) or "<li>No cross-provider clues for this query.</li>"
    return """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ΦRemember369 · Observatory</title><style>
:root{color-scheme:dark}*{box-sizing:border-box}body{background:#101722;color:#e5edf6;font:16px/1.5 system-ui;margin:0}
main{max-width:1050px;margin:auto;padding:32px 20px}h1{font-size:2rem;letter-spacing:-.03em;margin:0}h2{color:#a9e2df;margin-top:30px}p{margin:8px 0}
nav{display:flex;gap:12px;flex-wrap:wrap;margin:20px 0}a{color:#87d8d0}section,article{border:1px solid #354657;border-radius:12px;padding:16px;margin:12px 0;background:#172332}
article{background:#101b29}h3{margin:0 0 8px;font-size:1rem}table{width:100%;border-collapse:collapse;text-align:left}td,th{padding:9px;border-bottom:1px solid #354657;vertical-align:top}
code{font-size:.78rem;overflow-wrap:anywhere;word-break:break-all;color:#a6d9eb}li{margin:12px 0}.muted{color:#aebdcb}.table-wrap{overflow-x:auto}
</style></head><body><main><h1>ΦRemember369 Observatory</h1>
<p class="muted">Offline research preview · no raw transcript text · all clues unverified</p>
<nav><a href="#archive">Archive</a><a href="#seeds">Excavation</a><a href="#timeline">Timeline</a><a href="#connections">Connections</a>""" + queue_nav + repo_nav + """</nav>
<section id="archive"><h2>Archive</h2><div class="table-wrap"><table><thead><tr><th>Provider</th><th>Account alias</th><th>Conversations</th><th>Batch ID</th></tr></thead><tbody>""" + archive_rows + """</tbody></table></div></section>
<section id="seeds"><h2>Excavation</h2><p class="muted">Review exact message IDs using the local CLI; these are not discovered facts or executable tasks.</p>""" + cards + """</section>
<section id="timeline"><h2>Idea timeline</h2><p class="muted">User-role seed clues matching the query, not verified history. UTC conversion uses explicit offset timestamps or the ChatGPT native-format fixture seconds convention. Missing or ambiguous dates stay separate. All implementation statuses remain unknown.</p>
<p>""" + esc(chrono_summary) + """</p><h3>Dated candidates · newest first</h3>""" + dated_cards + """
<h3>Unplaced candidates · stable ID order, not chronology</h3>""" + unplaced_cards + """</section>
<section id="connections"><h2>Connections</h2><ul>""" + links + """</ul></section>
""" + queue_section + repo_section + """<p class="muted">This report contains private metadata. Do not publish or commit it. Deleting the vault cannot revoke this exported copy.</p></main></body></html>"""


def save_new(path, content):
    path = Path(path)
    require(path.parent.is_dir(), "output directory must exist")
    # No overwrite; caller is responsible for private directory and Windows ACLs.
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(content if isinstance(content, bytes) else content.encode("utf-8"))
