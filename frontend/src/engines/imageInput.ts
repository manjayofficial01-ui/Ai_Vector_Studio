import { ApiError } from '../api/client';

export const SUPPORTED_IMAGE_EXTENSIONS = ['png', 'jpg', 'jpeg', 'webp', 'bmp', 'tif', 'tiff'];
export const DEFAULT_MAX_UPLOAD_BYTES = 32 * 1024 * 1024;

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function extensionOf(name: string): string {
  const dot = name.lastIndexOf('.');
  return dot < 0 ? '' : name.slice(dot + 1).toLowerCase();
}

/**
 * Pre-flight check for a user supplied image. Returns a message to show when
 * the file cannot be ingested, or null when the file is acceptable.
 *
 * The backend remains authoritative: it validates by magic bytes, not by the
 * name or the declared type.
 */
export function validateImageFile(file: File, maxBytes = DEFAULT_MAX_UPLOAD_BYTES): string | null {
  if (!file.size) return 'That file is empty.';
  if (file.size > maxBytes) {
    return `That image is ${formatBytes(file.size)}. The limit is ${formatBytes(maxBytes)}.`;
  }
  const type = file.type || '';
  if (type && !type.startsWith('image/')) {
    return 'Choose a PNG, JPG, WebP, BMP or TIFF image.';
  }
  if (!type) {
    const extension = extensionOf(file.name);
    if (extension && !SUPPORTED_IMAGE_EXTENSIONS.includes(extension)) {
      return 'Choose a PNG, JPG, WebP, BMP or TIFF image.';
    }
  }
  return null;
}

/** Turn an API or transport failure into a message worth showing a user. */
export function describeUploadFailure(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 0) return 'The backend could not be reached.';
    return error.message || `Request failed (${error.status}).`;
  }
  if (error instanceof Error) return error.message;
  return String(error);
}
