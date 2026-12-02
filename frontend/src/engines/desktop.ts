import type { DesktopImagePayload } from '../desktop';

export function isDesktop(): boolean {
  return typeof window !== 'undefined' && Boolean(window.desktopApi);
}

/** Convert a native dialog result into the File shape the upload engine expects. */
export async function fileFromDesktopImage(payload: DesktopImagePayload): Promise<File> {
  const response = await fetch(payload.dataUrl);
  const blob = await response.blob();
  return new File([blob], payload.name, { type: blob.type || 'image/png' });
}

export const SVG_FILTERS = [
  { name: 'SVG document', extensions: ['svg'] },
  { name: 'All files', extensions: ['*'] },
];

export const TEXT_FILTERS = [
  { name: 'Text file', extensions: ['txt', 'svg', 'json'] },
  { name: 'All files', extensions: ['*'] },
];
