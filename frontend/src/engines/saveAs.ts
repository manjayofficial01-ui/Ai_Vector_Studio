/** Format-aware saving: one format table for the native dialog and every encode path. */

import { api } from '../api/client';
import {
  canvasToBlob,
  download,
  encodeBmp,
  encodeIco,
  encodePsd,
  encodeTiff,
  fitSvgDimensions,
  rasterize,
} from './export';
import { buildLayeredPsd } from './psd';

export interface SaveType {
  /** Menu/export kind; the four SVG profiles share the svg row of the dialog. */
  format: string;
  label: string;
  extensions: string[];
}

export const SAVE_TYPES: SaveType[] = [
  { format: 'svg', label: 'SVG — original', extensions: ['svg'] },
  { format: 'svgz', label: 'SVGZ — compressed', extensions: ['svgz'] },
  { format: 'pdf', label: 'PDF — true vector', extensions: ['pdf'] },
  { format: 'eps', label: 'EPS — PostScript vector', extensions: ['eps'] },
  { format: 'dxf', label: 'DXF — CAD / laser', extensions: ['dxf'] },
  { format: 'ase', label: 'ASE — Adobe swatches', extensions: ['ase'] },
  { format: 'png', label: 'PNG — raster', extensions: ['png'] },
  { format: 'jpeg', label: 'JPEG — raster', extensions: ['jpg', 'jpeg'] },
  { format: 'webp', label: 'WebP — web raster', extensions: ['webp'] },
  { format: 'tiff', label: 'TIFF — print (300 DPI)', extensions: ['tif', 'tiff'] },
  { format: 'bmp', label: 'BMP — uncompressed', extensions: ['bmp'] },
  { format: 'psd', label: 'PSD — Photoshop', extensions: ['psd'] },
  { format: 'ico', label: 'ICO — favicon', extensions: ['ico'] },
  { format: 'raw', label: 'TXT — raw generation text', extensions: ['txt'] },
  { format: 'project', label: 'JSON — project', extensions: ['json'] },
];

const SVG_PROFILES = new Set(['svg', 'svg-browser', 'svg-editor', 'svg-compact']);
const SERVER_FORMATS = new Set([...SVG_PROFILES, 'svgz', 'pdf', 'eps', 'dxf', 'ase', 'raw', 'project']);

const EXTENSION: Record<string, string> = {
  svg: 'svg', 'svg-browser': 'svg', 'svg-editor': 'svg', 'svg-compact': 'svg',
  svgz: 'svgz', pdf: 'pdf', eps: 'eps', dxf: 'dxf', ase: 'ase',
  png: 'png', jpeg: 'jpg', webp: 'webp', tiff: 'tiff', bmp: 'bmp', psd: 'psd', ico: 'ico',
  raw: 'txt', project: 'json',
};

const BY_EXTENSION: Record<string, string> = {
  svg: 'svg', svgz: 'svgz', pdf: 'pdf', eps: 'eps', dxf: 'dxf', ase: 'ase',
  png: 'png', jpg: 'jpeg', jpeg: 'jpeg', webp: 'webp', tif: 'tiff', tiff: 'tiff',
  bmp: 'bmp', psd: 'psd', ico: 'ico', txt: 'raw', json: 'project',
};

export function extensionFor(format: string): string {
  return EXTENSION[format] ?? format;
}

/** Dialog filters: the requested format first, then every other type, then All files. */
export function dialogFilters(format: string): Array<{ name: string; extensions: string[] }> {
  const base = SVG_PROFILES.has(format) ? 'svg' : format;
  const chosen = SAVE_TYPES.filter((type) => type.format === base);
  const rest = SAVE_TYPES.filter((type) => type.format !== base);
  return [...chosen, ...rest, { format: 'all', label: 'All files', extensions: ['*'] }].map((type) => ({
    name: type.format === 'all' ? 'All files' : `${type.label} (*.${type.extensions.join('; *.')})`,
    extensions: type.extensions,
  }));
}

/**
 * Resolve the format from the path the dialog returned. `.svg` keeps the
 * requested SVG profile so "SVG — compact" stays compact.
 */
export function formatFromPath(filePath: string, requested: string): string | null {
  const match = /\.([A-Za-z0-9]+)$/.exec(filePath);
  if (!match) return null;
  const mapped = BY_EXTENSION[match[1].toLowerCase()];
  if (!mapped) return null;
  if (mapped === 'svg' && SVG_PROFILES.has(requested)) return requested;
  return mapped;
}

function knownExtension(filePath: string): boolean {
  const match = /\.([A-Za-z0-9]+)$/.exec(filePath);
  return Boolean(match && BY_EXTENSION[match[1].toLowerCase()]);
}

export interface Artifact {
  bytes: Uint8Array;
  extension: string;
  mime: string;
  /** 'layered' when a PSD carried real layers. */
  note?: string;
}

interface BuildOptions {
  project?: Record<string, unknown>;
  generationId?: string | null;
  onProgress?: (done: number, total: number) => void;
}

function concat(parts: Uint8Array[]): Uint8Array {
  const total = parts.reduce((sum, part) => sum + part.length, 0);
  const bytes = new Uint8Array(total);
  let at = 0;
  for (const part of parts) {
    bytes.set(part, at);
    at += part.length;
  }
  return bytes;
}

