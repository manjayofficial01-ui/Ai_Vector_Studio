/**
 * Incremental SVG rendering engine.
 *
 * The canonical generation buffer is never modified. This module builds a
 * temporary, sanitized, renderable document from a partial stream. Temporary
 * closing tags exist only in the preview string.
 */

export interface PreviewResult {
  svg: string;
  elementCount: number;
  complete: boolean;
  warnings: string[];
}

interface Token {
  kind: 'open' | 'close' | 'self' | 'text' | 'comment';
  raw: string;
  name: string;
  complete: boolean;
}

const VOID_TAGS = new Set([
  'stop', 'path', 'rect', 'circle', 'ellipse', 'line', 'use',
  'feMergeNode', 'feOffset', 'feGaussianBlur', 'feFlood', 'feDropShadow',
]);

const ALLOWED_ELEMENTS = new Set([
  'svg', 'g', 'defs', 'title', 'desc', 'metadata',
  'rect', 'circle', 'ellipse', 'line', 'polyline', 'polygon', 'path',
  'text', 'tspan', 'textPath',
  'linearGradient', 'radialGradient', 'stop', 'pattern', 'mask',
  'clipPath', 'symbol', 'use', 'marker',
  'filter', 'feGaussianBlur', 'feOffset', 'feMerge', 'feMergeNode',
  'feBlend', 'feColorMatrix', 'feComponentTransfer', 'feFuncR',
  'feFuncG', 'feFuncB', 'feFuncA', 'feComposite', 'feFlood', 'feDropShadow',
]);

const ALLOWED_ATTRIBUTES = new Set([
  'id', 'class', 'style', 'transform', 'opacity', 'color',
  'fill', 'fill-opacity', 'fill-rule', 'stroke', 'stroke-width',
  'stroke-linecap', 'stroke-linejoin', 'stroke-dasharray',
  'stroke-dashoffset', 'stroke-opacity', 'paint-order', 'visibility',
  'display', 'clip-path', 'mask', 'filter', 'font-family', 'font-size',
  'font-weight', 'font-style', 'text-anchor', 'dominant-baseline',
  'letter-spacing', 'xml:space', 'vector-effect', 'viewBox', 'width',
  'height', 'x', 'y', 'cx', 'cy', 'r', 'rx', 'ry', 'x1', 'y1', 'x2', 'y2',
  'points', 'd', 'offset', 'stop-color', 'stop-opacity', 'gradientUnits',
  'gradientTransform', 'spreadMethod', 'fx', 'fy', 'patternUnits',
  'patternContentUnits', 'patternTransform', 'preserveAspectRatio',
  'clipPathUnits', 'maskUnits', 'maskContentUnits', 'filterUnits',
  'primitiveUnits', 'stdDeviation', 'dx', 'dy', 'in', 'in2', 'mode',
  'type', 'values', 'tableValues', 'slope', 'intercept', 'amplitude',
  'exponent', 'result', 'href', 'xlink:href', 'role', 'aria-label', 'target',
  'aria-labelledby', 'aria-describedby', 'focusable', 'xmlns',
  'xmlns:xlink', 'refX', 'refY', 'markerWidth', 'markerHeight',
  'orient', 'markerUnits', 'startOffset', 'method',
]);

const UNSAFE_VALUE = /(javascript\s*:|data\s*:|vbscript\s*:|@import|expression\s*\(|behavior\s*:)/i;
const URL_REFERENCE = /url\s*\(\s*([^)]*)\)/gi;

