import { AnnaAppRuntime } from "/static/anna-apps/_sdk/latest/index.js";
import {
  CERTIFICATE_SCHEMA,
  compareMetrics,
  compactSvg,
  downloadBlob,
  ensureAccessibility,
  ensureLayerIds,
  extractSvg,
  findLayerElement,
  formatSvg,
  layerList,
  makeSample,
  measureCertificate,
  parseSvg,
  rasterize,
  sanitizeSvg,
  svgToDataUrl,
  thumbnail,
  updateLayer,
  validateSvg,
} from "./core.js";

const $ = (id) => document.getElementById(id);
const STATE_KEY = "ai-vector-studio/state/v2";
const MAX_SAVED = 4;
const MAX_SVG_BYTES = 140_000;

const ui = {
  storageBadge: $("storageBadge"), themeBtn: $("themeBtn"), footerStatus: $("footerStatus"),
  footerStats: $("footerStats"), dropzone: $("dropzone"), fileInput: $("fileInput"),
  sourcePreview: $("sourcePreview"), sourcePreviewWrap: $("sourcePreviewWrap"),
  sourceMeta: $("sourceMeta"), clearImage: $("clearImage"), sampleRow: $("sampleRow"),
  mode: $("mode"), prompt: $("prompt"), advancedToggle: $("advancedToggle"),
  advancedChevron: $("advancedChevron"), advancedSettings: $("advancedSettings"),
  detail: $("detail"), colorCount: $("colorCount"), curvePolicy: $("curvePolicy"),
  background: $("background"), palette: $("palette"), continuation: $("continuation"),
  continuationValue: $("continuationValue"), accessible: $("accessible"),
  generateBtn: $("generateBtn"), status: $("status"), savedList: $("savedList"),
  emptyState: $("emptyState"), svgPreview: $("svgPreview"), copyBtn: $("copyBtn"),
  exportFormat: $("exportFormat"), exportBtn: $("exportBtn"), chatBtn: $("chatBtn"),
  saveBtn: $("saveBtn"), cert: $("cert"), compareModes: $("compareModes"),
  analyzeBtn: $("analyzeBtn"), sliderLabel: $("sliderLabel"), compareSlider: $("compareSlider"),
  compareStage: $("compareStage"), compareMetrics: $("compareMetrics"),
  undoLayerBtn: $("undoLayerBtn"), redoLayerBtn: $("redoLayerBtn"),
  deleteLayerBtn: $("deleteLayerBtn"), duplicateLayerBtn: $("duplicateLayerBtn"),
  moveUpBtn: $("moveUpBtn"), moveDownBtn: $("moveDownBtn"), layerList: $("layerList"),
  properties: $("properties"), formatBtn: $("formatBtn"), findToggleBtn: $("findToggleBtn"),
  copyCodeBtn: $("copyCodeBtn"), validation: $("validation"), findRow: $("findRow"),
  findInput: $("findInput"), replaceInput: $("replaceInput"), replaceBtn: $("replaceBtn"),
  codeEditor: $("codeEditor"), applyBtn: $("applyBtn"), codeUndoBtn: $("codeUndoBtn"),
  codeRedoBtn: $("codeRedoBtn"), dirtyIndicator: $("dirtyIndicator"),
  copyRawBtn: $("copyRawBtn"), runSummary: $("runSummary"), runLog: $("runLog"),
  rawOutput: $("rawOutput"),
};

let anna = null;
let busy = false;
let abortRequested = false;
let persistTimer = null;
let historyPast = [];
let historyFuture = [];
let codeDirty = false;
let metricsResult = null;

const defaultSettings = {
  detail: "balanced",
  colorCount: "unlimited",
  curvePolicy: "auto",
  background: "match",
  palette: "",
  continuation: 3,
  accessible: true,
};

const state = {
  sourceName: "",
  sourceDataUrl: "",
  sourceThumb: "",
  sourceMeta: null,
  mode: "auto",
  prompt: "",
  settings: { ...defaultSettings },
  svg: "",
  saved: [],
  lastMeta: null,
  certificate: null,
  runLog: [],
  rawOutput: "",
  theme: "dark",
  bootedOnce: false,
  compareMode: "side",
  selectedLayer: null,
  lockedIds: [],
};

function setStatus(message, kind = "") {
  ui.status.textContent = message;
  ui.status.className = `status ${kind}`.trim();
  ui.footerStatus.textContent = message;
}

function setBadge(text, kind = "") {
  ui.storageBadge.textContent = text;
  ui.storageBadge.className = `badge ${kind}`.trim();
}

function baseName() {
  return (state.sourceName || "vector-studio").replace(/\.[^.]+$/, "").replace(/[^a-z0-9_-]+/gi, "-").toLowerCase();
}

function pushLog(stage, detail, ms = 0) {
  state.runLog.push({ stage, detail, ms: Math.round(ms), at: new Date().toISOString() });
  state.runLog = state.runLog.slice(-24);
}

