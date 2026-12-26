import {PROVIDERS,ROLES,MAX_MESSAGES,MAX_TEXT,MAX_BYTES,newDraft,addMessage,serialize,hashBytes} from "./studio-core.mjs";
export const STAGE_SCHEMA="phi.remember.visible-selection.v1";
const encoder=new TextEncoder();
const check=(ok,msg)=>{if(!ok)throw new Error(msg);};
const exactKeys=(value,keys)=>value&&typeof value==="object"&&!Array.isArray(value)&&
  Object.keys(value).length===keys.length&&keys.every(k=>Object.hasOwn(value,k));

export function validateStage(input) {
  check(exactKeys(input,["schema","provider","mode","scope","excluded_nodes","messages"]),"Unrecognized capture stage.");
  check(input.schema===STAGE_SCHEMA&&input.scope==="single_selected_range","Unsupported stage scope.");
  check(PROVIDERS.includes(input.provider),"Select a supported provider.");
  check(input.mode==="structured"||input.mode==="unknown","Unsupported stage mode.");
  check(Number.isInteger(input.excluded_nodes)&&input.excluded_nodes>=0&&input.excluded_nodes<=24000,"Invalid exclusion count.");
  check(Array.isArray(input.messages)&&input.messages.length>=1&&input.messages.length<=MAX_MESSAGES,"Invalid message count.");
  check(input.mode!=="unknown"||input.messages.length===1,"Unknown-mode stage requires one message.");
  let bytes=0;
  const messages=input.messages.map(m=>{
    check(exactKeys(m,["role","content"])&&ROLES.includes(m.role),"Invalid message shape or role.");
    check(input.mode!=="unknown"||m.role==="unknown","Unknown-mode role must remain unknown.");
    check(typeof m.content==="string"&&m.content.length<=MAX_TEXT&&m.content.trim(),"Invalid selected message.");
    // Refuse lone surrogates before TextEncoder replaces them.
    check(!/[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/u.test(m.content),"Invalid Unicode.");
    bytes+=encoder.encode(m.content).length;
    check(bytes<=MAX_BYTES,"Capture exceeds 2 MiB.");
    return {role:m.role,content:m.content};
  });
  return {schema:STAGE_SCHEMA,provider:input.provider,mode:input.mode,scope:"single_selected_range",
          excluded_nodes:input.excluded_nodes,messages};
}

export function stageFromResult(provider,mode,result) {
  check(result?.ok===true,"No complete eligible selection.");
  return validateStage({schema:STAGE_SCHEMA,provider,mode,scope:"single_selected_range",
    excluded_nodes:result.excluded_nodes,messages:result.messages});
}

export function stageBytes(input) {
  const text=JSON.stringify(validateStage(input),null,2)+"\n";
  const bytes=encoder.encode(text);
  check(bytes.length<=MAX_BYTES,"Serialized stage exceeds 2 MiB.");
  return {text,bytes};
}

export async function draftFromStage(bytes,idFactory,cryptography=globalThis.crypto) {
  check(bytes instanceof Uint8Array&&bytes.length>0&&bytes.length<=MAX_BYTES,"Invalid stage file size.");
  const text=new TextDecoder("utf-8",{fatal:true}).decode(bytes);
  let parsed;
  try{parsed=JSON.parse(text);}catch{throw new Error("Invalid stage JSON.");}
  const stage=validateStage(parsed);
  // Require canonical producer bytes to reject duplicate keys, altered formatting, BOM and unknown fields.
  const expected=stageBytes(stage);
  check(expected.text===text&&expected.bytes.length===bytes.length,"Stage was not emitted in the expected exact format.");
  const draft=newDraft(idFactory());
  draft.provider=stage.provider;
  draft.captureOriginHash=await hashBytes(bytes,cryptography);
  for(const [i,m] of stage.messages.entries()){
    addMessage(draft,idFactory());
    Object.assign(draft.messages.at(-1),{role:m.role,content:m.content,
      sourceReference:`visible-selection:row:${i+1}`});
  }
  serialize(draft); // ensure final portable budget also holds
  return {draft,stage};
}
