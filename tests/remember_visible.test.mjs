import test from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import {webcrypto,createHash} from "node:crypto";
import {collectVisibleSelection} from "../tools/remember-capture/visible-selection.mjs";
import {stageFromResult,stageBytes,draftFromStage,validateStage} from "../tools/remember-capture/visible-stage.mjs";
import {PROVIDERS,serialize} from "../tools/remember-capture/studio-core.mjs";

function element(tag, attrs={}, config={}){
  return {nodeType:1,tagName:tag,parentElement:null,children:[],isContentEditable:!!config.editable,
    style:{display:"block",visibility:"visible",opacity:"1",contentVisibility:"visible",webkitTextSecurity:"none",...config.style},
    hasAttribute:k=>Object.hasOwn(attrs,k),getAttribute:k=>attrs[k]??null,
    add(...children){for(const c of children){c.parentElement=this;this.children.push(c);}return this;}};
}
function txt(value,{selected=true,rendered=true,secret=false}={}){
  return {nodeType:3,parentElement:null,length:value.length,selected,rendered,
    get data(){if(secret)throw new Error("ineligible text must not be read");return value;}};
}
function collect(root,mode,{start=null,end=null,from=0,to=null,collapsed=false,rangeCount=1}={}){
  const selected=[];
  function walk(n){selected.push(n);for(const c of n.children??[])walk(c);}
  walk(root);
  const texts=selected.filter(n=>n.nodeType===3);
  const range={commonAncestorContainer:root,startContainer:start??texts[0],endContainer:end??texts.at(-1),
    startOffset:from,endOffset:to??texts.at(-1)?.length??0,intersectsNode:n=>n.selected};
  const document={contains:n=>selected.includes(n),createRange:()=>{let chosen;
    return {setStart(n){chosen=n;},setEnd(){},getClientRects(){return chosen.rendered?[{width:10,height:12}]:[];}};},
    createTreeWalker(){let i=1;return {nextNode:()=>selected[i++]??null};}};
  const window={getSelection:()=>({rangeCount,isCollapsed:collapsed,getRangeAt:()=>range}),getComputedStyle:n=>n.style};
  // Serialize the injected function into a fresh realm to prove no module closure is required.
  return JSON.parse(JSON.stringify(vm.runInNewContext("("+collectVisibleSelection.toString()+")(mode)",
    {document,window,NodeFilter:{SHOW_ALL:-1},TextEncoder,mode})));
}

test("structured selected subranges only; explicit roles/order, no hidden or editable text",()=>{
  const a=txt("outsideSELECTED"),b=txt("replyEXCLUDED");
  const root=element("MAIN").add(
    element("DIV",{"data-message-author-role":"user"}).add(txt("outside",{selected:false}),a,
      element("SPAN",{hidden:""}).add(txt("hidden",{secret:true})),
      element("BUTTON").add(txt("control",{secret:true}))),
    element("DIV",{"data-message-role":"assistant"}).add(b,
      element("DIV",{}, {editable:true}).add(txt("editor",{secret:true})),
      element("SPAN",{}, {style:{opacity:"0"}}).add(txt("masked",{secret:true})),
      txt("layout hidden",{rendered:false,secret:true})));
  const result=collect(root,"structured",{start:a,end:b,from:7,to:5});
  assert.equal(result.ok,true);
  assert.deepEqual(result.messages,[{role:"user",content:"SELECTED"},{role:"assistant",content:"reply"}]);
  assert.equal(result.excluded_nodes,5);
});

test("unmarked text fails structured; unknown mode keeps one selected excerpt",()=>{
  const root=element("MAIN").add(element("P").add(txt("  invented 🌊\n")),element("P").add(txt("another")));
  assert.equal(collect(root,"structured").code,"unmarked_selected_text");
  assert.deepEqual(collect(root,"unknown").messages,[{role:"unknown",content:"  invented 🌊\nanother"}]);
});

test("conflicting, nested and unsupported markers never invent speakers",()=>{
  const conflicting=element("MAIN").add(element("DIV",{"data-message-author-role":"user","data-message-role":"assistant"}).add(txt("fixture")));
  assert.equal(collect(conflicting,"structured").code,"ambiguous_marker");
  const nested=element("MAIN").add(element("DIV",{"data-message-role":"user"}).add(element("SPAN",{"data-message-role":"assistant"}).add(txt("fixture"))));
  assert.equal(collect(nested,"structured").code,"ambiguous_marker");
  const unknown=element("MAIN").add(element("DIV",{"data-message-role":"mystery"}).add(txt("fixture")));
  assert.deepEqual(collect(unknown,"structured").messages,[{role:"unknown",content:"fixture"}]);
});

test("selection and traversal bounds refuse without partial output",()=>{
  const root=element("MAIN").add(element("DIV",{"data-message-role":"user"}).add(txt("a".repeat(200001))));
  assert.deepEqual(collect(root,"structured"),{ok:false,code:"message_budget"});
  assert.equal(collect(root,"structured",{collapsed:true}).code,"one_selection_required");
  assert.equal(collect(root,"structured",{rangeCount:2}).code,"one_selection_required");
  const count=element("MAIN");
  for(let i=0;i<257;i++)count.add(element("DIV",{"data-message-role":"user"}).add(txt("fixture")));
  assert.deepEqual(collect(count,"structured"),{ok:false,code:"message_count_budget"});
  const traversal=element("MAIN").add(element("DIV",{"data-message-role":"user"}).add(txt("fixture")));
  for(let i=0;i<24000;i++)traversal.add(element("SPAN"));
  assert.deepEqual(collect(traversal,"structured"),{ok:false,code:"node_budget"});
});

