/**
 * Pure SVG path geometry, Bézier handle, node cleanup, and palette editing engine.
 * Designed around post-generation vector editing workflows:
 * - Lossless De Casteljau subdivision for node insertion
 * - Dual node deletion (shape-preserving heal vs. contour break)
 * - G0 (corner), G1 (smooth), C1 (symmetric) handle continuity constraints
 * - Ramer-Douglas-Peucker + corner-preserving path simplification
 * - Document-wide color aggregation and bulk remapping
 */

export interface Point {
  x: number;
  y: number;
}

export type HandleMode = 'corner' | 'smooth' | 'symmetric';

export interface AnchorNode {
  id: string;
  x: number;
  y: number;
  inHandle: Point | null;
  outHandle: Point | null;
  mode: HandleMode;
}

export interface Subpath {
  id: string;
  closed: boolean;
  nodes: AnchorNode[];
}

export interface DocumentColor {
  color: string;
  count: number;
  fillCount: number;
  strokeCount: number;
}

const EPS = 1e-4;

function dist(a: Point, b: Point): number {
  return Math.hypot(a.x - b.x, a.y - b.y);
}

function roundNum(value: number, decimals = 2): number {
  const factor = 10 ** decimals;
  const rounded = Math.round(value * factor) / factor;
  return Object.is(rounded, -0) ? 0 : rounded;
}

function fmt(value: number, decimals = 2): string {
  return String(roundNum(value, decimals));
}

function inferHandleMode(anchor: Point, inH: Point | null, outH: Point | null): HandleMode {
  if (!inH || !outH) return 'corner';
  const dx1 = inH.x - anchor.x;
  const dy1 = inH.y - anchor.y;
  const dx2 = outH.x - anchor.x;
  const dy2 = outH.y - anchor.y;
  const len1 = Math.hypot(dx1, dy1);
  const len2 = Math.hypot(dx2, dy2);
  if (len1 < EPS || len2 < EPS) return 'corner';
  const dot = (dx1 * dx2 + dy1 * dy2) / (len1 * len2);
  if (dot > -0.995) return 'corner';
  return Math.abs(len1 - len2) < 0.5 ? 'symmetric' : 'smooth';
}

/** Convert an SVG elliptical arc to 1..4 cubic Bézier segments (W3C SVG F.6.5/F.6.6). */
function arcToCubicSegments(
  x0: number,
  y0: number,
  rxIn: number,
  ryIn: number,
  angleDeg: number,
  largeArc: boolean,
  sweep: boolean,
  x: number,
  y: number,
): Array<[Point, Point, Point]> {
  if (Math.abs(x0 - x) < EPS && Math.abs(y0 - y) < EPS) return [];
  let rx = Math.abs(rxIn);
  let ry = Math.abs(ryIn);
  if (rx < EPS || ry < EPS) {
    return [[{ x: x0, y: y0 }, { x, y }, { x, y }]];
  }

  const phi = (angleDeg * Math.PI) / 180;
  const cosPhi = Math.cos(phi);
  const sinPhi = Math.sin(phi);

  const dx2 = (x0 - x) / 2;
  const dy2 = (y0 - y) / 2;
  const x1p = cosPhi * dx2 + sinPhi * dy2;
  const y1p = -sinPhi * dx2 + cosPhi * dy2;

  const rx2 = rx * rx;
  const ry2 = ry * ry;
  const x1p2 = x1p * x1p;
  const y1p2 = y1p * y1p;

  const lambda = x1p2 / rx2 + y1p2 / ry2;
  if (lambda > 1) {
    const scale = Math.sqrt(lambda);
    rx *= scale;
    ry *= scale;
  }

  const rxSq = rx * rx;
  const rySq = ry * ry;
  const num = Math.max(0, rxSq * rySq - rxSq * y1p2 - rySq * x1p2);
  const den = rxSq * y1p2 + rySq * x1p2;
  const factor = den < EPS ? 0 : Math.sqrt(num / den) * (largeArc === sweep ? -1 : 1);

  const cxp = factor * ((rx * y1p) / ry);
  const cyp = factor * (-(ry * x1p) / rx);

  const cx = cosPhi * cxp - sinPhi * cyp + (x0 + x) / 2;
  const cy = sinPhi * cxp + cosPhi * cyp + (y0 + y) / 2;

  const vecAngle = (ux: number, uy: number, vx: number, vy: number): number => {
    const dot = ux * vx + uy * vy;
    const len = Math.hypot(ux, uy) * Math.hypot(vx, vy);
    const cos = Math.max(-1, Math.min(1, len < EPS ? 1 : dot / len));
    const sign = ux * vy - uy * vx < 0 ? -1 : 1;
    return sign * Math.acos(cos);
  };

  const ux = (x1p - cxp) / rx;
  const uy = (y1p - cyp) / ry;
  const vx = (-x1p - cxp) / rx;
  const vy = (-y1p - cyp) / ry;

  const theta1 = vecAngle(1, 0, ux, uy);
  let dTheta = vecAngle(ux, uy, vx, vy);
  if (!sweep && dTheta > 0) dTheta -= 2 * Math.PI;
  if (sweep && dTheta < 0) dTheta += 2 * Math.PI;

  const segs = Math.max(1, Math.ceil(Math.abs(dTheta) / (Math.PI / 2)));
  const delta = dTheta / segs;
  const alpha = (4 / 3) * Math.tan(delta / 4);

  const mapPt = (px: number, py: number): Point => ({
    x: cx + cosPhi * rx * px - sinPhi * ry * py,
    y: cy + sinPhi * rx * px + cosPhi * ry * py,
  });

  const result: Array<[Point, Point, Point]> = [];
  for (let i = 0; i < segs; i++) {
    const t1 = theta1 + i * delta;
    const t2 = t1 + delta;
    const cos1 = Math.cos(t1);
    const sin1 = Math.sin(t1);
    const cos2 = Math.cos(t2);
    const sin2 = Math.sin(t2);

    const cp1 = mapPt(cos1 - alpha * sin1, sin1 + alpha * cos1);
    const cp2 = mapPt(cos2 + alpha * sin2, sin2 - alpha * cos2);
    const end = i === segs - 1 ? { x, y } : mapPt(cos2, sin2);
    result.push([cp1, cp2, end]);
  }
  return result;
}

