/* KB Assistant — chat UI logic (no framework, no build step). */
"use strict";

// ---------------------------------------------------------------- icons
const ICONS = {
  plus: '<path d="M12 5v14M5 12h14"/>',
  menu: '<path d="M4 6h16M4 12h16M4 18h16"/>',
  send: '<path d="M5 12h14M13 6l6 6-6 6"/>',
  x: '<path d="M18 6 6 18M6 6l12 12"/>',
  file: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8l-5-5Z"/><path d="M14 3v5h5M9 13h6M9 17h4"/>',
  trash: '<path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/>',
  copy: '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V5a1 1 0 0 1 1-1h10"/>',
  up: '<path d="M7 10v10H4V10h3Zm0 0 4-7a2 2 0 0 1 3 2l-1 5h5a2 2 0 0 1 2 2.3l-1.3 6A2 2 0 0 1 16.7 20H7"/>',
  down: '<path d="M7 14V4H4v10h3Zm0 0 4 7a2 2 0 0 0 3-2l-1-5h5a2 2 0 0 0 2-2.3l-1.3-6A2 2 0 0 0 16.7 4H7"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>',
  alert: '<path d="M12 9v4M12 17h.01"/><path d="M10.3 3.9 2 18a2 2 0 0 0 1.7 3h16.6a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z"/>',
};
const svg = (name) =>
  `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${ICONS[name] || ""}</svg>`;
const icon = (name) => `<span class="icon">${svg(name)}</span>`;
function hydrateIcons(root = document) {
  root.querySelectorAll("[data-icon]").forEach((el) => { el.innerHTML = svg(el.dataset.icon); });
}

// ---------------------------------------------------------------- helpers
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const ext = (name) => (name.includes(".") ? name.split(".").pop().toLowerCase() : "");
const uid = () => Math.random().toString(36).slice(2, 10) + Date.now().toString(36);
// Shown in the UI instead of the raw file name: no extension, no underscores.
const displayName = (name) => String(name || "").replace(/\.[^.]+$/, "").replace(/_+/g, " ").replace(/\s+/g, " ").trim();
const docName = (id) => { const d = state.docs.find((x) => x.id === id); return d ? displayName(d.name) : ""; };

function toast(text, ms = 2600) {
  const t = $("toast");
  t.textContent = text;
  t.classList.add("show");
  clearTimeout(toast._t);
  toast._t = setTimeout(() => t.classList.remove("show"), ms);
}

async function api(path, options = {}) {
  const res = await fetch(path, options);
  let body = null;
  try { body = await res.json(); } catch { /* empty body */ }
  if (!res.ok) throw new Error((body && (body.detail || body.error)) || `HTTP ${res.status}`);
  return body;
}