function snapshot() {
  return {
    sourceName: state.sourceName,
    sourceThumb: state.sourceThumb.slice(0, 40_000),
    sourceMeta: state.sourceMeta,
    mode: state.mode,
    prompt: state.prompt,
    settings: state.settings,
    svg: state.svg.slice(0, 70_000),
    saved: state.saved.slice(0, 2).map((item) => ({ ...item, svg: item.svg.slice(0, 20_000) })),
    lastMeta: state.lastMeta,
    certificate: state.certificate,
    runLog: state.runLog.slice(-12),
    rawOutput: state.rawOutput.slice(0, 20_000),
    theme: document.documentElement.dataset.theme,
    bootedOnce: true,
    compareMode: state.compareMode,
    selectedLayer: state.selectedLayer,
    lockedIds: state.lockedIds,
  };
}

async function persistNow() {
  if (!anna) { setBadge("session", ""); return false; }
  let value = snapshot();
  let encoded = JSON.stringify(value);
  if (encoded.length > 240_000) {
    value.saved = value.saved.slice(0, 1);
    value.rawOutput = value.rawOutput.slice(0, 8_000);
    value.runLog = value.runLog.slice(-6);
    encoded = JSON.stringify(value);
  }
  try {
    await anna.storage.set({ key: STATE_KEY, value, scope: "app" });
    setBadge("saved to Anna", "durable");
    return true;
  } catch (error) {
    setBadge("save failed", "failed");
    setStatus(`Could not save to Anna: ${error.message}`, "err");
    return false;
  }
}

function schedulePersist() {
  if (!anna) return;
  if (persistTimer) clearTimeout(persistTimer);
  persistTimer = setTimeout(() => { persistTimer = null; void persistNow(); }, 300);
}

function escapeHtml(value) {
  return String(value || "").replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[ch]);
}

function renderSource() {
  if (state.sourceDataUrl || state.sourceThumb) {
    ui.sourcePreview.src = state.sourceDataUrl || state.sourceThumb;
    ui.sourcePreviewWrap.classList.remove("hidden");
  } else {
    ui.sourcePreviewWrap.classList.add("hidden");
  }
  const meta = state.sourceMeta;
  ui.sourceMeta.textContent = meta
    ? `${meta.width}×${meta.height} · ${(meta.bytes / 1024).toFixed(1)} KB${state.sourceDataUrl ? "" : " · thumbnail only"}`
    : "";
  ui.generateBtn.disabled = !state.sourceDataUrl || busy;
}

function renderSvg() {
  const has = Boolean(state.svg);
  ui.emptyState.classList.toggle("hidden", has);
  ui.svgPreview.classList.toggle("hidden", !has);
  if (has) ui.svgPreview.src = svgToDataUrl(state.svg);
  else ui.svgPreview.removeAttribute("src");
  [ui.copyBtn, ui.exportBtn, ui.chatBtn, ui.saveBtn, ui.formatBtn, ui.copyCodeBtn, ui.copyRawBtn].forEach((btn) => {
    btn.disabled = !has;
  });
  ui.applyBtn.disabled = !has;
  ui.analyzeBtn.disabled = !has || !state.sourceDataUrl && !state.sourceThumb;
  if (!codeDirty) ui.codeEditor.value = state.svg;
  ui.codeEditor.disabled = !has;
  const cert = state.certificate;
  ui.footerStats.textContent = cert
    ? `${cert.elements} elements · ${cert.paths} paths · ${cert.colorCount} colors · ${(cert.bytes / 1024).toFixed(1)} KB`
    : "No document";
}

function renderCertificate() {
  ui.cert.innerHTML = "";
  const cert = state.certificate;
  if (!cert) {
    ui.cert.textContent = "Generate an SVG to inspect its measured artifact certificate.";
    return;
  }
  const rows = [
    ["Schema", cert.schema.replace(CERTIFICATE_SCHEMA, "anna/artifact/1")],
    ["Elements / paths", `${cert.elements} / ${cert.paths}`],
    ["Nodes / primitives", `${cert.nodes} / ${cert.primitives}`],
    ["Colors", `${cert.colorCount} (${cert.translucent} translucent)`],
    ["Gradients / stops", `${cert.gradients} / ${cert.stops}`],
    ["True vector", cert.trueVector ? "yes" : "no"],
    ["Accessible", cert.accessible ? "yes" : "no"],
    ["ViewBox", cert.viewBox || "missing"],
    ["Bytes", cert.bytes.toLocaleString()],
    ["Model", state.lastMeta?.model || "—"],
    ["Stop reason", state.lastMeta?.stopReason || "—"],
    ["Takes", String(state.lastMeta?.takes || 1)],
  ];
  rows.forEach(([label, value]) => {
    const row = document.createElement("div");
    row.className = "cert-row";
    const name = document.createElement("span");
    name.textContent = label;
    const strong = document.createElement("strong");
    strong.textContent = value;
    row.append(name, strong);
    ui.cert.appendChild(row);
  });
  if (cert.colors.length) {
    const palette = document.createElement("div");
    palette.className = "palette";
    cert.colors.slice(0, 14).forEach((color) => {
      const swatch = document.createElement("span");
      swatch.className = "swatch";
      swatch.title = color;
      swatch.style.background = color;
      palette.appendChild(swatch);
    });
    ui.cert.appendChild(palette);
  }
  if (cert.issues.length) {
    const issues = document.createElement("div");
    issues.className = "muted";
    issues.textContent = `Checks: ${cert.issues.join(" · ")}`;
    ui.cert.appendChild(issues);
  }
}