/** Tokenize an SVG path `d` string into commands and numeric arguments. */
function tokenizePath(d: string): Array<{ cmd: string; args: number[] }> {
  const tokens: Array<{ cmd: string; args: number[] }> = [];
  const cmdRegex = /([MmLlHhVvCcSsQqTtAaZz])([^MmLlHhVvCcSsQqTtAaZz]*)/g;
  const numRegex = /[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?/g;
  let match: RegExpExecArray | null;
  while ((match = cmdRegex.exec(d)) !== null) {
    const cmd = match[1];
    const argStr = match[2];
    const args: number[] = [];
    let numMatch: RegExpExecArray | null;
    while ((numMatch = numRegex.exec(argStr)) !== null) {
      args.push(Number(numMatch[0]));
    }
    tokens.push({ cmd, args });
  }
  return tokens;
}

/** Parse an SVG `d` attribute into editable cubic-capable subpaths. */
export function parseSvgPath(d: string): Subpath[] {
  const tokens = tokenizePath(d);
  const subpaths: Subpath[] = [];
  let current: Subpath | null = null;
  let curX = 0;
  let curY = 0;
  let startX = 0;
  let startY = 0;
  let lastCubicCtrl: Point | null = null;
  let lastQuadCtrl: Point | null = null;
  let nodeCounter = 0;
  let subCounter = 0;

  const nextNodeId = () => `pt-${++nodeCounter}`;
  const startSubpath = (x: number, y: number) => {
    current = {
      id: `sub-${++subCounter}`,
      closed: false,
      nodes: [{ id: nextNodeId(), x, y, inHandle: null, outHandle: null, mode: 'corner' }],
    };
    subpaths.push(current);
    curX = x;
    curY = y;
    startX = x;
    startY = y;
  };

  const pushCubic = (cp1: Point, cp2: Point, end: Point) => {
    if (!current) startSubpath(curX, curY);
    const active = current!;
    const prev = active.nodes[active.nodes.length - 1];
    prev.outHandle = cp1;
    prev.mode = inferHandleMode(prev, prev.inHandle, prev.outHandle);
    active.nodes.push({
      id: nextNodeId(),
      x: end.x,
      y: end.y,
      inHandle: cp2,
      outHandle: null,
      mode: 'corner',
    });
    curX = end.x;
    curY = end.y;
  };

  const pushLine = (x: number, y: number) => {
    if (!current) startSubpath(curX, curY);
    const active = current!;
    active.nodes.push({
      id: nextNodeId(),
      x,
      y,
      inHandle: null,
      outHandle: null,
      mode: 'corner',
    });
    curX = x;
    curY = y;
  };

  for (const { cmd, args } of tokens) {
    const rel = cmd === cmd.toLowerCase();
    const upper = cmd.toUpperCase();

    if (upper === 'M') {
      for (let i = 0; i + 1 < args.length; i += 2) {
        const nx = (rel ? curX : 0) + args[i];
        const ny = (rel ? curY : 0) + args[i + 1];
        if (i === 0) {
          startSubpath(nx, ny);
        } else {
          pushLine(nx, ny);
        }
      }
      lastCubicCtrl = null;
      lastQuadCtrl = null;
    } else if (upper === 'L') {
      for (let i = 0; i + 1 < args.length; i += 2) {
        const nx = (rel ? curX : 0) + args[i];
        const ny = (rel ? curY : 0) + args[i + 1];
        pushLine(nx, ny);
      }
      lastCubicCtrl = null;
      lastQuadCtrl = null;
    } else if (upper === 'H') {
      for (const a of args) {
        const nx = (rel ? curX : 0) + a;
        pushLine(nx, curY);
      }
      lastCubicCtrl = null;
      lastQuadCtrl = null;
    } else if (upper === 'V') {
      for (const a of args) {
        const ny = (rel ? curY : 0) + a;
        pushLine(curX, ny);
      }
      lastCubicCtrl = null;
      lastQuadCtrl = null;
    } else if (upper === 'C') {
      for (let i = 0; i + 5 < args.length; i += 6) {
        const ox = rel ? curX : 0;
        const oy = rel ? curY : 0;
        const cp1 = { x: ox + args[i], y: oy + args[i + 1] };
        const cp2 = { x: ox + args[i + 2], y: oy + args[i + 3] };
        const end = { x: ox + args[i + 4], y: oy + args[i + 5] };
        pushCubic(cp1, cp2, end);
        lastCubicCtrl = cp2;
      }
      lastQuadCtrl = null;
    } else if (upper === 'S') {
      for (let i = 0; i + 3 < args.length; i += 4) {
        const ox = rel ? curX : 0;
        const oy = rel ? curY : 0;
        const cp1 = lastCubicCtrl
          ? { x: 2 * curX - lastCubicCtrl.x, y: 2 * curY - lastCubicCtrl.y }
          : { x: curX, y: curY };
        const cp2 = { x: ox + args[i], y: oy + args[i + 1] };
        const end = { x: ox + args[i + 2], y: oy + args[i + 3] };
        pushCubic(cp1, cp2, end);
        lastCubicCtrl = cp2;
      }
      lastQuadCtrl = null;
    } else if (upper === 'Q') {
      for (let i = 0; i + 3 < args.length; i += 4) {
        const ox = rel ? curX : 0;
        const oy = rel ? curY : 0;
        const qc = { x: ox + args[i], y: oy + args[i + 1] };
        const end = { x: ox + args[i + 2], y: oy + args[i + 3] };
        const cp1 = { x: curX + (2 / 3) * (qc.x - curX), y: curY + (2 / 3) * (qc.y - curY) };
        const cp2 = { x: end.x + (2 / 3) * (qc.x - end.x), y: end.y + (2 / 3) * (qc.y - end.y) };
        pushCubic(cp1, cp2, end);
        lastQuadCtrl = qc;
      }
      lastCubicCtrl = null;
    } else if (upper === 'T') {
      for (let i = 0; i + 1 < args.length; i += 2) {
        const ox = rel ? curX : 0;
        const oy = rel ? curY : 0;
        const qc: Point = lastQuadCtrl
          ? { x: 2 * curX - lastQuadCtrl.x, y: 2 * curY - lastQuadCtrl.y }
          : { x: curX, y: curY };
        const end = { x: ox + args[i], y: oy + args[i + 1] };
        const cp1 = { x: curX + (2 / 3) * (qc.x - curX), y: curY + (2 / 3) * (qc.y - curY) };
        const cp2 = { x: end.x + (2 / 3) * (qc.x - end.x), y: end.y + (2 / 3) * (qc.y - end.y) };
        pushCubic(cp1, cp2, end);
        lastQuadCtrl = qc;
      }
      lastCubicCtrl = null;
    } else if (upper === 'A') {
      for (let i = 0; i + 6 < args.length; i += 7) {
        const ox = rel ? curX : 0;
        const oy = rel ? curY : 0;
        const segs = arcToCubicSegments(
          curX,
          curY,
          args[i],
          args[i + 1],
          args[i + 2],
          args[i + 3] !== 0,
          args[i + 4] !== 0,
          ox + args[i + 5],
          oy + args[i + 6],
        );
        for (const [cp1, cp2, end] of segs) {
          pushCubic(cp1, cp2, end);
        }
      }
      lastCubicCtrl = null;
      lastQuadCtrl = null;
    } else if (upper === 'Z') {
      const activeSub = subpaths[subpaths.length - 1];
      if (activeSub) {
        activeSub.closed = true;
        if (activeSub.nodes.length > 1) {
          const first = activeSub.nodes[0];
          const last = activeSub.nodes[activeSub.nodes.length - 1];
          if (dist(first, last) < 0.05) {
            first.inHandle = last.inHandle;
            first.mode = inferHandleMode(first, first.inHandle, first.outHandle);
            activeSub.nodes.pop();
          }
        }
        curX = startX;
        curY = startY;
      }
      lastCubicCtrl = null;
      lastQuadCtrl = null;
    }
  }

  return subpaths;
}

/** Serialize subpaths back to a clean SVG `d` string. */
export function serializeSvgPath(subpaths: Subpath[], decimals = 2): string {
  const parts: string[] = [];
  for (const sub of subpaths) {
    if (!sub.nodes.length) continue;
    const first = sub.nodes[0];
    parts.push(`M ${fmt(first.x, decimals)} ${fmt(first.y, decimals)}`);
    const count = sub.closed ? sub.nodes.length : sub.nodes.length - 1;
    for (let i = 0; i < count; i++) {
      const a = sub.nodes[i];
      const b = sub.nodes[(i + 1) % sub.nodes.length];
      if (a.outHandle || b.inHandle) {
        const c1 = a.outHandle ?? { x: a.x, y: a.y };
        const c2 = b.inHandle ?? { x: b.x, y: b.y };
        parts.push(
          `C ${fmt(c1.x, decimals)} ${fmt(c1.y, decimals)} ${fmt(c2.x, decimals)} ${fmt(c2.y, decimals)} ${fmt(b.x, decimals)} ${fmt(b.y, decimals)}`,
        );
      } else if (!(sub.closed && i === count - 1)) {
        parts.push(`L ${fmt(b.x, decimals)} ${fmt(b.y, decimals)}`);
      }
    }
    if (sub.closed) parts.push('Z');
  }
  return parts.join(' ');
}

/** Evaluate a segment (line or cubic Bézier) at parameter t in [0, 1]. */
export function evalSegment(a: AnchorNode, b: AnchorNode, t: number): Point {
  if (!a.outHandle && !b.inHandle) {
    return {
      x: a.x + (b.x - a.x) * t,
      y: a.y + (b.y - a.y) * t,
    };
  }
  const p0 = a;
  const p1 = a.outHandle ?? a;
  const p2 = b.inHandle ?? b;
  const p3 = b;
  const u = 1 - t;
  const tt = t * t;
  const uu = u * u;
  return {
    x: uu * u * p0.x + 3 * uu * t * p1.x + 3 * u * tt * p2.x + tt * t * p3.x,
    y: uu * u * p0.y + 3 * uu * t * p1.y + 3 * u * tt * p2.y + tt * t * p3.y,
  };
}

/** Find closest segment index and parameter t in a subpath to a target point. */
export function findClosestSegment(
  subpath: Subpath,
  target: Point,
  samplesPerSeg = 24,
): { segIndex: number; t: number; distance: number; point: Point } | null {
  const segCount = subpath.closed ? subpath.nodes.length : subpath.nodes.length - 1;
  if (segCount <= 0) return null;

  let best: { segIndex: number; t: number; distance: number; point: Point } | null = null;
  for (let i = 0; i < segCount; i++) {
    const a = subpath.nodes[i];
    const b = subpath.nodes[(i + 1) % subpath.nodes.length];
    for (let s = 1; s < samplesPerSeg; s++) {
      const t = s / samplesPerSeg;
      const pt = evalSegment(a, b, t);
      const d = dist(pt, target);
      if (!best || d < best.distance) {
        best = { segIndex: i, t, distance: d, point: pt };
      }
    }
  }
  return best;
}

/**
 * Lossless De Casteljau subdivision: inserts a node at parameter t on segment `segIndex`
 * with zero geometric error (E_Hausdorff = 0).
 */
export function insertNodeOnSegment(subpath: Subpath, segIndex: number, t = 0.5): Subpath {
  const n = subpath.nodes.length;
  const segCount = subpath.closed ? n : n - 1;
  if (segIndex < 0 || segIndex >= segCount) return subpath;

  const nextIndex = (segIndex + 1) % n;
  const a = subpath.nodes[segIndex];
  const b = subpath.nodes[nextIndex];
  const nodes = subpath.nodes.map((node) => ({
    ...node,
    inHandle: node.inHandle ? { ...node.inHandle } : null,
    outHandle: node.outHandle ? { ...node.outHandle } : null,
  }));

  const newId = `pt-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`;

  if (!a.outHandle && !b.inHandle) {
    const mid = { x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t };
    const inserted: AnchorNode = {
      id: newId,
      x: mid.x,
      y: mid.y,
      inHandle: null,
      outHandle: null,
      mode: 'corner',
    };
    nodes.splice(segIndex + 1, 0, inserted);
    return { ...subpath, nodes };
  }

  const p0 = { x: a.x, y: a.y };
  const p1 = a.outHandle ? { ...a.outHandle } : { ...p0 };
  const p2 = b.inHandle ? { ...b.inHandle } : { x: b.x, y: b.y };
  const p3 = { x: b.x, y: b.y };

  const lerp = (u: Point, v: Point): Point => ({
    x: u.x + (v.x - u.x) * t,
    y: u.y + (v.y - u.y) * t,
  });

  const q0 = lerp(p0, p1);
  const q1 = lerp(p1, p2);
  const q2 = lerp(p2, p3);
  const r0 = lerp(q0, q1);
  const r1 = lerp(q1, q2);
  const s = lerp(r0, r1);

  nodes[segIndex].outHandle = q0;
  nodes[nextIndex].inHandle = q2;
  const inserted: AnchorNode = {
    id: newId,
    x: s.x,
    y: s.y,
    inHandle: r0,
    outHandle: r1,
    mode: 'smooth',
  };
  nodes.splice(segIndex + 1, 0, inserted);
  return { ...subpath, nodes };
}

/**
 * Shape-preserving node deletion (Heal): removes node `nodeIndex` and bridges
 * adjacent anchors with refitted cubic handles so closed contours stay closed.
 */
export function deleteNodeAndHeal(subpath: Subpath, nodeIndex: number): Subpath {
  const n = subpath.nodes.length;
  if (n <= 2 || nodeIndex < 0 || nodeIndex >= n) {
    return { ...subpath, nodes: subpath.nodes.filter((_, idx) => idx !== nodeIndex) };
  }

  const nodes = subpath.nodes.map((node) => ({
    ...node,
    inHandle: node.inHandle ? { ...node.inHandle } : null,
    outHandle: node.outHandle ? { ...node.outHandle } : null,
  }));

  if (!subpath.closed && (nodeIndex === 0 || nodeIndex === n - 1)) {
    nodes.splice(nodeIndex, 1);
    if (nodeIndex === 0 && nodes.length) nodes[0].inHandle = null;
    if (nodeIndex === n - 1 && nodes.length) nodes[nodes.length - 1].outHandle = null;
    return { ...subpath, nodes };
  }

  const prevIdx = (nodeIndex - 1 + n) % n;
  const nextIdx = (nodeIndex + 1) % n;
  const prev = nodes[prevIdx];
  const curr = nodes[nodeIndex];
  const next = nodes[nextIdx];

  // Estimate tangent-preserving handles across the removed anchor
  const hadCurves = Boolean(prev.outHandle || curr.inHandle || curr.outHandle || next.inHandle);
  if (hadCurves) {
    const span = dist(prev, next);
    const prevOutDir = prev.outHandle
      ? { x: prev.outHandle.x - prev.x, y: prev.outHandle.y - prev.y }
      : { x: curr.x - prev.x, y: curr.y - prev.y };
    const nextInDir = next.inHandle
      ? { x: next.inHandle.x - next.x, y: next.inHandle.y - next.y }
      : { x: curr.x - next.x, y: curr.y - next.y };

    const len1 = Math.hypot(prevOutDir.x, prevOutDir.y);
    const len2 = Math.hypot(nextInDir.x, nextInDir.y);
    const scale1 = Math.min(span * 0.45, dist(prev, curr) + (curr.outHandle ? dist(curr, curr.outHandle) * 0.35 : 0));
    const scale2 = Math.min(span * 0.45, dist(curr, next) + (curr.inHandle ? dist(curr, curr.inHandle) * 0.35 : 0));

    if (len1 > EPS) {
      prev.outHandle = {
        x: prev.x + (prevOutDir.x / len1) * scale1,
        y: prev.y + (prevOutDir.y / len1) * scale1,
      };
    }
    if (len2 > EPS) {
      next.inHandle = {
        x: next.x + (nextInDir.x / len2) * scale2,
        y: next.y + (nextInDir.y / len2) * scale2,
      };
    }
  }

  nodes.splice(nodeIndex, 1);
  return { ...subpath, nodes };
}

/**
 * Break / Sever node deletion (Shift+Delete): removes the node and opens
 * a closed contour at the deletion point.
 */
export function deleteNodeAndBreak(subpath: Subpath, nodeIndex: number): Subpath {
  const n = subpath.nodes.length;
  if (nodeIndex < 0 || nodeIndex >= n) return subpath;
  if (!subpath.closed) {
    const nodes = subpath.nodes.filter((_, idx) => idx !== nodeIndex);
    if (nodes.length) {
      nodes[0] = { ...nodes[0], inHandle: null };
      nodes[nodes.length - 1] = { ...nodes[nodes.length - 1], outHandle: null };
    }
    return { ...subpath, nodes };
  }

  // Rotate nodes so the node after `nodeIndex` becomes index 0, and open the path
  const rotated: AnchorNode[] = [];
  for (let i = 1; i < n; i++) {
    const src = subpath.nodes[(nodeIndex + i) % n];
    rotated.push({
      ...src,
      inHandle: src.inHandle ? { ...src.inHandle } : null,
      outHandle: src.outHandle ? { ...src.outHandle } : null,
    });
  }
  if (rotated.length) {
    rotated[0].inHandle = null;
    rotated[rotated.length - 1].outHandle = null;
  }
  return { ...subpath, closed: false, nodes: rotated };
}

/** Move an anchor node by (dx, dy), translating its attached handles with it. */
export function moveAnchor(subpath: Subpath, nodeIndex: number, dx: number, dy: number): Subpath {
  const nodes = subpath.nodes.map((node, idx) => {
    if (idx !== nodeIndex) return node;
    return {
      ...node,
      x: node.x + dx,
      y: node.y + dy,
      inHandle: node.inHandle ? { x: node.inHandle.x + dx, y: node.inHandle.y + dy } : null,
      outHandle: node.outHandle ? { x: node.outHandle.x + dx, y: node.outHandle.y + dy } : null,
    };
  });
  return { ...subpath, nodes };
}

/** Move a directional handle while enforcing corner (G0), smooth (G1), or symmetric (C1) continuity. */
export function moveHandle(
  subpath: Subpath,
  nodeIndex: number,
  which: 'in' | 'out',
  pos: Point,
  altBreak = false,
): Subpath {
  const nodes = subpath.nodes.map((node, idx) => {
    if (idx !== nodeIndex) return node;
    const mode: HandleMode = altBreak ? 'corner' : node.mode;
    const nextNode: AnchorNode = {
      ...node,
      mode,
      inHandle: which === 'in' ? { ...pos } : node.inHandle ? { ...node.inHandle } : null,
      outHandle: which === 'out' ? { ...pos } : node.outHandle ? { ...node.outHandle } : null,
    };

    const vx = pos.x - node.x;
    const vy = pos.y - node.y;
    const len = Math.hypot(vx, vy);

    if (mode === 'symmetric') {
      const mirrored = { x: node.x - vx, y: node.y - vy };
      if (which === 'in' && nextNode.outHandle) nextNode.outHandle = mirrored;
      if (which === 'out' && nextNode.inHandle) nextNode.inHandle = mirrored;
    } else if (mode === 'smooth' && len > EPS) {
      const other = which === 'in' ? nextNode.outHandle : nextNode.inHandle;
      if (other) {
        const otherLen = Math.hypot(other.x - node.x, other.y - node.y);
        const adjusted = {
          x: node.x - (vx / len) * otherLen,
          y: node.y - (vy / len) * otherLen,
        };
        if (which === 'in') nextNode.outHandle = adjusted;
        else nextNode.inHandle = adjusted;
      }
    }
    return nextNode;
  });
  return { ...subpath, nodes };
}

/** Change the handle continuity mode of a node and align handles if needed. */
export function setNodeMode(subpath: Subpath, nodeIndex: number, mode: HandleMode): Subpath {
  const nodes = subpath.nodes.map((node, idx) => {
    if (idx !== nodeIndex) return node;
    if (mode === 'corner') {
      return { ...node, mode };
    }
    const next = { ...node, mode };
    if (next.inHandle && next.outHandle) {
      const dx = next.outHandle.x - next.x;
      const dy = next.outHandle.y - next.y;
      const lenOut = Math.hypot(dx, dy);
      const lenIn = Math.hypot(next.inHandle.x - next.x, next.inHandle.y - next.y);
      if (lenOut > EPS) {
        const targetLen = mode === 'symmetric' ? lenOut : lenIn;
        next.inHandle = {
          x: next.x - (dx / lenOut) * targetLen,
          y: next.y - (dy / lenOut) * targetLen,
        };
      }
    }
    return next;
  });
  return { ...subpath, nodes };
}

/** Perpendicular distance from point p to segment ab. */
function pointToLineDist(p: Point, a: Point, b: Point): number {
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  const lenSq = dx * dx + dy * dy;
  if (lenSq < EPS) return dist(p, a);
  const t = Math.max(0, Math.min(1, ((p.x - a.x) * dx + (p.y - a.y) * dy) / lenSq));
  return dist(p, { x: a.x + t * dx, y: a.y + t * dy });
}

function rdpIndices(points: Point[], start: number, end: number, tolerance: number, keep: Set<number>): void {
  if (end <= start + 1) return;
  let maxDist = 0;
  let maxIdx = -1;
  for (let i = start + 1; i < end; i++) {
    const d = pointToLineDist(points[i], points[start], points[end]);
    if (d > maxDist) {
      maxDist = d;
      maxIdx = i;
    }
  }
  if (maxDist > tolerance && maxIdx !== -1) {
    keep.add(maxIdx);
    rdpIndices(points, start, maxIdx, tolerance, keep);
    rdpIndices(points, maxIdx, end, tolerance, keep);
  }
}

/**
 * Simplify a subpath using Ramer-Douglas-Peucker with corner-angle preservation.
 * Preserves sharp corners whose turning angle exceeds `angleThresholdDeg`.
 */
export function simplifySubpath(
  subpath: Subpath,
  tolerance = 1.5,
  angleThresholdDeg = 135,
): { subpath: Subpath; beforeCount: number; afterCount: number } {
  const beforeCount = subpath.nodes.length;
  if (beforeCount <= 3) {
    return { subpath, beforeCount, afterCount: beforeCount };
  }

  const pts = subpath.nodes.map((n) => ({ x: n.x, y: n.y }));
  const keep = new Set<number>([0, beforeCount - 1]);

  // Preserve sharp corners based on angle threshold
  for (let i = 1; i < beforeCount - 1; i++) {
    const a = pts[i - 1];
    const b = pts[i];
    const c = pts[i + 1];
    const v1x = a.x - b.x;
    const v1y = a.y - b.y;
    const v2x = c.x - b.x;
    const v2y = c.y - b.y;
    const l1 = Math.hypot(v1x, v1y);
    const l2 = Math.hypot(v2x, v2y);
    if (l1 > EPS && l2 > EPS) {
      const cos = Math.max(-1, Math.min(1, (v1x * v2x + v1y * v2y) / (l1 * l2)));
      const deg = (Math.acos(cos) * 180) / Math.PI;
      if (deg <= angleThresholdDeg) keep.add(i);
    }
  }

  rdpIndices(pts, 0, beforeCount - 1, Math.max(0.1, tolerance), keep);
  const sorted = Array.from(keep).sort((a, b) => a - b);
  const nextNodes = sorted.map((idx) => ({
    ...subpath.nodes[idx],
    inHandle: subpath.nodes[idx].inHandle ? { ...subpath.nodes[idx].inHandle! } : null,
    outHandle: subpath.nodes[idx].outHandle ? { ...subpath.nodes[idx].outHandle! } : null,
  }));

  return {
    subpath: { ...subpath, nodes: nextNodes },
    beforeCount,
    afterCount: nextNodes.length,
  };
}

/** Extract unique fill and stroke colors across the SVG document with usage counts. */
export function extractDocumentColors(source: string): DocumentColor[] {
  const doc = new DOMParser().parseFromString(source, 'image/svg+xml');
  if (doc.getElementsByTagName('parsererror').length) return [];
  const map = new Map<string, DocumentColor>();

  const record = (raw: string | null, kind: 'fill' | 'stroke') => {
    if (!raw) return;
    const val = raw.trim();
    if (!val || val === 'none' || val === 'transparent' || val.startsWith('url(')) return;
    const key = val.toLowerCase();
    const existing = map.get(key) ?? { color: val, count: 0, fillCount: 0, strokeCount: 0 };
    existing.count += 1;
    if (kind === 'fill') existing.fillCount += 1;
    else existing.strokeCount += 1;
    map.set(key, existing);
  };

  for (const el of Array.from(doc.getElementsByTagName('*'))) {
    record(el.getAttribute('fill'), 'fill');
    record(el.getAttribute('stroke'), 'stroke');
    const style = el.getAttribute('style');
    if (style) {
      for (const decl of style.split(';')) {
        const idx = decl.indexOf(':');
        if (idx === -1) continue;
        const prop = decl.slice(0, idx).trim().toLowerCase();
        const val = decl.slice(idx + 1).trim();
        if (prop === 'fill') record(val, 'fill');
        if (prop === 'stroke') record(val, 'stroke');
      }
    }
  }

  return Array.from(map.values()).sort((a, b) => b.count - a.count);
}

/** Bulk-remap every matching fill/stroke color across the entire SVG document. */
export function remapDocumentColor(source: string, fromColor: string, toColor: string): string {
  const doc = new DOMParser().parseFromString(source, 'image/svg+xml');
  if (doc.getElementsByTagName('parsererror').length) return source;
  const target = fromColor.trim().toLowerCase();
  if (!target) return source;

  for (const el of Array.from(doc.getElementsByTagName('*'))) {
    const fill = el.getAttribute('fill');
    if (fill && fill.trim().toLowerCase() === target) {
      el.setAttribute('fill', toColor);
    }
    const stroke = el.getAttribute('stroke');
    if (stroke && stroke.trim().toLowerCase() === target) {
      el.setAttribute('stroke', toColor);
    }
    const style = el.getAttribute('style');
    if (style) {
      const updated = style
        .split(';')
        .map((part) => {
          const idx = part.indexOf(':');
          if (idx === -1) return part;
          const prop = part.slice(0, idx).trim().toLowerCase();
          const val = part.slice(idx + 1).trim();
          if ((prop === 'fill' || prop === 'stroke') && val.toLowerCase() === target) {
            return `${prop}: ${toColor}`;
          }
          return part;
        })
        .join('; ');
      el.setAttribute('style', updated);
    }
  }

  return new XMLSerializer().serializeToString(doc.documentElement);
}

/** Translate an SVG element by (dx, dy) using its transform attribute. */
export function translateElement(source: string, id: string, dx: number, dy: number): string {
  if (Math.abs(dx) < EPS && Math.abs(dy) < EPS) return source;
  const doc = new DOMParser().parseFromString(source, 'image/svg+xml');
  if (doc.getElementsByTagName('parsererror').length) return source;
  const el = doc.getElementById(id);
  if (!el || el === doc.documentElement) return source;

  const existing = (el.getAttribute('transform') ?? '').trim();
  const translateRegex = /^translate\(\s*([+-]?[\d.]+)(?:[\s,]+([+-]?[\d.]+))?\s*\)(.*)$/;
  const match = existing.match(translateRegex);
  if (match) {
    const curX = Number(match[1]) || 0;
    const curY = Number(match[2] ?? 0) || 0;
    const rest = match[3].trim();
    const nextTranslate = `translate(${fmt(curX + dx)} ${fmt(curY + dy)})`;
    el.setAttribute('transform', rest ? `${nextTranslate} ${rest}` : nextTranslate);
  } else {
    const nextTranslate = `translate(${fmt(dx)} ${fmt(dy)})`;
    el.setAttribute('transform', existing ? `${nextTranslate} ${existing}` : nextTranslate);
  }

  return new XMLSerializer().serializeToString(doc.documentElement);
}

export interface CleanSvgOptions {
  decimals: number;
  responsive: boolean;
  stripMetadata: boolean;
}

const GEOM_ROUND_ATTRS = ['x', 'y', 'width', 'height', 'cx', 'cy', 'r', 'rx', 'ry', 'x1', 'y1', 'x2', 'y2'];

/** Serialize a clean, configurable SVG with decimal rounding, responsive sizing, and metadata stripping. */
export function serializeCleanSvg(source: string, options: CleanSvgOptions): string {
  const doc = new DOMParser().parseFromString(source, 'image/svg+xml');
  if (doc.getElementsByTagName('parsererror').length) return source;
  const root = doc.documentElement;
  if (!root || root.localName !== 'svg') return source;

  const decimals = Math.max(0, Math.min(6, Math.round(options.decimals)));

  if (options.responsive) {
    if (!root.getAttribute('viewBox')) {
      const w = parseFloat(root.getAttribute('width') ?? '');
      const h = parseFloat(root.getAttribute('height') ?? '');
      if (Number.isFinite(w) && Number.isFinite(h) && w > 0 && h > 0) {
        root.setAttribute('viewBox', `0 0 ${fmt(w, decimals)} ${fmt(h, decimals)}`);
      }
    }
    root.removeAttribute('width');
    root.removeAttribute('height');
  }

  for (const el of Array.from(doc.getElementsByTagName('*'))) {
    if (el.localName === 'path') {
      const d = el.getAttribute('d');
      if (d) {
        const subs = parseSvgPath(d);
        if (subs.length) el.setAttribute('d', serializeSvgPath(subs, decimals));
      }
    }
    if (el !== root) {
      for (const attr of GEOM_ROUND_ATTRS) {
        const val = el.getAttribute(attr);
        if (val !== null && /^[+-]?(?:\d+\.?\d*|\.\d+)$/.test(val.trim())) {
          el.setAttribute(attr, fmt(Number(val), decimals));
        }
      }
    }
    if (options.stripMetadata) {
      for (const attr of Array.from(el.attributes)) {
        if (attr.name.startsWith('data-')) el.removeAttribute(attr.name);
      }
    }
  }

  if (options.stripMetadata) {
    const removeComments = (node: Node) => {
      for (const child of Array.from(node.childNodes)) {
        if (child.nodeType === 8) node.removeChild(child);
        else removeComments(child);
      }
    };
    removeComments(root);
  }

  return new XMLSerializer().serializeToString(root);
}

export type BooleanOp = 'unite' | 'subtract' | 'intersect' | 'exclude';

function pointInPolygon(pt: Point, poly: Point[]): boolean {
  let inside = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const xi = poly[i].x;
    const yi = poly[i].y;
    const xj = poly[j].x;
    const yj = poly[j].y;
    const intersect = yi > pt.y !== yj > pt.y && pt.x < ((xj - xi) * (pt.y - yi)) / (yj - yi + 1e-12) + xi;
    if (intersect) inside = !inside;
  }
  return inside;
}

