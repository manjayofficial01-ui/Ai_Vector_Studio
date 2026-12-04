import { describe, expect, it } from 'vitest';
import {
  buildSceneTree,
  deleteElement,
  duplicateElement,
  ensureStableIds,
  isValidSvg,
  moveElement,
  renameElement,
  reorderElement,
  setAttributes,
  setTextContent,
  setVisibility,
} from '../store/editor';
import { buildReplayFrames, frameAtTime } from '../engines/replay';
import type { StudioEvent } from '../types';

const SVG =
  '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><g id="bg"><rect id="r" width="10" height="10" fill="#fff"/></g><text id="t">Hello</text></svg>';

function event(seq: number, delta: string, ts: string): StudioEvent {
  return { jobId: 'job', seq, ts, type: 'generation.delta', data: { delta, take: 1 } };
}

describe('SVG editor engine', () => {
  it('edits attributes and keeps the document valid', () => {
    const next = setAttributes(SVG, 'r', { fill: '#000', opacity: '0.5' });
    expect(isValidSvg(next)).toBe(true);
    expect(next).toContain('fill="#000"');
    expect(next).toContain('opacity="0.5"');
  });

  it('assigns stable ids to unnamed elements so layers are editable', () => {
    const source = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><g><rect width="2" height="2"/></g></svg>';
    const canonical = ensureStableIds(source);
    expect(canonical).toContain('id="node-g-1"');
    expect(canonical).toContain('id="node-rect-1"');
    expect(isValidSvg(setAttributes(canonical, 'node-rect-1', { fill: '#000' }))).toBe(true);
  });

  it('renames ids and internal references', () => {
    const source = '<svg xmlns="http://www.w3.org/2000/svg"><defs><linearGradient id="g"/></defs><rect fill="url(#g)"/></svg>';
    const next = renameElement(source, 'g', 'main-gradient');
    expect(next).toContain('id="main-gradient"');
    expect(next).toContain('url(#main-gradient)');
  });

  it('shows a layer that was hidden through visibility, display, or inline style', () => {
    const hidden = setVisibility('<svg xmlns="http://www.w3.org/2000/svg"><rect id="r" visibility="hidden"/></svg>', 'r', false);
    expect(hidden).toContain('display="none"');
    const shown = setVisibility(hidden, 'r', true);
    expect(shown).not.toContain('display="none"');
    expect(shown).not.toContain('visibility="hidden"');

    const styledHidden = '<svg xmlns="http://www.w3.org/2000/svg"><rect id="r" style="fill: red; display: none"/></svg>';
    expect(buildSceneTree(styledHidden)?.tree.children[0].visible).toBe(false);
    const styledShown = setVisibility(styledHidden, 'r', true);
    expect(buildSceneTree(styledShown)?.tree.children[0].visible).toBe(true);
    expect(styledShown).toContain('fill: red');
  });

  it('moves a layer before, after, or inside another layer without corrupting ancestors', () => {
    const source = '<svg xmlns="http://www.w3.org/2000/svg" id="svg-root"><g id="g"><rect id="a"/><rect id="b"/><rect id="c"/></g><g id="g2"/></svg>';
    const before = moveElement(source, 'c', 'a', 'before');
    expect(before.indexOf('id="c"')).toBeLessThan(before.indexOf('id="a"'));
    const after = moveElement(source, 'a', 'c', 'after');
    expect(after.indexOf('id="a"')).toBeGreaterThan(after.indexOf('id="c"'));
    const crossGroup = moveElement(source, 'a', 'g2', 'inside');
    expect(crossGroup).toMatch(/<g id="g2"><rect id="a"\s*\/><\/g>/);
    // Moving before/after root or moving an ancestor into its descendant is rejected.
    expect(moveElement(source, 'a', 'svg-root', 'after')).toBe(source);
    expect(moveElement(source, 'g', 'a', 'after')).toBe(source);
    expect(isValidSvg(before)).toBe(true);
  });

  it('supports visibility, text, reordering, duplication and deletion', () => {
    let next = setVisibility(SVG, 'bg', false);
    expect(next).toContain('display="none"');
    next = setTextContent(next, 't', 'World');
    expect(next).toContain('World');
    next = reorderElement(next, 't', 'up');
    expect(isValidSvg(next)).toBe(true);
    next = duplicateElement(next, 'r');
    expect(next).toContain('id="r-copy"');
    next = deleteElement(next, 'r-copy');
    expect(next).not.toContain('r-copy');
  });
});

describe('replay engine', () => {
  it('reconstructs frames from genuine deltas', () => {
    const events = [
      event(1, '<svg ', '2026-01-01T00:00:00.000Z'),
      event(2, 'viewBox="0 0 1 1">', '2026-01-01T00:00:01.000Z'),
      event(3, '</svg>', '2026-01-01T00:00:02.000Z'),
    ];
    const frames = buildReplayFrames(events);
    expect(frames).toHaveLength(3);
    expect(frames[2].code).toContain('</svg>');
    expect(frameAtTime(frames, 500)?.seq).toBe(1);
    expect(frameAtTime(frames, 1500)?.seq).toBe(2);
  });
});
