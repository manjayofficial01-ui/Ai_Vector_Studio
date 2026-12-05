import { describe, expect, it } from 'vitest';
import { encodeBmp, encodePsd, encodeTiff, fitSvgDimensions } from '../engines/export';

const WIDTH = 2;
const HEIGHT = 2;
// Row 0: red, green. Row 1: blue, white.
const PIXELS = new Uint8ClampedArray([
  255, 0, 0, 255, 0, 255, 0, 255,
  0, 0, 255, 255, 255, 255, 255, 255,
]);

describe('TIFF encoder', () => {
  it('writes a baseline little-endian header with RGBA strips and DPI', () => {
    const bytes = encodeTiff(PIXELS, WIDTH, HEIGHT, 300);
    const view = new DataView(bytes.buffer);

    expect(bytes[0]).toBe(0x49); // 'I'
    expect(bytes[1]).toBe(0x49); // 'I'
    expect(view.getUint16(2, true)).toBe(42);
    expect(view.getUint16(8, true)).toBe(13); // IFD entry count

    const tagAt = (index: number): { tag: number; value: number } => {
      const at = 10 + index * 12;
      return { tag: view.getUint16(at, true), value: view.getUint32(at + 8, true) };
    };
    expect(tagAt(0)).toEqual({ tag: 256, value: WIDTH });
    expect(tagAt(1)).toEqual({ tag: 257, value: HEIGHT });
    expect(tagAt(5)).toEqual({ tag: 273, value: 194 }); // StripOffsets
    expect(tagAt(8)).toEqual({ tag: 279, value: WIDTH * HEIGHT * 4 }); // StripByteCounts
    expect(tagAt(9).tag).toBe(282); // XResolution
    expect(tagAt(12)).toEqual({ tag: 338, value: 2 }); // unassociated alpha

    // XResolution rational = 300/1
    expect(view.getUint32(178, true)).toBe(300);
    expect(view.getUint32(182, true)).toBe(1);

    // First pixel kept as RGBA
    expect(Array.from(bytes.slice(194, 198))).toEqual([255, 0, 0, 255]);
    expect(bytes.byteLength).toBe(194 + WIDTH * HEIGHT * 4);
  });
});

describe('PSD encoder', () => {
  it('writes an 8BPS flattened RGB document with alpha and DPI resource', () => {
    const bytes = encodePsd(PIXELS, WIDTH, HEIGHT, 300);
    const view = new DataView(bytes.buffer);

    expect(Array.from(bytes.slice(0, 4))).toEqual([0x38, 0x42, 0x50, 0x53]); // '8BPS'
    expect(view.getUint16(4, false)).toBe(1); // version
    expect(view.getUint16(12, false)).toBe(4); // channels
    expect(view.getUint32(14, false)).toBe(HEIGHT); // rows
    expect(view.getUint32(18, false)).toBe(WIDTH); // columns
    expect(view.getUint16(22, false)).toBe(8); // depth
    expect(view.getUint16(24, false)).toBe(3); // RGB mode

    // Layer and mask section is zero-length: flattened composite.
    expect(view.getUint32(62, false)).toBe(0);
    expect(view.getUint16(66, false)).toBe(0); // raw compression

    // Planar data, top row first: R plane starts with row 0 (red, green) -> 255, 0.
    expect(bytes[68]).toBe(255);
    expect(bytes[69]).toBe(0);
    // G plane starts after R plane: row 0 greens -> 0, 255.
    expect(bytes[68 + WIDTH * HEIGHT]).toBe(0);
    expect(bytes[68 + WIDTH * HEIGHT + 1]).toBe(255);
    // Alpha plane last: all opaque.
    expect(bytes[68 + 3 * WIDTH * HEIGHT]).toBe(255);
  });
});

describe('raster aspect-ratio consistency', () => {
  const WIDE_SVG =
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100"><rect width="200" height="100" fill="#ff0000"/></svg>';
  const TALL_SVG =
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 200"><rect width="100" height="200" fill="#00ff00"/></svg>';

  it('fits wide, tall, and percentage-sized SVGs to their aspect ratio within 2048px', () => {
    expect(fitSvgDimensions(WIDE_SVG, 2048)).toEqual({ width: 2048, height: 1024 });
    expect(fitSvgDimensions(TALL_SVG, 2048)).toEqual({ width: 1024, height: 2048 });
    expect(
      fitSvgDimensions('<svg xmlns="http://www.w3.org/2000/svg" width="800" height="400"/>', 2048),
    ).toEqual({ width: 2048, height: 1024 });
    expect(
      fitSvgDimensions('<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%" viewBox="0 0 400 300"/>', 2048),
    ).toEqual({ width: 2048, height: 1536 });
    expect(
      fitSvgDimensions(
        '<svg xmlns="http://www.w3.org/2000/svg" width="300" height="100" viewBox="0 0 100 100" preserveAspectRatio="none"/>',
        2048,
      ),
    ).toEqual({ width: 2048, height: 683 });
  });

  it('encodeTiff writes non-square fitted dimensions into IFD tags without stretching', () => {
    const fitted = fitSvgDimensions(WIDE_SVG, 200);
    expect(fitted).toEqual({ width: 200, height: 100 });
    const pixels = new Uint8ClampedArray(fitted.width * fitted.height * 4);
    const tiff = encodeTiff(pixels, fitted.width, fitted.height, 300);
    const view = new DataView(tiff.buffer);
    expect(view.getUint32(10 + 0 * 12 + 8, true)).toBe(200); // ImageWidth
    expect(view.getUint32(10 + 1 * 12 + 8, true)).toBe(100); // ImageLength
    expect(view.getUint32(10 + 8 * 12 + 8, true)).toBe(200 * 100 * 4); // StripByteCounts
  });
});

describe('BMP encoder', () => {
  it('writes a 24-bit bottom-up file over the flattened background', () => {
    const bytes = encodeBmp(PIXELS, WIDTH, HEIGHT);
    const view = new DataView(bytes.buffer);

    expect(bytes[0]).toBe(0x42); // 'B'
    expect(bytes[1]).toBe(0x4d); // 'M'
    expect(view.getUint32(14, true)).toBe(40); // BITMAPINFOHEADER
    expect(view.getUint32(18, true)).toBe(WIDTH);
    expect(view.getUint32(22, true)).toBe(HEIGHT);
    expect(view.getUint16(28, true)).toBe(24); // bits per pixel
    expect(view.getUint32(34, true)).toBe(8 * HEIGHT); // rowStride 8 padded

    // First stored row is the bottom row: blue then white, as BGR.
    expect(Array.from(bytes.slice(54, 60))).toEqual([255, 0, 0, 255, 255, 255]);
    expect(bytes.byteLength).toBe(54 + 8 * HEIGHT);
  });
});