// ---------------------------------------------------------------- markdown (safe: escapes first)
function inlineMd(text) {
  const codes = [];
  let s = esc(text).replace(/`([^`]+)`/g, (_, c) => { codes.push(c); return `\u0000${codes.length - 1}\u0000`; });
  s = s.replace(/\[([^\]]+)\]\(((?:https?:\/\/|\/)[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
  s = s.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>").replace(/__([^_]+)__/g, "<strong>$1</strong>");
  s = s.replace(/(^|[^*\w])\*([^*\n]+)\*(?!\*)/g, "$1<em>$2</em>");
  s = s.replace(/\[(S\d+)\]/g, '<button class="cite" data-cite="$1" title="Show source $1">$1</button>');
  return s.replace(/\u0000(\d+)\u0000/g, (_, i) => `<code>${codes[i]}</code>`);
}

function renderMarkdown(src) {
  const lines = String(src || "").replace(/\r\n/g, "\n").split("\n");
  const out = [];
  let i = 0;
  const isTableSep = (l) => /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(l);
  const cells = (l) => l.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());

  while (i < lines.length) {
    const line = lines[i];
    if (/^\s*```/.test(line)) {                                   // fenced code
      const buf = [];
      i++;
      while (i < lines.length && !/^\s*```/.test(lines[i])) buf.push(lines[i++]);
      i++;
      out.push(`<pre><code>${esc(buf.join("\n"))}</code></pre>`);
      continue;
    }
    const h = line.match(/^(#{1,4})\s+(.*)$/);                   // heading
    if (h) { out.push(`<h${h[1].length}>${inlineMd(h[2])}</h${h[1].length}>`); i++; continue; }

    if (line.includes("|") && i + 1 < lines.length && isTableSep(lines[i + 1])) {   // table
      const head = cells(line);
      i += 2;
      const rows = [];
      while (i < lines.length && lines[i].includes("|") && lines[i].trim()) rows.push(cells(lines[i++]));
      out.push('<div class="table-wrap"><table><thead><tr>' + head.map((c) => `<th>${inlineMd(c)}</th>`).join("") +
        "</tr></thead><tbody>" + rows.map((r) => "<tr>" + r.map((c) => `<td>${inlineMd(c)}</td>`).join("") + "</tr>").join("") +
        "</tbody></table></div>");
      continue;
    }
    if (/^\s*([-*+]|\d+[.)])\s+/.test(line)) {                     // list
      const ordered = /^\s*\d+[.)]\s+/.test(line);
      const items = [];
      while (i < lines.length && /^\s*([-*+]|\d+[.)])\s+/.test(lines[i])) {
        let item = lines[i].replace(/^\s*([-*+]|\d+[.)])\s+/, "");
        i++;
        while (i < lines.length && /^\s{2,}\S/.test(lines[i]) && !/^\s*([-*+]|\d+[.)])\s+/.test(lines[i])) item += " " + lines[i++].trim();
        items.push(`<li>${inlineMd(item)}</li>`);
      }
      out.push(ordered ? `<ol>${items.join("")}</ol>` : `<ul>${items.join("")}</ul>`);
      continue;
    }
    if (/^\s*>\s?/.test(line)) {                                    // quote
      const buf = [];
      while (i < lines.length && /^\s*>\s?/.test(lines[i])) buf.push(lines[i++].replace(/^\s*>\s?/, ""));
      out.push(`<blockquote>${inlineMd(buf.join(" "))}</blockquote>`);
      continue;
    }
    if (!line.trim()) { i++; continue; }
    const buf = [];                                                 // paragraph
    while (i < lines.length && lines[i].trim() && !/^(#{1,4}\s|\s*```|\s*([-*+]|\d+[.)])\s+|\s*>)/.test(lines[i]) &&
           !(lines[i].includes("|") && i + 1 < lines.length && isTableSep(lines[i + 1]))) buf.push(lines[i++]);
    out.push(`<p>${buf.map(inlineMd).join("<br>")}</p>`);
  }
  return out.join("");
}

// ---------------------------------------------------------------- state
const store = {
  get chats() { try { return JSON.parse(localStorage.getItem("kb.chats") || "[]"); } catch { return []; } },
  set chats(v) { localStorage.setItem("kb.chats", JSON.stringify(v.slice(0, 40))); },
};
const state = {
  chats: store.chats,
  currentId: localStorage.getItem("kb.current") || null,
  docs: [],                                         // [{id, name}] from the server, indexed documents only
  docId: localStorage.getItem("kb.doc") || "",      // selected document ("" = all documents)
  busy: false,
  health: null,
};

const current = () => state.chats.find((c) => c.id === state.currentId) || null;
function saveChats() { store.chats = state.chats; localStorage.setItem("kb.current", state.currentId || ""); }
function saveDoc() { localStorage.setItem("kb.doc", state.docId); }

function newChat() {
  state.currentId = null;
  saveChats();
  renderAll();
  $("input").focus();
}

function ensureChat(firstQuestion) {
  let chat = current();
  if (!chat) {
    chat = { id: uid(), title: firstQuestion.slice(0, 60), messages: [], updated: Date.now(), docId: state.docId };
    state.chats.unshift(chat);
    state.currentId = chat.id;
  }
  return chat;
}

// ---------------------------------------------------------------- chat list
function renderChatList() {
  const list = $("chatList");
  if (!state.chats.length) { list.innerHTML = '<div class="chat-empty">No chats yet</div>'; return; }
  list.innerHTML = state.chats.map((c) => `
    <div class="chat-item ${c.id === state.currentId ? "active" : ""}" data-id="${c.id}" role="button" tabindex="0">
      <span class="t">${esc(c.title)}</span>
      <button class="del" data-del="${c.id}" aria-label="Delete chat" title="Delete chat">${icon("trash")}</button>
    </div>`).join("");
}