function elementToPolygon(el: Element): Point[] {
  const tag = el.localName;
  let pts: Point[] = [];
  if (tag === 'rect') {
    const x = parseFloat(el.getAttribute('x') ?? '0') || 0;
    const y = parseFloat(el.getAttribute('y') ?? '0') || 0;
    const w = parseFloat(el.getAttribute('width') ?? '0') || 0;
    const h = parseFloat(el.getAttribute('height') ?? '0') || 0;
    if (w > 0 && h > 0) {
      pts = [{ x, y }, { x: x + w, y }, { x: x + w, y: y + h }, { x, y: y + h }];
    }
  } else if (tag === 'circle') {
    const cx = parseFloat(el.getAttribute('cx') ?? '0') || 0;
    const cy = parseFloat(el.getAttribute('cy') ?? '0') || 0;
    const r = parseFloat(el.getAttribute('r') ?? '0') || 0;
    if (r > 0) {
      for (let i = 0; i < 32; i++) {
        const a = (i / 32) * Math.PI * 2;
        pts.push({ x: cx + Math.cos(a) * r, y: cy + Math.sin(a) * r });
      }
    }
  } else if (tag === 'ellipse') {
    const cx = parseFloat(el.getAttribute('cx') ?? '0') || 0;
    const cy = parseFloat(el.getAttribute('cy') ?? '0') || 0;
    const rx = parseFloat(el.getAttribute('rx') ?? '0') || 0;
    const ry = parseFloat(el.getAttribute('ry') ?? '0') || 0;
    if (rx > 0 && ry > 0) {
      for (let i = 0; i < 32; i++) {
        const a = (i / 32) * Math.PI * 2;
        pts.push({ x: cx + Math.cos(a) * rx, y: cy + Math.sin(a) * ry });
      }
    }
  } else if (tag === 'polygon') {
    const raw = (el.getAttribute('points') ?? '').trim().split(/[\s,]+/).map(Number);
    for (let i = 0; i + 1 < raw.length; i += 2) {
      if (Number.isFinite(raw[i]) && Number.isFinite(raw[i + 1])) {
        pts.push({ x: raw[i], y: raw[i + 1] });
      }
    }
  } else if (tag === 'path') {
    const subs = parseSvgPath(el.getAttribute('d') ?? '');
    if (subs.length) {
      const sub = subs[0];
      const segCount = sub.closed ? sub.nodes.length : sub.nodes.length - 1;
      for (let i = 0; i < segCount; i++) {
        const a = sub.nodes[i];
        const b = sub.nodes[(i + 1) % sub.nodes.length];
        const steps = a.outHandle || b.inHandle ? 10 : 1;
        for (let s = 0; s < steps; s++) {
          pts.push(evalSegment(a, b, s / steps));
        }
      }
    }
  }

  // Apply simple translate(tx, ty) if present
  const tr = (el.getAttribute('transform') ?? '').trim();
  const match = tr.match(/translate\(\s*([+-]?[\d.]+)(?:[\s,]+([+-]?[\d.]+))?\s*\)/);
  if (match && pts.length) {
    const tx = Number(match[1]) || 0;
    const ty = Number(match[2] ?? 0) || 0;
    pts = pts.map((p) => ({ x: p.x + tx, y: p.y + ty }));
  }
  return pts;
}

