import {PROVIDERS, ROLES, MAX_MESSAGES, MAX_TEXT, newDraft, addMessage, moveMessage,
  removeMessage, serialize, hashBytes, createReviewState} from "./studio-core.mjs";

import {draftFromStage} from "./visible-stage.mjs";

const $ = id => document.getElementById(id);
const node = (tag, text, className) => {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  if (className) el.className = className;
  return el;
};
const uid = () => crypto.randomUUID();
let draft = newDraft(uid());
const reviewState = createReviewState();

function status(text) { $("status").textContent = text; }
function invalidate() {
  reviewState.invalidate();
  $("preview").textContent = "";
  $("summary").textContent = "Draft changed. Validate and preview again.";
  $("attest").checked = false;
  $("attest").disabled = true;
  $("download").disabled = true;
  status("");
}
function options(select, pairs, selected) {
  select.replaceChildren();
  for (const [value, label] of pairs) {
    const opt = node("option", label);
    opt.value = value;
    select.append(opt);
  }
  select.value = selected;
}
function labelFor(text, input) {
  const label = node("label", text);
  label.append(input);
  return label;
}
function bind(control, value, update) {
  control.value = value;
  control.addEventListener("input", () => { update(control.value); invalidate(); });
}
function messageLabel(m, i) { return `${i+1}. ${m.role} · ${m.id.slice(0,8)}`; }
function choices(exclude) {
  return [["","No claimed link"], ...draft.messages.flatMap((m,i) =>
    m.id === exclude ? [] : [[m.id, messageLabel(m,i)]])];
}
function render() {
  $("provider").value = draft.provider;
  $("title").value = draft.title;
  $("source").value = draft.sourceReference;
  $("conversation-id").textContent = draft.id;
  if ($("stage-origin")) $("stage-origin").textContent = draft.captureOriginHash ? "Derived from selection stage SHA-256: " + draft.captureOriginHash : "";
  options($("active-leaf"), [["","Not specified"], ...choices().slice(1)], draft.activeLeaf);
  $("message-count").textContent = `${draft.messages.length} / ${MAX_MESSAGES} · order is capture order`;
  $("add").disabled = draft.messages.length >= MAX_MESSAGES;
  const container = $("messages");
  container.replaceChildren();
  if (!draft.messages.length) container.append(node("p","Add a turn, then paste its source text. No speaker or parent is inferred.","muted"));
  for (const [i,m] of draft.messages.entries()) {
    const card = node("article",undefined,"message");
    const head = node("div",undefined,"message-head");
    const title = node("h3",`Message ${i+1} · ${m.id.slice(0,8)}`);
    const actions = node("div",undefined,"actions");
    for (const [caption, disabled, handler] of [
      ["Move up", i===0, () => moveMessage(draft,m.id,-1)],
      ["Move down", i===draft.messages.length-1, () => moveMessage(draft,m.id,1)],
      ["Remove", false, () => removeMessage(draft,m.id)]
    ]) {
      const btn = node("button",caption,"secondary");
      btn.type = "button"; btn.disabled = disabled;
      btn.setAttribute("aria-label",caption+" message "+(i+1));
      btn.addEventListener("click", () => {
        try { handler(); invalidate(); render(); } catch(e) { status(e.message); }
      });
      actions.append(btn);
    }
    head.append(title,actions); card.append(head);
    const grid = node("div",undefined,"message-grid");
    const role = node("select");
    options(role,ROLES.map(r=>[r,r]),m.role);
    role.setAttribute("aria-label","Role for message "+(i+1));
    role.addEventListener("change", () => { m.role=role.value; invalidate(); render(); });
    const parent = node("select");
    options(parent,choices(m.id),m.parentId);
    parent.setAttribute("aria-label","Parent for message "+(i+1));
    parent.addEventListener("change", () => { m.parentId=parent.value; invalidate(); });
    grid.append(labelFor("Speaker role",role),labelFor("Parent message",parent));
    for(const [label,key,max,placeholder] of [
      ["Timestamp (optional)","timestamp",256,"Exact source timestamp"],
      ["Model (optional)","model",1024,"Exact source model"],
      ["Source reference (optional)","sourceReference",2048,"Source message locator or local reference"]
    ]) {
      const input = node("input"); input.maxLength=max; input.placeholder=placeholder;
      bind(input,m[key],v=>m[key]=v);
      const field=labelFor(label,input); if(key==="sourceReference") field.className="full";
      grid.append(field);
    }
    const area=node("textarea"); area.maxLength=MAX_TEXT; area.rows=5;
    area.setAttribute("aria-label","Content for message "+(i+1));
    bind(area,m.content,v=>m.content=v);
    card.append(grid,labelFor("Exact message text",area));
    container.append(card);
  }
}
options($("provider"),[["","Select source provider"], ...PROVIDERS.map(p=>[p,p])],draft.provider);
$("provider").addEventListener("change",()=>{draft.provider=$("provider").value;invalidate();});
bind($("title"),draft.title,v=>draft.title=v);
bind($("source"),draft.sourceReference,v=>draft.sourceReference=v);
$("active-leaf").addEventListener("change",()=>{draft.activeLeaf=$("active-leaf").value;invalidate();});
$("add").addEventListener("click",()=>{try{addMessage(draft,uid());invalidate();render();}catch(e){status(e.message);}});
$("clear").addEventListener("click",()=>{
  if(draft.messages.length && !confirm("Discard the current in-memory draft?"))return;
  draft=newDraft(uid());invalidate();render();
});
if ($("stage-load")) {
  let loadGeneration=0;
  for(const id of ["stage-file","stage-fixture"])$(id).addEventListener("change",()=>{loadGeneration++;});
  $("stage-load").addEventListener("click",async()=>{
    const file=$("stage-file").files?.[0];
    if(!$("stage-fixture").checked||!file||file.size<=0||file.size>2*1024*1024){
      $("stage-status").textContent="Select and attest a bounded non-sensitive stage file.";return;
    }
    if(draft.messages.length&&!confirm("Replace the current in-memory draft with this stage?"))return;
    invalidate();
    const revision=reviewState.revision(),generation=++loadGeneration;
    try{
      const loaded=await draftFromStage(new Uint8Array(await file.arrayBuffer()),uid);
      if(revision!==reviewState.revision()||generation!==loadGeneration||!$("stage-fixture").checked)return;
      draft=loaded.draft;invalidate();render();
      $("stage-file").value="";$("stage-fixture").checked=false;
      $("stage-status").textContent="Stage loaded. Review the roles, text and source evidence before exporting portable JSON.";
    }catch{
      if(revision===reviewState.revision()&&generation===loadGeneration)$("stage-status").textContent="Stage refused. The draft was not replaced.";
    }
  });
}
$("review").addEventListener("click",async()=>{
  invalidate();
  const revision=reviewState.revision();
  try {
    const candidate=serialize(draft);
    const digest=await hashBytes(candidate.bytes);
    if(!reviewState.accept(revision,{text:candidate.text,digest}))return;
    $("preview").textContent=candidate.text;
    $("summary").textContent=`${draft.messages.length} messages · ${candidate.bytes.length.toLocaleString()} bytes · SHA-256: ${digest}`;
    $("attest").disabled=false;
    status("Review the exact JSON and confirm before download.");
  } catch(e) {
    if (reviewState.revision()===revision) status(e.message);
  }
});
$("attest").addEventListener("change",()=>{$("download").disabled=!$("attest").checked;});
$("download").addEventListener("click",()=>{
  try {
    const snapshot=reviewState.approved(draft,$("attest").checked);
    const url=URL.createObjectURL(new Blob([snapshot.text],{type:"application/json;charset=utf-8"}));
    const a=node("a");a.href=url;a.download=`phiremember-${draft.provider}-${draft.id}.json`;
    a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
    $("attest").checked=false;$("download").disabled=true;
    status("Download requested. Keep the plaintext fixture local and run the separate TMC import preview.");
  } catch(e){invalidate();status(e.message);}
});
render();
