import { describe, expect, it } from 'vitest';
import { decodeDataUrl, fileFromDesktopImage } from '../engines/desktop';
import { describeUploadFailure, validateImageFile } from '../engines/imageInput';

const PNG_BYTES = Uint8Array.from([
  0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0x00, 0x01, 0x02, 0x03,
]);

/** jsdom's File has no arrayBuffer(); read it the classic way. */
function readBytes(file: File): Promise<Uint8Array> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(new Uint8Array(reader.result as ArrayBuffer));
    reader.onerror = () => reject(reader.error);
    reader.readAsArrayBuffer(file);
  });
}

describe('desktop image input', () => {
  it('builds a File from the bytes sent over IPC', async () => {
    const file = await fileFromDesktopImage({
      name: 'source.png',
      size: PNG_BYTES.length,
      mime: 'image/png',
      bytes: PNG_BYTES,
    });
    expect(file.name).toBe('source.png');
    expect(file.type).toBe('image/png');
    expect(file.size).toBe(PNG_BYTES.length);
    expect(await readBytes(file)).toEqual(PNG_BYTES);
  });

  it('falls back to decoding a legacy data URL without fetch', async () => {
    const dataUrl = `data:image/png;base64,${Buffer.from(PNG_BYTES).toString('base64')}`;
    const file = await fileFromDesktopImage({
      name: 'legacy.png',
      size: PNG_BYTES.length,
      mime: 'image/png',
      bytes: new Uint8Array(),
      dataUrl,
    });
    expect(file.size).toBe(PNG_BYTES.length);
    expect(await readBytes(file)).toEqual(PNG_BYTES);
  });

  it('decodes data URLs to the original bytes', () => {
    const dataUrl = `data:image/png;base64,${Buffer.from(PNG_BYTES).toString('base64')}`;
    expect(decodeDataUrl(dataUrl)).toEqual(PNG_BYTES);
  });

  it('rejects an empty selection instead of uploading nothing', async () => {
    await expect(
      fileFromDesktopImage({ name: 'empty.png', size: 0, mime: 'image/png', bytes: new Uint8Array() }),
    ).rejects.toThrow(/empty/i);
  });
});

describe('image pre-flight validation', () => {
  it('accepts a normal image', () => {
    const file = new File([PNG_BYTES], 'source.png', { type: 'image/png' });
    expect(validateImageFile(file)).toBeNull();
  });

  it('rejects files that are not images', () => {
    const file = new File(['notes'], 'notes.txt', { type: 'text/plain' });
    expect(validateImageFile(file)).toMatch(/PNG, JPG/i);
  });

  it('rejects an empty file', () => {
    const file = new File([], 'empty.png', { type: 'image/png' });
    expect(validateImageFile(file)).toMatch(/empty/i);
  });

  it('rejects a file above the size limit', () => {
    const file = new File([PNG_BYTES], 'big.png', { type: 'image/png' });
    expect(validateImageFile(file, 4)).toMatch(/limit/i);
  });

  it('describes API failures with their server message', () => {
    expect(describeUploadFailure(new Error('boom'))).toBe('boom');
    expect(describeUploadFailure('nope')).toBe('nope');
  });
});
