import { describe, expect, it } from 'vitest';
import { COALESCE_MS, commit, createHistory, HISTORY_LIMIT, redo, undo } from '../store/history';

describe('SVG edit history', () => {
  it('records commits and walks back and forward', () => {
    let state = createHistory('<svg id="a"/>');
    state = commit(state, '<svg id="b"/>', 1000, 0);
    state = commit(state, '<svg id="c"/>', 1000 + COALESCE_MS + 1, 1000);

    state = undo(state);
    expect(state.present).toBe('<svg id="b"/>');
    state = undo(state);
    expect(state.present).toBe('<svg id="a"/>');
    expect(state.past).toHaveLength(0);

    state = redo(state);
    expect(state.present).toBe('<svg id="b"/>');
    state = redo(state);
    expect(state.present).toBe('<svg id="c"/>');
  });

  it('coalesces rapid edits but clears the redo branch', () => {
    let state = createHistory('<svg/>');
    state = commit(state, '<svg>a</svg>', 1000, 0);
    state = commit(state, '<svg>ab</svg>', 1000 + 50, 1000);
    expect(state.past).toEqual(['<svg/>']);

    state = undo(state);
    expect(state.future).toHaveLength(1);
    state = commit(state, '<svg>ac</svg>', 2000, 0);
    expect(state.future).toHaveLength(0);
  });

  it('caps the stack at the configured limit', () => {
    let state = createHistory('0');
    let last = 0;
    for (let index = 1; index <= HISTORY_LIMIT + 10; index += 1) {
      const now = index * (COALESCE_MS + 10);
      state = commit(state, String(index), now, last);
      last = now;
    }
    expect(state.past).toHaveLength(HISTORY_LIMIT);
    expect(state.present).toBe(String(HISTORY_LIMIT + 10));
  });
});
