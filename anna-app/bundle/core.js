export const CERTIFICATE_SCHEMA = "ai-vector-studio/anna-artifact/1";

const SVG_NS = "http://www.w3.org/2000/svg";
const DANGEROUS_TAGS = new Set(["script", "foreignobject", "iframe", "object", "embed"]);
const NON_LAYER_TAGS = new Set([
  "title", "desc", "defs", "lineargradient", "radialgradient", "stop",
  "clippath", "mask", "pattern", "metadata", "style",
]);

const NAMED_COLORS = {
  black: "#000000", white: "#ffffff", red: "#ff0000", green: "#008000",
  blue: "#0000ff", gray: "#808080", grey: "#808080", yellow: "#ffff00",
  orange: "#ffa500", purple: "#800080", pink: "#ffc0cb", cyan: "#00ffff",
  magenta: "#ff00ff", navy: "#000080", teal: "#008080", silver: "#c0c0c0",
  transparent: "#00000000", none: "",
};

export function parseSvg(svg) {
  const doc = new DOMParser().parseFromString(String(svg || ""), "image/svg+xml");
  if (doc.querySelector("parsererror") || !doc.documentElement || doc.documentElement.localName !== "svg") {
    throw new Error("The document is not well-formed SVG.");
  }
  return doc;
}

export function serializeSvg(doc) {
  return new XMLSerializer().serializeToString(doc.documentElement);
}

export function extractSvg(text) {
  if (!text) return "";
  let cleaned = String(text).replace(/```(?:svg|xml)?/gi, "").replace(/```/g, "").trim();
  const start = cleaned.search(/<svg[\s>]/i);
  if (start < 0) return "";
  const end = cleaned.lastIndexOf("</svg>");
  cleaned = end > start ? cleaned.slice(start, end + 6) : cleaned.slice(start);
  return cleaned.trim();
}

export function sanitizeSvg(svg) {
  const doc = parseSvg(svg);
  const issues = [];
  const clean = (el) => {
    const tag = String(el.localName || "").toLowerCase();
    if (DANGEROUS_TAGS.has(tag)) {
      el.remove();
      issues.push(`Removed <${tag}>`);
      return;
    }
    for (const attr of Array.from(el.attributes || [])) {
      const name = attr.name.toLowerCase();
      const value = attr.value.trim().toLowerCase();
      const unsafeHref = ["href", "xlink:href"].includes(name)
        && /^(javascript|data:text\/html|file):/.test(value);
      if (name.startsWith("on") || unsafeHref) {
        el.removeAttribute(attr.name);
        issues.push(`Removed unsafe ${attr.name}`);
      }
      if (["href", "xlink:href"].includes(name) && /^data:image\//.test(value)) {
        el.removeAttribute(attr.name);
        issues.push("Removed embedded raster");
      }
    }
    for (const child of Array.from(el.children || [])) clean(child);
  };
  clean(doc.documentElement);
  return { svg: serializeSvg(doc), issues };
}

function childByLocalName(root, name) {
  return Array.from(root.children || []).find((el) => el.localName === name) || null;
}

function stableId(root, el, fallback) {
  if (!el) return "";
  if (el.getAttribute("id")) return el.getAttribute("id");
  const taken = new Set(Array.from(root.querySelectorAll("[id]")).map((item) => item.getAttribute("id")));
  let candidate = fallback;
  let suffix = 1;
  while (taken.has(candidate)) {
    candidate = `${fallback}-${suffix}`;
    suffix += 1;
  }
  el.setAttribute("id", candidate);
  return candidate;
}

