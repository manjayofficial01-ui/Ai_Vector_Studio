import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { NOTIFICATION_TTL_MS, useStudio } from '../store/useStudio';

beforeEach(() => {
  vi.useFakeTimers();
  useStudio.setState({ notifications: [] });
});

afterEach(() => {
  vi.clearAllTimers();
  vi.useRealTimers();
  useStudio.setState({ notifications: [] });
});

describe('notification lifecycle', () => {
  it('replaces an identical message instead of stacking duplicate toasts', () => {
    const { notify } = useStudio.getState();
    notify('success', 'Vector reconstruction complete');
    notify('success', 'Vector reconstruction complete');

    const notifications = useStudio.getState().notifications;
    expect(notifications).toHaveLength(1);
    expect(notifications[0].message).toBe('Vector reconstruction complete');
  });

  it('dismisses a success toast automatically after its time-to-live', () => {
    useStudio.getState().notify('success', 'Vector reconstruction complete');
    expect(useStudio.getState().notifications).toHaveLength(1);

    vi.advanceTimersByTime(NOTIFICATION_TTL_MS.success);
    expect(useStudio.getState().notifications).toHaveLength(0);
  });

  it('keeps the newest toast when the stack exceeds its limit and cancels dropped timers', () => {
    const { notify } = useStudio.getState();
    const messages = ['one', 'two', 'three', 'four', 'five', 'six'];
    messages.forEach((message) => notify('info', message));

    expect(useStudio.getState().notifications.map((item) => item.message)).toEqual(messages.slice(1));

    vi.advanceTimersByTime(NOTIFICATION_TTL_MS.info);
    expect(useStudio.getState().notifications).toHaveLength(0);
  });

  it('does not bring a manually dismissed toast back after its timer would have fired', () => {
    useStudio.getState().notify('success', 'Saved');
    const id = useStudio.getState().notifications[0].id;
    useStudio.getState().dismissNotification(id);

    vi.advanceTimersByTime(NOTIFICATION_TTL_MS.success);
    expect(useStudio.getState().notifications).toHaveLength(0);
  });
});