function renderSaved() {
  ui.savedList.innerHTML = "";
  if (!state.saved.length) {
    ui.savedList.textContent = "None yet.";
    return;
  }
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
      commitSvg(entry.svg, "Opened saved output", { record: false });
      switchTab("preview");
      setStatus("Opened saved output.", "ok");
    };
    const del = document.createElement("button");
    del.className = "link-btn";
    del.textContent = "×";
    del.onclick = () => {
      state.saved.splice(index, 1);
      renderSaved();
      schedulePersist();
    };
    row.append(name, open, del);
    ui.savedList.appendChild(row);
  });
}

function renderLayers() {
  ui.layerList.innerHTML = "";
  ui.properties.innerHTML = "";
  if (!state.svg) {
    ui.layerList.textContent = "No layers yet.";
    ui.properties.textContent = "Select a layer to edit its paint.";
    return;
  }
  const rows = layerList(state.svg);
  if (!rows.length) {
    ui.layerList.textContent = "No editable layers detected.";
    return;
  }
  rows.forEach((layer) => {
    const row = document.createElement("div");
    row.className = `layer-row${layer.id === state.selectedLayer ? " selected" : ""}${layer.visible ? "" : " hidden-layer"}`;
    row.style.paddingLeft = `${6 + layer.depth * 14}px`;
    const name = document.createElement("span");
    name.className = "layer-name";
    name.textContent = layer.name;
    name.title = "Double-click to rename";
    name.ondblclick = () => {
      const input = document.createElement("input");
      input.type = "text";
      input.value = layer.name;
      input.onchange = () => commitSvg(updateLayer(state.svg, layer.id, "rename", { name: input.value }), "Renamed layer");
      name.replaceWith(input);
      input.focus();
    };
    const tag = document.createElement("span");
    tag.className = "layer-tag";
    tag.textContent = layer.tag;
    const eye = document.createElement("button");
    eye.className = "link-btn";
    eye.textContent = layer.visible ? "◉" : "○";
    eye.title = layer.visible ? "Hide layer" : "Show layer";
    eye.onclick = (event) => {
      event.stopPropagation();
      commitSvg(updateLayer(state.svg, layer.id, "visibility"), "Toggled layer visibility");
    };
    const lock = document.createElement("button");
    lock.className = "link-btn";
    lock.textContent = state.lockedIds.includes(layer.id) ? "L" : "·";
    lock.title = state.lockedIds.includes(layer.id) ? "Unlock layer" : "Lock layer";
    lock.onclick = (event) => {
      event.stopPropagation();
      state.lockedIds = state.lockedIds.includes(layer.id)
        ? state.lockedIds.filter((item) => item !== layer.id)
        : [...state.lockedIds, layer.id];
      renderLayers();
      schedulePersist();
    };
    row.append(name, tag, eye, lock);
    row.onclick = () => {
      state.selectedLayer = layer.id;
      renderLayers();
      schedulePersist();
    };
    ui.layerList.appendChild(row);
  });

  const selected = rows.find((layer) => layer.id === state.selectedLayer);
  const locked = state.lockedIds.includes(state.selectedLayer);
  [ui.deleteLayerBtn, ui.duplicateLayerBtn, ui.moveUpBtn, ui.moveDownBtn].forEach((btn) => { btn.disabled = !selected || locked; });
  if (!selected) {
    ui.properties.textContent = "Select a layer to edit its paint.";
    return;
  }
  ui.properties.innerHTML = "";
  const title = document.createElement("p");
  title.className = "muted";
  title.textContent = `${selected.name} · ${selected.tag}${locked ? " · locked" : ""}`;
  ui.properties.appendChild(title);
  const grid = document.createElement("div");
  grid.className = "property-grid";
  const selectedElement = findLayerElement(parseSvg(state.svg), selected.id);
  const fields = ["fill", "stroke", "opacity", "stroke-width"];
  fields.forEach((key) => {
    const label = document.createElement("label");
    label.textContent = key;
    const input = document.createElement("input");
    input.type = "text";
    input.value = selectedElement?.getAttribute(key) || "";
    input.disabled = locked;
    input.onchange = () => {
      commitSvg(updateLayer(state.svg, selected.id, "attributes", { [key]: input.value }), `Changed ${key}`);
    };
    grid.append(label, input);
  });
  ui.properties.appendChild(grid);
}

function renderCode() {
  if (!codeDirty && ui.codeEditor.value !== state.svg) ui.codeEditor.value = state.svg;
  const result = validateSvg(codeDirty ? ui.codeEditor.value : state.svg);
  ui.validation.textContent = !state.svg ? "No document" : result.ok ? "well-formed XML" : result.issues[0];
  ui.validation.className = `validation${state.svg ? (result.ok ? " ok" : " bad") : ""}`;
  ui.dirtyIndicator.textContent = codeDirty ? "Unapplied changes" : "";
  ui.codeUndoBtn.disabled = !historyPast.length;
  ui.codeRedoBtn.disabled = !historyFuture.length;
  ui.undoLayerBtn.disabled = !historyPast.length;
  ui.redoLayerBtn.disabled = !historyFuture.length;
}