export function ensureAccessibility(svg, { title = "Vector artwork", desc = "" } = {}) {
  const doc = parseSvg(svg);
  const root = doc.documentElement;
  const changes = [];

  if (!root.getAttribute("role")) {
    root.setAttribute("role", "img");
    changes.push("role=img");
  }
  let titleEl = childByLocalName(root, "title");
  if (!titleEl) {
    titleEl = doc.createElementNS(SVG_NS, "title");
    root.insertBefore(titleEl, root.firstChild);
    changes.push("title");
  }
  if (!titleEl.textContent.trim() && title) {
    titleEl.textContent = title;
    changes.push("title text");
  }
  let descEl = childByLocalName(root, "desc");
  if (!descEl) {
    descEl = doc.createElementNS(SVG_NS, "desc");
    root.insertBefore(descEl, titleEl ? titleEl.nextSibling : root.firstChild);
    changes.push("desc");
  }
  if (!descEl.textContent.trim() && desc) {
    descEl.textContent = desc;
    changes.push("desc text");
  }

  const titleId = stableId(root, titleEl, "avs-title");
  const descId = stableId(root, descEl, "avs-desc");
  if (!root.getAttribute("aria-label") && root.getAttribute("aria-labelledby") !== titleId) {
    root.setAttribute("aria-labelledby", titleId);
    changes.push("aria-labelledby");
  }
  if (!root.getAttribute("aria-label") && root.getAttribute("aria-describedby") !== descId) {
    root.setAttribute("aria-describedby", descId);
    changes.push("aria-describedby");
  }
  if (root.getAttribute("focusable") === null) {
    root.setAttribute("focusable", "false");
    changes.push("focusable=false");
  }
  return { svg: serializeSvg(doc), changes };
}

export function ensureLayerIds(svg) {
  const doc = parseSvg(svg);
  const existing = Array.from(doc.querySelectorAll("[data-vs-id]"))
    .map((el) => Number(String(el.getAttribute("data-vs-id")).replace(/\D/g, "")) || 0);
  let counter = existing.length ? Math.max(...existing) : 0;
  const walk = (el) => {
    const tag = String(el.localName || "").toLowerCase();
    if (el !== doc.documentElement && !NON_LAYER_TAGS.has(tag) && !el.getAttribute("data-vs-id")) {
      counter += 1;
      el.setAttribute("data-vs-id", `L${counter}`);
      el.setAttribute("data-vs-name", `${tag} ${counter}`);
    }
    for (const child of Array.from(el.children || [])) walk(child);
  };
  walk(doc.documentElement);
  return serializeSvg(doc);
}

export function findLayerElement(doc, id) {
  return Array.from(doc.querySelectorAll("[data-vs-id]"))
    .find((el) => el.getAttribute("data-vs-id") === id) || null;
}

export function layerList(svg) {
  const doc = parseSvg(svg);
  const rows = [];
  const walk = (el, depth) => {
    for (const child of Array.from(el.children || [])) {
      const tag = String(child.localName || "").toLowerCase();
      if (NON_LAYER_TAGS.has(tag)) continue;
      const id = child.getAttribute("data-vs-id");
      if (id) {
        rows.push({
          id,
          name: child.getAttribute("data-vs-name") || `${tag} ${id}`,
          tag,
          depth,
          visible: child.getAttribute("display") !== "none",
          children: child.children.length,
        });
      }
      walk(child, id ? depth + 1 : depth);
    }
  };
  walk(doc.documentElement, 0);
  return rows;
}

export function updateLayer(svg, id, operation, payload = {}) {
  const doc = parseSvg(svg);
  const el = findLayerElement(doc, id);
  if (!el) return svg;
  const parent = el.parentNode;
  if (operation === "visibility") {
    if (el.getAttribute("display") === "none") el.removeAttribute("display");
    else el.setAttribute("display", "none");
  } else if (operation === "delete") {
    parent.removeChild(el);
  } else if (operation === "duplicate") {
    const clone = el.cloneNode(true);
    clone.removeAttribute("data-vs-id");
    for (const child of Array.from(clone.querySelectorAll("[data-vs-id]"))) child.removeAttribute("data-vs-id");
    parent.insertBefore(clone, el.nextSibling);
  } else if (operation === "move") {
    if (payload.direction === "up" && el.previousElementSibling) {
      parent.insertBefore(el, el.previousElementSibling);
    } else if (payload.direction === "down" && el.nextElementSibling) {
      parent.insertBefore(el, el.nextElementSibling.nextSibling || null);
    }
  } else if (operation === "rename") {
    el.setAttribute("data-vs-name", String(payload.name || el.getAttribute("data-vs-name") || el.localName).slice(0, 60));
  } else if (operation === "attributes") {
    for (const key of ["fill", "stroke", "opacity", "stroke-width"]) {
      if (payload[key] !== undefined) {
        if (String(payload[key]).trim()) el.setAttribute(key, String(payload[key]).trim());
        else el.removeAttribute(key);
      }
    }
  }
  return ensureLayerIds(serializeSvg(doc));
}

