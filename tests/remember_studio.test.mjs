import test from "node:test";
import assert from "node:assert/strict";
import {createHash, webcrypto} from "node:crypto";
import {stageFromResult,stageBytes} from "../tools/remember-capture/visible-stage.mjs";
import {PROVIDERS, MAX_MESSAGES, MAX_TEXT, newDraft, addMessage, moveMessage, removeMessage,
  makePayload, serialize, hashBytes, createReviewState} from "../tools/remember-capture/studio-core.mjs";

function fixture(provider="meta") {
  const d=newDraft("synthetic-capture");
  d.provider=provider;
  d.title="Invented telescope";
  d.sourceReference="fixture://conversation";
  addMessage(d,"prompt"); addMessage(d,"reply"); addMessage(d,"alternative");
  Object.assign(d.messages[0],{role:"user",content:"  Invented telescope\nλ 🌊\n",sourceReference:"fixture://prompt"});
  Object.assign(d.messages[1],{role:"assistant",content:"<script>synthetic</script>",parentId:"prompt",timestamp:"2026-01-01T00:00:00Z",model:"fixture-model"});
  Object.assign(d.messages[2],{role:"unknown",content:"Distinct alternative",parentId:"prompt"});
  d.activeLeaf="alternative";
  return d;
}

test("every provider emits strict portable shape; unknown stays unknown",()=>{
  for(const provider of PROVIDERS) {
    const d=fixture(provider);
    const [c]=makePayload(d);
    assert.equal(c.schema,"phi.remember.portable.v1");
    assert.equal(c.provider,provider);
    assert.equal(c.messages[0].content,d.messages[0].content);
    assert.equal(c.messages[0].source_reference,"fixture://prompt");
    assert.equal(c.capture_metadata.source_reference,"fixture://conversation");
    assert.equal(c.capture_metadata.id_origin,"capture_local");
    assert.deepEqual(c.messages.map(m=>m.parent_id),[undefined,"prompt","prompt"]);
    assert.equal(c.messages[2].role,"unknown");
    assert.equal(c.active_leaf,"alternative");
    assert.equal(c.messages[0].timestamp,undefined);
    assert.equal(c.messages[2].model,undefined);
  }
});

test("reorder preserves IDs and explicit branch; removal blocks dangling links",()=>{
  const d=fixture();
  moveMessage(d,"alternative",-1);
  assert.deepEqual(makePayload(d)[0].messages.map(m=>m.id),["prompt","alternative","reply"]);
  assert.throws(()=>removeMessage(d,"prompt"),/Clear references/);
  assert.throws(()=>removeMessage(d,"alternative"),/Clear references/);
  d.activeLeaf="";
  removeMessage(d,"alternative");
  assert.deepEqual(makePayload(d)[0].messages.map(m=>m.id),["prompt","reply"]);
  assert.throws(()=>addMessage(d,"reply"),/Duplicate/);
});

test("invalid state is rejected: cycle, missing parent, duplicate ID, invalid roles and provider",()=>{
  const edits=[
    d=>d.messages[0].parentId="reply",
    d=>d.messages[0].parentId="missing",
    d=>d.messages[1].id="prompt",
    d=>d.messages[1].role="guessed",
    d=>d.activeLeaf="missing",
    d=>d.provider="guessed",
    d=>d.messages[0].content="  ",
    d=>d.messages[0].content="\ud800",
    d=>d.messages[0].timestamp="a".repeat(257)
  ];
  for(const edit of edits){const d=fixture();edit(d);assert.throws(()=>serialize(d));}
  assert.throws(()=>serialize(newDraft("empty")),/Select a supported provider/);
  const empty=newDraft("empty");empty.provider="meta";assert.throws(()=>serialize(empty),/Add 1/);
});

test("bounds reject oversized message, serialized payload and additional message",()=>{
  const d=fixture();
  d.messages[0].content="x".repeat(MAX_TEXT+1);
  assert.throws(()=>serialize(d),/Invalid message/);
  const large=newDraft("large");large.provider="meta";
  for(let i=0;i<12;i++){addMessage(large,"m"+i);large.messages[i].content="x".repeat(MAX_TEXT);}
  assert.throws(()=>serialize(large),/byte budget/);
  const max=newDraft("max");
  for(let i=0;i<MAX_MESSAGES;i++)addMessage(max,"m"+i);
  assert.throws(()=>addMessage(max,"overflow"),/limit reached/);
});

test("review exact bytes, attestation, invalidation and async revision race",async()=>{
  const d=fixture();
  const state=createReviewState();
  const snap=serialize(d);
  const digest=await hashBytes(snap.bytes,webcrypto);
  assert.equal(digest,createHash("sha256").update(snap.bytes).digest("hex"));
  assert.throws(()=>state.approved(d,true));
  const first=state.revision();
  state.invalidate();
  assert.equal(state.accept(first,{text:snap.text,digest}),false);
  assert.equal(state.accept(state.revision(),{text:snap.text,digest}),true);
  assert.throws(()=>state.approved(d,false));
  assert.deepEqual(state.approved(d,true),{text:snap.text,digest});
  d.title="Changed after review";
  assert.throws(()=>state.approved(d,true),/changed/);
  state.invalidate();
  assert.throws(()=>state.approved(d,true));
});