$("chatList").addEventListener("click", (e) => {
  const del = e.target.closest("[data-del]");
  if (del) {
    state.chats = state.chats.filter((c) => c.id !== del.dataset.del);
    if (state.currentId === del.dataset.del) state.currentId = null;
    saveChats(); renderAll();
    return;
  }
  const item = e.target.closest(".chat-item");
  if (item) {
    state.currentId = item.dataset.id;
    state.docId = current().docId || "";              // a chat keeps the document it was about
    saveChats(); saveDoc(); renderAll(); $("app").classList.remove("sidebar-open");
  }
});

// ---------------------------------------------------------------- messages
function welcomeHtml() {
  if (!state.docs.length) {
    return `<div class="welcome"><div class="avatar">KB</div><h1>Knowledge Base Assistant</h1>
      <p>No documents are available yet.</p>
      <div class="empty-kb">Documents are added on the server by an administrator. Once they are indexed,
      choose one from the <b>Document</b> list at the top and ask your questions.</div></div>`;
  }
  if (state.docId) {
    const name = docName(state.docId);
    const qs = ["Summarize this document", "What are the key rules or requirements?",
                "Who does this apply to?", "What are the responsibilities described?"];
    return `<div class="welcome"><div class="avatar">KB</div><h1>Ask about this document</h1>
      <p>${icon("file")} <b>${esc(name)}</b><br>Answers come only from this document. Follow-up questions are understood in context.</p>
      <div class="suggestions">${qs.map((q) => `<button class="suggestion" data-q="${esc(q)}">${esc(q)}</button>`).join("")}</div></div>`;
  }
  const n = state.docs.length;
  return `<div class="welcome"><div class="avatar">KB</div><h1>How can I help?</h1>
    <p>Choose a document to ask about, or just type a question to search ${n === 1 ? "the knowledge base" : `all ${n} documents`}.</p>
    <div class="suggestions">${state.docs.slice(0, 6).map((d) => `<button class="suggestion" data-pick="${esc(d.id)}">
      ${icon("file")} ${esc(displayName(d.name))}<small>Ask about this document</small></button>`).join("")}</div></div>`;
}

function sourcesHtml(cits) {
  if (!cits || !cits.length) return "";
  return `<div class="sources"><div class="sources-label">Sources</div>${cits.map((c) => `
    <div class="source" data-sid="${esc(c.id)}">
      <div class="source-head" data-toggle role="button" tabindex="0" title="Show the passage used">
        <span class="source-id">${esc(c.id)}</span>
        <span class="ftype ${esc(ext(c.document))}">${esc(ext(c.document).toUpperCase() || "FILE")}</span>
        <span class="source-name">${esc(displayName(c.document))}</span>
        <span class="source-loc">${esc(c.location || "")}</span>
      </div>
      <div class="source-excerpt">${esc(c.excerpt)}</div>
    </div>`).join("")}</div>`;
}

function messageHtml(m, idx) {
  if (m.role === "note") return `<div class="note">${icon("file")}<span>${esc(m.content)}</span></div>`;
  if (m.role === "user") return `<div class="msg user"><div class="bubble-user">${esc(m.content)}</div></div>`;
  let body;
  if (m.outcome === "refused_no_match" || m.outcome === "refused_by_llm") {
    body = `<div class="answer refusal">${icon("info")}<div>${esc(m.content)}</div></div>`;
  } else if (m.outcome === "error") {
    body = `<div class="answer error">${icon("alert")}<div>${esc(m.content)}</div></div>`;
  } else {
    body = `<div class="answer">${renderMarkdown(m.content)}</div>${sourcesHtml(m.citations)}`;
  }
  const canRate = m.query_id && m.outcome !== "greeting";
  const actions = `<div class="msg-actions">
      <button class="icon-btn" data-copy="${idx}" title="Copy answer" aria-label="Copy answer">${icon("copy")}</button>
      ${canRate ? `<button class="icon-btn ${m.feedback === 1 ? "on" : ""}" data-rate="1" data-idx="${idx}" title="Helpful" aria-label="Helpful">${icon("up")}</button>
      <button class="icon-btn ${m.feedback === -1 ? "on" : ""}" data-rate="-1" data-idx="${idx}" title="Not helpful" aria-label="Not helpful">${icon("down")}</button>` : ""}
      ${m.latency_ms ? `<span class="meta">${(m.latency_ms / 1000).toFixed(1)}s${m.docName ? ` · ${esc(m.docName)}` : ""}</span>` : ""}
    </div>`;
  return `<div class="msg bot" data-idx="${idx}"><div class="avatar">KB</div><div class="bot-body">${body}${actions}</div></div>`;
}