async function rasterBytes(
  svg: string,
  width: number,
  height: number,
  background: string | undefined,
  mime: string,
  quality?: number,
): Promise<Uint8Array> {
  const canvas = await rasterize(svg, width, height, background);
  const blob = await canvasToBlob(canvas, mime, quality);
  return new Uint8Array(await blob.arrayBuffer());
}

/** Encode one export target to bytes, whatever it takes. */
export async function buildArtifact(svg: string, format: string, options: BuildOptions = {}): Promise<Artifact> {
  const extension = extensionFor(format);
  if (SERVER_FORMATS.has(format)) {
    const result = await api.exportFile(svg, format, options.project, options.generationId ?? undefined);
    const bytes =
      result.encoding === 'base64'
        ? Uint8Array.from(atob(result.content), (char) => char.charCodeAt(0))
        : new TextEncoder().encode(result.content);
    return { bytes, extension, mime: result.mime };
  }
  const fitted = fitSvgDimensions(svg, 2048);
  if (format === 'png') {
    return { bytes: await rasterBytes(svg, fitted.width, fitted.height, undefined, 'image/png'), extension, mime: 'image/png' };
  }
  if (format === 'jpeg') {
    return {
      bytes: await rasterBytes(svg, fitted.width, fitted.height, '#ffffff', 'image/jpeg', 0.92),
      extension,
      mime: 'image/jpeg',
    };
  }
  if (format === 'webp') {
    return { bytes: await rasterBytes(svg, fitted.width, fitted.height, undefined, 'image/webp', 0.92), extension, mime: 'image/webp' };
  }
  if (format === 'tiff') {
    const canvas = await rasterize(svg, fitted.width, fitted.height);
    const pixels = pixelsOf(canvas);
    return { bytes: encodeTiff(pixels, canvas.width, canvas.height, 300), extension, mime: 'image/tiff' };
  }
  if (format === 'bmp') {
    const canvas = await rasterize(svg, fitted.width, fitted.height, '#ffffff');
    const pixels = pixelsOf(canvas);
    return { bytes: encodeBmp(pixels, canvas.width, canvas.height), extension, mime: 'image/bmp' };
  }
  if (format === 'ico') {
    const canvas = await rasterize(svg, 256, 256, undefined, true);
    return { bytes: await encodeIco(canvas), extension, mime: 'image/x-icon' };
  }
  if (format === 'psd') {
    try {
      const layered = await buildLayeredPsd(svg, {
        width: fitted.width,
        height: fitted.height,
        dpi: 300,
        onProgress: options.onProgress,
      });
      if (layered) {
        return {
          bytes: concat(layered.parts),
          extension,
          mime: 'image/vnd.adobe.photoshop',
          note: `layered:${layered.layerCount}`,
        };
      }
    } catch {
      // fall through to flattened
    }
    const canvas = await rasterize(svg, fitted.width, fitted.height);
    const pixels = pixelsOf(canvas);
    return {
      bytes: encodePsd(pixels, canvas.width, canvas.height, 300),
      extension,
      mime: 'image/vnd.adobe.photoshop',
      note: 'flattened',
    };
  }
  throw new Error(`Unsupported export format: ${format}`);
}

function pixelsOf(canvas: HTMLCanvasElement): Uint8ClampedArray {
  const context = canvas.getContext('2d');
  if (!context) throw new Error('Canvas is not available');
  return context.getImageData(0, 0, canvas.width, canvas.height).data;
}

export interface SaveOutcome {
  canceled: boolean;
  format: string;
  filename: string;
  note?: string;
}

/**
 * Desktop: open the native save dialog with every format in "Save as type",
 * encode the format the user actually chose, and write to the picked path.
 * Web (or an older shell): encode and trigger a filtered download.
 */
export async function saveExport(
  svg: string,
  requested: string,
  baseName: string,
  options: BuildOptions = {},
): Promise<SaveOutcome> {
  const desktop = window.desktopApi;
  const requestedExtension = extensionFor(SVG_PROFILES.has(requested) ? 'svg' : requested);
  if (desktop?.chooseSavePath && desktop.writeBinary) {
    const choice = await desktop.chooseSavePath({
      defaultName: `${baseName}.${requestedExtension}`,
      filters: dialogFilters(requested),
    });
    if (choice.canceled || !choice.filePath) return { canceled: true, format: requested, filename: '' };
    const format = formatFromPath(choice.filePath, requested) ?? requested;
    const artifact = await buildArtifact(svg, format, options);
    let filePath = choice.filePath;
    // Windows may hide extensions in the dialog; never save an extension-less file.
    if (!knownExtension(filePath)) filePath = `${filePath}.${artifact.extension}`;
    const filename = await desktop.writeBinary(filePath, artifact.bytes);
    return {
      canceled: false,
      format,
      filename: filename.split(/[\\/]/).pop() ?? filename,
      note: artifact.note,
    };
  }
  const artifact = await buildArtifact(svg, requested, options);
  const blob = new Blob([artifact.bytes as BlobPart], { type: artifact.mime });
  const filename = `${baseName}.${artifact.extension}`;
  if (desktop?.saveBinary) {
    // Older shell without the dialog-first IPC: still show every format.
    const saved = await desktop.saveBinary(
      { defaultName: filename, filters: dialogFilters(requested) },
      artifact.bytes,
    );
    return {
      canceled: !saved,
      format: requested,
      filename: saved ? (saved.split(/[\\/]/).pop() ?? filename) : '',
      note: artifact.note,
    };
  }
  download(blob, filename);
  return {
    canceled: false,
    format: requested,
    filename,
    note: artifact.note,
  };
}