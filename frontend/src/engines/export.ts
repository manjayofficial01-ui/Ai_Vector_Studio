import { buildPreviewSvg } from './incrementalSvg';
import type { ReplayFrame } from './replay';

function download(blob: Blob, filename: string): void {
  if (window.desktopApi) {
    void blob
      .arrayBuffer()
      .then((buffer) => window.desktopApi!.saveBinary({ defaultName: filename }, new Uint8Array(buffer)))
      .catch(() => undefined);
    return;
  }
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}

export function svgToDataUrl(svg: string): string {
  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
}

export async function copyText(text: string): Promise<void> {
  if (navigator.clipboard?.writeText) {
    await navigator.clipboard.writeText(text);
    return;
  }
  const area = document.createElement('textarea');
  area.value = text;
  document.body.appendChild(area);
  area.select();
  document.execCommand('copy');
  area.remove();
}

export function downloadText(content: string, filename: string, mime: string): void {
  download(new Blob([content], { type: mime }), filename);
}

export function downloadExportResult(result: {
  content: string;
  mime: string;
  filename: string;
  encoding?: 'base64';
}): void {
  if (result.encoding !== 'base64') {
    downloadText(result.content, result.filename, result.mime);
    return;
  }
  const binary = atob(result.content);
  const bytes = new Uint8Array(binary.length);
  for (let index = 0; index < binary.length; index += 1) bytes[index] = binary.charCodeAt(index);
  download(new Blob([bytes], { type: result.mime }), result.filename);
}

export async function rasterize(
  svg: string,
  width: number,
  height: number,
  background?: string,
  contain = false,
): Promise<HTMLCanvasElement> {
  const canvas = document.createElement('canvas');
  canvas.width = Math.max(1, Math.min(8192, Math.round(width)));
  canvas.height = Math.max(1, Math.min(8192, Math.round(height)));
  const context = canvas.getContext('2d');
  if (!context) throw new Error('Canvas is not available');
  if (background) {
    context.fillStyle = background;
    context.fillRect(0, 0, canvas.width, canvas.height);
  }
  const image = new Image();
  image.decoding = 'sync';
  await new Promise<void>((resolve, reject) => {
    image.onload = () => resolve();
    image.onerror = () => reject(new Error('SVG could not be rasterized'));
    image.src = svgToDataUrl(svg);
  });
  if (contain && image.naturalWidth > 0 && image.naturalHeight > 0) {
    const scale = Math.min(canvas.width / image.naturalWidth, canvas.height / image.naturalHeight);
    const drawW = image.naturalWidth * scale;
    const drawH = image.naturalHeight * scale;
    context.drawImage(
      image,
      (canvas.width - drawW) / 2,
      (canvas.height - drawH) / 2,
      drawW,
      drawH,
    );
  } else {
    context.drawImage(image, 0, 0, canvas.width, canvas.height);
  }
  return canvas;
}

export async function canvasDataUrl(
  svg: string,
  width: number,
  height: number,
  contain = false,
): Promise<string> {
  const canvas = await rasterize(svg, width, height, '#ffffff', contain);
  return canvas.toDataURL('image/png');
}

async function canvasToBlob(canvas: HTMLCanvasElement, type: string, quality?: number): Promise<Blob> {
  return new Promise((resolve, reject) => {
    canvas.toBlob(
      (blob) => (blob ? resolve(blob) : reject(new Error('Encoding failed'))),
      type,
      quality,
    );
  });
}

export async function exportRaster(
  svg: string,
  filename: string,
  options: { width: number; height: number; format: 'png' | 'jpeg'; background?: string; quality?: number },
): Promise<void> {
  const canvas = await rasterize(svg, options.width, options.height, options.background);
  const blob = await canvasToBlob(
    canvas,
    options.format === 'png' ? 'image/png' : 'image/jpeg',
    options.quality,
  );
  download(blob, filename);
}

export function exportPdf(svg: string, title: string): void {
  const windowHandle = window.open('', '_blank');
  if (!windowHandle) throw new Error('Pop-up blocked; allow pop-ups to export PDF');
  const document = windowHandle.document;
  // Render through an <img> data URL: scripts and event handlers inside an
  // SVG loaded as an image never execute, even if the source was edited.
  document.title = title;
  document.head.innerHTML =
    '<style>@page{margin:12mm}body{margin:0;display:flex;align-items:center;justify-content:center;min-height:100vh}img{max-width:100%;max-height:100vh}</style>';
  document.body.innerHTML = '';
  const image = document.createElement('img');
  image.alt = title;
  image.src = svgToDataUrl(svg);
  document.body.appendChild(image);
  windowHandle.focus();
  image.onload = () => setTimeout(() => windowHandle.print(), 100);
}

export function webmSupported(): boolean {
  return (
    typeof MediaRecorder !== 'undefined' &&
    typeof HTMLCanvasElement.prototype.captureStream === 'function' &&
    MediaRecorder.isTypeSupported('video/webm;codecs=vp9')
  );
}

/** Export the actual recorded drawing progression, not a decorative animation. */
export async function exportReplayWebM(
  frames: ReplayFrame[],
  durationMs: number,
  width: number,
  height: number,
  onProgress?: (ratio: number) => void,
): Promise<void> {
  if (!webmSupported()) throw new Error('WebM recording is not supported in this browser');
  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = height;
  const context = canvas.getContext('2d');
  if (!context) throw new Error('Canvas is not available');
  const stream = canvas.captureStream(30);
  const recorder = new MediaRecorder(stream, {
    mimeType: 'video/webm;codecs=vp9',
    videoBitsPerSecond: 4_000_000,
  });
  const chunks: Blob[] = [];
  recorder.ondataavailable = (event) => {
    if (event.data.size) chunks.push(event.data);
  };
  const finished = new Promise<void>((resolve) => {
    recorder.onstop = () => resolve();
  });

  const render = (svg: string): Promise<void> =>
    new Promise((resolve) => {
      if (!svg) {
        context.clearRect(0, 0, width, height);
        resolve();
        return;
      }
      const image = new Image();
      image.onload = () => {
        context.clearRect(0, 0, width, height);
        context.drawImage(image, 0, 0, width, height);
        resolve();
      };
      image.onerror = () => resolve();
      image.src = svgToDataUrl(svg);
    });

  recorder.start();
  const started = performance.now();
  let index = 0;
  while (performance.now() - started < durationMs) {
    const elapsed = performance.now() - started;
    while (index < frames.length && frames[index].time <= elapsed) index += 1;
    const frame = frames[Math.max(0, index - 1)];
    await render(frame?.svg ?? '');
    onProgress?.(Math.min(1, elapsed / durationMs));
    await new Promise((resolve) => setTimeout(resolve, 33));
  }
  recorder.stop();
  await finished;
  stream.getTracks().forEach((track) => track.stop());
  download(new Blob(chunks, { type: 'video/webm' }), 'vector-studio-replay.webm');
}

export function previewAt(source: string, offset: number): string {
  return buildPreviewSvg(source.slice(0, offset)).svg;
}