function renderRunLog() {
  ui.runLog.innerHTML = "";
  if (!state.runLog.length) {
    ui.runLog.textContent = "Run stages and timings will appear here.";
    return;
  }
  state.runLog.forEach((entry) => {
    const row = document.createElement("div");
    row.className = "log-row";
    const stage = document.createElement("span");
    stage.className = "stage";
    stage.textContent = entry.stage;
    const detail = document.createElement("span");
    detail.textContent = entry.detail;
    const ms = document.createElement("span");
    ms.className = "ms";
    ms.textContent = `${entry.ms} ms`;
    row.append(stage, detail, ms);
    ui.runLog.appendChild(row);
  });
  const meta = state.lastMeta;
  ui.runSummary.textContent = meta
    ? `${meta.model || "model"} · ${meta.stopReason || "—"} · ${meta.takes || 1} take(s)`
    : "No runs yet.";
  ui.rawOutput.classList.toggle("hidden", !state.rawOutput);
  ui.rawOutput.textContent = state.rawOutput;
}

function renderCompare() {
  const source = state.sourceDataUrl || state.sourceThumb;
  ui.compareStage.innerHTML = "";
  ui.compareModes.querySelectorAll(".seg").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.compare === state.compareMode);
  });
  const isSlider = state.compareMode === "slider";
  ui.sliderLabel.classList.toggle("hidden", !isSlider);
  ui.compareSlider.classList.toggle("hidden", !isSlider);
  if (!state.svg || !source) {
    const p = document.createElement("p");
    p.className = "muted";
    p.textContent = "Generate an SVG to compare it with the source image.";
    ui.compareStage.appendChild(p);
    return;
  }
  const vectorUrl = svgToDataUrl(state.svg);
  if (state.compareMode === "side") {
    const wrap = document.createElement("div");
    wrap.className = "compare-side";
    [["Original", source], ["Reconstructed SVG", vectorUrl]].forEach(([label, url]) => {
      const figure = document.createElement("figure");
      const img = document.createElement("img");
      img.src = url;
      img.alt = label;
      const caption = document.createElement("figcaption");
      caption.textContent = label;
      figure.append(img, caption);
      wrap.appendChild(figure);
    });
    ui.compareStage.appendChild(wrap);
  } else {
    const wrap = document.createElement("div");
    wrap.className = "compare-overlay";
    const original = document.createElement("img");
    original.src = source;
    original.alt = "Original image";
    const vector = document.createElement("img");
    vector.src = vectorUrl;
    vector.alt = "Reconstructed SVG";
    vector.className = `vector ${state.compareMode === "difference" ? "difference" : state.compareMode === "overlay" ? "overlay" : ""}`;
    wrap.append(original, vector);
    if (isSlider) {
      vector.style.clipPath = `inset(0 0 0 ${ui.compareSlider.value}%)`;
      const divider = document.createElement("div");
      divider.className = "compare-divider";
      divider.style.left = `${ui.compareSlider.value}%`;
      wrap.appendChild(divider);
    }
    ui.compareStage.appendChild(wrap);
  }
  ui.compareMetrics.innerHTML = "";
  if (metricsResult) {
    [
      ["Pixel agreement", metricsResult.pixelAgreement],
      ["Histogram agreement", metricsResult.histogramAgreement],
      ["Edge agreement", metricsResult.edgeAgreement],
    ].forEach(([label, value]) => {
      const span = document.createElement("span");
      const strong = document.createElement("strong");
      strong.textContent = `${(value * 100).toFixed(1)}%`;
      span.append(`${label}: `, strong);
      ui.compareMetrics.appendChild(span);
    });
    const note = document.createElement("span");
    note.textContent = "Descriptive diagnostics only — not semantic fidelity.";
    ui.compareMetrics.appendChild(note);
  }
}

function renderAll() {
  renderSource();
  renderSvg();
  renderCertificate();
  renderSaved();
  renderLayers();
  renderCode();
  renderRunLog();
  renderCompare();
}

function switchTab(name) {
  document.querySelectorAll(".tab").forEach((tab) => {
    const active = tab.dataset.tab === name;
    tab.classList.toggle("active", active);
    tab.setAttribute("aria-selected", String(active));
  });
  ["preview", "compare", "layers", "code", "log"].forEach((key) => {
    $(`panel-${key}`).classList.toggle("hidden", key !== name);
  });
}

function commitSvg(next, label = "Edited SVG", { record = true } = {}) {
  if (!next || next === state.svg) return;
  if (record) {
    historyPast.push(state.svg);
    if (historyPast.length > 30) historyPast.shift();
    historyFuture = [];
  }
  state.svg = next;
  state.certificate = measureCertificate(next, state.sourceMeta);
  codeDirty = false;
  renderAll();
  schedulePersist();
  if (label) setStatus(label, "ok");
}

function undo() {
  if (!historyPast.length) return;
  historyFuture.push(state.svg);
  state.svg = historyPast.pop();
  state.certificate = measureCertificate(state.svg, state.sourceMeta);
  codeDirty = false;
  renderAll();
  schedulePersist();
  setStatus("Undo applied.", "ok");
}

function redo() {
  if (!historyFuture.length) return;
  historyPast.push(state.svg);
  state.svg = historyFuture.pop();
  state.certificate = measureCertificate(state.svg, state.sourceMeta);
  codeDirty = false;
  renderAll();
  schedulePersist();
  setStatus("Redo applied.", "ok");
}

