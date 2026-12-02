/** Transactional, structural SVG edits. One canonical document is the source of truth. */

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

export function setVisibility(source: string, id: string, visible: boolean): string {
  return withElement(source, id, (element) => {
    if (visible) element.removeAttribute('display');
    else element.setAttribute('display', 'none');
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