function renderMessages() {
  const chat = current();
  const box = $("messages");
  $("chatTitle").textContent = chat ? chat.title : "New chat";
  if (!chat || !chat.messages.length) { box.innerHTML = welcomeHtml(); return; }
  box.innerHTML = `<div class="thread">${chat.messages.map(messageHtml).join("")}${state.busy ? typingHtml() : ""}</div>`;
  box.scrollTop = box.scrollHeight;
}

const TYPING_STEPS = ["Understanding your question…", "Searching the knowledge base…", "Reading the most relevant passages…", "Writing the answer…"];
const slowHint = () => (state.health && state.health.llm_provider === "ollama" ? " (local model: 1-3 minutes on CPU)" : "");
function typingHtml() {
  return `<div class="msg bot"><div class="avatar">KB</div><div class="typing"><span class="dots"><i></i><i></i><i></i></span><span id="typingText">${TYPING_STEPS[0]}</span></div></div>`;
}

$("messages").addEventListener("click", async (e) => {
  const sug = e.target.closest("[data-q]");
  if (sug) { ask(sug.dataset.q); return; }
  const pick = e.target.closest("[data-pick]");
  if (pick) { selectDoc(pick.dataset.pick); $("input").focus(); return; }

  const cite = e.target.closest("[data-cite]");
  if (cite) {
    const msg = cite.closest(".msg");
    const card = msg && msg.querySelector(`.source[data-sid="${cite.dataset.cite}"]`);
    if (card) {
      card.classList.add("open", "flash");
      card.scrollIntoView({ behavior: "smooth", block: "nearest" });
      setTimeout(() => card.classList.remove("flash"), 1400);
    }
    return;
  }
  const toggle = e.target.closest("[data-toggle]");
  if (toggle) { toggle.parentElement.classList.toggle("open"); return; }

  const chat = current();
  const copy = e.target.closest("[data-copy]");
  if (copy && chat) {
    const text = chat.messages[+copy.dataset.copy].content.replace(/\s?\[S\d+\]/g, "");
    await navigator.clipboard.writeText(text);
    toast("Answer copied");
    return;
  }
  const rate = e.target.closest("[data-rate]");
  if (rate && chat) {
    const m = chat.messages[+rate.dataset.idx];
    const rating = +rate.dataset.rate;
    try {
      await api("/feedback", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ query_id: m.query_id, rating }) });
      m.feedback = rating; saveChats(); renderMessages(); toast("Thanks for the feedback");
    } catch (err) { toast(`Could not save feedback: ${err.message}`); }
  }
});

// ---------------------------------------------------------------- asking
async function ask(question) {
  question = question.trim();
  if (!question || state.busy) return;
  const chat = ensureChat(question);
  // History for follow-ups: earlier turns, without error messages.
  const history = chat.messages.filter((m) => (m.role === "user" || m.role === "assistant") && m.outcome !== "error")
    .map((m) => ({ role: m.role, content: m.content }));
  chat.messages.push({ role: "user", content: question });
  chat.updated = Date.now();
  state.busy = true;
  saveChats(); renderChatList(); renderMessages(); renderDocSelect(); updateComposer();

  let step = 0;
  const ticker = setInterval(() => {
    step = Math.min(step + 1, TYPING_STEPS.length - 1);
    const el = $("typingText"); if (el) el.textContent = TYPING_STEPS[step] + (step === TYPING_STEPS.length - 1 ? slowHint() : "");
  }, 2200);

  const docIds = state.docId ? [state.docId] : [];
  const askedDoc = docName(state.docId);
  try {
    const r = await api("/chat", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, history, doc_ids: docIds }),
    });
    chat.messages.push({ role: "assistant", content: r.answer, citations: r.citations, outcome: r.outcome,
                         query_id: r.query_id, latency_ms: r.latency_ms, docName: askedDoc });
  } catch (err) {
    chat.messages.push({ role: "assistant", content: `Could not reach the assistant: ${err.message}`, outcome: "error" });
  } finally {
    clearInterval(ticker);
    state.busy = false;
    saveChats(); renderMessages(); renderDocSelect(); updateComposer();
    $("input").focus();
  }
}