/** Mirror the server boundary: url() references must be local fragment ids. */
function hasUnsafeUrl(value: string): boolean {
  for (const match of value.matchAll(URL_REFERENCE)) {
    const target = (match[1] ?? '').trim().replace(/^['"]|['"]$/g, '');
    if (!target.startsWith('#') || target.length < 2) return true;
  }
  return false;
}

function localName(tag: string): string {
  const index = tag.lastIndexOf(':');
  return (index >= 0 ? tag.slice(index + 1) : tag).replace(/^.*\}/, '');
}

/** Tokenize only complete constructs; an incomplete tail is deliberately ignored. */
export function tokenizePartial(source: string): Token[] {
  const tokens: Token[] = [];
  let index = 0;

  while (index < source.length) {
    if (source[index] !== '<') {
      const next = source.indexOf('<', index);
      const end = next === -1 ? source.length : next;
      tokens.push({
        kind: 'text',
        raw: source.slice(index, end),
        name: '',
        complete: next !== -1,
      });
      index = end;
      continue;
    }

    if (source.startsWith('<!--', index)) {
      const end = source.indexOf('-->', index + 4);
      if (end === -1) {
        tokens.push({ kind: 'comment', raw: source.slice(index), name: '', complete: false });
        break;
      }
      tokens.push({
        kind: 'comment',
        raw: source.slice(index, end + 3),
        name: '',
        complete: true,
      });
      index = end + 3;
      continue;
    }

    if (source.startsWith('</', index)) {
      const end = source.indexOf('>', index + 2);
      if (end === -1) {
        tokens.push({ kind: 'close', raw: source.slice(index), name: '', complete: false });
        break;
      }
      const raw = source.slice(index, end + 1);
      tokens.push({
        kind: 'close',
        raw,
        name: localName(raw.slice(2, -1).trim()),
        complete: true,
      });
      index = end + 1;
      continue;
    }

    let quote: string | null = null;
    let end = -1;
    for (let cursor = index + 1; cursor < source.length; cursor += 1) {
      const char = source[cursor];
      if (quote) {
        if (char === quote) quote = null;
      } else if (char === '"' || char === "'") {
        quote = char;
      } else if (char === '>') {
        end = cursor;
        break;
      }
    }
    if (end === -1) {
      tokens.push({ kind: 'open', raw: source.slice(index), name: '', complete: false });
      break;
    }
    const raw = source.slice(index, end + 1);
    const inner = raw.slice(1, -1).trim();
    const selfClosing = raw.endsWith('/>');
    const nameMatch = inner.match(/^([A-Za-z][\w:-]*)/);
    tokens.push({
      kind: selfClosing ? 'self' : 'open',
      raw,
      name: nameMatch ? localName(nameMatch[1]) : '',
      complete: true,
    });
    index = end + 1;
  }

  return tokens;
}

function sanitizeDocument(source: string, warnings: string[]): string {
  const parser = new DOMParser();
  const document = parser.parseFromString(source, 'image/svg+xml');
  if (document.getElementsByTagName('parsererror').length) {
    warnings.push('Partial document could not be parsed yet');
    return '';
  }
  const root = document.documentElement;
  if (localName(root.tagName) !== 'svg') {
    warnings.push('No SVG root yet');
    return '';
  }

  let count = 0;
  const walk = (element: Element, depth: number): void => {
    if (depth > 60 || count > 30_000) return;
    for (const child of Array.from(element.children)) {
      count += 1;
      const name = localName(child.tagName);
      if (!ALLOWED_ELEMENTS.has(name) || name === 'image') {
        child.remove();
        warnings.push(`Removed unsafe element: ${name}`);
        continue;
      }
      walk(child, depth + 1);
    }
    for (const attribute of Array.from(element.attributes)) {
      const name = attribute.name;
      const lower = name.toLowerCase();
      const value = attribute.value;
      const unsafe =
        lower.startsWith('on') ||
        (!ALLOWED_ATTRIBUTES.has(name) && !ALLOWED_ATTRIBUTES.has(lower)) ||
        UNSAFE_VALUE.test(value) ||
        hasUnsafeUrl(value) ||
        ((lower === 'href' || lower === 'xlink:href') && !value.startsWith('#'));
      if (unsafe) {
        element.removeAttributeNode(attribute);
        warnings.push(`Removed unsafe attribute: ${name}`);
      }
    }
  };
  walk(root, 0);

  if (!root.getAttribute('viewBox') && root.getAttribute('width') && root.getAttribute('height')) {
    root.setAttribute(
      'viewBox',
      `0 0 ${parseFloat(root.getAttribute('width') || '1000') || 1000} ${
        parseFloat(root.getAttribute('height') || '1000') || 1000
      }`,
    );
  }
  return new XMLSerializer().serializeToString(root);
}

export function buildPreviewSvg(source: string): PreviewResult {
  const warnings: string[] = [];
  if (!source.trim()) return { svg: '', elementCount: 0, complete: false, warnings };

  const tokens = tokenizePartial(source);
  const stack: string[] = [];
  let assembled = '';
  let truncated = false;

  for (const token of tokens) {
    if (!token.complete) {
      truncated = true;
      break;
    }
    assembled += token.raw;
    if (token.kind === 'open') {
      if (!VOID_TAGS.has(token.name)) stack.push(token.name);
    } else if (token.kind === 'close') {
      const position = stack.lastIndexOf(token.name);
      if (position >= 0) stack.splice(position, 1);
    }
  }

  for (let index = stack.length - 1; index >= 0; index -= 1) {
    assembled += `</${stack[index]}>`;
  }

  let svg = '';
  try {
    svg = sanitizeDocument(assembled, warnings);
  } catch (error) {
    warnings.push(`Preview error: ${(error as Error).message}`);
  }

  const complete = !truncated && stack.length === 0 && /<\/svg\s*>/i.test(source);
  return {
    svg,
    elementCount: tokens.filter((token) => token.kind === 'open' || token.kind === 'self').length,
    complete,
    warnings,
  };
}