function hydrate(data) {
  if (!data || typeof data !== "object") return;
  state = {
    ...state,
    ...data,
    settings: { ...defaultSettings, ...(data.settings || {}) },
    saved: Array.isArray(data.saved) ? data.saved : [],
    runLog: Array.isArray(data.runLog) ? data.runLog : [],
    lockedIds: Array.isArray(data.lockedIds) ? data.lockedIds : [],
  };
  ui.mode.value = state.mode || "auto";
  ui.prompt.value = state.prompt || "";
  ui.detail.value = state.settings.detail || "balanced";
  ui.colorCount.value = state.settings.colorCount || "unlimited";
  ui.curvePolicy.value = state.settings.curvePolicy || "auto";
  ui.background.value = state.settings.background || "match";
  ui.palette.value = state.settings.palette || "";
  ui.continuation.value = String(state.settings.continuation || 3);
  ui.continuationValue.textContent = ui.continuation.value;
  ui.accessible.checked = state.settings.accessible !== false;
  if (state.theme) document.documentElement.dataset.theme = state.theme;
}

function applyPayload(payload) {
  if (!payload || typeof payload !== "object") return;
  if (typeof payload.prompt === "string" && payload.prompt) ui.prompt.value = payload.prompt;
  if (["auto", "precision", "illustration", "photo"].includes(payload.mode)) ui.mode.value = payload.mode;
  if (["unlimited", "2", "4", "8", "16"].includes(String(payload.color_count))) ui.colorCount.value = String(payload.color_count);
  if (["auto", "smooth", "polygon"].includes(payload.curve_policy)) ui.curvePolicy.value = payload.curve_policy;
  if (["minimal", "balanced", "maximum"].includes(payload.detail)) ui.detail.value = payload.detail;
  if (typeof payload.palette === "string") ui.palette.value = payload.palette;
  state.prompt = ui.prompt.value;
  state.mode = ui.mode.value;
  readSettings();
  renderSource();
}

function readSettings() {
  state.settings = {
    detail: ui.detail.value,
    colorCount: ui.colorCount.value,
    curvePolicy: ui.curvePolicy.value,
    background: ui.background.value,
    palette: ui.palette.value,
    continuation: Number(ui.continuation.value),
    accessible: ui.accessible.checked,
  };
  ui.continuationValue.textContent = ui.continuation.value;
}

function modeTemperature(mode) {
  return { auto: 0.2, precision: 0, illustration: 0.4, photo: 0.6 }[mode] ?? 0.2;
}

function buildMessages() {
  const instruction = ui.prompt.value.trim();
  const s = state.settings;
  const modeText = state.mode === "auto" ? "faithful, clean vector" : state.mode;
  const pieces = [
    "You are an expert vector artist. Convert the user's image into one self-contained SVG.",
    "Output ONLY the SVG element. No prose, no markdown fences, no XML declaration.",
    "Use a viewBox matching the image. Prefer clean editable paths and primitive shapes over embedded raster.",
    `Style: ${modeText}. Detail: ${s.detail}.`,
    `Curve policy: ${s.curvePolicy === "auto" ? "choose the best fit" : s.curvePolicy}.`,
    `Background treatment: ${s.background}.`,
    s.colorCount === "unlimited"
      ? "Use the palette the image needs."
      : `Use at most ${s.colorCount} distinct colours; do not introduce extra hues.`,
  ];
  if (s.palette.trim()) pieces.push(`Prefer this brand palette: ${s.palette.trim()}.`);
  if (s.accessible) pieces.push("Include a short <title> and <desc> describing the artwork.");
  pieces.push("Never use scripts, foreignObject, external references, event handlers, or embedded raster images.");
  pieces.push("Keep the SVG well-formed and compact.");
  return [
    { role: "system", content: { type: "text", text: pieces.join(" ") } },
    {
      role: "user",
      content: [
        { type: "text", text: instruction || "Trace this image into editable SVG." },
        {
          type: "image",
          data: state.sourceDataUrl.includes(",") ? state.sourceDataUrl.slice(state.sourceDataUrl.indexOf(",") + 1) : state.sourceDataUrl,
          mimeType: /^data:([^;,]+)/.exec(state.sourceDataUrl)?.[1] || "image/png",
        },
      ],
    },
  ];
}

async function completeWithContinuation(messages) {
  const started = performance.now();
  const maxTokens = 8192;
  let reply = await anna.llm.complete({
    messages,
    maxTokens,
    temperature: modeTemperature(state.mode),
  });
  let text = reply.content?.text || "";
  pushLog("llm.complete", `${reply.model || "model"} · ${text.length} chars`, performance.now() - started);
  const takesLimit = Math.max(1, Math.min(4, state.settings.continuation || 3));
  for (let take = 1; take < takesLimit && reply.stopReason === "maxTokens" && !abortRequested; take += 1) {
    setStatus(`SVG truncated — continuing (${take}/${takesLimit - 1})…`);
    const followup = [
      ...messages,
      { role: "assistant", content: { type: "text", text } },
      { role: "user", content: { type: "text", text: "Continue the SVG exactly where you stopped. Output only the remaining characters, no repetition, no preamble." } },
    ];
    reply = await anna.llm.complete({ messages: followup, maxTokens, temperature: modeTemperature(state.mode) });
    text += reply.content?.text || "";
    pushLog("continuation", `${reply.model || "model"} · ${text.length} chars`, performance.now() - started);
  }
  return { text, reply, elapsed: performance.now() - started };
}