test("every provider stage is shape-checked and converted with exact origin hash",async()=>{
  for(const provider of PROVIDERS){
    const result={ok:true,excluded_nodes:0,messages:[{role:"user",content:"  Invented 🌊\n"},{role:"assistant",content:"Synthetic answer"}]};
    const stage=stageFromResult(provider,"structured",result);
    const bytes=stageBytes(stage).bytes;
    let i=0;
    const {draft}=await draftFromStage(bytes,()=>String(++i),webcrypto);
    const payload=JSON.parse(serialize(draft).text)[0];
    assert.equal(payload.provider,provider);
    assert.equal(payload.capture_metadata.source_capture_sha256,createHash("sha256").update(bytes).digest("hex"));
    assert.equal(payload.capture_metadata.method,"operator_reviewed_visible_stage_derived");
    assert.deepEqual(payload.messages.map(m=>m.role),["user","assistant"]);
    assert.equal(payload.messages[0].content,"  Invented 🌊\n");
    assert.equal(payload.messages[0].source_reference,"visible-selection:row:1");
    assert.equal(payload.messages[1].parent_id,undefined);
  }
});

test("stage parser rejects malformed, duplicate key, edited format, mismatched role and oversize",async()=>{
  const stage=stageFromResult("meta","unknown",{ok:true,excluded_nodes:0,messages:[{role:"unknown",content:"Invented"}]});
  assert.throws(()=>validateStage({...stage,provider:"unknown-provider"}));
  assert.throws(()=>validateStage({...stage,messages:[{role:"assistant",content:"Invented"}]}));
  assert.throws(()=>validateStage({...stage,extra:"unexpected"}));
  assert.throws(()=>validateStage({...stage,messages:[{role:"unknown",content:"\ud800"}]}));
  const encode=new TextEncoder();
  for(const bad of ["{}",JSON.stringify(stage),stageBytes(stage).text.replace('"schema":','"schema": "duplicate",\n"schema":'),
    stageBytes(stage).text+"\n","\ufeff"+stageBytes(stage).text]){
    await assert.rejects(draftFromStage(encode.encode(bad),()=>crypto.randomUUID(),webcrypto));
  }
  await assert.rejects(draftFromStage(new Uint8Array(2*1024*1024+1),()=>crypto.randomUUID(),webcrypto));
});

test("mock popup: fixture gate, top-frame selection, stale-result rejection, reviewed stage download",async()=>{
  const ids=["visible-provider","visible-mode","visible-fixture","visible-preview","visible-summary","visible-attest",
    "visible-download","visible-read","visible-status"];
  class El {
    constructor(tag){this.tag=tag;this.value="";this.textContent="";this.disabled=false;this.checked=false;this.handlers={};this.children=[];}
    append(x){this.children.push(x);}
    addEventListener(k,f){(this.handlers[k]??=[]).push(f);}
    async fire(k){for(const f of this.handlers[k]??[])await f();}
    click(){if(this.tag==="a")download={href:this.href,name:this.download};else return this.fire("click");}
  }
  const map=new Map(ids.map(id=>[id,new El("div")]));
  const el=id=>map.get(id);
  const oldDoc=globalThis.document,oldChrome=globalThis.chrome,oldCrypto=Object.getOwnPropertyDescriptor(globalThis,"crypto");
  const oldCreate=URL.createObjectURL,oldRevoke=URL.revokeObjectURL;
  let calls=0,invoke=null,download=null,blob=null,pending=null;
  const ready=[{result:{ok:true,excluded_nodes:0,messages:[{role:"user",content:"Synthetic selected text 🌊"}]}}];
  try{
    globalThis.document={getElementById:el,createElement:t=>new El(t)};
    Object.defineProperty(globalThis,"crypto",{value:webcrypto,configurable:true});
    globalThis.chrome={tabs:{query:async()=>[{id:123}]},scripting:{executeScript:async args=>{
      calls++;invoke=args;return pending??ready;
    }}};
    URL.createObjectURL=b=>{blob=b;return "blob:synthetic-test";};URL.revokeObjectURL=()=>{};
    await import("../tools/remember-capture/visible-popup.mjs");
    el("visible-provider").value="meta";await el("visible-provider").fire("change");
    el("visible-mode").value="structured";await el("visible-mode").fire("change");
    await el("visible-read").click();assert.equal(calls,0);
    el("visible-fixture").checked=true;await el("visible-fixture").fire("change");
    // A change during a pending result must revoke it.
    let release;pending=new Promise(r=>release=r);
    const reading=el("visible-read").click();
    await Promise.resolve();await Promise.resolve();
    el("visible-fixture").checked=false;await el("visible-fixture").fire("change");
    release(ready);await reading;
    assert.equal(el("visible-preview").textContent,"");
    pending=null;
    el("visible-fixture").checked=true;await el("visible-fixture").fire("change");
    await el("visible-read").click();
    assert.deepEqual(invoke.target,{tabId:123,frameIds:[0]});
    assert.deepEqual(invoke.args,["structured"]);
    assert.equal(invoke.func,collectVisibleSelection);
    const exact=el("visible-preview").textContent;
    assert.equal(JSON.parse(exact).messages[0].role,"user");
    assert.ok(el("visible-download").disabled);
    await el("visible-download").click();assert.equal(download,null);
    el("visible-attest").checked=true;await el("visible-attest").fire("change");
    await el("visible-download").click();
    assert.equal(await blob.text(),exact);
    assert.equal(download.name,"phiremember-visible-meta-stage.json");
    assert.ok(el("visible-download").disabled);
  }finally{
    globalThis.document=oldDoc;globalThis.chrome=oldChrome;
    if(oldCrypto)Object.defineProperty(globalThis,"crypto",oldCrypto);else delete globalThis.crypto;
    URL.createObjectURL=oldCreate;URL.revokeObjectURL=oldRevoke;
  }
});
