import { describe, expect, it, vi } from 'vitest';
import * as exportEngine from '../engines/export';
import { buildLayeredPsd, encodeLayeredPsd, type PsdLayerData } from '../engines/psd';

// Canvas 4x4. Layer A "Group 1": 2x2 red block at (1,1), visible.
// Layer B "Path 1": full 4x4 white at half alpha, hidden. Written bottom-to-top.
const LAYERS: PsdLayerData[] = [
  {
    name: 'Group 1',
    visible: true,
    left: 1,
    top: 1,
    width: 2,
    height: 2,
    pixels: new Uint8ClampedArray(2 * 2 * 4).fill(0).map((_, index) => (index % 4 === 0 ? 255 : index % 4 === 3 ? 255 : 0)),
  },
  {
    name: 'Path 1',
    visible: false,
    left: 0,
    top: 0,
    width: 4,
    height: 4,
    pixels: new Uint8ClampedArray(4 * 4 * 4).fill(255).map((value, index) => (index % 4 === 3 ? 128 : value)),
  },
];
const COMPOSITE = new Uint8ClampedArray(4 * 4 * 4).map((_, index) =>
  index % 4 === 3 ? 255 : Math.floor(index / 4),
);

const view = (() => {
  const parts = encodeLayeredPsd(LAYERS, COMPOSITE, 4, 4, 300);
  const total = parts.reduce((sum, part) => sum + part.length, 0);
  const bytes = new Uint8Array(total);
  let at = 0;
  for (const part of parts) {
    bytes.set(part, at);
    at += part.length;
  }
  return { bytes, data: new DataView(bytes.buffer) };
})();

