import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { TopBar } from '../components/TopBar';
import { useStudio } from '../store/useStudio';

const SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect id="a" fill="#ff0000"/></svg>';

const exportFile = vi.fn();
vi.mock('../api/client', () => ({
  api: { exportFile: (...args: unknown[]) => exportFile(...args) },
}));

const saveBinary = vi.fn(async (..._args: unknown[]) => undefined);

// jsdom 25 ships Blob without arrayBuffer(); browsers have it. Shim via FileReader
// so the desktop-save chain in download() runs under test.
if (typeof Blob.prototype.arrayBuffer !== 'function') {
  (Blob.prototype as unknown as { arrayBuffer(): Promise<ArrayBuffer> }).arrayBuffer = function (this: Blob) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result as ArrayBuffer);
      reader.onerror = () => reject(reader.error);
      reader.readAsArrayBuffer(this);
    });
  };
}

function renderTopBar() {
  return render(<TopBar onNewProject={() => undefined} onOpenSettings={() => undefined} onOpenHelp={() => undefined} />);
}

function openMenu(): HTMLElement {
  fireEvent.click(screen.getByRole('button', { name: 'Export' }));
  return screen.getByRole('menu', { name: 'Export formats' });
}

beforeEach(() => {
  exportFile.mockReset();
  saveBinary.mockReset();
  (window as unknown as { desktopApi?: unknown }).desktopApi = { saveBinary };
  useStudio.setState({
    finalSvg: SVG,
    project: { id: 'p1', title: 'Sunrise Logo', created_at: '', updated_at: '' },
    providers: [],
    providerId: undefined,
    status: 'completed',
    notifications: [],
    generation: null,
  });
});

afterEach(() => {
  cleanup();
  delete (window as unknown as { desktopApi?: unknown }).desktopApi;
});

describe('export menu contract', () => {
  it('announces the menu and focuses the first item on open', () => {
    renderTopBar();
    const trigger = screen.getByRole('button', { name: 'Export' }) as HTMLButtonElement;
    expect(trigger.getAttribute('aria-haspopup')).toBe('menu');
    fireEvent.click(trigger);
    expect(trigger.getAttribute('aria-expanded')).toBe('true');
    const items = screen.getAllByRole('menuitem') as HTMLButtonElement[];
    expect(items[0].textContent).toContain('Copy SVG source');
    expect(document.activeElement).toBe(items[0]);
  });

  it('returns focus to the trigger on Escape (P2-1)', () => {
    renderTopBar();
    const trigger = screen.getByRole('button', { name: 'Export' });
    const menu = openMenu();
    fireEvent.keyDown(menu, { key: 'Escape' });
    expect(screen.queryByRole('menu')).toBeNull();
    expect(document.activeElement).toBe(trigger);
  });

  it('closes on an outside pointerdown without hijacking focus (P2-2)', () => {
    renderTopBar();
    const trigger = screen.getByRole('button', { name: 'Export' });
    openMenu();
    fireEvent.pointerDown(screen.getByRole('button', { name: 'Settings' }));
    expect(screen.queryByRole('menu')).toBeNull();
    expect(document.activeElement).not.toBe(trigger);
  });

  it('does not close when the pointer leaves the menu area (P2-2)', () => {
    renderTopBar();
    const menu = openMenu();
    fireEvent.mouseLeave(menu);
    expect(screen.queryByRole('menu')).not.toBeNull();
  });

  it('exports with the project title as filename and a friendly toast (P3-1, P3-4)', async () => {
    exportFile.mockResolvedValue({ content: '<svg/>', mime: 'image/svg+xml', filename: 'vector-studio.svg' });
    renderTopBar();
    const trigger = screen.getByRole('button', { name: 'Export' });
    openMenu();
    fireEvent.click(screen.getByRole('menuitem', { name: 'SVG — original' }));
    await waitFor(() => expect(saveBinary).toHaveBeenCalled());
    expect(saveBinary.mock.calls[0][0]).toEqual({ defaultName: 'sunrise-logo.svg' });
    // Toast text lives in App.tsx; the TopBar-only render still records it in the store.
    await waitFor(() =>
      expect(useStudio.getState().notifications.some((n) => n.message === 'SVG exported')).toBe(true),
    );
    await waitFor(() => expect(document.activeElement).toBe(trigger));
  });

  it('marks the trigger busy while an export runs and restores focus after (P2-3)', async () => {
    let resolveExport: (value: unknown) => void = () => undefined;
    exportFile.mockImplementation(() => new Promise((resolve) => { resolveExport = resolve; }));
    renderTopBar();
    const trigger = screen.getByRole('button', { name: 'Export' });
    openMenu();
    fireEvent.click(screen.getByRole('menuitem', { name: 'SVG — original' }));
    await waitFor(() => expect(trigger.getAttribute('aria-busy')).toBe('true'));
    resolveExport({ content: '<svg/>', mime: 'image/svg+xml', filename: 'vector-studio.svg' });
    await waitFor(() => expect(trigger.getAttribute('aria-busy')).toBe('false'));
    await waitFor(() => expect(document.activeElement).toBe(trigger));
  });

  it('surfaces export failures as an error toast and stays recoverable', async () => {
    exportFile.mockRejectedValue(new Error('boom'));
    renderTopBar();
    openMenu();
    fireEvent.click(screen.getByRole('menuitem', { name: 'SVG — original' }));
    await waitFor(() =>
      expect(useStudio.getState().notifications.some((n) => n.kind === 'error' && n.message === 'boom')).toBe(true),
    );
    expect((screen.getByRole('button', { name: 'Export' }) as HTMLButtonElement).disabled).toBe(false);
  });
});