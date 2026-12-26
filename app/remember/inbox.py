"""Fixture-only, encrypted immutable capsule review snapshots. No delivery or execution."""
from __future__ import annotations

import json

from . import bridge, capture, integrity, reconnect
from .export_review import read_fixture
from .pilot import fresh_file
from .review_queue import digest_field

SCHEMA = "phi.remember.bridge-inbox.v1"
MAGIC = b"PHIREMEMBER-INBOX-V1\n"
AAD = b"memory-bridge:inbox:v1"
MAX_BYTES = 256 * 1024
MAX_ITEMS = 100
MAX_REVISION = 1_000_000
DISPOSITIONS = frozenset({"pending","shortlist","defer","dismiss"})
ACTIONS = frozenset({"register","shortlist","defer","dismiss","remove"})
FIELDS = {"capsule_sha256","recipient","packet_sha256","checkpoint_sha256",
          "message_count","excerpt_characters","truncated_messages","disposition","decision_revision"}


def empty():
    return {"schema":SCHEMA,"revision":0,"previous_ciphertext_sha256":None,"items":[]}


def validate(state, *, root=False):
    capture.require(isinstance(state,dict) and set(state)==set(empty()) and state["schema"]==SCHEMA,
                    "invalid inbox schema")
    rev,parent,items = state["revision"],state["previous_ciphertext_sha256"],state["items"]
    capture.require(type(rev) is int and (0 if root else 1)<=rev<=MAX_REVISION
                    and ((rev<=1 and parent is None) or (rev>1 and digest_field(parent)))
                    and isinstance(items,list) and len(items)<=MAX_ITEMS and (rev>0 or not items),
                    "invalid inbox snapshot")
    last = ""
    for item in items:
        capture.require(isinstance(item,dict) and set(item)==FIELDS,"invalid inbox item")
        ident = item["capsule_sha256"]
        capture.require(digest_field(ident) and ident>last and digest_field(item["packet_sha256"])
                        and digest_field(item["checkpoint_sha256"]),"invalid inbox identity")
        bridge.checked_recipient(item["recipient"])
        n,c,t = item["message_count"],item["excerpt_characters"],item["truncated_messages"]
        capture.require(type(n) is int and 1<=n<=9 and type(c) is int and 1<=c<=8192
                        and c<=2048*n and type(t) is int and 0<=t<=n,
                        "invalid inbox counts")
        capture.require(isinstance(item["disposition"],str) and item["disposition"] in DISPOSITIONS
                        and type(item["decision_revision"]) is int and 1<=item["decision_revision"]<=rev,
                        "invalid inbox decision")
        last=ident
    return state


def load(verifier,path):
    if path is None:
        return empty(),None
    raw = read_fixture(integrity.local_path(path),limit=MAX_BYTES)
    capture.require(raw.startswith(MAGIC) and len(raw)>len(MAGIC)+28,"invalid inbox file")
    plain=verifier._open(raw[len(MAGIC):],AAD)
    state=validate(json.loads(plain.decode("utf-8"),object_pairs_hook=reconnect.unique_pairs,
                              parse_constant=reconnect.bad_constant))
    capture.require(plain==capture.canonical(state),"noncanonical inbox snapshot")
    return state,capture.sha(raw)


def view(path,password,expected,inbox_path):
    capture.require(inbox_path is not None,"select one inbox snapshot")
    with bridge.verified_view(path,password,expected) as (cp,verifier,_):
        state,digest=load(verifier,inbox_path)
        current=capture.sha(capture.canonical(cp))
        items=[dict(x,checkpoint_status="checkpoint_matches_capsule_not_rechecked" if
                    x["checkpoint_sha256"]==current else "checkpoint_changed",
                    authority="none") for x in state["items"]]
        result={"schema":"phi.remember.bridge-inbox-view.v1","authority":"none",
                "revision":state["revision"],"ciphertext_sha256":digest,
                "previous_ciphertext_sha256":state["previous_ciphertext_sha256"],
                "current_checkpoint_sha256":current,"items":items,
                "counts":{k:sum(x["disposition"]==k for x in items) for k in sorted(DISPOSITIONS)},
                "stale_count":sum(x["checkpoint_status"]=="checkpoint_changed" for x in items),
                "capsule_availability":"not_checked","recipient_authentication":"not_implemented"}
    return result


def selected_raw(action,capsule,recipient,capsule_sha256):
    capture.require(isinstance(action,str) and action in ACTIONS,"invalid inbox action")
    if action=="remove":
        capture.require(capsule is None and recipient is None and digest_field(capsule_sha256),
                        "remove requires only registered capsule digest")
        return None
    capture.require(capsule is not None and capsule_sha256 is None,"select one explicit capsule file")
    bridge.checked_recipient(recipient)
    return read_fixture(integrity.local_path(capsule),limit=bridge.MAX_CAPSULE)


