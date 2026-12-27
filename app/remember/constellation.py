"""Approval-bound offline convergence graph; no scripts or live integration."""
from __future__ import annotations

import hmac
import math

from . import capture, convergence, integrity, review_queue
from .pilot import fresh_file
from .report import esc


def graph(family, edges, labels):
    """Deterministic square circular layout; one line per direct edge only."""
    members = family["message_ids"]
    positions = {}
    for index, mid in enumerate(members):
        angle = -math.pi / 2 + 2 * math.pi * index / len(members)
        positions[mid] = (50 + 38 * math.cos(angle), 50 + 38 * math.sin(angle))
    lines, links, rows = [], [], []
    for edge in edges:
        a, b = edge["a"], edge["b"]
        if a not in positions or b not in positions:
            continue
        x, y = positions[a]
        bx, by = positions[b]
        length = math.hypot(bx - x, by - y)
        rotation = math.degrees(math.atan2(by - y, bx - x))
        la, lb = labels[a], labels[b]
        lines.append(f'<span class="edge" aria-hidden="true" data-a="{la}" data-b="{lb}" '
                     f'style="left:{x:.4f}%;top:{y:.4f}%;width:{length:.4f}%;transform:rotate({rotation:.4f}deg)"></span>')
        rows.append(f'<li><a href="#node-{la}">Idea {la}</a> ↔ <a href="#node-{lb}">Idea {lb}</a>'
                    f' · {esc(edge["shared_term_count"])} shared distinct terms</li>')
    for mid in members:
        x, y = positions[mid]
        label = labels[mid]
        links.append(f'<a class="star" href="#node-{label}" aria-label="Open evidence for idea {label}" '
                     f'style="left:{x:.4f}%;top:{y:.4f}%">{label}</a>')
    return ('<div class="map" aria-label="Direct lexical relationship map">' + "".join(lines + links) +
            '</div><div><h4>Direct relationship clues</h4><ul class="edge-list">' +
            "".join(rows) + '</ul></div>')


def node_card(node, label):
    evidence = node["message_evidence"]
    refs = "".join("<li><code>" + esc(capture.canonical(ref).decode("utf-8")) + "</code></li>"
                   for ref in evidence["sources"])
    return (f'<article id="node-{label}" tabindex="-1"><h3>Idea {label} · ' +
            esc(evidence["provider"]) + "</h3><p>" + esc(node["queue_disposition"]) +
            " · source-claimed user · implementation unknown</p><p>Message ID: <code>" +
            esc(node["message_id"]) + "</code></p><details><summary>Expand source evidence</summary>"
            "<p>Text SHA-256: <code>" + esc(evidence["text_sha256"]) +
            "</code></p><p>Evidence SHA-256: <code>" + esc(evidence["evidence_sha256"]) +
            "</code></p><ul>" + refs + "</ul></details><p><a href=\"#top\">Back to overview</a></p></article>")


