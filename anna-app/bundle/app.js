import { AnnaAppRuntime } from "/static/anna-apps/_sdk/latest/index.js";

const $ = (id) => document.getElementById(id);
const STATE_KEY = "ai-vector-studio/state/v1";
const MAX_SAVED = 5;
const MAX_SVG_BYTES = 180_000;

const ui = {
  dropzone: $("dropzone"), fileInput: $("fileInput"), sourcePreview: $("sourcePreview"),
  sourcePreviewWrap: $("sourcePreviewWrap"), clearImage: $("clearImage"), sampleBtn: $("sampleBtn"),
  mode: $("mode"), prompt: $("prompt"), generateBtn: $("generateBtn"), status: $("status"),
  savedList: $("savedList"), storageBadge: $("storageBadge"), themeBtn: $("themeBtn"),
  emptyState: $("emptyState"), svgPreview: $("svgPreview"), copyBtn: $("copyBtn"),
  downloadBtn: $("downloadBtn"), chatBtn: $("chatBtn"), saveBtn: $("saveBtn"),
  cert: $("cert"), codeEditor: $("codeEditor"), applyBtn: $("applyBtn"),
};

let anna = null;
let state = {
  sourceName: "", sourceDataUrl: "", mode: "auto", prompt: "", svg: "",
  saved: [], lastMeta: null, bootedOnce: false,
};
let busy = false;

function setStatus(message, kind = "") {
  ui.status.textContent = message;
  ui.status.className = `status ${kind}`.trim();
}

function setBadge(text, kind = "") {
  ui.storageBadge.textContent = text;
  ui.storageBadge.className = `badge ${kind}`.trim();
}

function b64FromDataUrl(dataUrl) {
  const comma = dataUrl.indexOf(",");
  return comma >= 0 ? dataUrl.slice(comma + 1) : dataUrl;
}

function mimeFromDataUrl(dataUrl) {
  const match = /^data:([^;,]+)/.exec(dataUrl || "");
  return match ? match[1] : "image/png";
}

function extractSvg(text) {
  if (!text) return "";
  let cleaned = String(text).replace(/```(?:svg|xml)?/gi, "").replace(/```/g, "").trim();
  const start = cleaned.search(/<svg[\s>]/i);
  if (start < 0) return "";
  const end = cleaned.lastIndexOf("</svg>");
  cleaned = end > start ? cleaned.slice(start, end + 6) : cleaned.slice(start);
  return cleaned.trim();
}

function sanitizeSvg(svg) {
  const doc = new DOMParser().parseFromString(svg, "image/svg+xml");
  if (doc.querySelector("parsererror") || !doc.documentElement || doc.documentElement.localName !== "svg") {
    throw new Error("The model did not return valid SVG.");
  }
  const root = doc.documentElement;
  const walk = (node) => {
    for (const child of Array.from(node.children || [])) {
      const tag = String(child.localName || "").toLowerCase();
      if (["script", "foreignobject", "iframe", "object", "embed"].includes(tag)) {
        child.remove();
        continue;
      }
      for (const attr of Array.from(child.attributes || [])) {
        const name = attr.name.toLowerCase();
        const value = attr.value.trim().toLowerCase();
        if (name.startsWith("on") || (name === "href" && /^(javascript|data:text\/html):/.test(value))) {
          child.removeAttribute(attr.name);
        }
      }
      walk(child);
    }
  };
  walk(root);
  return new XMLSerializer().serializeToString(root);
}

