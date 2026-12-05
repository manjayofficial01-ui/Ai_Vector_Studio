import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from '../api/client';
import { useStudio } from '../store/useStudio';

interface SaveResult {
  svg: string;
}

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

async function flushMicrotasks(): Promise<void> {
  for (let index = 0; index < 10; index += 1) await Promise.resolve();
}

beforeEach(() => {
  vi.useFakeTimers();
  useStudio.setState({
    generation: { id: 'gen-1' } as never,
    finalSvg: '<svg id="a"/>',
    previewSvg: '<svg id="a"/>',
    historyPast: [],
    historyFuture: [],
    saveState: 'idle',
    savedAt: null,
  });
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.clearAllTimers();
  vi.useRealTimers();
  useStudio.setState({
    generation: null,
    finalSvg: '',
    previewSvg: '',
    historyPast: [],
    historyFuture: [],
    saveState: 'idle',
    savedAt: null,
  });
});

describe('autosave ordering', () => {
  it('does not start a second save while an earlier save is still in flight', async () => {
    const first = deferred<SaveResult>();
    const second = deferred<SaveResult>();
    const saveSvg = vi
      .spyOn(api, 'saveSvg')
      .mockReturnValueOnce(first.promise)
      .mockReturnValueOnce(second.promise);

    useStudio.getState().recordCodeEdit('<svg id="b"/>');
    vi.advanceTimersByTime(1500);
    await flushMicrotasks();
    expect(saveSvg).toHaveBeenCalledTimes(1);

    useStudio.getState().recordCodeEdit('<svg id="c"/>');
    vi.advanceTimersByTime(1500);
    await flushMicrotasks();
    expect(saveSvg).toHaveBeenCalledTimes(1);

    first.resolve({ svg: '<svg id="b"/>' });
    await flushMicrotasks();
    expect(saveSvg).toHaveBeenCalledTimes(2);
    expect(saveSvg).toHaveBeenLastCalledWith('gen-1', '<svg id="c"/>');

    second.resolve({ svg: '<svg id="c"/>' });
    await flushMicrotasks();
    expect(useStudio.getState().saveState).toBe('saved');
  });
});