function parsePaint(value) {
  const raw = String(value || "").trim();
  if (!raw) return null;
  const lower = raw.toLowerCase();
  if (NAMED_COLORS[lower] !== undefined) return NAMED_COLORS[lower] || null;
  if (/^#([0-9a-f]{3,8})$/i.test(raw)) {
    let digits = raw.slice(1);
    if (digits.length === 3 || digits.length === 4) digits = digits.split("").map((ch) => ch + ch).join("");
    if (digits.length === 6) return `#${digits.toLowerCase()}`;
    if (digits.length === 8) return `#${digits.slice(0, 6).toLowerCase()}${digits.slice(6).toLowerCase()}`;
  }
  const rgb = /^rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)/i.exec(raw);
  if (rgb) {
    const hex = rgb.slice(1, 4).map((part) => Math.max(0, Math.min(255, Math.round(Number(part)))).toString(16).padStart(2, "0")).join("");
    return `#${hex}`;
  }
  return null;
}

export function measureCertificate(svg, sourceMeta = null) {
  const doc = parseSvg(svg);
  const root = doc.documentElement;
  const all = Array.from(doc.querySelectorAll("*"));
  const colors = new Set();
  let translucent = 0;

  for (const el of all) {
    for (const attr of ["fill", "stroke", "stop-color"]) {
      const color = parsePaint(el.getAttribute(attr));
      if (color) colors.add(color.toLowerCase());
    }
    const opacity = Number(el.getAttribute("opacity") || "1");
    const fillOpacity = Number(el.getAttribute("fill-opacity") || "1");
    const strokeOpacity = Number(el.getAttribute("stroke-opacity") || "1");
    if (opacity < 1 || fillOpacity < 1 || strokeOpacity < 1) translucent += 1;
  }

  const paths = Array.from(doc.querySelectorAll("path"));
  const nodes = paths.reduce((sum, path) => {
    const d = path.getAttribute("d") || "";
    return sum + (d.match(/[AaCcHhLlMmQqSsTtVvZz]/g) || []).length;
  }, 0);
  const primitives = doc.querySelectorAll("circle,rect,ellipse,line,polygon,polyline").length;
  const gradients = doc.querySelectorAll("linearGradient,radialGradient").length;
  const stops = doc.querySelectorAll("stop").length;
  const raster = doc.querySelectorAll("image").length;
  const externalRefs = all.filter((el) => {
    const href = (el.getAttribute("href") || el.getAttribute("xlink:href") || "").trim().toLowerCase();
    return href.startsWith("http:") || href.startsWith("https:") || href.startsWith("data:text/html");
  }).length;
  const bytes = new TextEncoder().encode(svg).length;
  const viewBox = root.getAttribute("viewBox") || "";
  const title = doc.querySelector("title")?.textContent.trim() || "";
  const desc = doc.querySelector("desc")?.textContent.trim() || "";
  const accessible = Boolean(root.getAttribute("role") === "img" && title && desc);

  const issues = [];
  if (!viewBox) issues.push("Missing viewBox");
  if (raster) issues.push("Contains raster content");
  if (externalRefs) issues.push("Contains external references");
  if (!accessible) issues.push("Missing accessible name/description");

  return {
    schema: CERTIFICATE_SCHEMA,
    bytes,
    elements: all.length,
    paths: paths.length,
    nodes,
    primitives,
    gradients,
    stops,
    colors: Array.from(colors),
    colorCount: colors.size,
    translucent,
    trueVector: raster === 0 && externalRefs === 0,
    viewBox,
    accessible,
    issues,
    source: sourceMeta ? `${sourceMeta.width}×${sourceMeta.height}` : "unknown",
  };
}

