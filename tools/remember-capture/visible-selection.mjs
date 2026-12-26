// This entire function is injected once into the explicitly selected active top frame.
// It must have no external closures. The page is untrusted; do not execute page text,
// inspect storage, read attributes other than role/visibility markers, or follow links.
export function collectVisibleSelection(mode) {
  const MAX_NODES=24000, MAX_DEPTH=128, MAX_GROUPS=256, MAX_TEXT=200000, MAX_BYTES=2*1024*1024;
  const roles=["user","assistant","human","system","developer","tool","unknown"];
  const markers=["data-message-author-role","data-message-role"];
  const forbidden=new Set(["INPUT","TEXTAREA","SELECT","OPTION","BUTTON","SCRIPT","STYLE",
    "TEMPLATE","NOSCRIPT","IFRAME","OBJECT","EMBED","SVG","CANVAS"]);
  const fail=code=>({ok:false,code});
  if(mode!=="structured"&&mode!=="unknown")return fail("unsupported_mode");
  try {
    const selection=window.getSelection();
    if(!selection||selection.rangeCount!==1||selection.isCollapsed)return fail("one_selection_required");
    const range=selection.getRangeAt(0);
    const root=range.commonAncestorContainer;
    if(!root||!document.contains(root))return fail("unsupported_selection");
    const groups=[],seenMarkers=new Set();
    let visited=0,excluded=0,bytes=0,lastMarker=null;
    const encoder=new TextEncoder();

    function ancestors(text) {
      let depth=0,marker=null,role=null;
      for(let el=text.parentElement;el;el=el.parentElement){
        if(++depth>MAX_DEPTH)return {blocked:true};
        if(forbidden.has(el.tagName.toUpperCase())||el.isContentEditable||
            el.hasAttribute("hidden")||el.hasAttribute("inert")||el.getAttribute("aria-hidden")==="true")
          return {blocked:true};
        const style=window.getComputedStyle(el);
        if(style.display==="none"||style.visibility==="hidden"||style.visibility==="collapse"||
           style.contentVisibility==="hidden"||Number(style.opacity)===0||
           (style.webkitTextSecurity&&style.webkitTextSecurity!=="none"))return {blocked:true};
        if(mode==="structured"){
          const values=markers.filter(attr=>el.hasAttribute(attr)).map(attr=>el.getAttribute(attr));
          if(values.length){
            if(marker||values.some(v=>v!==values[0]))return {ambiguous:true};
            marker=el;role=roles.includes(values[0])?values[0]:"unknown";
          }
        }
      }
      return {marker,role};
    }

    function consume(node) {
      if(++visited>MAX_NODES)return "node_budget";
      if(node.nodeType!==3||!range.intersectsNode(node))return null;
      const start=node===range.startContainer?range.startOffset:0;
      const end=node===range.endContainer?range.endOffset:node.length;
      if(end<=start)return null;
      const info=ancestors(node);
      if(info.blocked){excluded++;return null;}
      const probe=document.createRange();
      probe.setStart(node,start);probe.setEnd(node,end);
      if(!Array.from(probe.getClientRects()).some(r=>r.width>0&&r.height>0)){
        excluded++;return null;
      }
      if(info.ambiguous)return "ambiguous_marker";
      if(end-start>MAX_TEXT)return "message_budget";
      // Read only the selected substring, after the visibility/ancestor checks.
      const slice=node.data.slice(start,end);
      if(mode==="structured"&&!info.marker){
        if(slice.trim())return "unmarked_selected_text";
        return null;
      }
      bytes+=encoder.encode(slice).length;
      if(bytes>MAX_BYTES)return "byte_budget";
      const marker=mode==="structured"?info.marker:root;
      const role=mode==="structured"?info.role:"unknown";
      if(groups.length===0||lastMarker!==marker){
        if(seenMarkers.has(marker))return "noncontiguous_marker";
        if(groups.length>=MAX_GROUPS)return "message_count_budget";
        seenMarkers.add(marker);lastMarker=marker;
        groups.push({role,content:""});
      }
      const group=groups[groups.length-1];
      if(group.content.length+slice.length>MAX_TEXT)return "message_budget";
      group.content+=slice;
      return null;
    }
    let error=consume(root);
    if(error)return fail(error);
    const walker=document.createTreeWalker(root,NodeFilter.SHOW_ALL);
    for(let node=walker.nextNode();node;node=walker.nextNode()){
      error=consume(node);if(error)return fail(error);
    }
    // No empty dialogue rows or claimed branch structure.
    const messages=groups.filter(g=>g.content.trim());
    if(!messages.length)return fail("no_eligible_text");
    return {ok:true,messages,excluded_nodes:excluded};
  }catch{
    // Do not return raw exception text, DOM, attributes, URLs, or partial messages.
    return fail("selection_unavailable");
  }
}
