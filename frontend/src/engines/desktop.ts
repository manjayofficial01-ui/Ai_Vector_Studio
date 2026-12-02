import type { DesktopImagePayload } from '../desktop';

export function isDesktop(): boolean {
  return typeof window !== 'undefined' && Boolean(window.desktopApi);
}

/**
 * Decode a `data:` URL into raw bytes.
 *
 * The desktop shell runs under a Content-Security-Policy whose `connect-src`
 * does not allow `data:` URLs, so `fetch(dataUrl)` is refused by the browser
 * and never resolves. Decoding the payload in-process keeps image input
 * working inside the packaged app.
 */
export function decodeDataUrl(dataUrl: string): Uint8Array {
  const separator = dataUrl.indexOf(',');
  if (separator < 0) throw new Error('The selected file could not be read');
  const binary = atob(dataUrl.slice(separator + 1));
  const bytes = new Uint8Array(binary.length);
  for (let index = 0; index < binary.length; index += 1) {
    bytes[index] = binary.charCodeAt(index);
  }
  return bytes;
}

/** Convert a native dialog result into the File shape the upload engine expects. */
export async function fileFromDesktopImage(payload: DesktopImagePayload): Promise<File> {
  const bytes = payload.bytes?.length
    ? payload.bytes
    : payload.dataUrl
      ? decodeDataUrl(payload.dataUrl)
      : new Uint8Array();
  if (!bytes.length) throw new Error('The selected file is empty');
  const type = payload.mime && payload.mime !== 'application/octet-stream' ? payload.mime : 'image/png';
  return new File([bytes], payload.name, { type });
}

export const SVG_FILTERS = [
  { name: 'SVG document', extensions: ['svg'] },
  { name: 'All files', extensions: ['*'] },
];

export const TEXT_FILTERS = [
  { name: 'Text file', extensions: ['txt', 'svg', 'json'] },
  { name: 'All files', extensions: ['*'] },
];
