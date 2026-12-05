/** Transactional, structural SVG edits. One canonical document is the source of truth. */

import type { LayerNode, SceneTree } from '../types';

function parse(source: string): Document | null {
  const document = new DOMParser().parseFromString(source, 'image/svg+xml');
  if (document.getElementsByTagName('parsererror').length) return null;
  return document;
}

function serialize(document: Document): string {
  return new XMLSerializer().serializeToString(document.documentElement);
}

export function isValidSvg(source: string): boolean {
  return parse(source) !== null && parse(source)?.documentElement.localName === 'svg';
}

/** Stable IDs make every rendered element addressable by the layer tree. */
export function ensureStableIds(source: string): string {
  const document = parse(source);
  if (!document) return source;
  const counters: Record<string, number> = {};
  const used = new Set(
    Array.from(document.getElementsByTagName('*'))
      .map((element) => element.getAttribute('id'))
      .filter((value): value is string => Boolean(value)),
  );
  for (const element of Array.from(document.getElementsByTagName('*'))) {
    const tag = element.localName;
    counters[tag] = (counters[tag] ?? 0) + 1;
    if (element.getAttribute('id')) continue;
    let candidate = `node-${tag}-${counters[tag]}`;
    let suffix = 2;
    while (used.has(candidate)) {
      candidate = `node-${tag}-${counters[tag]}-${suffix}`;
      suffix += 1;
    }
    element.setAttribute('id', candidate);
    used.add(candidate);
  }
  return serialize(document);
}

function withElement(source: string, id: string, mutate: (element: Element) => void): string {
  const document = parse(source);
  if (!document) return source;
  const element = document.getElementById(id);
  if (!element) return source;
  mutate(element);
  return serialize(document);
}

export function setAttributes(source: string, id: string, attributes: Record<string, string>): string {
  return withElement(source, id, (element) => {
    for (const [key, value] of Object.entries(attributes)) {
      if (value === '') element.removeAttribute(key);
      else element.setAttribute(key, value);
    }
  });
}

export function renameElement(source: string, id: string, name: string): string {
  const document = parse(source);
  if (!document) return source;
  const element = document.getElementById(id);
  if (!element) return source;
  const next = name.trim().replace(/[^A-Za-z0-9_-]+/g, '-');
  if (!next || document.getElementById(next)) return source;
  element.setAttribute('id', next);
  for (const node of Array.from(document.getElementsByTagName('*'))) {
    for (const attribute of Array.from(node.attributes)) {
      if (attribute.value.includes(`#${id}`)) {
        node.setAttribute(attribute.name, attribute.value.replaceAll(`#${id}`, `#${next}`));
      }
    }
  }
  return serialize(document);
}

export function hasElement(source: string, id: string): boolean {
  const document = parse(source);
  return Boolean(document?.getElementById(id));
}

function parseStyleDeclarations(style: string | null): Array<[string, string]> {
  if (!style) return [];
  return style
    .split(';')
    .map((part) => part.trim())
    .filter(Boolean)
    .map((part) => {
      const colon = part.indexOf(':');
      if (colon === -1) return null;
      const prop = part.slice(0, colon).trim().toLowerCase();
      const val = part.slice(colon + 1).trim();
      return prop ? ([prop, val] as [string, string]) : null;
    })
    .filter((entry): entry is [string, string] => entry !== null);
}

function writeStyleDeclarations(element: Element, entries: Array<[string, string]>): void {
  if (entries.length === 0) {
    element.removeAttribute('style');
  } else {
    element.setAttribute('style', entries.map(([k, v]) => `${k}: ${v}`).join('; '));
  }
}

export function isElementVisible(element: Element): boolean {
  if (element.getAttribute('display') === 'none') return false;
  const vis = element.getAttribute('visibility');
  if (vis === 'hidden' || vis === 'collapse') return false;
  for (const [prop, val] of parseStyleDeclarations(element.getAttribute('style'))) {
    const lower = val.toLowerCase();
    if (prop === 'display' && lower === 'none') return false;
    if (prop === 'visibility' && (lower === 'hidden' || lower === 'collapse')) return false;
  }
  return true;
}

export function setVisibility(source: string, id: string, visible: boolean): string {
  return withElement(source, id, (element) => {
    const styles = parseStyleDeclarations(element.getAttribute('style'));
    if (visible) {
      element.removeAttribute('display');
      const vis = element.getAttribute('visibility');
      if (vis === 'hidden' || vis === 'collapse') element.removeAttribute('visibility');
      const nextStyles = styles.filter(([prop, val]) => {
        const lower = val.toLowerCase();
        if (prop === 'display' && lower === 'none') return false;
        if (prop === 'visibility' && (lower === 'hidden' || lower === 'collapse')) return false;
        return true;
      });
      if (nextStyles.length !== styles.length) writeStyleDeclarations(element, nextStyles);
    } else {
      const nextStyles = styles.filter(([prop]) => prop !== 'display');
      if (nextStyles.length !== styles.length) writeStyleDeclarations(element, nextStyles);
      element.setAttribute('display', 'none');
    }
  });
}

export function setTextContent(source: string, id: string, text: string): string {
  return withElement(source, id, (element) => {
    element.textContent = text;
  });
}

export function deleteElement(source: string, id: string): string {
  const document = parse(source);
  if (!document) return source;
  const element = document.getElementById(id);
  if (!element || element === document.documentElement) return source;
  element.remove();
  return serialize(document);
}