function prepareSvg(text) {
  let svg = extractSvg(text);
  if (!svg) throw new Error("No SVG element was found in the model output.");
  const sanitized = sanitizeSvg(svg);
  svg = sanitized.svg;
  if (sanitized.issues.length) pushLog("sanitize", sanitized.issues.join(", "));
  if (state.settings.accessible) {
    const title = state.prompt.trim() || state.sourceName || "Vector artwork";
    const measured = measureCertificate(svg, state.sourceMeta);
    const result = ensureAccessibility(svg, {
      title: title.slice(0, 120),
      desc: `Editable vector with ${measured.elements} elements, ${measured.paths} paths and ${measured.colorCount} colours.`,
    });
    svg = result.svg;
    if (result.changes.length) pushLog("accessibility", result.changes.join(", "));
  }
  return ensureLayerIds(svg);
}

async function generate() {
  if (!state.sourceDataUrl || busy) return;
  busy = true;
  abortRequested = false;
  state.runLog = [];
  metricsResult = null;
  ui.generateBtn.disabled = true;
  setStatus("Asking Anna's AI to trace the image…");
  readSettings();
  const started = performance.now();
  pushLog("request", `${state.mode} · ${state.settings.colorCount} colours`);
  try {
    if (!anna) throw new Error("Anna host connection is unavailable.");
    const messages = buildMessages();
    const { text, reply, elapsed } = await completeWithContinuation(messages);
    state.rawOutput = text.slice(0, 40_000);
    const svg = prepareSvg(text);
    if (new Blob([svg]).size > MAX_SVG_BYTES) {
      throw new Error("SVG is too large to display. Try a simpler instruction or lower detail.");
    }
    state.svg = svg;
    state.prompt = ui.prompt.value.trim();
    state.mode = ui.mode.value;
    state.certificate = measureCertificate(svg, state.sourceMeta);
    state.lastMeta = {
      model: reply.model,
      stopReason: reply.stopReason,
      usage: reply.usage || null,
      takes: Math.max(1, Math.round((text.length / 6000) || 1)),
      elapsedMs: Math.round(elapsed),
    };
    pushLog("measure", `${state.certificate.elements} elements · ${state.certificate.colorCount} colours`, performance.now() - started);
    codeDirty = false;
    historyPast = [];
    historyFuture = [];
    renderAll();
    setStatus(`Generated SVG in ${(elapsed / 1000).toFixed(1)}s${reply.model ? ` · ${reply.model}` : ""}.`, "ok");
    await persistNow();
  } catch (error) {
    const code = error?.code || "";
    if (code === "quota_exceeded" || code === "APP_QUOTA_EXCEEDED") setStatus("Anna AI quota exceeded. Try again later or with a smaller image.", "err");
    else if (code === "model_not_vision_capable" || code === "APP_MODEL_NOT_VISION_CAPABLE" || /vision/i.test(error.message || "")) setStatus("Your current Anna model is not vision-capable. Switch to a vision model in Anna settings.", "err");
    else setStatus(`Generation failed: ${error.message}`, "err");
    pushLog("error", error.message);
    renderRunLog();
  } finally {
    busy = false;
    renderSource();
  }
}

async function setSource(dataUrl, name) {
  try {
    const img = await new Promise((resolve, reject) => {
      const element = new Image();
      element.onload = () => resolve(element);
      element.onerror = () => reject(new Error("Could not decode that image."));
      element.src = dataUrl;
    });
    state.sourceDataUrl = dataUrl;
    state.sourceName = name;
    state.sourceMeta = {
      width: img.naturalWidth,
      height: img.naturalHeight,
      bytes: Math.round((dataUrl.length * 3) / 4),
      mime: /^data:([^;,]+)/.exec(dataUrl)?.[1] || "image/png",
    };
    state.sourceThumb = await thumbnail(dataUrl);
    metricsResult = null;
    renderSource();
    renderCompare();
    setStatus(`${name} loaded · ${state.sourceMeta.width}×${state.sourceMeta.height}.`, "ok");
    schedulePersist();
  } catch (error) {
    setStatus(error.message, "err");
  }
}

function loadFile(file) {
  if (!file || !file.type.startsWith("image/")) { setStatus("Choose an image file.", "err"); return; }
  if (file.size > 20 * 1024 * 1024) { setStatus("Image must be under 20 MB.", "err"); return; }
  const reader = new FileReader();
  reader.onload = () => void setSource(String(reader.result), file.name);
  reader.onerror = () => setStatus("Could not read that file.", "err");
  reader.readAsDataURL(file);
}

function saveOutput() {
  if (!state.svg) return;
  const entry = {
    title: (ui.prompt.value.trim() || state.sourceName || "Vector").slice(0, 60),
    svg: state.svg,
    meta: state.lastMeta,
    certificate: state.certificate,
    createdAt: new Date().toISOString(),
  };
  state.saved = [entry, ...state.saved].slice(0, MAX_SAVED);
  renderSaved();
  void persistNow().then((ok) => {
    if (ok) setStatus("Saved to your Anna library — see Saved outputs.", "ok");
  });
}

