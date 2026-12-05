/** Small undo/redo stack for SVG snapshots. Pure functions for easy testing. */

export interface HistoryState<T> {
  past: T[];
  present: T;
  future: T[];
}

export const HISTORY_LIMIT = 100;
export const COALESCE_MS = 300;

export function createHistory<T>(present: T): HistoryState<T> {
  return { past: [], present, future: [] };
}

export function commit<T>(
  state: HistoryState<T>,
  next: T,
  now = Date.now(),
  lastCommitAt = 0,
): HistoryState<T> {
  if (next === state.present) return state;
  const coalesce = now - lastCommitAt < COALESCE_MS && state.past.length > 0;
  return {
    past: coalesce ? state.past : [...state.past, state.present].slice(-HISTORY_LIMIT),
    present: next,
    future: [],
  };
}

export function undo<T>(state: HistoryState<T>): HistoryState<T> {
  if (!state.past.length) return state;
  return {
    past: state.past.slice(0, -1),
    present: state.past[state.past.length - 1],
    future: [state.present, ...state.future].slice(0, HISTORY_LIMIT),
  };
}

export function redo<T>(state: HistoryState<T>): HistoryState<T> {
  if (!state.future.length) return state;
  return {
    past: [...state.past, state.present].slice(-HISTORY_LIMIT),
    present: state.future[0],
    future: state.future.slice(1),
  };
}
