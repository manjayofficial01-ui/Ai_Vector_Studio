import { buildPreviewSvg } from './incrementalSvg';
import type { ReplayFrame } from './replay';

/** Desktop save dialogs get a type filter for the file's own extension. */
function filtersForFilename(filename: string): Array<{ name: string; extensions: string[] }> {
  const extension = (filename.split('.').pop() || '').toLowerCase();
  if (!extension || extension === filename.toLowerCase()) return [{ name: 'All files', extensions: ['*'] }];
  return [
    { name: `${extension.toUpperCase()} file (*.${extension})`, extensions: [extension] },
    { name: 'All files', extensions: ['*'] },
  ];
}

export function download(blob: Blob, filename: string): void {
  if (window.desktopApi) {
    void blob
      .arrayBuffer()
      .then((buffer) =>
        window.desktopApi!.saveBinary(
          { defaultName: filename, filters: filtersForFilename(filename) },
          new Uint8Array(buffer),
        ),
      )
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

export function downloadExportResult(
  result: {
    content: string;
    mime: string;
    filename: string;
    encoding?: 'base64';
  },
  filenameOverride?: string,
): void {
  const filename = filenameOverride ?? result.filename;
  if (result.encoding !== 'base64') {
    downloadText(result.content, filename, result.mime);
    return;
  }
  const binary = atob(result.content);
  const bytes = new Uint8Array(binary.length);
  for (let index = 0; index < binary.length; index += 1) bytes[index] = binary.charCodeAt(index);
  download(new Blob([bytes], { type: result.mime }), filename);
}

function parseSvgLength(value: string | null): number | null {
  if (!value) return null;
  const trimmed = value.trim();
  if (!trimmed || trimmed.endsWith('%')) return null;
  const parsed = Number.parseFloat(trimmed);
  return Number.isFinite(parsed) && parsed > 0 ? parsed : null;
}

/**
 * Compute raster dimensions fitted within `maxDimension` while preserving the
 * SVG's intrinsic aspect ratio (from viewBox, or numeric width/height).
 */
export function fitSvgDimensions(svg: string, maxDimension: number): { width: number; height: number } {
  const safeMax = Math.max(1, Math.min(8192, Math.round(maxDimension)));
  let aspect = 1;
  try {
    const doc = new DOMParser().parseFromString(svg, 'image/svg+xml');
    const root = doc.documentElement;
    if (root && root.localName === 'svg') {
      const viewBox = root.getAttribute('viewBox');
      let vbW: number | null = null;
      let vbH: number | null = null;
      if (viewBox) {
        const parts = viewBox.trim().split(/[\s,]+/).map(Number);
        if (parts.length === 4 && Number.isFinite(parts[2]) && Number.isFinite(parts[3]) && parts[2] > 0 && parts[3] > 0) {
          vbW = parts[2];
          vbH = parts[3];
        }
      }
      const attrW = parseSvgLength(root.getAttribute('width'));
      const attrH = parseSvgLength(root.getAttribute('height'));
      const preserve = root.getAttribute('preserveAspectRatio')?.trim();
      if (vbW && vbH) {
        aspect = preserve === 'none' && attrW && attrH ? attrW / attrH : vbW / vbH;
      } else if (attrW && attrH) {
        aspect = attrW / attrH;
      }
    }
  } catch {
    // Fallback to square if DOMParser is unavailable or SVG is malformed.
  }
  if (aspect >= 1) {
    return { width: safeMax, height: Math.max(1, Math.round(safeMax / aspect)) };
  }
  return { width: Math.max(1, Math.round(safeMax * aspect)), height: safeMax };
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
  const context = canvas.getContext('2d', { colorSpace: 'srgb' }) ?? canvas.getContext('2d');
  if (!context) throw new Error('Canvas is not available');
  context.imageSmoothingEnabled = true;
  context.imageSmoothingQuality = 'high';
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

export async function canvasToBlob(canvas: HTMLCanvasElement, type: string, quality?: number): Promise<Blob> {
  return new Promise((resolve, reject) => {
    canvas.toBlob(
      (blob) => (blob ? resolve(blob) : reject(new Error('Encoding failed'))),
      type,
      quality,
    );
  });
}

export type RasterFormat = 'png' | 'jpeg' | 'webp' | 'tiff' | 'bmp' | 'psd' | 'ico';

interface RasterOptions {
  width: number;
  height: number;
  format: RasterFormat;
  background?: string;
  quality?: number;
  /** Print resolution written into TIFF/PSD metadata. */
  dpi?: number;
}

const RASTER_MIME: Record<RasterFormat, string> = {
  png: 'image/png',
  jpeg: 'image/jpeg',
  webp: 'image/webp',
  tiff: 'image/tiff',
  bmp: 'image/bmp',
  psd: 'image/vnd.adobe.photoshop',
  ico: 'image/x-icon',
};

function canvasPixels(canvas: HTMLCanvasElement): Uint8ClampedArray {
  const context = canvas.getContext('2d');
  if (!context) throw new Error('Canvas is not available');
  return context.getImageData(0, 0, canvas.width, canvas.height).data;
}

/**
 * Baseline TIFF (little-endian, uncompressed, RGBA with unassociated alpha).
 * Carries X/YResolution so print tools honour the chosen output DPI.
 */
export function encodeTiff(pixels: Uint8ClampedArray, width: number, height: number, dpi: number): Uint8Array {
  const sampleCount = 4;
  const longValue = (value: number): number[] => [value >>> 0, 0];
  const entry = (tag: number, type: number, count: number, value: number[]): [number, number, number, number[]] => [
    tag,
    type,
    count,
    value,
  ];

  // Layout: header(8) + IFD(2 + 13*12 + 4) + BitsPerSample(8) + two RATIONals(8+8).
  const ifdSize = 2 + 13 * 12 + 4;
  const bitsOffset = 8 + ifdSize;
  const xResOffset = bitsOffset + 8;
  const yResOffset = xResOffset + 8;
  const pixelStart = yResOffset + 8;

  const entries = [
    entry(256, 4, 1, longValue(width)), // ImageWidth
    entry(257, 4, 1, longValue(height)), // ImageLength
    entry(258, 3, sampleCount, [0, 0]), // BitsPerSample (offset patched below)
    entry(259, 3, 1, [1, 0]), // Compression: none
    entry(262, 3, 1, [2, 0]), // Photometric: RGB
    entry(273, 4, 1, [0, 0]), // StripOffsets (patched below)
    entry(277, 3, 1, [sampleCount, 0]), // SamplesPerPixel
    entry(278, 4, 1, longValue(height)), // RowsPerStrip
    entry(279, 4, 1, longValue(width * height * sampleCount)), // StripByteCounts
    entry(282, 5, 1, [0, 0]), // XResolution (offset patched below)
    entry(283, 5, 1, [0, 0]), // YResolution (offset patched below)
    entry(296, 3, 1, [2, 0]), // ResolutionUnit: inch
    entry(338, 3, 1, [2, 0]), // ExtraSamples: unassociated alpha
  ];
  const values = entries.map(([, , , value]) => value);
  values[2] = longValue(bitsOffset);
  values[5] = longValue(pixelStart);
  values[9] = longValue(xResOffset);
  values[10] = longValue(yResOffset);
  const patched = entries.map(
    ([tag, type, count], index) => [tag, type, count, values[index]] as [number, number, number, number[]],
  );

  const buffer = new ArrayBuffer(pixelStart + width * height * sampleCount);
  const view = new DataView(buffer);
  const bytes = new Uint8Array(buffer);
  bytes.set([0x49, 0x49, 42, 0, 8, 0, 0, 0]); // II, magic 42, IFD at 8
  view.setUint16(8, entries.length, true);
  patched.forEach(([tag, type, count, value], index) => {
    const at = 10 + index * 12;
    view.setUint16(at, tag, true);
    view.setUint16(at + 2, type, true);
    view.setUint32(at + 4, count, true);
    if (type === 3 && count === 1) {
      view.setUint16(at + 8, value[0], true);
    } else {
      view.setUint32(at + 8, value[0] >>> 0, true);
    }
  });
  view.setUint32(10 + entries.length * 12, 0, true); // no next IFD

  view.setUint16(bitsOffset, 8, true);
  view.setUint16(bitsOffset + 2, 8, true);
  view.setUint16(bitsOffset + 4, 8, true);
  view.setUint16(bitsOffset + 6, 8, true);
  view.setUint32(xResOffset, Math.round(dpi), true);
  view.setUint32(xResOffset + 4, 1, true);
  view.setUint32(yResOffset, Math.round(dpi), true);
  view.setUint32(yResOffset + 4, 1, true);

  let out = pixelStart;
  for (let index = 0; index < width * height; index += 1) {
    const at = index * 4;
    bytes[out] = pixels[at];
    bytes[out + 1] = pixels[at + 1];
    bytes[out + 2] = pixels[at + 2];
    bytes[out + 3] = pixels[at + 3];
    out += 4;
  }
  return bytes;
}

/**
 * Photoshop PSD: flattened composite, 8-bit RGB + alpha, uncompressed.
 * A zero-length layer section keeps the document flat, which every
 * Photoshop-compatible editor opens and can re-edit or re-rasterize.
 */
export function encodePsd(pixels: Uint8ClampedArray, width: number, height: number, dpi: number): Uint8Array {
  const channels = 4;
  const planeSize = width * height;
  const resolutionResource = 4 + 2 + 2 + 4 + 16; // '8BIM' + id + name + size + data
  const headerSize = 26 + 4 + 4 + resolutionResource + 4; // header + colour mode + resources + layer section
  const imageSize = 2 + channels * planeSize; // compression 0 + planar channel data
  const buffer = new ArrayBuffer(headerSize + imageSize);
  const view = new DataView(buffer);
  const bytes = new Uint8Array(buffer);

  let at = 0;
  bytes.set([0x38, 0x42, 0x50, 0x53], at); // '8BPS'
  at += 4;
  view.setUint16(at, 1, false); // version
  at += 2;
  at += 6; // reserved
  view.setUint16(at, channels, false);
  at += 2;
  view.setUint32(at, height, false);
  at += 4;
  view.setUint32(at, width, false);
  at += 4;
  view.setUint16(at, 8, false); // depth
  at += 2;
  view.setUint16(at, 3, false); // RGB mode
  at += 2;
  view.setUint32(at, 0, false); // colour mode data
  at += 4;
  view.setUint32(at, resolutionResource, false); // image resources
  at += 4;
  bytes.set([0x38, 0x42, 0x49, 0x4d], at); // '8BIM'
  at += 4;
  view.setUint16(at, 0x03ed, false); // resolution info resource
  at += 2;
  view.setUint16(at, 0, false); // empty pascal name
  at += 2;
  view.setUint32(at, 16, false);
  at += 4;
  const fixed = Math.round(dpi * 65536); // 16.16 fixed point
  view.setUint32(at, fixed, false); // hRes
  view.setUint16(at + 4, 1, false); // pixels per inch
  view.setUint16(at + 6, 1, false); // width unit
  view.setUint32(at + 8, fixed, false); // vRes
  view.setUint16(at + 12, 1, false);
  view.setUint16(at + 14, 1, false);
  at += 16;
  view.setUint32(at, 0, false); // layer and mask section: flat
  at += 4;
  view.setUint16(at, 0, false); // image data compression: raw
  at += 2;

  // Planar R,G,B,A, rows stored top-to-bottom like Photoshop composite data.
  for (let channel = 0; channel < channels; channel += 1) {
    for (let row = 0; row < height; row += 1) {
      const source = row * width * 4 + channel;
      for (let column = 0; column < width; column += 1) {
        bytes[at] = pixels[source + column * 4];
        at += 1;
      }
    }
  }
  return bytes;
}

/** 24-bit bottom-up BMP over the composited background. */
export function encodeBmp(pixels: Uint8ClampedArray, width: number, height: number): Uint8Array {
  const rowStride = Math.ceil((width * 3) / 4) * 4;
  const buffer = new ArrayBuffer(54 + rowStride * height);
  const view = new DataView(buffer);
  const bytes = new Uint8Array(buffer);
  view.setUint16(0, 0x424d, false); // 'BM'
  view.setUint32(2, buffer.byteLength, true);
  view.setUint32(10, 54, true); // pixel data offset
  view.setUint32(14, 40, true); // BITMAPINFOHEADER
  view.setUint32(18, width, true);
  view.setUint32(22, height, true); // positive = bottom-up
  view.setUint16(26, 1, true); // planes
  view.setUint16(28, 24, true); // bits per pixel
  view.setUint32(30, 0, true); // BI_RGB
  view.setUint32(34, rowStride * height, true);
  view.setUint32(38, 2835, true); // 72 DPI
  view.setUint32(42, 2835, true);
  let out = 54;
  for (let row = height - 1; row >= 0; row -= 1) {
    const rowStart = out;
    let at = row * width * 4;
    for (let column = 0; column < width; column += 1) {
      bytes[out] = pixels[at + 2];
      bytes[out + 1] = pixels[at + 1];
      bytes[out + 2] = pixels[at];
      at += 4;
      out += 3;
    }
    out = rowStart + rowStride; // skip row padding
  }
  return bytes;
}

/** ICO container holding one embedded PNG (the Vista+ way to carry large icons). */
export async function encodeIco(canvas: HTMLCanvasElement): Promise<Uint8Array> {
  const blob = await canvasToBlob(canvas, 'image/png');
  const png = new Uint8Array(await blob.arrayBuffer());
  const buffer = new ArrayBuffer(22 + png.byteLength);
  const view = new DataView(buffer);
  const bytes = new Uint8Array(buffer);
  view.setUint16(2, 1, true); // type: icon
  view.setUint16(4, 1, true); // one image
  view.setUint16(6, 0, true); // width 256 encoded as 0
  view.setUint16(7, 0, true); // height 256 encoded as 0
  view.setUint16(10, 1, true); // planes
  view.setUint16(12, 32, true); // bits per pixel
  view.setUint32(14, png.byteLength, true);
  view.setUint32(18, 22, true); // PNG data offset
  bytes.set(png, 22);
  return bytes;
}

export async function exportRaster(svg: string, filename: string, options: RasterOptions): Promise<void> {
  const mime = RASTER_MIME[options.format];
  if (options.format === 'ico') {
    const canvas = await rasterize(svg, options.width, options.height, options.background, true);
    const icon = await encodeIco(canvas);
    download(new Blob([icon as BlobPart], { type: mime }), filename);
    return;
  }
  const fitted = fitSvgDimensions(svg, Math.max(options.width, options.height));
  const background =
    options.background ?? (options.format === 'jpeg' || options.format === 'bmp' ? '#ffffff' : undefined);
  if (options.format === 'png' || options.format === 'jpeg' || options.format === 'webp') {
    const canvas = await rasterize(svg, fitted.width, fitted.height, background);
    const blob = await canvasToBlob(canvas, mime, options.quality);
    download(blob, filename);
    return;
  }
  const canvas = await rasterize(svg, fitted.width, fitted.height, background);
  const pixels = canvasPixels(canvas);
  if (options.format === 'tiff') {
    download(
      new Blob([encodeTiff(pixels, canvas.width, canvas.height, options.dpi ?? 300) as BlobPart], { type: mime }),
      filename,
    );
    return;
  }
  if (options.format === 'psd') {
    download(
      new Blob([encodePsd(pixels, canvas.width, canvas.height, options.dpi ?? 300) as BlobPart], { type: mime }),
      filename,
    );
    return;
  }
  download(new Blob([encodeBmp(pixels, canvas.width, canvas.height) as BlobPart], { type: mime }), filename);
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