async function copySvg() {
  if (!state.svg) return;
  try {
    await navigator.clipboard.writeText(state.svg);
    setStatus("SVG copied.", "ok");
  } catch {
    switchTab("code");
    ui.codeEditor.focus();
    ui.codeEditor.select();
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
        data: {
          svg: state.svg,
          source: state.sourceName,
          prompt: state.prompt,
          meta: state.lastMeta,
          certificate: state.certificate,
        },
      },
    });
    setStatus("Result sent to chat.", "ok");
  } catch (error) {
    setStatus(`Could not send to chat: ${error.message}`, "err");
  }
}

async function doExport() {
  if (!state.svg) return;
  const format = ui.exportFormat.value;
  if (format === "png") {
    setStatus("Rendering PNG…");
    try {
      const canvas = await rasterize(state.svg, 2048, 2048);
      const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/png"));
      downloadBlob(blob, `${baseName()}.png`);
      setStatus("PNG exported at 2048 px.", "ok");
    } catch (error) {
      setStatus(`PNG export failed: ${error.message}`, "err");
    }
    return;
  }
  if (format === "project") {
    const project = {
      app: "ai-vector-studio",
      schema: CERTIFICATE_SCHEMA,
      exportedAt: new Date().toISOString(),
      source: { name: state.sourceName, meta: state.sourceMeta },
      mode: state.mode,
      prompt: state.prompt,
      settings: state.settings,
      svg: state.svg,
      saved: state.saved,
      certificate: state.certificate,
      lastMeta: state.lastMeta,
      runLog: state.runLog,
    };
    downloadBlob(new Blob([JSON.stringify(project, null, 2)], { type: "application/json" }), `${baseName()}-project.json`);
    setStatus("Project JSON exported.", "ok");
    return;
  }
  const content = format === "compact" ? compactSvg(state.svg) : state.svg;
  downloadBlob(new Blob([content], { type: "image/svg+xml" }), `${baseName()}${format === "compact" ? "-compact" : ""}.svg`);
  setStatus(`${format === "compact" ? "Compact SVG" : "SVG"} exported.`, "ok");
}

async function analyze() {
  if (!state.svg) return;
  setStatus("Analyzing fidelity…");
  ui.analyzeBtn.disabled = true;
  try {
    metricsResult = await compareMetrics(state.sourceDataUrl || state.sourceThumb, state.svg);
    renderCompare();
    setStatus("Fidelity metrics computed — descriptive only.", "ok");
  } catch (error) {
    setStatus(`Analysis failed: ${error.message}`, "err");
  } finally {
    ui.analyzeBtn.disabled = false;
  }
}