export function duplicateElement(source: string, id: string): string {
  const document = parse(source);
  if (!document) return source;
  const element = document.getElementById(id);
  if (!element || !element.parentElement) return source;
  const clone = element.cloneNode(true) as Element;
  const regenerate = (node: Element): void => {
    const current = node.getAttribute('id');
    if (current) node.setAttribute('id', `${current}-copy`);
    for (const child of Array.from(node.children)) regenerate(child);
  };
  regenerate(clone);
  element.parentElement.insertBefore(clone, element.nextSibling);
  return serialize(document);
}

export function reorderElement(source: string, id: string, direction: 'up' | 'down'): string {
  const document = parse(source);
  if (!document) return source;
  const element = document.getElementById(id);
  const parent = element?.parentElement;
  if (!element || !parent) return source;
  if (direction === 'down' && element.nextElementSibling) {
    parent.insertBefore(element.nextElementSibling, element);
  } else if (direction === 'up' && element.previousElementSibling) {
    parent.insertBefore(element, element.previousElementSibling);
  }
  return serialize(document);
}

/** Reorder a layer relative to another layer or move it inside a container. */
export function moveElement(
  source: string,
  id: string,
  targetId: string,
  position: 'before' | 'after' | 'inside',
): string {
  const document = parse(source);
  if (!document) return source;
  const element = document.getElementById(id);
  const target = document.getElementById(targetId);
  if (!element || !target || element === target) return source;
  if (element === document.documentElement) return source;
  if (element.contains(target)) return source;

  if (position === 'inside') {
    if (element.parentElement === target && element.nextElementSibling === null) return source;
    target.appendChild(element);
    return serialize(document);
  }

  if (target === document.documentElement) return source;
  const targetParent = target.parentElement;
  if (!targetParent) return source;

  if (position === 'before') {
    if (element.parentElement === targetParent && element.nextElementSibling === target) return source;
    targetParent.insertBefore(element, target);
  } else {
    if (element.parentElement === targetParent && element.previousElementSibling === target) return source;
    targetParent.insertBefore(element, target.nextSibling);
  }
  return serialize(document);
}

export const FRIENDLY_TAGS: Record<string, string> = {
  g: 'Group',
  rect: 'Rectangle',
  circle: 'Circle',
  ellipse: 'Ellipse',
  line: 'Line',
  polyline: 'Polyline',
  polygon: 'Polygon',
  path: 'Path',
  text: 'Text',
  tspan: 'Text span',
  defs: 'Definitions',
  linearGradient: 'Linear gradient',
  radialGradient: 'Radial gradient',
  clipPath: 'Clip path',
  mask: 'Mask',
  pattern: 'Pattern',
  symbol: 'Symbol',
  use: 'Instance',
  filter: 'Filter',
};

const HIDDEN_ATTRS = new Set(['xmlns', 'xmlns:xlink', 'version', 'id', 'class']);

/** Build a scene tree synchronously in the browser so layer edits reflect immediately. */
export function buildSceneTree(source: string): SceneTree | null {
  const document = parse(source);
  if (!document || document.documentElement.localName !== 'svg') return null;
  const counters: Record<string, number> = {};
  const counts: Record<string, number> = {};

  const build = (element: Element): LayerNode => {
    const tag = element.localName;
    counters[tag] = (counters[tag] ?? 0) + 1;
    counts[tag] = (counts[tag] ?? 0) + 1;
    const rawId = element.getAttribute('id');
    const name = rawId
      ? rawId.replace(/[-_]+/g, ' ').replace(/\b\w/g, (ch) => ch.toUpperCase())
      : `${FRIENDLY_TAGS[tag] ?? tag.replace(/\b\w/g, (ch) => ch.toUpperCase())} ${counters[tag]}`;
    const attributes: Record<string, string> = {};
    for (const attr of Array.from(element.attributes)) {
      if (!HIDDEN_ATTRS.has(attr.localName)) attributes[attr.localName] = attr.value;
    }
    return {
      id: rawId || `node-${tag}-${counters[tag]}`,
      name,
      tag,
      attributes,
      text: tag === 'text' || tag === 'tspan' ? (element.textContent ?? '').trim().slice(0, 200) : '',
      visible: isElementVisible(element),
      locked: false,
      children: Array.from(element.children).map(build),
    };
  };

  const tree = build(document.documentElement);
  const total = Object.values(counts).reduce((sum, n) => sum + n, 0);
  return {
    tree,
    stats: {
      elements: total,
      byTag: counts,
      groups: counts.g ?? 0,
      paths: counts.path ?? 0,
      textNodes: counts.text ?? 0,
      gradients: (counts.linearGradient ?? 0) + (counts.radialGradient ?? 0),
    },
  };
}

export function formatSvg(source: string): string {
  const document = parse(source);
  if (!document) return source;
  const indent = (element: Element, depth: number): void => {
    const children = Array.from(element.children);
    if (!children.length) return;
    const pad = '  '.repeat(depth + 1);
    const closingPad = '  '.repeat(depth);
    for (const child of children) {
      element.insertBefore(document.createTextNode(`\n${pad}`), child);
      indent(child, depth + 1);
    }
    element.appendChild(document.createTextNode(`\n${closingPad}`));
  };
  indent(document.documentElement, 0);
  return serialize(document);
}
