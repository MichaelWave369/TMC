"use strict";
const $ = id => document.getElementById(id);
$("capture").addEventListener("click", async () => {
  try {
    const [tab] = await chrome.tabs.query({active:true,currentWindow:true});
    if (!tab?.id) throw Error("No active page");
    const [{result}] = await chrome.scripting.executeScript({
      target:{tabId:tab.id},
      func:() => window.getSelection()?.toString() || ""
    });
    if (!result || result.length > 200000) throw Error("Selection is empty or too long");
    $("text").value = result;
    $("status").textContent = "Review the selection before downloading.";
  } catch {
    $("status").textContent = "No readable selection, or page access denied. Paste text manually instead.";
  }
});
$("save").addEventListener("click", () => {
  const content = $("text").value;
  if (!content.trim() || content.length > 200000) {
    $("status").textContent = "Select or paste a bounded non-empty excerpt.";
    return;
  }
  const provider = $("provider").value;
  const payload = {capture_provider:provider, capture_method:"user_reviewed_selection", conversations:[{
    id:crypto.randomUUID(),title:"Reviewed excerpt",messages:[{id:"excerpt",role:"unknown",content}]
  }]};
  const url = URL.createObjectURL(new Blob([JSON.stringify(payload,null,2)],{type:"application/json"}));
  const a = document.createElement("a");
  a.href=url; a.download="phiremember-"+provider+"-excerpt.json";
  a.click();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
  $("status").textContent="Download requested. Keep the file local; choose its provider explicitly during import.";
});