const input = $("input");
function autosize() { input.style.height = "auto"; input.style.height = Math.min(input.scrollHeight, 200) + "px"; }
function updateComposer() { $("sendBtn").disabled = state.busy || !input.value.trim(); }
input.addEventListener("input", () => { autosize(); updateComposer(); });
input.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $("composer").requestSubmit(); }
});
$("composer").addEventListener("submit", (e) => {
  e.preventDefault();
  const q = input.value;
  if (!q.trim() || state.busy) return;
  input.value = ""; autosize(); updateComposer();
  ask(q);
});

// ---------------------------------------------------------------- document picker
async function refreshDocs() {
  try {
    if (!state.health) state.health = await api("/health");
    state.docs = await api("/documents");
    setStatus(true);
  } catch (err) {
    setStatus(false, err.message);
  }
  if (state.docId && state.docs.length && !state.docs.some((d) => d.id === state.docId)) {
    state.docId = "";                                  // the document was removed on the server
    saveDoc();
  }
  renderDocSelect();
  if (!current() || !current().messages.length) renderMessages();
}

function setStatus(ok, msg) {
  const el = $("status");
  el.classList.toggle("ok", ok); el.classList.toggle("err", !ok);
  const n = state.docs.length;
  $("statusText").textContent = ok ? `Connected · ${n} document${n === 1 ? "" : "s"}` : `API unreachable (${msg})`;
  const llm = state.health && state.health.llm;
  if (ok && llm) {
    $("statusText").textContent += ` · ${llm}`;
    $("statusText").title = state.health.llm_provider === "ollama"
      ? "Answers are written by a free model running on this computer" : "Answers are written by the Claude API";
  }
}

function renderDocSelect() {
  const sel = $("docSelect");
  const docs = [...state.docs].sort((a, b) => displayName(a.name).localeCompare(displayName(b.name)));
  sel.innerHTML = `<option value="">All documents</option>` +
    docs.map((d) => `<option value="${esc(d.id)}">${esc(displayName(d.name))}</option>`).join("");
  sel.value = state.docId;
  sel.disabled = state.busy;
  sel.closest(".doc-picker").classList.toggle("active", !!state.docId);
  sel.title = state.docId ? docName(state.docId) : "Answers may come from any document";
}

function selectDoc(id) {
  if (id === state.docId) return;
  state.docId = id;
  saveDoc();
  const chat = current();
  if (chat && chat.messages.length) {                  // switching document inside a conversation
    chat.docId = id;
    chat.messages.push({ role: "note", content: id ? `Now answering from: ${docName(id)}` : "Now answering from: all documents" });
    saveChats();
  }
  renderDocSelect(); renderMessages();
}

$("docSelect").addEventListener("change", (e) => selectDoc(e.target.value));

// Files dropped on the page are ignored (documents are managed on the server),
// instead of the browser navigating away to open them.
window.addEventListener("dragover", (e) => e.preventDefault());
window.addEventListener("drop", (e) => e.preventDefault());

// ---------------------------------------------------------------- layout
$("newChatBtn").addEventListener("click", newChat);
$("menuBtn").addEventListener("click", () => $("app").classList.toggle("sidebar-open"));

function renderAll() { renderChatList(); renderMessages(); renderDocSelect(); updateComposer(); }

// ---------------------------------------------------------------- start
localStorage.removeItem("kb.scope"); localStorage.removeItem("kb.panel");   // settings of the old UI
hydrateIcons();
if (state.currentId && !current()) state.currentId = null;
if (current()) state.docId = current().docId || "";
renderAll();
refreshDocs();
setInterval(refreshDocs, 30000);
input.focus();