export function validateSvg(svg) {
  try {
    parseSvg(svg);
    return { ok: true, issues: [] };
  } catch (error) {
    return { ok: false, issues: [error.message] };
  }
}

export function compactSvg(svg) {
  return String(svg || "")
    .replace(/<!--[\s\S]*?-->/g, "")
    .replace(/\sdata-vs-(?:id|name)="[^"]*"/g, "")
    .replace(/>\s+</g, "><")
    .replace(/\s{2,}/g, " ")
    .trim();
}

export function formatSvg(svg) {
  const tokens = compactSvg(svg).replace(/></g, ">\n<").split("\n");
  let depth = 0;
  return tokens.map((line) => {
    const closing = /^<\//.test(line);
    const selfClosing = /\/>$/.test(line) || /^<(?:title|desc|text)\b/.test(line);
    if (closing) depth = Math.max(0, depth - 1);
    const out = `${"  ".repeat(depth)}${line.trim()}`;
    if (!closing && !selfClosing && /^<[^!?]/.test(line)) depth += 1;
    return out;
  }).join("\n");
}

export function svgToDataUrl(svg) {
  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
}

export function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function loadImage(src) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error("Could not decode image"));
    img.src = src;
  });
}

export function rasterize(svg, width = 512, height = 512) {
  return loadImage(svgToDataUrl(svg)).then((img) => {
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, width, height);
    const scale = Math.min(width / (img.naturalWidth || width), height / (img.naturalHeight || height));
    const w = (img.naturalWidth || width) * scale;
    const h = (img.naturalHeight || height) * scale;
    ctx.drawImage(img, (width - w) / 2, (height - h) / 2, w, h);
    return canvas;
  });
}

function edgeMap(data, width, height) {
  const gray = new Uint8Array(width * height);
  for (let i = 0; i < gray.length; i += 1) {
    const p = i * 4;
    gray[i] = Math.round(0.299 * data[p] + 0.587 * data[p + 1] + 0.114 * data[p + 2]);
  }
  const edges = new Uint8Array(gray.length);
  for (let y = 1; y < height - 1; y += 1) {
    for (let x = 1; x < width - 1; x += 1) {
      const i = y * width + x;
      const gx = gray[i + 1] - gray[i - 1];
      const gy = gray[i + width] - gray[i - width];
      edges[i] = Math.abs(gx) + Math.abs(gy) > 48 ? 1 : 0;
    }
  }
  return edges;
}

export async function compareMetrics(sourceUrl, svg) {
  if (!sourceUrl) return null;
  const size = 256;
  const sourceImg = await loadImage(sourceUrl);
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  ctx.fillStyle = "#ffffff";
  ctx.fillRect(0, 0, size, size);
  const scale = Math.min(size / (sourceImg.naturalWidth || size), size / (sourceImg.naturalHeight || size));
  const sw = (sourceImg.naturalWidth || size) * scale;
  const sh = (sourceImg.naturalHeight || size) * scale;
  ctx.drawImage(sourceImg, (size - sw) / 2, (size - sh) / 2, sw, sh);
  const sourceData = ctx.getImageData(0, 0, size, size).data;

  const vectorCanvas = await rasterize(svg, size, size);
  const vectorData = vectorCanvas.getContext("2d", { willReadFrequently: true }).getImageData(0, 0, size, size).data;

  let diff = 0;
  const sourceHist = new Uint32Array(512);
  const vectorHist = new Uint32Array(512);
  for (let i = 0; i < sourceData.length; i += 4) {
    diff += Math.abs(sourceData[i] - vectorData[i]);
    diff += Math.abs(sourceData[i + 1] - vectorData[i + 1]);
    diff += Math.abs(sourceData[i + 2] - vectorData[i + 2]);
    const si = ((sourceData[i] >> 5) << 6) | ((sourceData[i + 1] >> 5) << 3) | (sourceData[i + 2] >> 5);
    const vi = ((vectorData[i] >> 5) << 6) | ((vectorData[i + 1] >> 5) << 3) | (vectorData[i + 2] >> 5);
    sourceHist[si] += 1;
    vectorHist[vi] += 1;
  }
  const pixels = size * size;
  const pixelAgreement = 1 - diff / (pixels * 3 * 255);
  let histOverlap = 0;
  for (let i = 0; i < 512; i += 1) histOverlap += Math.min(sourceHist[i], vectorHist[i]);
  const histogramAgreement = histOverlap / pixels;

  const sourceEdges = edgeMap(sourceData, size, size);
  const vectorEdges = edgeMap(vectorData, size, size);
  let intersection = 0;
  let union = 0;
  for (let i = 0; i < sourceEdges.length; i += 1) {
    if (sourceEdges[i] && vectorEdges[i]) intersection += 1;
    if (sourceEdges[i] || vectorEdges[i]) union += 1;
  }
  return {
    pixelAgreement,
    histogramAgreement,
    edgeAgreement: union ? intersection / union : 1,
  };
}

