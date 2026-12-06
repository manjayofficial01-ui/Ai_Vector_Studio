import { describe, expect, it } from 'vitest';
import {
  booleanPathOp,
  deleteNodeAndBreak,
  deleteNodeAndHeal,
  evalSegment,
  extractDocumentColors,
  insertNodeOnSegment,
  moveAnchor,
  moveHandle,
  parseSvgPath,
  remapDocumentColor,
  serializeCleanSvg,
  serializeSvgPath,
  setNodeMode,
  simplifySubpath,
  translateElement,
} from '../engines/pathEditor';

describe('pathEditor geometry and color engine', () => {
  it('parses M/L/C/Q/Z commands and round-trips subpaths cleanly', () => {
    const subs = parseSvgPath('M 10 20 L 50 20 C 60 20 70 30 70 40 Q 70 60 50 60 Z');
    expect(subs).toHaveLength(1);
    expect(subs[0].closed).toBe(true);
    expect(subs[0].nodes).toHaveLength(4);
    const serialized = serializeSvgPath(subs);
    expect(serialized).toContain('M 10 20');
    expect(serialized).toContain('C ');
    expect(serialized).toContain('Z');
  });

  it('inserts a node via De Casteljau subdivision with zero geometric error', () => {
    const subs = parseSvgPath('M 0 0 C 0 100 100 100 100 0');
    const originalMid = evalSegment(subs[0].nodes[0], subs[0].nodes[1], 0.5);
    const divided = insertNodeOnSegment(subs[0], 0, 0.5);
    expect(divided.nodes).toHaveLength(3);
    expect(divided.nodes[1].x).toBeCloseTo(originalMid.x, 4);
    expect(divided.nodes[1].y).toBeCloseTo(originalMid.y, 4);
  });

  it('distinguishes heal delete (keeps closed) from break delete (opens contour)', () => {
    const subs = parseSvgPath('M 0 0 L 100 0 L 100 100 L 0 100 Z');
    const healed = deleteNodeAndHeal(subs[0], 1);
    expect(healed.closed).toBe(true);
    expect(healed.nodes).toHaveLength(3);

    const broken = deleteNodeAndBreak(subs[0], 1);
    expect(broken.closed).toBe(false);
    expect(broken.nodes).toHaveLength(3);
  });

  it('enforces corner (G0), smooth (G1), and symmetric (C1) handle modes', () => {
    const subs = parseSvgPath('M 0 0 C 20 0 30 0 50 0 C 70 0 80 0 100 0');
    const symmetric = setNodeMode(subs[0], 1, 'symmetric');
    const movedSym = moveHandle(symmetric, 1, 'out', { x: 80, y: 20 });
    expect(movedSym.nodes[1].inHandle?.x).toBeCloseTo(20, 4);
    expect(movedSym.nodes[1].inHandle?.y).toBeCloseTo(-20, 4);

    // Alt-break overrides to corner mode
    const broken = moveHandle(movedSym, 1, 'out', { x: 90, y: 10 }, true);
    expect(broken.nodes[1].mode).toBe('corner');
    expect(broken.nodes[1].inHandle?.x).toBeCloseTo(20, 4);
    expect(broken.nodes[1].inHandle?.y).toBeCloseTo(-20, 4);

    // Move anchor translates attached handles
    const shifted = moveAnchor(broken, 1, 10, -5);
    expect(shifted.nodes[1].x).toBeCloseTo(60, 4);
    expect(shifted.nodes[1].y).toBeCloseTo(-5, 4);
    expect(shifted.nodes[1].outHandle?.x).toBeCloseTo(100, 4);
  });

  it('simplifies redundant collinear nodes while preserving sharp corners', () => {
    const dense = parseSvgPath('M 0 0 L 20 0.1 L 40 -0.1 L 60 0 L 100 0 L 100 100');
    const { subpath, beforeCount, afterCount } = simplifySubpath(dense[0], 1.0, 135);
    expect(beforeCount).toBe(6);
    expect(afterCount).toBeLessThan(beforeCount);
    expect(subpath.nodes.some((n) => n.x === 100 && n.y === 0)).toBe(true);
  });

  it('extracts document colors and bulk-remaps matching fills and strokes', () => {
    const svg = `<svg viewBox="0 0 100 100" xmlns="http://www.w3.org/2000/svg">
      <rect id="r1" x="0" y="0" width="50" height="50" fill="#ff0000" stroke="#111111" />
      <circle id="c1" cx="70" cy="70" r="20" fill="#FF0000" />
    </svg>`;
    const colors = extractDocumentColors(svg);
    expect(colors[0].color.toLowerCase()).toBe('#ff0000');
    expect(colors[0].count).toBe(2);

    const remapped = remapDocumentColor(svg, '#ff0000', '#00aaff');
    const nextColors = extractDocumentColors(remapped);
    expect(nextColors.some((c) => c.color.toLowerCase() === '#00aaff' && c.count === 2)).toBe(true);
  });

  it('translates an element cleanly via transform attribute', () => {
    const svg = `<svg viewBox="0 0 100 100" xmlns="http://www.w3.org/2000/svg">
      <rect id="box" x="10" y="10" width="20" height="20" fill="#000" />
    </svg>`;
    const moved = translateElement(svg, 'box', 15, -5);
    expect(moved).toContain('translate(15 -5)');
    const movedAgain = translateElement(moved, 'box', 5, 10);
    expect(movedAgain).toContain('translate(20 5)');
  });

  it('performs boolean unite, subtract, intersect, and exclude on overlapping shapes', () => {
    const svg = `<svg viewBox="0 0 100 100" xmlns="http://www.w3.org/2000/svg">
      <rect id="a" x="0" y="0" width="60" height="60" fill="#ff0000" />
      <rect id="b" x="30" y="30" width="60" height="60" fill="#0000ff" />
    </svg>`;
    for (const op of ['unite', 'subtract', 'intersect', 'exclude'] as const) {
      const res = booleanPathOp(svg, 'a', 'b', op);
      expect(res).toContain('<path id="a"');
      expect(res).not.toContain('id="b"');
    }
  });

  it('serializes clean SVG with decimal rounding, responsive sizing, and metadata stripping', () => {
    const svg = `<svg width="200" height="200" xmlns="http://www.w3.org/2000/svg"><!--comment--><path id="p1" data-editor="tmp" d="M 10.12345 20.6789 L 50.1111 60.9999 Z" /></svg>`;
    const clean = serializeCleanSvg(svg, { decimals: 1, responsive: true, stripMetadata: true });
    expect(clean).toContain('viewBox="0 0 200 200"');
    expect(clean).not.toContain('width=');
    expect(clean).not.toContain('height=');
    expect(clean).not.toContain('data-editor');
    expect(clean).not.toContain('<!--comment-->');
    expect(clean).toContain('M 10.1 20.7 L 50.1 61 Z');
  });
});