def render(result):
    """Render only a freshly computed convergence preview with all nodes eligible."""
    capture.require(result["export_eligible"] and not result["held_message_ids"],
                    "held evidence cannot be rendered to a file")
    labels = {node["message_id"]: index for index, node in enumerate(result["nodes"], 1)}
    providers = {node["message_id"]: node["message_evidence"]["provider"] for node in result["nodes"]}
    sections, nav = [], []
    for index, family in enumerate(result["families"], 1):
        links = "".join(f'<li><a href="#node-{labels[mid]}">Idea {labels[mid]} · {esc(providers[mid])}</a></li>'
                        for mid in family["message_ids"])
        nav.append(f'<a href="#family-{index}">Neighborhood {index}</a>')
        sections.append(f'<section id="family-{index}"><h2>Neighborhood {index}</h2><p>' +
                        esc(", ".join(family["providers"])) + " · " +
                        esc(family["direct_edge_count"]) + " direct edges · " +
                        esc(family["unlinked_pair_count"]) + " unlinked pairs</p><p>Connected neighborhood, not equivalence.</p>"
                        '<div class="map-layout">' + graph(family, result["edges"], labels) +
                        '</div><h4>Members</h4><ul class="members">' + links +
                        "</ul><details><summary>Membership digest</summary><code>" +
                        esc(family["family_id"]) + "</code></details></section>")
    isolated = "".join(f'<li><a href="#node-{labels[mid]}">Idea {labels[mid]} · {esc(providers[mid])}</a></li>'
                       for mid in result["isolated_message_ids"])
    cards = "".join(node_card(node, labels[node["message_id"]]) for node in result["nodes"])
    counts = [(len(result["nodes"]), "Selected ideas"), (len(result["families"]), "Neighborhoods"),
              (len(result["edges"]), "Direct edges"), (len(result["isolated_message_ids"]), "Isolated")]
    metrics = "".join("<div><strong>" + esc(value) + "</strong><span>" + label + "</span></div>"
                      for value, label in counts)
    return """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ΦRemember369 · Constellation Observatory</title><style>
:root{color-scheme:dark;--bg:#0b1321;--panel:#142336;--line:#34495f;--accent:#a0e4dc}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:#e6edf5;font:16px/1.55 system-ui}
main{max-width:1120px;margin:auto;padding:28px 20px}h1{font-size:clamp(1.6rem,4vw,2.5rem);margin:0;letter-spacing:-.03em}h2{margin:0;color:var(--accent)}h3,h4{margin:8px 0}p{margin:8px 0}a,summary{color:var(--accent)}a:focus-visible,summary:focus-visible{outline:3px solid #f2d080;outline-offset:3px}nav{display:flex;gap:14px;flex-wrap:wrap;margin:16px 0}
section,article{border:1px solid var(--line);border-radius:14px;padding:16px;margin:16px 0;background:var(--panel)}article:target,section:target{outline:2px solid var(--accent)}code{font-size:.8rem;overflow-wrap:anywhere;color:#b3daee}ul{padding-left:22px}summary{cursor:pointer}
.metrics{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px}.metrics div{background:var(--panel);padding:12px;border-radius:10px}.metrics strong,.metrics span{display:block}.metrics strong{font-size:1.6rem}.metrics span{font-size:.9rem}
.map-layout{display:grid;grid-template-columns:minmax(0,1.25fr) minmax(0,1fr);gap:18px;align-items:center}.map{position:relative;width:100%;max-width:450px;aspect-ratio:1;background:#0b1829;border:1px solid var(--line);border-radius:16px;margin:auto}
.edge{position:absolute;height:2px;transform-origin:left center;background:#7396af;pointer-events:none}.star{display:grid;place-items:center;position:absolute;transform:translate(-50%,-50%);width:36px;height:36px;background:#213d50;border:2px solid var(--accent);border-radius:50%;text-decoration:none;font-weight:700;color:#e5fcfa}.star:hover{background:#345965}.edge-list li{margin:8px 0}.members{display:flex;gap:8px 24px;flex-wrap:wrap}.evidence{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}.evidence article{margin:0}.muted{color:#b5c4d1}
@media(max-width:720px){main{padding:18px 12px}.metrics{grid-template-columns:repeat(2,minmax(0,1fr))}.map-layout,.evidence{grid-template-columns:1fr}}
</style></head><body><main id="top"><h1>ΦConstellation Observatory</h1>
<p class="muted">Fixture-only · private metadata · direct lexical clues, not verified relationships.</p>
<div class="metrics">""" + metrics + """</div>
<section aria-label="Review scope"><p>Selected queue revision """ + esc(result["queue_revision"]) + """ · not independently verified as latest.</p><p>Queue ciphertext SHA-256: <code>""" + esc(result["queue_ciphertext_sha256"]) + """</code></p><p>Convergence preview SHA-256: <code>""" + esc(result["approval_sha256"]) + """</code></p><p>Compared cross-provider pairs: """ + esc(result["compared_cross_provider_pairs"]) + """ · minimum shared terms: """ + esc(result["minimum_shared_distinct_terms"]) + """</p><p>Graph positions are layout only; absence of an edge is not proof of no relationship.</p></section>
<nav aria-label="Neighborhoods">""" + "".join(nav) + """<a href="#isolated">Isolated ideas</a><a href="#evidence">Source evidence</a></nav>
""" + ("".join(sections) or "<p>No direct links in this selection.</p>") + '<section id="isolated"><h2>Isolated ideas</h2>' + ("<ul>" + isolated + "</ul>" if isolated else "<p>No isolated ideas.</p>") + """</section>
<section id="evidence"><h2>Source evidence</h2><p>Exact IDs and references for manual review; no transcript or term text.</p><div class="evidence">""" + cards + """</div></section>
<p class="muted">This snapshot cannot change the archive or queue. Do not publish or commit; deleting inputs cannot revoke copies. No agent delivery or execution.</p></main></body></html>"""


def report(vault, queue_path, queue_pin, ids, out, approval):
    target = integrity.new_target(out)
    result = convergence.preview(vault, queue_path, queue_pin, ids)
    capture.require(result["export_eligible"], "held evidence cannot be exported")
    capture.require(review_queue.digest_field(approval) and
                    hmac.compare_digest(approval, result["approval_sha256"]), "convergence approval mismatch")
    raw = render(result).encode("utf-8")
    integrity.new_target(target)
    fresh_file(target, raw)
    return {"status": "private_metadata_constellation_created", "authority": "none",
            "family_count": len(result["families"]), "edge_count": len(result["edges"]),
            "report_sha256": capture.sha(raw)}