interface GHVertex {
  x: number;
  y: number;
  next: GHVertex;
  prev: GHVertex;
  intersect: boolean;
  entry: boolean;
  alpha: number;
  neighbor: GHVertex | null;
  visited: boolean;
}

function buildGHList(poly: Point[]): GHVertex {
  const nodes: GHVertex[] = poly.map((p) => ({
    x: p.x,
    y: p.y,
    next: null as unknown as GHVertex,
    prev: null as unknown as GHVertex,
    intersect: false,
    entry: false,
    alpha: 0,
    neighbor: null,
    visited: false,
  }));
  for (let i = 0; i < nodes.length; i++) {
    nodes[i].next = nodes[(i + 1) % nodes.length];
    nodes[i].prev = nodes[(i - 1 + nodes.length) % nodes.length];
  }
  return nodes[0];
}

function insertGHVertex(v: GHVertex, start: GHVertex, end: GHVertex): void {
  let curr = start.next;
  while (curr !== end && curr.alpha < v.alpha) {
    curr = curr.next;
  }
  v.prev = curr.prev;
  v.next = curr;
  curr.prev.next = v;
  curr.prev = v;
}

function clipPolygons(polyA: Point[], polyB: Point[], op: BooleanOp): Point[][] {
  if (polyA.length < 3 || polyB.length < 3) return [];
  const headA = buildGHList(polyA);
  const headB = buildGHList(polyB);

  const origA: GHVertex[] = [];
  let c = headA;
  do {
    origA.push(c);
    c = c.next;
  } while (c !== headA);

  const origB: GHVertex[] = [];
  c = headB;
  do {
    origB.push(c);
    c = c.next;
  } while (c !== headB);

  let hasIntersections = false;
  for (let i = 0; i < origA.length; i++) {
    const a1 = origA[i];
    const a2 = origA[(i + 1) % origA.length];
    for (let j = 0; j < origB.length; j++) {
      const b1 = origB[j];
      const b2 = origB[(j + 1) % origB.length];
      const denom = (b2.y - b1.y) * (a2.x - a1.x) - (b2.x - b1.x) * (a2.y - a1.y);
      if (Math.abs(denom) < 1e-9) continue;
      const ua = ((b2.x - b1.x) * (a1.y - b1.y) - (b2.y - b1.y) * (a1.x - b1.x)) / denom;
      const ub = ((a2.x - a1.x) * (a1.y - b1.y) - (a2.y - a1.y) * (a1.x - b1.x)) / denom;
      if (ua > 1e-6 && ua < 1 - 1e-6 && ub > 1e-6 && ub < 1 - 1e-6) {
        hasIntersections = true;
        const ix = a1.x + ua * (a2.x - a1.x);
        const iy = a1.y + ua * (a2.y - a1.y);
        const vA: GHVertex = {
          x: ix,
          y: iy,
          next: null as unknown as GHVertex,
          prev: null as unknown as GHVertex,
          intersect: true,
          entry: false,
          alpha: ua,
          neighbor: null,
          visited: false,
        };
        const vB: GHVertex = {
          x: ix,
          y: iy,
          next: null as unknown as GHVertex,
          prev: null as unknown as GHVertex,
          intersect: true,
          entry: false,
          alpha: ub,
          neighbor: vA,
          visited: false,
        };
        vA.neighbor = vB;
        insertGHVertex(vA, a1, a2);
        insertGHVertex(vB, b1, b2);
      }
    }
  }

  if (!hasIntersections) {
    const aInB = pointInPolygon(polyA[0], polyB);
    const bInA = pointInPolygon(polyB[0], polyA);
    if (op === 'unite') {
      if (aInB) return [polyB];
      if (bInA) return [polyA];
      return [polyA, polyB];
    }
    if (op === 'intersect') {
      if (aInB) return [polyA];
      if (bInA) return [polyB];
      return [];
    }
    if (op === 'subtract') {
      if (aInB) return [];
      if (bInA) return [polyA, polyB];
      return [polyA];
    }
    return [polyA, polyB];
  }

  const markEntry = (head: GHVertex, otherPoly: Point[], entryOnInside: boolean) => {
    let status = pointInPolygon({ x: head.x, y: head.y }, otherPoly);
    let curr = head;
    do {
      if (curr.intersect) {
        curr.entry = entryOnInside ? !status : status;
        status = !status;
      }
      curr = curr.next;
    } while (curr !== head);
  };

  // Greiner-Hormann entry/exit marking per operation
  if (op === 'intersect') {
    markEntry(headA, polyB, true);
    markEntry(headB, polyA, true);
  } else if (op === 'unite') {
    markEntry(headA, polyB, false);
    markEntry(headB, polyA, false);
  } else if (op === 'subtract') {
    markEntry(headA, polyB, false);
    markEntry(headB, polyA, true);
  } else {
    // exclude = (A - B) + (B - A)
    return [...clipPolygons(polyA, polyB, 'subtract'), ...clipPolygons(polyB, polyA, 'subtract')];
  }

  const result: Point[][] = [];
  const allIntersections: GHVertex[] = [];
  let curr = headA;
  do {
    if (curr.intersect) allIntersections.push(curr);
    curr = curr.next;
  } while (curr !== headA);

  for (const start of allIntersections) {
    if (start.visited) continue;
    const out: Point[] = [];
    let p: GHVertex = start;
    let guard = 0;
    do {
      guard += 1;
      if (guard > 4000) break;
      p.visited = true;
      if (p.neighbor) p.neighbor.visited = true;
      const forward = p.entry;
      do {
        out.push({ x: p.x, y: p.y });
        p = forward ? p.next : p.prev;
        guard += 1;
      } while (!p.intersect && guard <= 4000);
      if (p.neighbor) p = p.neighbor;
    } while (p !== start && p.neighbor !== start && guard <= 4000);
    if (out.length >= 3) result.push(out);
  }

  return result;
}