def plan(cp,verifier,archive_view,state,parent,action,raw,recipient,digest,target):
    items={x["capsule_sha256"]:x.copy() for x in state["items"]}
    rev=state["revision"]+1
    capture.require(rev<=MAX_REVISION,"inbox revision budget exceeded")
    if action=="remove":
        ident=digest
        capture.require(ident in items,"capsule not registered")
        prior=items.pop(ident)
        evidence="not_rechecked_removal_only"
    else:
        review,_=bridge.inspect_raw(raw,cp,verifier,archive_view,recipient)
        ident=review["capsule_sha256"]
        prior=items.get(ident)
        if action=="register":
            capture.require(prior is None and len(items)<MAX_ITEMS,"already registered or inbox full")
        else:
            capture.require(prior is not None,"capsule not registered")
            capture.require(prior["disposition"]!=action,"disposition unchanged")
            capture.require(all(prior[k]==review[k] for k in FIELDS-{"disposition","decision_revision"}),
                            "registered metadata mismatch")
        items[ident]={k:review[k] for k in FIELDS-{"disposition","decision_revision"}}
        items[ident].update(disposition="pending" if action=="register" else action,decision_revision=rev)
        evidence="capsule_reconstructed_from_current_archive"
    proposed=validate({"schema":SCHEMA,"revision":rev,"previous_ciphertext_sha256":parent,
                      "items":[items[k] for k in sorted(items)]})
    result={"schema":"phi.remember.bridge-inbox-preview.v1","status":"preview_only",
            "authority":"none","action":action,"capsule_sha256":ident,
            "recipient":prior["recipient"] if action=="remove" else recipient,
            "previous_disposition":prior["disposition"] if prior else None,
            "next_disposition":items[ident]["disposition"] if ident in items else None,
            "previous_ciphertext_sha256":parent,"next_revision":rev,"next_item_count":len(items),
            "current_checkpoint_sha256":capture.sha(capture.canonical(cp)),
            "proposed_state_sha256":capture.sha(capture.canonical(proposed)),
            "destination_label_sha256":capture.sha(str(target).encode("utf-8")),
            "evidence_status":evidence,"recipient_authentication":"not_implemented"}
    result["approval_sha256"]=capture.sha(capture.canonical(result))
    return result,proposed


def operation(path,password,expected,inbox_path,out,action,*,capsule=None,recipient=None,
              capsule_sha256=None,approval=None,apply=False):
    target=integrity.new_target(out)
    raw=selected_raw(action,capsule,recipient,capsule_sha256)
    with bridge.verified_view(path,password,expected) as (cp,verifier,archive_view):
        state,parent=load(verifier,inbox_path)
        review,proposed=plan(cp,verifier,archive_view,state,parent,action,raw,recipient,capsule_sha256,target)
        if apply:
            bridge.approve(approval,review["approval_sha256"])
            data=MAGIC+verifier._seal(capture.canonical(proposed),AAD)
            capture.require(len(data)<=MAX_BYTES,"inbox byte budget exceeded")
    if not apply:
        return review
    integrity.new_target(target)
    fresh_file(target,data)
    return dict(review,status="encrypted_inbox_snapshot_created",ciphertext_sha256=capture.sha(data))


def preview(*args,**kwargs):
    return operation(*args,**kwargs)


def apply(*args,approval,**kwargs):
    return operation(*args,approval=approval,apply=True,**kwargs)


def render(result):
    """Local static review board; no commands, scripts, links or transcript excerpts."""
    from .report import esc
    groups="".join(f'<div class="metric"><span>{esc(k.title())}</span><strong>{v}</strong></div>'
                   for k,v in result["counts"].items())
    rows="".join(
        f'<tr><td>{esc(item["recipient"])}</td><td>{esc(item["disposition"])}</td>'
        f'<td>{item["message_count"]}</td><td>{item["truncated_messages"]}</td>'
        f'<td>{"Checkpoint changed; re-register fresh capsule" if item["checkpoint_status"]=="checkpoint_changed" else "Checkpoint matches; file not rechecked"}</td>'
        f'<td><code>{esc(item["capsule_sha256"])}</code></td></tr>'
        for item in result["items"]) or '<tr><td colspan="6">No retained capsule registrations.</td></tr>'
    return """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ΦRemember369 · Memory Bridge Inbox</title><style>
:root{color-scheme:dark}*{box-sizing:border-box}body{margin:0;background:#101722;color:#e5edf6;font:16px/1.5 system-ui}
main{max-width:1100px;margin:auto;padding:32px 20px}h1{font-size:2rem;margin:0;letter-spacing:-.03em}
h2{font-size:1.2rem;color:#a9e2df}p{color:#b4c3d1}.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(125px,1fr));gap:12px;margin:24px 0}
.metric{border:1px solid #354657;background:#172332;border-radius:12px;padding:16px}.metric span{display:block;color:#b4c3d1}.metric strong{font-size:1.9rem}
section{background:#172332;border:1px solid #354657;border-radius:12px;padding:18px}.table-wrap{overflow-x:auto}table{width:100%;border-collapse:collapse;text-align:left}
th,td{padding:12px;border-bottom:1px solid #354657;vertical-align:top}code{font-size:.78rem;overflow-wrap:anywhere;word-break:break-all;color:#a6d9eb}
</style></head><body><main><h1>Memory Bridge Inbox</h1>
<p>ΦRemember369 · offline local review · no transcript excerpts or delivery authority</p>
<div class="metrics">""" + groups + """</div><section><h2>Selected inbox snapshot</h2>
<p>Revision """ + esc(result["revision"]) + """ · """ + esc(result["stale_count"]) + """ checkpoint-changed registrations</p>
<p>Snapshot SHA-256: <code>""" + esc(result["ciphertext_sha256"]) + """</code></p>
<p>Capsule availability and recipient identity are not verified by this board. Use the explicit local CLI to review or change state.</p>
<div class="table-wrap"><table><thead><tr><th>Recipient label</th><th>Disposition</th><th>Messages</th><th>Truncated</th><th>Evidence status</th><th>Capsule SHA-256</th></tr></thead><tbody>""" + rows + """</tbody></table></div></section>
<p>Private metadata only. Do not publish or commit. This board cannot reveal capsules, send them, or change the inbox.</p></main></body></html>"""


def report(path,password,expected,inbox_path,out):
    target=integrity.new_target(out)
    result=view(path,password,expected,inbox_path)
    html=render(result).encode("utf-8")
    integrity.new_target(target)
    fresh_file(target,html)
    return {"status":"private_metadata_board_created","authority":"none",
            "revision":result["revision"],"item_count":len(result["items"]),
            "report_sha256":capture.sha(html)}