describe('layered PSD encoder', () => {
  it('writes the flat-document header and resolution resource', () => {
    expect(Array.from(view.bytes.slice(0, 4))).toEqual([0x38, 0x42, 0x50, 0x53]); // '8BPS'
    expect(view.data.getUint16(4, false)).toBe(1);
    expect(view.data.getUint16(12, false)).toBe(4); // composite channels
    expect(view.data.getUint32(14, false)).toBe(4); // rows
    expect(view.data.getUint32(18, false)).toBe(4); // columns
    expect(view.data.getUint16(24, false)).toBe(3); // RGB
    expect(view.data.getUint32(30, false)).toBe(28); // resolution resource
    expect(view.data.getUint16(38, false)).toBe(0x03ed);
  });

  it('declares two layers whose records cover the whole layer info section', () => {
    expect(view.data.getUint16(70, false)).toBe(2); // layer count
    // Record A: "Group 1" 2x2 at (1,1). Fixed part is 58 bytes.
    expect(view.data.getInt32(72, false)).toBe(1); // top
    expect(view.data.getInt32(76, false)).toBe(1); // left
    expect(view.data.getInt32(80, false)).toBe(3); // bottom
    expect(view.data.getInt32(84, false)).toBe(3); // right
    expect(view.data.getUint16(88, false)).toBe(4); // channels
    expect(view.data.getInt16(90, false)).toBe(0); // R
    expect(view.data.getInt16(96, false)).toBe(1); // G
    expect(view.data.getInt16(102, false)).toBe(2); // B
    expect(view.data.getInt16(108, false)).toBe(-1); // alpha
    expect(view.data.getUint32(92, false)).toBe(2 + 2 * 2); // channel data length
    expect(Array.from(view.bytes.slice(114, 118))).toEqual([0x38, 0x42, 0x49, 0x4d]); // '8BIM'
    expect(Array.from(view.bytes.slice(118, 122))).toEqual([0x6e, 0x6f, 0x72, 0x6d]); // 'norm'
    expect(view.bytes[122]).toBe(255); // opacity
    expect(view.bytes[124]).toBe(0); // flags: visible
    // Extra data: mask 0 + ranges 0 + Pascal name + luni.
    expect(view.data.getUint32(126, false)).toBe(48);
    expect(view.bytes[138]).toBe(7); // Pascal length
    expect(new TextDecoder().decode(view.bytes.slice(139, 146))).toBe('Group 1');
    expect(view.data.getUint32(154, false)).toBe(20); // luni data length
    expect(view.data.getUint32(158, false)).toBe(7); // UTF-16 unit count
  });

  it('marks hidden layers with flag bit 1 and keeps their pixels', () => {
    // Records are contiguous: record A = 58 fixed + 48 extra; channel data comes later.
    const recordB = 72 + 106;
    expect(view.data.getInt32(recordB, false)).toBe(0); // top
    expect(view.data.getInt32(recordB + 12, false)).toBe(4); // right
    expect(view.bytes[recordB + 52]).toBe(2); // flags: hidden
    expect(new TextDecoder().decode(view.bytes.slice(recordB + 67, recordB + 73))).toBe('Path 1');
  });

  it('appends the flattened composite image data after the layer section', () => {
    const layerInfoLength = 2 + 130 + (58 + 44 + 4 * (2 + 16));
    expect(view.data.getUint32(66, false)).toBe(layerInfoLength);
    expect(view.data.getUint32(62, false)).toBe(layerInfoLength + 8); // section length
    const globalMaskAt = 62 + 8 + layerInfoLength; // count + records live inside layer info
    expect(view.data.getUint32(globalMaskAt, false)).toBe(0); // global layer mask info
    const compositeAt = globalMaskAt + 4;
    expect(view.data.getUint16(compositeAt, false)).toBe(0); // raw compression
    // R plane of the composite, row-major.
    const plane = Array.from(view.bytes.slice(compositeAt + 2, compositeAt + 2 + 16));
    expect(plane).toEqual([0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15]);
    expect(view.bytes.byteLength).toBe(compositeAt + 2 + 4 * 16);
  });

  it('writes zero-size records for empty layers', () => {
    const empty: PsdLayerData[] = [{ name: 'X', visible: true, left: 0, top: 0, width: 0, height: 0, pixels: null }];
    const parts = encodeLayeredPsd(empty, new Uint8ClampedArray(4 * 4 * 4), 4, 4, 96);
    const bytes = new Uint8Array(parts.reduce((sum, part) => sum + part.length, 0));
    let at = 0;
    for (const part of parts) {
      bytes.set(part, at);
      at += part.length;
    }
    const data = new DataView(bytes.buffer);
    expect(data.getInt32(72, false)).toBe(0); // top
    expect(data.getInt32(80, false)).toBe(0); // bottom = top + 0
    expect(data.getUint32(92, false)).toBe(2); // channel data: compression marker only
  });

  it('isolates each layer individually without hiding the target layer and preserves aspect ratio', async () => {
    const svg =
      '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100">' +
      '<rect id="bg" width="200" height="100" fill="#ff0000"/>' +
      '<circle id="dot" cx="100" cy="50" r="20" fill="#00ff00" display="none"/>' +
      '</svg>';

    const seenSvgs: Array<{ svg: string; width: number; height: number }> = [];
    const spy = vi.spyOn(exportEngine, 'rasterize').mockImplementation(async (docSvg, width, height) => {
      seenSvgs.push({ svg: docSvg, width, height });
      const data = new Uint8ClampedArray(width * height * 4);
      // Paint one opaque pixel so alphaBounds is non-null.
      data[0] = 255;
      data[3] = 255;
      return {
        width,
        height,
        getContext: () => ({ getImageData: () => ({ width, height, data }) }),
      } as unknown as HTMLCanvasElement;
    });

    try {
      const built = await buildLayeredPsd(svg, { width: 200, height: 200, dpi: 300 });
      expect(built).not.toBeNull();
      expect(built!.layerCount).toBe(2);
      // 2 isolated layers + 1 composite, all fitted to 200x100 (2:1).
      expect(seenSvgs).toHaveLength(3);
      for (const call of seenSvgs) {
        expect(call.width).toBe(200);
        expect(call.height).toBe(100);
      }
      // Layer 1 (#bg): #bg is visible, #dot is hidden.
      const layer1Doc = new DOMParser().parseFromString(seenSvgs[0].svg, 'image/svg+xml');
      expect(layer1Doc.getElementById('bg')?.getAttribute('display')).toBeNull();
      expect(layer1Doc.getElementById('dot')?.getAttribute('display')).toBe('none');
      // Layer 2 (#dot): #dot is un-hidden for pixel extraction, #bg is hidden.
      const layer2Doc = new DOMParser().parseFromString(seenSvgs[1].svg, 'image/svg+xml');
      expect(layer2Doc.getElementById('dot')?.getAttribute('display')).toBeNull();
      expect(layer2Doc.getElementById('bg')?.getAttribute('display')).toBe('none');
    } finally {
      spy.mockRestore();
    }
  });
});