function polygonsToPathD(polys: Point[][], decimals = 2): string {
  return polys
    .filter((p) => p.length >= 3)
    .map((poly) => {
      const head = `M ${fmt(poly[0].x, decimals)} ${fmt(poly[0].y, decimals)}`;
      const rest = poly
        .slice(1)
        .map((pt) => `L ${fmt(pt.x, decimals)} ${fmt(pt.y, decimals)}`)
        .join(' ');
      return `${head} ${rest} Z`;
    })
    .join(' ');
}

/**
 * Perform a boolean path operation (unite, subtract, intersect, exclude) on two SVG shapes.
 * Replaces `idA` with the resulting `<path>` and removes `idB`.
 */
export function booleanPathOp(source: string, idA: string, idB: string, op: BooleanOp): string {
  const doc = new DOMParser().parseFromString(source, 'image/svg+xml');
  if (doc.getElementsByTagName('parsererror').length) return source;
  const elA = doc.getElementById(idA);
  const elB = doc.getElementById(idB);
  if (!elA || !elB || elA === elB) return source;

  const polyA = elementToPolygon(elA);
  const polyB = elementToPolygon(elB);
  if (polyA.length < 3 || polyB.length < 3) return source;

  const resultPolys = clipPolygons(polyA, polyB, op);
  const d = polygonsToPathD(resultPolys);
  if (!d) {
    elA.remove();
    elB.remove();
    return new XMLSerializer().serializeToString(doc.documentElement);
  }

  const pathEl = doc.createElementNS('http://www.w3.org/2000/svg', 'path');
  pathEl.setAttribute('id', idA);
  pathEl.setAttribute('d', d);
  for (const attr of ['fill', 'stroke', 'stroke-width', 'opacity']) {
    const val = elA.getAttribute(attr);
    if (val !== null) pathEl.setAttribute(attr, val);
  }
  if (resultPolys.length > 1) {
    pathEl.setAttribute('fill-rule', 'evenodd');
  }

  elA.replaceWith(pathEl);
  elB.remove();
  return new XMLSerializer().serializeToString(doc.documentElement);
}