test("mock DOM: add, edit, role, branch, review, revoke and exact download event path",async()=>{
  // Exercise actual studio.mjs UI event wiring without asserting real browser rendering.
  const elements=new Map();
  let download=null, blob=null;
  class Element {
    constructor(tag){this.tag=tag;this.children=[];this.events={};this.attrs={};this.value="";this.textContent="";this.disabled=false;this.checked=false;}
    append(...children){this.children.push(...children);}
    replaceChildren(...children){this.children=[...children];}
    setAttribute(name,value){this.attrs[name]=value;}
    addEventListener(name,callback){(this.events[name]??=[]).push(callback);}
    async fire(name){for(const callback of this.events[name]??[])await callback();}
    click(){if(this.tag==="a")download={href:this.href,name:this.download};else return this.fire("click");}
  }
  const ids=["provider","title","source","active-leaf","conversation-id","message-count","add","messages","clear",
             "review","preview","summary","attest","download","status","stage-file","stage-load","stage-fixture","stage-status","stage-origin"];
  for(const id of ids)elements.set(id,new Element("div"));
  const el=id=>elements.get(id);
  const get=(name)=> {
    const walk=e=>e.attrs["aria-label"]===name?e:e.children.map(walk).find(Boolean);
    const found=walk(el("messages"));assert.ok(found,name);return found;
  };
  const oldDoc=globalThis.document, oldConfirm=globalThis.confirm;
  const oldCrypto=Object.getOwnPropertyDescriptor(globalThis,"crypto");
  const oldCreate=URL.createObjectURL, oldRevoke=URL.revokeObjectURL;
  try{
    globalThis.document={getElementById:el,createElement:tag=>new Element(tag)};
    globalThis.confirm=()=>true;
    Object.defineProperty(globalThis,"crypto",{value:webcrypto,configurable:true});
    URL.createObjectURL=b=>{blob=b;return "blob:synthetic-test";};
    URL.revokeObjectURL=()=>{};
    await import("../tools/remember-capture/studio.mjs");
    assert.equal(el("provider").value,"");
    el("provider").value="chatgpt";await el("provider").fire("change");
    await el("add").click(); await el("add").click(); await el("add").click();
    for(let n=1;n<=3;n++){
      const content=get("Content for message "+n);
      content.value=n===1?"  Synthetic <img> λ\n":"Synthetic answer "+n;
      await content.fire("input");
    }
    const role=get("Role for message 1");role.value="user";await role.fire("change");
    const role2=get("Role for message 2");role2.value="assistant";await role2.fire("change");
    const parent=get("Parent for message 2");parent.value=parent.children[1].value;await parent.fire("change");
    const alt=get("Parent for message 3");alt.value=alt.children[1].value;await alt.fire("change");
    // Two branches; the source text is presented as literal preview, not DOM markup.
    await el("review").click();
    const staged=JSON.parse(el("preview").textContent)[0];
    assert.equal(staged.messages[0].content,"  Synthetic <img> λ\n");
    assert.equal(staged.messages[1].parent_id,staged.messages[0].id);
    assert.equal(staged.messages[2].parent_id,staged.messages[0].id);
    assert.ok(el("download").disabled);
    el("attest").checked=true;await el("attest").fire("change");
    assert.equal(el("download").disabled,false);
    el("title").value="Modified after review";await el("title").fire("input");
    assert.ok(el("download").disabled);assert.equal(el("preview").textContent,"");
    await el("download").click();assert.equal(download,null);
    await el("review").click();
    const exact=el("preview").textContent;
    el("attest").checked=true;await el("attest").fire("change");await el("download").click();
    assert.equal(await blob.text(),exact);
    assert.ok(download.name.startsWith("phiremember-chatgpt-"));
    assert.ok(el("download").disabled);
    // Explicit load replaces a draft only after a fixture acknowledgement.
    const stage=stageBytes(stageFromResult("meta","structured",{ok:true,excluded_nodes:0,
      messages:[{role:"user",content:"Synthetic imported stage 🌊"},{role:"assistant",content:"Synthetic reply"}]}));
    el("stage-file").files=[{size:stage.bytes.length,arrayBuffer:async()=>stage.bytes.buffer}];
    await el("stage-load").click();
    assert.equal(el("provider").value,"chatgpt");
    el("stage-fixture").checked=true;await el("stage-fixture").fire("change");
    await el("stage-load").click();
    assert.equal(el("provider").value,"meta");
    assert.equal(get("Content for message 1").value,"Synthetic imported stage 🌊");
    assert.ok(el("download").disabled);
    await el("review").click();
    const derived=JSON.parse(el("preview").textContent)[0];
    assert.equal(derived.capture_metadata.source_capture_sha256,createHash("sha256").update(stage.bytes).digest("hex"));
    assert.equal(derived.messages[1].parent_id,undefined);
  }finally{
    globalThis.document=oldDoc;globalThis.confirm=oldConfirm;
    if(oldCrypto)Object.defineProperty(globalThis,"crypto",oldCrypto);else delete globalThis.crypto;
    URL.createObjectURL=oldCreate;URL.revokeObjectURL=oldRevoke;
  }
});
