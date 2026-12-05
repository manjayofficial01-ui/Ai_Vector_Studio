/** True layered PSD export: every top-level SVG element becomes a Photoshop layer. */

import { FRIENDLY_TAGS, isElementVisible } from '../store/editor';
import { download, fitSvgDimensions, rasterize } from './export';

const DRAWABLE_TAGS = new Set([
  'g', 'path', 'rect', 'circle', 'ellipse', 'line', 'polyline', 'polygon', 'text', 'image', 'use',
]);

/** Layer info channels in Photoshop's usual R,G,B,alpha order. */
const CHANNEL_IDS = [0, 1, 2, -1] as const;

interface TopLayer {
  name: string;
  visible: boolean;
  node: Element;
  childIndex: number;
}

/** Data for one PSD layer record: cropped RGBA pixels plus its canvas rect. */
export interface PsdLayerData {
  name: string;
  visible: boolean;
  left: number;
  top: number;
  width: number;
  height: number;
  /** Cropped RGBA pixels, or null for an empty layer. */
  pixels: Uint8ClampedArray | null;
}

function titleize(id: string): string {
  return id.replace(/[-_]+/g, ' ').replace(/\b\w/g, (ch) => ch.toUpperCase());
}

function parseTopLayers(svg: string): { document: Document; layers: TopLayer[] } | null {
  const document = new DOMParser().parseFromString(svg, 'image/svg+xml');
  if (document.getElementsByTagName('parsererror').length) return null;
  const root = document.documentElement;
  if (root.localName !== 'svg') return null;
  const counters: Record<string, number> = {};
  const layers: TopLayer[] = [];
  Array.from(root.children).forEach((child, childIndex) => {
    if (!DRAWABLE_TAGS.has(child.localName)) return;
    counters[child.localName] = (counters[child.localName] ?? 0) + 1;
    const rawId = child.getAttribute('id');
    const name = rawId
      ? titleize(rawId)
      : `${FRIENDLY_TAGS[child.localName] ?? child.localName} ${counters[child.localName]}`;
    layers.push({ name, visible: isElementVisible(child), node: child, childIndex });
  });
  return layers.length ? { document, layers } : null;
}

/** Split an SVG document into its top-level drawable layers, mirroring the layer tree. */
export function splitTopLayers(svg: string): TopLayer[] | null {
  return parseTopLayers(svg)?.layers ?? null;
}

/** Rasterize one top-level element alone (all drawable siblings hidden) with transparency. */
async function rasterizeIsolated(
  document: Document,
  targetIndex: number,
  width: number,
  height: number,
): Promise<ImageData> {
  const clone = document.documentElement.cloneNode(true) as Element;
  Array.from(clone.children).forEach((child, position) => {
    if (position === targetIndex) {
      // Hidden SVG layers still carry their pixels in PSD with the hidden flag.
      child.removeAttribute('display');
      child.removeAttribute('visibility');
      const style = child.getAttribute('style');
      if (style) {
        const cleaned = style
          .split(';')
          .map((s) => s.trim())
          .filter((s) => s && !/^display\s*:\s*none$/i.test(s) && !/^visibility\s*:\s*hidden$/i.test(s))
          .join('; ');
        if (cleaned) child.setAttribute('style', cleaned);
        else child.removeAttribute('style');
      }
      return;
    }
    if (!DRAWABLE_TAGS.has(child.localName)) return;
    child.setAttribute('display', 'none');
  });
  const svg = new XMLSerializer().serializeToString(clone);
  const canvas = await rasterize(svg, width, height);
  const context = canvas.getContext('2d');
  if (!context) throw new Error('Canvas is not available');
  return context.getImageData(0, 0, canvas.width, canvas.height);
}