function wireEvents() {
  ui.dropzone.addEventListener("click", () => ui.fileInput.click());
  ui.dropzone.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") ui.fileInput.click();
  });
  ui.fileInput.addEventListener("change", (event) => loadFile(event.target.files?.[0]));
  ["dragenter", "dragover"].forEach((type) => ui.dropzone.addEventListener(type, (event) => {
    event.preventDefault();
    ui.dropzone.classList.add("drag");
  }));
  ["dragleave", "drop"].forEach((type) => ui.dropzone.addEventListener(type, (event) => {
    event.preventDefault();
    ui.dropzone.classList.remove("drag");
  }));
  ui.dropzone.addEventListener("drop", (event) => loadFile(event.dataTransfer?.files?.[0]));
  ui.clearImage.addEventListener("click", () => {
    state.sourceDataUrl = "";
    state.sourceThumb = "";
    state.sourceName = "";
    state.sourceMeta = null;
    metricsResult = null;
    renderSource();
    renderCompare();
    setStatus("Image removed.");
    schedulePersist();
  });
  ui.sampleRow.querySelectorAll(".sample-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const sample = makeSample(Number(btn.dataset.sample));
      void setSource(sample.dataUrl, sample.name);
    });
  });

  ui.mode.addEventListener("change", () => { state.mode = ui.mode.value; schedulePersist(); });
  ui.prompt.addEventListener("input", () => { state.prompt = ui.prompt.value; schedulePersist(); });
  ui.advancedToggle.addEventListener("click", () => {
    const open = ui.advancedSettings.classList.toggle("hidden") === false;
    ui.advancedToggle.setAttribute("aria-expanded", String(open));
    ui.advancedChevron.textContent = open ? "▴" : "▾";
  });
  [ui.detail, ui.colorCount, ui.curvePolicy, ui.background].forEach((el) => el.addEventListener("change", () => { readSettings(); schedulePersist(); }));
  ui.palette.addEventListener("input", () => { readSettings(); schedulePersist(); });
  ui.continuation.addEventListener("input", () => { readSettings(); schedulePersist(); });
  ui.accessible.addEventListener("change", () => { readSettings(); schedulePersist(); });
  ui.generateBtn.addEventListener("click", () => void generate());

  document.querySelectorAll(".tab").forEach((tab) => tab.addEventListener("click", () => switchTab(tab.dataset.tab)));
  ui.copyBtn.addEventListener("click", () => void copySvg());
  ui.exportBtn.addEventListener("click", () => void doExport());
  ui.chatBtn.addEventListener("click", () => void shareToChat());
  ui.saveBtn.addEventListener("click", saveOutput);
  ui.analyzeBtn.addEventListener("click", () => void analyze());
  ui.compareModes.querySelectorAll(".seg").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.compareMode = btn.dataset.compare;
      renderCompare();
      schedulePersist();
    });
  });
  ui.compareSlider.addEventListener("input", () => renderCompare());

  ui.undoLayerBtn.addEventListener("click", undo);
  ui.redoLayerBtn.addEventListener("click", redo);
  ui.codeUndoBtn.addEventListener("click", undo);
  ui.codeRedoBtn.addEventListener("click", redo);
  ui.deleteLayerBtn.addEventListener("click", () => {
    if (!state.selectedLayer) return;
    commitSvg(updateLayer(state.svg, state.selectedLayer, "delete"), "Layer deleted");
    state.selectedLayer = null;
  });
  ui.duplicateLayerBtn.addEventListener("click", () => {
    if (!state.selectedLayer) return;
    commitSvg(updateLayer(state.svg, state.selectedLayer, "duplicate"), "Layer duplicated");
  });
  ui.moveUpBtn.addEventListener("click", () => {
    if (!state.selectedLayer) return;
    commitSvg(updateLayer(state.svg, state.selectedLayer, "move", { direction: "up" }), "Layer moved up");
  });
  ui.moveDownBtn.addEventListener("click", () => {
    if (!state.selectedLayer) return;
    commitSvg(updateLayer(state.svg, state.selectedLayer, "move", { direction: "down" }), "Layer moved down");
  });

  ui.formatBtn.addEventListener("click", () => {
    if (!state.svg) return;
    commitSvg(formatSvg(state.svg), "Document formatted");
  });
  ui.findToggleBtn.addEventListener("click", () => ui.findRow.classList.toggle("hidden"));
  ui.replaceBtn.addEventListener("click", () => {
    const find = ui.findInput.value;
    if (!find || !state.svg) return;
    const count = state.svg.split(find).length - 1;
    commitSvg(state.svg.split(find).join(ui.replaceInput.value), `Replaced ${count} occurrence(s)`);
  });
  ui.copyCodeBtn.addEventListener("click", () => void copySvg());
  ui.codeEditor.addEventListener("input", () => {
    codeDirty = ui.codeEditor.value !== state.svg;
    renderCode();
  });
  ui.applyBtn.addEventListener("click", () => {
    const next = ui.codeEditor.value.trim();
    if (!next) return;
    try {
      const prepared = ensureLayerIds(sanitizeSvg(extractSvg(next)).svg);
      commitSvg(prepared, "SVG applied");
    } catch (error) {
      setStatus(error.message, "err");
    }
  });
  ui.copyRawBtn.addEventListener("click", async () => {
    if (!state.rawOutput) return;
    try {
      await navigator.clipboard.writeText(state.rawOutput);
      setStatus("Raw output copied.", "ok");
    } catch {
      setStatus("Clipboard blocked.", "err");
    }
  });

  ui.themeBtn.addEventListener("click", () => {
    const next = document.documentElement.dataset.theme === "light" ? "dark" : "light";
    document.documentElement.dataset.theme = next;
    state.theme = next;
    schedulePersist();
  });

  document.addEventListener("paste", (event) => {
    if (busy) return;
    const file = Array.from(event.clipboardData?.files || []).find((item) => item.type.startsWith("image/"));
    if (file) {
      event.preventDefault();
      loadFile(file);
    }
  });
  document.addEventListener("keydown", (event) => {
    const modifier = event.ctrlKey || event.metaKey;
    if (!modifier) return;
    if (event.key === "Enter") {
      event.preventDefault();
      void generate();
      return;
    }
    const target = event.target;
    const inEditor = target === ui.codeEditor || target === ui.layerList || target === ui.properties;
    if (!inEditor) return;
    if (event.key.toLowerCase() === "z" && !event.shiftKey) {
      event.preventDefault();
      undo();
    } else if ((event.key.toLowerCase() === "z" && event.shiftKey) || event.key.toLowerCase() === "y") {
      event.preventDefault();
      redo();
    }
  });
}

async function main() {
  wireEvents();
  renderAll();
  try {
    anna = await AnnaAppRuntime.connect();
  } catch {
    setStatus("Standalone preview — Anna host APIs unavailable.", "");
    return;
  }
  await anna.window.set_title({ title: "AI Vector Studio" });
  anna.onThemeChange?.(({ theme }) => {
    document.documentElement.dataset.theme = theme;
    state.theme = theme;
  });
  if (anna.runtimeState?.theme) document.documentElement.dataset.theme = anna.runtimeState.theme;

  let stored = null;
  try { stored = await anna.storage.get({ key: STATE_KEY, scope: "app" }); } catch { /* first run */ }
  if (stored?.value) hydrate(stored.value);
  else if (anna.runtimeState && Object.keys(anna.runtimeState).length) hydrate(anna.runtimeState);

  if (anna.entryPayload) applyPayload(anna.entryPayload);
  anna.on("entry_payload", applyPayload);
  anna.on("runtime_state_synced", (next) => hydrate(next?.value || next));

  renderAll();
  setStatus("Ready. Choose an image, paste one, or use a sample.", "");
  if (!stored?.value) setBadge("session", "");
}

main();