function svgStats(svg) {
  const doc = new DOMParser().parseFromString(svg, "image/svg+xml");
  const elements = doc.querySelectorAll("*").length;
  const colors = new Set();
  doc.querySelectorAll("*").forEach((el) => {
    for (const attr of ["fill", "stroke"]) {
      const value = el.getAttribute(attr);
      if (value && /^#[0-9a-f]{3,8}$/i.test(value)) colors.add(value.toLowerCase());
    }
  });
  return { bytes: new Blob([svg]).size, elements, colors: colors.size };
}

function renderSource() {
  if (state.sourceDataUrl) {
    ui.sourcePreview.src = state.sourceDataUrl;
    ui.sourcePreviewWrap.classList.remove("hidden");
  } else {
    ui.sourcePreviewWrap.classList.add("hidden");
  }
  ui.generateBtn.disabled = !state.sourceDataUrl || busy;
}

function renderSvg() {
  const has = Boolean(state.svg);
  ui.emptyState.classList.toggle("hidden", has);
  ui.svgPreview.classList.toggle("hidden", !has);
  if (has) {
    ui.svgPreview.src = `data:image/svg+xml;base64,${btoa(unescape(encodeURIComponent(state.svg)))}`;
    const stats = svgStats(state.svg);
    ui.cert.textContent = `${stats.elements} elements · ${stats.colors} named colors · ${(stats.bytes / 1024).toFixed(1)} KB`;
    if (ui.codeEditor.value !== state.svg) ui.codeEditor.value = state.svg;
  } else {
    ui.svgPreview.removeAttribute("src");
    ui.cert.textContent = "";
  }
  [ui.copyBtn, ui.downloadBtn, ui.chatBtn, ui.saveBtn, ui.applyBtn].forEach((btn) => { btn.disabled = !has; });
}

function renderSaved() {
  if (!state.saved.length) {
    ui.savedList.innerHTML = '<p class="muted">None yet.</p>';
    return;
  }
  ui.savedList.innerHTML = "";
  state.saved.forEach((entry, index) => {
    const row = document.createElement("div");
    row.className = "saved-item";
    const name = document.createElement("span");
    name.className = "name";
    name.textContent = entry.title || `Output ${index + 1}`;
    const open = document.createElement("button");
    open.className = "link-btn";
    open.textContent = "Open";
    open.onclick = () => {
      state.svg = entry.svg;
      state.lastMeta = entry.meta || null;
      renderSvg();
      switchTab("preview");
      setStatus("Opened saved output.", "ok");
    };
    const del = document.createElement("button");
    del.className = "link-btn";
    del.textContent = "×";
    del.onclick = () => {
      state.saved.splice(index, 1);
      renderSaved();
      void persist();
    };
    row.append(name, open, del);
    ui.savedList.appendChild(row);
  });
}

function applyPayload(payload) {
  if (!payload || typeof payload !== "object") return;
  if (typeof payload.prompt === "string" && payload.prompt) ui.prompt.value = payload.prompt;
  if (["auto", "precision", "illustration", "photo"].includes(payload.mode)) ui.mode.value = payload.mode;
  state.prompt = ui.prompt.value;
  state.mode = ui.mode.value;
}

function switchTab(name) {
  document.querySelectorAll(".tab").forEach((tab) => {
    const active = tab.dataset.tab === name;
    tab.classList.toggle("active", active);
    tab.setAttribute("aria-selected", String(active));
  });
  $("panel-preview").classList.toggle("hidden", name !== "preview");
  $("panel-code").classList.toggle("hidden", name !== "code");
}

function hydrate(data) {
  if (!data || typeof data !== "object") return;
  state = { ...state, ...data };
  ui.mode.value = state.mode || "auto";
  ui.prompt.value = state.prompt || "";
  renderSource();
  renderSvg();
  renderSaved();
}

async function persist() {
  if (!anna) { setBadge("session", ""); return false; }
  // The source image can be multi-hundred-KB base64 and cannot live in the
  // 256 KB state bucket. Persist settings + SVG outputs; the image stays in
  // the current session only, which the status bar states explicitly.
  const snapshot = {
    mode: state.mode,
    prompt: state.prompt,
    svg: state.svg.slice(0, 80_000),
    saved: state.saved.slice(0, 3).map((item) => ({
      ...item,
      svg: item.svg.slice(0, 50_000),
    })),
    lastMeta: state.lastMeta,
    bootedOnce: true,
    theme: document.documentElement.dataset.theme,
  };
  try {
    await anna.storage.set({ key: STATE_KEY, value: snapshot, scope: "app" });
    setBadge("saved to Anna", "durable");
    return true;
  } catch (error) {
    setBadge("save failed", "failed");
    setStatus(`Could not save to Anna: ${error.message}`, "err");
    return false;
  }
}

function buildMessages(instruction) {
  const modeText = state.mode === "auto" ? "faithful, clean vector" : state.mode;
  const systemPrompt = [
    "You are an expert vector artist. Convert the user's image into a single self-contained SVG.",
    "Output ONLY the SVG element. No prose, no markdown fences, no XML declaration.",
    "Use a viewBox matching the image. Prefer clean paths and shapes over embedded raster.",
    `Style: ${modeText}.`,
    "Never use scripts, foreignObject, external references, or event handlers.",
    "Keep the SVG compact and well-formed.",
  ].join(" ");
  return [
    { role: "system", content: { type: "text", text: systemPrompt } },
    {
      role: "user",
      content: [
        { type: "text", text: instruction || "Trace this image into editable SVG." },
        { type: "image", data: b64FromDataUrl(state.sourceDataUrl), mimeType: mimeFromDataUrl(state.sourceDataUrl) },
      ],
    },
  ];
}

async function completeWithContinuation(messages) {
  let reply = await anna.llm.complete({ messages, maxTokens: 6000, temperature: 0.2 });
  let text = reply.content?.text || "";
  for (let take = 0; take < 2 && reply.stopReason === "maxTokens"; take += 1) {
    setStatus(`SVG truncated — continuing (${take + 1}/2)…`);
    const followup = [
      ...messages,
      { role: "assistant", content: { type: "text", text } },
      { role: "user", content: { type: "text", text: "Continue the SVG exactly where you stopped. Output only the remaining characters, no repetition, no preamble." } },
    ];
    reply = await anna.llm.complete({ messages: followup, maxTokens: 6000, temperature: 0.2 });
    text += reply.content?.text || "";
  }
  return { text, reply };
}

async function generate() {
  if (!state.sourceDataUrl || busy) return;
  busy = true;
  ui.generateBtn.disabled = true;
  setStatus("Asking Anna's AI to trace the image…");
  try {
    if (!anna) throw new Error("Anna host connection is unavailable.");
    const instruction = ui.prompt.value.trim();
    const { text, reply } = await completeWithContinuation(buildMessages(instruction));
    const svg = sanitizeSvg(extractSvg(text));
    if (new Blob([svg]).size > MAX_SVG_BYTES) throw new Error("SVG is too large to display (>180 KB). Try a simpler instruction.");
    state.svg = svg;
    state.prompt = instruction;
    state.mode = ui.mode.value;
    state.lastMeta = { model: reply.model, stopReason: reply.stopReason, usage: reply.usage || null };
    renderSvg();
    const model = reply.model ? ` · ${reply.model}` : "";
    setStatus(`Generated SVG${model}.`, "ok");
    await persist();
  } catch (error) {
    const code = error?.code || "";
    if (code === "quota_exceeded") setStatus("Anna AI quota exceeded. Try again later or with a smaller image.", "err");
    else if (code === "model_not_vision_capable" || /vision/i.test(error.message || "")) setStatus("Your current Anna model is not vision-capable. Switch to a vision model in Anna settings.", "err");
    else setStatus(`Generation failed: ${error.message}`, "err");
  } finally {
    busy = false;
    renderSource();
  }
}

function makeSample() {
  const canvas = document.createElement("canvas");
  canvas.width = 512; canvas.height = 512;
  const ctx = canvas.getContext("2d");
  const gradient = ctx.createLinearGradient(0, 0, 512, 512);
  gradient.addColorStop(0, "#6ea8fe"); gradient.addColorStop(1, "#b083f0");
  ctx.fillStyle = gradient; ctx.fillRect(0, 0, 512, 512);
  ctx.fillStyle = "#0e1116";
  ctx.beginPath(); ctx.arc(256, 240, 120, 0, Math.PI * 2); ctx.fill();
  ctx.fillStyle = "#e8edf4";
  ctx.font = "bold 64px sans-serif"; ctx.textAlign = "center";
  ctx.fillText("AVS", 256, 262);
  state.sourceDataUrl = canvas.toDataURL("image/png");
  state.sourceName = "sample-shape.png";
  renderSource();
  setStatus("Sample loaded. Generate an SVG.", "ok");
}

async function saveOutput() {
  if (!state.svg) return;
  const entry = {
    title: (ui.prompt.value.trim() || state.sourceName || "Vector").slice(0, 60),
    svg: state.svg,
    meta: state.lastMeta,
    createdAt: new Date().toISOString(),
  };
  state.saved = [entry, ...state.saved].slice(0, MAX_SAVED);
  renderSaved();
  const ok = await persist();
  if (ok) setStatus("Saved to your Anna library — see Saved outputs.", "ok");
}

function download() {
  if (!state.svg) return;
  const blob = new Blob([state.svg], { type: "image/svg+xml" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url; a.download = `${(state.sourceName || "vector").replace(/\.[^.]+$/, "")}.svg`;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

async function copySvg() {
  if (!state.svg) return;
  try {
    await navigator.clipboard.writeText(state.svg);
    setStatus("SVG copied.", "ok");
  } catch {
    switchTab("code");
    ui.codeEditor.focus(); ui.codeEditor.select();
    setStatus("Clipboard blocked — select and copy the source in the Code tab.", "");
  }
}

async function shareToChat() {
  if (!state.svg || !anna) return;
  try {
    await anna.chat.append_artifact({
      artifact: {
        kind: "text",
        summary: "AI Vector Studio SVG",
        data: { svg: state.svg, source: state.sourceName, prompt: state.prompt, meta: state.lastMeta },
      },
    });
    setStatus("Result sent to chat.", "ok");
  } catch (error) {
    setStatus(`Could not send to chat: ${error.message}`, "err");
  }
}

function loadFile(file) {
  if (!file || !file.type.startsWith("image/")) { setStatus("Choose an image file.", "err"); return; }
  if (file.size > 20 * 1024 * 1024) { setStatus("Image must be under 20 MB.", "err"); return; }
  const reader = new FileReader();
  reader.onload = () => {
    state.sourceDataUrl = String(reader.result);
    state.sourceName = file.name;
    renderSource();
    setStatus(`${file.name} loaded. Generate an SVG.`, "ok");
  };
  reader.onerror = () => setStatus("Could not read that file.", "err");
  reader.readAsDataURL(file);
}

function wireEvents() {
  ui.dropzone.addEventListener("click", () => ui.fileInput.click());
  ui.dropzone.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") ui.fileInput.click(); });
  ui.fileInput.addEventListener("change", (e) => loadFile(e.target.files?.[0]));
  ["dragenter", "dragover"].forEach((type) => ui.dropzone.addEventListener(type, (e) => { e.preventDefault(); ui.dropzone.classList.add("drag"); }));
  ["dragleave", "drop"].forEach((type) => ui.dropzone.addEventListener(type, (e) => { e.preventDefault(); ui.dropzone.classList.remove("drag"); }));
  ui.dropzone.addEventListener("drop", (e) => loadFile(e.dataTransfer?.files?.[0]));
  ui.clearImage.addEventListener("click", () => { state.sourceDataUrl = ""; state.sourceName = ""; renderSource(); setStatus("Image removed."); });
  ui.sampleBtn.addEventListener("click", makeSample);
  ui.generateBtn.addEventListener("click", () => void generate());
  ui.copyBtn.addEventListener("click", () => void copySvg());
  ui.downloadBtn.addEventListener("click", download);
  ui.chatBtn.addEventListener("click", () => void shareToChat());
  ui.saveBtn.addEventListener("click", () => void saveOutput());
  ui.applyBtn.addEventListener("click", () => {
    const next = ui.codeEditor.value.trim();
    if (!next) return;
    try {
      state.svg = sanitizeSvg(next);
      renderSvg();
      setStatus("SVG applied.", "ok");
    } catch (error) { setStatus(error.message, "err"); }
  });
  ui.prompt.addEventListener("input", () => { state.prompt = ui.prompt.value; });
  ui.mode.addEventListener("change", () => { state.mode = ui.mode.value; });
  document.querySelectorAll(".tab").forEach((tab) => tab.addEventListener("click", () => switchTab(tab.dataset.tab)));
  ui.themeBtn.addEventListener("click", () => {
    const next = document.documentElement.dataset.theme === "light" ? "dark" : "light";
    document.documentElement.dataset.theme = next;
    void persist();
  });
}

async function main() {
  wireEvents();
  try {
    anna = await AnnaAppRuntime.connect();
  } catch {
    setStatus("Standalone preview — Anna host APIs unavailable.", "");
    renderSource(); renderSvg(); renderSaved();
    return;
  }
  await anna.window.set_title({ title: "AI Vector Studio" });
  anna.onThemeChange?.(({ theme }) => { document.documentElement.dataset.theme = theme; });
  if (anna.runtimeState?.theme) document.documentElement.dataset.theme = anna.runtimeState.theme;

  let stored = null;
  try { stored = await anna.storage.get({ key: STATE_KEY, scope: "app" }); } catch { /* first run */ }
  if (stored?.value) hydrate(stored.value);
  else if (anna.runtimeState && Object.keys(anna.runtimeState).length) hydrate(anna.runtimeState);

  if (anna.entryPayload) applyPayload(anna.entryPayload);
  anna.on("entry_payload", applyPayload);
  anna.on("runtime_state_synced", (next) => { if (next?.value) hydrate(next.value); else hydrate(next); });

  renderSource(); renderSvg(); renderSaved();
  setStatus("Ready. Choose an image or use the sample.", "");
  if (!stored?.value) setBadge("session", "");
}

main();