function alphaBounds(
  data: Uint8ClampedArray,
  width: number,
  height: number,
): { left: number; top: number; width: number; height: number } | null {
  let minX = width;
  let minY = height;
  let maxX = -1;
  let maxY = -1;
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      if (data[(y * width + x) * 4 + 3] === 0) continue;
      if (x < minX) minX = x;
      if (x > maxX) maxX = x;
      if (y < minY) minY = y;
      if (y > maxY) maxY = y;
    }
  }
  if (maxX < 0) return null;
  return { left: minX, top: minY, width: maxX - minX + 1, height: maxY - minY + 1 };
}

function crop(
  data: Uint8ClampedArray,
  sourceWidth: number,
  bounds: { left: number; top: number; width: number; height: number },
): Uint8ClampedArray {
  const out = new Uint8ClampedArray(bounds.width * bounds.height * 4);
  for (let row = 0; row < bounds.height; row += 1) {
    const source = ((bounds.top + row) * sourceWidth + bounds.left) * 4;
    out.set(data.subarray(source, source + bounds.width * 4), row * bounds.width * 4);
  }
  return out;
}

/** Big-endian PSD writer backed by chunks, so channel planes are never copied twice. */
class PsdWriter {
  readonly parts: Uint8Array[] = [];

  private push(view: DataView, bytes?: Uint8Array): void {
    this.parts.push(new Uint8Array(view.buffer));
    if (bytes) this.parts.push(bytes);
  }

  private scratch(size: number, write: (view: DataView) => void, bytes?: Uint8Array): void {
    const buffer = new ArrayBuffer(size);
    write(new DataView(buffer));
    this.push(new DataView(buffer), bytes);
  }

  bytes(value: Uint8Array): void {
    this.parts.push(value);
  }

  u8(value: number): void {
    this.scratch(1, (view) => view.setUint8(0, value));
  }

  u16(value: number): void {
    this.scratch(2, (view) => view.setUint16(0, value, false));
  }

  u32(value: number): void {
    this.scratch(4, (view) => view.setUint32(0, value, false));
  }

  i16(value: number): void {
    this.scratch(2, (view) => view.setInt16(0, value, false));
  }

  i32(value: number): void {
    this.scratch(4, (view) => view.setInt32(0, value, false));
  }

  ascii(text: string): void {
    const buffer = new ArrayBuffer(text.length);
    const bytes = new Uint8Array(buffer);
    for (let index = 0; index < text.length; index += 1) bytes[index] = text.charCodeAt(index) & 0xff;
    this.parts.push(bytes);
  }

  zeros(count: number): void {
    if (count > 0) this.parts.push(new Uint8Array(count));
  }

  utf16be(text: string): Uint8Array {
    // Encode as UTF-16 big-endian code units, including surrogate pairs.
    const codeUnits: number[] = [];
    for (const char of text) {
      const code = char.codePointAt(0) ?? 0;
      if (code > 0xffff) {
        const adjusted = code - 0x10000;
        codeUnits.push(0xd800 + (adjusted >> 10), 0xdc00 + (adjusted & 0x3ff));
      } else {
        codeUnits.push(code);
      }
    }
    const buffer = new ArrayBuffer(codeUnits.length * 2);
    const view = new DataView(buffer);
    codeUnits.forEach((unit, index) => view.setUint16(index * 2, unit, false));
    return new Uint8Array(buffer);
  }
}

const pad4 = (size: number): number => size + ((4 - (size % 4)) % 4);

function pascalPaddedSize(name: string): number {
  const latin = name.replace(/[^\x20-\x7e]/g, '?').slice(0, 255);
  return pad4(1 + latin.length);
}

function utf16UnitCount(name: string): number {
  return Array.from(name).reduce(
    (sum, char) => sum + ((char.codePointAt(0) ?? 0) > 0xffff ? 2 : 1),
    0,
  );
}

function luniBlockSize(name: string): number {
  return 12 + pad4(4 + utf16UnitCount(name) * 2);
}

function extraDataSize(name: string): number {
  return 4 + 4 + pascalPaddedSize(name) + luniBlockSize(name);
}