export function makeSample(kind = 0) {
  const canvas = document.createElement("canvas");
  canvas.width = 512;
  canvas.height = 512;
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = "#ffffff";
  ctx.fillRect(0, 0, 512, 512);

  if (kind === 0) {
    const gradient = ctx.createLinearGradient(0, 0, 512, 512);
    gradient.addColorStop(0, "#6ea8fe");
    gradient.addColorStop(1, "#b083f0");
    ctx.fillStyle = gradient;
    ctx.fillRect(0, 0, 512, 512);
    ctx.fillStyle = "#0e1116";
    ctx.beginPath();
    ctx.arc(256, 240, 120, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#e8edf4";
    ctx.font = "bold 64px sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("AVS", 256, 262);
  } else if (kind === 1) {
    ctx.fillStyle = "#111827";
    ctx.fillRect(0, 0, 512, 512);
    ctx.strokeStyle = "#6ee7b7";
    ctx.lineWidth = 18;
    ctx.beginPath();
    ctx.arc(256, 256, 150, 0, Math.PI * 2);
    ctx.stroke();
    ctx.fillStyle = "#f472b6";
    ctx.beginPath();
    ctx.arc(256, 256, 72, 0, Math.PI * 2);
    ctx.fill();
  } else if (kind === 2) {
    ctx.fillStyle = "#fde68a";
    ctx.fillRect(0, 0, 512, 512);
    ctx.fillStyle = "#fb7185";
    ctx.beginPath();
    ctx.arc(360, 150, 70, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#1d4ed8";
    ctx.beginPath();
    ctx.moveTo(0, 420);
    ctx.lineTo(180, 180);
    ctx.lineTo(320, 420);
    ctx.closePath();
    ctx.fill();
    ctx.fillStyle = "#0f766e";
    ctx.beginPath();
    ctx.moveTo(220, 420);
    ctx.lineTo(380, 220);
    ctx.lineTo(512, 420);
    ctx.closePath();
    ctx.fill();
  } else {
    ctx.fillStyle = "#eef2ff";
    ctx.fillRect(0, 0, 512, 512);
    ctx.fillStyle = "#4f46e5";
    ctx.beginPath();
    ctx.moveTo(256, 70);
    ctx.bezierCurveTo(400, 180, 400, 330, 256, 440);
    ctx.bezierCurveTo(112, 330, 112, 180, 256, 70);
    ctx.fill();
    ctx.fillStyle = "#a7f3d0";
    ctx.fillRect(246, 160, 20, 220);
  }

  const names = ["sample-shape.png", "sample-orbit.png", "sample-poster.png", "sample-leaf.png"];
  return { dataUrl: canvas.toDataURL("image/png"), name: names[kind % names.length] };
}

export function thumbnail(dataUrl, maxSide = 320, quality = 0.72) {
  return loadImage(dataUrl).then((img) => {
    const scale = Math.min(1, maxSide / Math.max(img.naturalWidth, img.naturalHeight));
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(img.naturalWidth * scale));
    canvas.height = Math.max(1, Math.round(img.naturalHeight * scale));
    canvas.getContext("2d").drawImage(img, 0, 0, canvas.width, canvas.height);
    return canvas.toDataURL("image/jpeg", quality);
  });
}
