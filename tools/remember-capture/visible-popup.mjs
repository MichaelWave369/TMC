import {PROVIDERS,hashBytes} from "./studio-core.mjs";
import {collectVisibleSelection} from "./visible-selection.mjs";
import {stageFromResult,stageBytes} from "./visible-stage.mjs";

const $=id=>document.getElementById(id);
let revision=0,snapshot=null;
const errorMessages={
  one_selection_required:"Select one nonempty text range on the active page first.",
  unmarked_selected_text:"Selected text has no explicit message-role marker. Narrow the selection or choose unknown-speaker mode.",
  ambiguous_marker:"Conflicting or nested role markers. Narrow the selection or use unknown-speaker mode.",
  noncontiguous_marker:"Ambiguous message grouping. Use unknown-speaker mode or select a smaller range.",
  no_eligible_text:"No eligible rendered selection.",
  node_budget:"Selected DOM traversal exceeds the fixture limit.",
  message_budget:"A selected message is too large.",
  message_count_budget:"Too many selected messages.",
  byte_budget:"Selected content exceeds the byte budget.",
  unsupported_selection:"Selection is not a supported top-frame DOM range.",
  selection_unavailable:"The selected content could not be read safely."
};
function status(text){$("visible-status").textContent=text;}
function invalidate(){
  revision++;snapshot=null;
  $("visible-preview").textContent="";
  $("visible-summary").textContent="No reviewed selection.";
  $("visible-attest").checked=false;
  $("visible-attest").disabled=true;
  $("visible-download").disabled=true;
  $("visible-read").disabled=!$("visible-fixture").checked||!PROVIDERS.includes($("visible-provider").value);
  status("");
}
for(const name of PROVIDERS){
  const opt=document.createElement("option");opt.value=name;opt.textContent=name;
  $("visible-provider").append(opt);
}
for(const id of ["visible-provider","visible-mode","visible-fixture"]){
  $(id).addEventListener("change",invalidate);
}
$("visible-read").addEventListener("click",async()=>{
  invalidate();
  if(!$("visible-fixture").checked||!PROVIDERS.includes($("visible-provider").value))return;
  const current=revision,provider=$("visible-provider").value,mode=$("visible-mode").value;
  $("visible-read").disabled=true;
  try{
    const [tab]=await chrome.tabs.query({active:true,currentWindow:true});
    if(current!==revision||!$("visible-fixture").checked)return;
    if(!Number.isInteger(tab?.id))throw new Error("No active page.");
    const results=await chrome.scripting.executeScript({target:{tabId:tab.id,frameIds:[0]},
      func:collectVisibleSelection,args:[mode]});
    if(current!==revision)return;
    const result=results?.length===1?results[0].result:null;
    if(!result?.ok){status(errorMessages[result?.code]??"No complete eligible selection.");return;}
    const stage=stageFromResult(provider,mode,result);
    const candidate=stageBytes(stage);
    const digest=await hashBytes(candidate.bytes);
    if(current!==revision)return;
    snapshot={text:candidate.text,digest};
    $("visible-preview").textContent=snapshot.text;
    $("visible-summary").textContent=`${stage.messages.length} selected message(s) · ${stage.excluded_nodes} excluded text node(s) · ${candidate.bytes.length} bytes · SHA-256: ${digest}`;
    $("visible-attest").disabled=false;
    status("Inspect the exact stage JSON. Download only if the selection and roles are correct.");
  }catch{
    if(current===revision)status("Selection refused or unavailable. No stage was saved.");
  }finally{
    if(current===revision)$("visible-read").disabled=false;
  }
});
$("visible-attest").addEventListener("change",()=>{
  $("visible-download").disabled=!snapshot||!$("visible-attest").checked||!$("visible-fixture").checked;
});
$("visible-download").addEventListener("click",()=>{
  if(!snapshot||!$("visible-attest").checked||!$("visible-fixture").checked)return;
  const url=URL.createObjectURL(new Blob([snapshot.text],{type:"application/json;charset=utf-8"}));
  const a=document.createElement("a");a.href=url;
  a.download="phiremember-visible-"+$("visible-provider").value+"-stage.json";a.click();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
  $("visible-attest").checked=false;$("visible-download").disabled=true;
  status("Stage download requested. Load that local file in Capture Studio for a separate review.");
});
invalidate();