function pascalName(writer: PsdWriter, name: string): void {
  const latin = name.replace(/[^\x20-\x7e]/g, '?').slice(0, 255);
  writer.u8(latin.length);
  if (latin) writer.ascii(latin);
  writer.zeros((4 - ((1 + latin.length) % 4)) % 4);
}

function luniBlock(writer: PsdWriter, name: string): void {
  const utf16 = writer.utf16be(name);
  const dataLength = pad4(4 + utf16.length);
  writer.ascii('8BIM');
  writer.ascii('luni');
  writer.u32(dataLength);
  writer.u32(utf16.length / 2); // UTF-16 code-unit count
  writer.bytes(utf16);
  writer.zeros(dataLength - 4 - utf16.length);
}

function writeHeader(writer: PsdWriter, width: number, height: number, dpi: number): void {
  writer.ascii('8BPS');
  writer.u16(1); // version
  writer.zeros(6); // reserved
  writer.u16(4); // composite channels: R,G,B,alpha
  writer.u32(height);
  writer.u32(width);
  writer.u16(8); // depth
  writer.u16(3); // RGB mode
  writer.u32(0); // colour mode data
  // Image resources: resolution info (0x03ED).
  writer.u32(28);
  writer.ascii('8BIM');
  writer.u16(0x03ed);
  writer.u16(0); // empty pascal name
  writer.u32(16);
  const fixed = Math.round(dpi * 65536);
  writer.u32(fixed); // hRes
  writer.u16(1); // pixels per inch
  writer.u16(1); // width unit
  writer.u32(fixed); // vRes
  writer.u16(1);
  writer.u16(1);
}

function writeLayerRecord(writer: PsdWriter, layer: PsdLayerData): void {
  const pixelBytes = layer.width * layer.height;
  const channelDataLength = pixelBytes + 2; // compression marker + raw plane

  writer.i32(layer.top);
  writer.i32(layer.left);
  writer.i32(layer.top + layer.height); // bottom
  writer.i32(layer.left + layer.width); // right
  writer.u16(CHANNEL_IDS.length);
  for (const _id of CHANNEL_IDS) {
    writer.i16(_id);
    writer.u32(pixelBytes === 0 ? 2 : channelDataLength);
  }
  writer.ascii('8BIM');
  writer.ascii('norm'); // blend mode
  writer.u8(255); // opacity
  writer.u8(0); // clipping: base
  writer.u8(layer.visible ? 0 : 2); // flags: bit 1 = hidden
  writer.u8(0); // filler

  // Extra data: layer mask (none), blending ranges (none), Pascal name, Unicode name.
  writer.u32(extraDataSize(layer.name));
  writer.u32(0);
  writer.u32(0);
  pascalName(writer, layer.name);
  luniBlock(writer, layer.name);
}

/** Channel image data comes after ALL records, in record order (PSD spec). */
function writeLayerChannelData(writer: PsdWriter, layer: PsdLayerData): void {
  const pixelBytes = layer.width * layer.height;
  if (pixelBytes === 0) {
    for (const _ of CHANNEL_IDS) writer.u16(0);
    return;
  }
  for (const channel of CHANNEL_IDS) {
    writer.u16(0);
    const plane = new Uint8Array(pixelBytes);
    const offset = channel === -1 ? 3 : channel;
    let at = 0;
    for (let index = 0; index < pixelBytes; index += 1) {
      plane[at] = layer.pixels![index * 4 + offset];
      at += 1;
    }
    writer.bytes(plane);
  }
}

