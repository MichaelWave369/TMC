// Pure offline draft operations. The output describes operator assertions, not authenticated provider history.
export const PROVIDERS = Object.freeze(["chatgpt","claude","gemini","grok","kimi","deepseek","copilot","perplexity","ollama","vessie","relay","meta","other"]);
export const ROLES = Object.freeze(["unknown","user","assistant","human","system","developer","tool"]);
export const MAX_MESSAGES = 256;
export const MAX_TEXT = 200000;
export const MAX_BYTES = 2 * 1024 * 1024;
const encoder = new TextEncoder();
const check = (ok, reason) => { if (!ok) throw new Error(reason); };

function field(value, limit, name, required = false) {
  check(typeof value === "string" && value.length <= limit && (!required || value.trim().length > 0), "Invalid " + name + ".");
  // TextEncoder replaces lone surrogates; refuse them rather than silently modify captured text.
  for (let i = 0; i < value.length; i++) {
    const u = value.charCodeAt(i);
    if (u >= 0xd800 && u <= 0xdbff) {
      const v = value.charCodeAt(++i);
      check(v >= 0xdc00 && v <= 0xdfff, "Invalid Unicode in " + name + ".");
    } else check(u < 0xdc00 || u > 0xdfff, "Invalid Unicode in " + name + ".");
  }
  return value;
}

export function newDraft(id) {
  return {id, provider:"", title:"", sourceReference:"", activeLeaf:"",
    captureOriginHash:"", messages:[]};
}

export function newMessage(id) {
  return {id, role:"unknown", content:"", parentId:"", timestamp:"", model:"", sourceReference:""};
}

export function addMessage(draft, id) {
  check(draft.messages.length < MAX_MESSAGES, "Message limit reached.");
  check(!draft.messages.some(m => m.id === id), "Duplicate local ID.");
  draft.messages.push(newMessage(id));
}

export function moveMessage(draft, id, direction) {
  check(direction === -1 || direction === 1, "Invalid move.");
  const index = draft.messages.findIndex(m => m.id === id);
  check(index >= 0, "Unknown message.");
  const next = index + direction;
  if (next >= 0 && next < draft.messages.length) {
    [draft.messages[index], draft.messages[next]] = [draft.messages[next], draft.messages[index]];
  }
}

export function removeMessage(draft, id) {
  check(draft.messages.some(m => m.id === id), "Unknown message.");
  check(draft.activeLeaf !== id && !draft.messages.some(m => m.parentId === id),
    "Clear references to this message before removing it.");
  draft.messages = draft.messages.filter(m => m.id !== id);
}

export function makePayload(draft) {
  check(PROVIDERS.includes(draft.provider), "Select a supported provider.");
  field(draft.id, 1024, "conversation ID", true);
  field(draft.title, 4096, "title");
  field(draft.sourceReference, 2048, "conversation source reference");
  check(!draft.captureOriginHash||/^[a-f0-9]{64}$/.test(draft.captureOriginHash), "Invalid capture origin hash.");
  check(Array.isArray(draft.messages) && draft.messages.length > 0 && draft.messages.length <= MAX_MESSAGES, "Add 1–256 messages.");
  const ids = new Set();
  let rawBytes = 0;
  for (const [i, m] of draft.messages.entries()) {
    field(m.id, 1024, "message ID", true);
    check(!ids.has(m.id), "Duplicate message ID.");
    ids.add(m.id);
    check(ROLES.includes(m.role), "Select an explicit role.");
    field(m.content, MAX_TEXT, "message " + (i + 1) + " content", true);
    field(m.parentId, 1024, "parent ID");
    field(m.timestamp, 256, "timestamp");
    field(m.model, 1024, "model");
    field(m.sourceReference, 2048, "message source reference");
    // Bound content before constructing the serialized payload.
    rawBytes += encoder.encode(m.content).length;
    check(rawBytes <= MAX_BYTES, "Draft content exceeds the byte budget.");
  }
  field(draft.activeLeaf, 1024, "active leaf");
  check(draft.activeLeaf === "" || ids.has(draft.activeLeaf), "Unknown active leaf.");
  const byId = new Map(draft.messages.map(m => [m.id, m]));
  for (const m of draft.messages) {
    let cursor = m.id;
    const seen = new Set();
    while (cursor) {
      check(byId.has(cursor), "A parent message is missing.");
      check(!seen.has(cursor), "Parent links contain a cycle.");
      seen.add(cursor);
      cursor = byId.get(cursor).parentId;
    }
  }
  return [{
    schema:"phi.remember.portable.v1",
    provider:draft.provider,
    id:draft.id,
    ...(draft.title ? {title:draft.title} : {}),
    ...(draft.activeLeaf ? {active_leaf:draft.activeLeaf} : {}),
    capture_metadata:{method:draft.captureOriginHash?"operator_reviewed_visible_stage_derived":"operator_reviewed_manual", id_origin:"capture_local",
      ...(draft.captureOriginHash ? {source_capture_sha256:draft.captureOriginHash} : {}),
      ...(draft.sourceReference ? {source_reference:draft.sourceReference} : {})},
    messages:draft.messages.map(m => ({
      id:m.id, role:m.role, content:m.content,
      ...(m.parentId ? {parent_id:m.parentId} : {}),
      ...(m.timestamp ? {timestamp:m.timestamp} : {}),
      ...(m.model ? {model:m.model} : {}),
      ...(m.sourceReference ? {source_reference:m.sourceReference} : {})
    }))
  }];
}

export function serialize(draft) {
  const text = JSON.stringify(makePayload(draft), null, 2) + "\n";
  const bytes = encoder.encode(text);
  check(bytes.length <= MAX_BYTES, "Serialized capture exceeds 2 MiB.");
  return {text, bytes};
}

export async function hashBytes(bytes, cryptography = globalThis.crypto) {
  const hash = await cryptography.subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(hash), n => n.toString(16).padStart(2,"0")).join("");
}

// A revision is captured before async review. Every edit revokes the snapshot.
export function createReviewState() {
  let revision = 0;
  let snapshot = null;
  return {
    invalidate() { revision++; snapshot = null; },
    revision() { return revision; },
    accept(expected, candidate) {
      if (expected !== revision) return false;
      snapshot = Object.freeze({...candidate});
      return true;
    },
    approved(draft, attested) {
      check(attested && snapshot, "Review and attest the current draft first.");
      const current = serialize(draft);
      check(current.text === snapshot.text, "Draft changed; review again.");
      return {text:snapshot.text, digest:snapshot.digest};
    }
  };
}