/** Assemble the PSD: header, layer records (bottom-to-top), composite image data. */
export function encodeLayeredPsd(
  layers: PsdLayerData[],
  composite: Uint8ClampedArray,
  width: number,
  height: number,
  dpi: number,
): Uint8Array[] {
  const writer = new PsdWriter();
  writeHeader(writer, width, height, dpi);

  const pixelBytes = width * height;
  const layerInfoLength =
    2 +
    layers.reduce((sum, layer) => {
      const size = layer.width * layer.height;
      return (
        sum +
        16 + // rect
        2 + // channel count
        CHANNEL_IDS.length * 6 + // channel info entries
        4 + // '8BIM'
        4 + // blend mode
        4 + // opacity, clipping, flags, filler
        4 + // extra data length
        extraDataSize(layer.name) +
        CHANNEL_IDS.length * (2 + size) // channel image data
      );
    }, 0);
  // Layer and mask information section: layer info + global layer mask info.
  writer.u32(layerInfoLength + 8); // + layer info length field + global mask length field
  writer.u32(layerInfoLength);
  writer.u16(layers.length);
  for (const layer of layers) writeLayerRecord(writer, layer);
  for (const layer of layers) writeLayerChannelData(writer, layer);
  writer.u32(0); // global layer mask info

  // Composite image data: raw, planar R,G,B,A, top-to-bottom.
  writer.u16(0);
  for (const channel of [0, 1, 2, 3]) {
    const plane = new Uint8Array(pixelBytes);
    let at = 0;
    for (let index = 0; index < pixelBytes; index += 1) {
      plane[at] = composite[index * 4 + channel];
      at += 1;
    }
    writer.bytes(plane);
  }
  return writer.parts;
}

export interface LayeredPsdOptions {
  width: number;
  height: number;
  dpi: number;
  /** Called before each layer rasterizes: (completed, total). */
  onProgress?: (done: number, total: number) => void;
}

/** Let the browser repaint between layers so progress updates actually show. */
const yieldToUi = (): Promise<void> => new Promise((resolve) => setTimeout(resolve, 0));

/**
 * Build a true layered PSD from an SVG document. Each top-level element becomes
 * a Photoshop layer (hidden layers keep their pixels with the hidden flag);
 * the flattened document becomes the composite. Returns null when the document
 * has no separable layers, so callers can fall back to a flattened export.
 */
export async function buildLayeredPsd(
  svg: string,
  options: LayeredPsdOptions,
): Promise<{ parts: Uint8Array[]; layerCount: number } | null> {
  const parsed = parseTopLayers(svg);
  if (!parsed) return null;
  const { document, layers } = parsed;
  const fitted = fitSvgDimensions(svg, Math.max(options.width, options.height));

  const layerData: PsdLayerData[] = [];
  for (const [index, layer] of layers.entries()) {
    options.onProgress?.(index, layers.length);
    await yieldToUi();
    const image = await rasterizeIsolated(document, layer.childIndex, fitted.width, fitted.height);
    const bounds = alphaBounds(image.data, image.width, image.height);
    if (bounds) {
      layerData.push({
        name: layer.name,
        visible: layer.visible,
        ...bounds,
        pixels: crop(image.data, image.width, bounds),
      });
    } else {
      layerData.push({
        name: layer.name,
        visible: layer.visible,
        left: 0,
        top: 0,
        width: 0,
        height: 0,
        pixels: null,
      });
    }
  }
  if (layerData.length === 0) return null;
  options.onProgress?.(layers.length, layers.length);

  const canvas = await rasterize(svg, fitted.width, fitted.height);
  const context = canvas.getContext('2d');
  if (!context) throw new Error('Canvas is not available');
  const composite = context.getImageData(0, 0, canvas.width, canvas.height).data;
  return {
    parts: encodeLayeredPsd(layerData, composite, canvas.width, canvas.height, options.dpi),
    layerCount: layerData.length,
  };
}

export async function exportLayeredPsd(
  svg: string,
  filename: string,
  options: LayeredPsdOptions,
): Promise<number | null> {
  const built = await buildLayeredPsd(svg, options);
  if (!built) return null;
  download(
    new Blob(built.parts as BlobPart[], { type: 'image/vnd.adobe.photoshop' }),
    filename,
  );
  return built.layerCount;
}
