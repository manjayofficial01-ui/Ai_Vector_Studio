import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { TopBar } from '../components/TopBar';
import { useStudio } from '../store/useStudio';

const SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect id="a" fill="#ff0000"/></svg>';

const exportFile = vi.fn();
vi.mock('../api/client', () => ({
  api: { exportFile: (...args: unknown[]) => exportFile(...args) },
}));

// The real desktop saveBinary resolves the written path (or null on cancel).
const saveBinary = vi.fn(async (..._args: unknown[]) => 'C:/art/sunrise-logo.svg');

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
  // mockClear keeps the default saveBinary implementation (a written path);
  // mockReset would strip it and make every save look canceled.
  saveBinary.mockClear();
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
    const options = saveBinary.mock.calls[0][0] as unknown as {
      defaultName: string;
      filters: Array<{ name: string; extensions: string[] }>;
    };
    expect(options.defaultName).toBe('sunrise-logo.svg');
    // Even the legacy saveBinary path carries the full format list.
    expect(options.filters).toHaveLength(16);
    expect(options.filters[0].extensions).toEqual(['svg']);
    // Toast text lives in App.tsx; the TopBar-only render still records it in the store.
    await waitFor(() =>
      expect(
        useStudio.getState().notifications.some((n) => n.message === 'SVG saved as sunrise-logo.svg'),
      ).toBe(true),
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

  it('uses the native save dialog with every format and honors the chosen type', async () => {
    const chooseSavePath = vi.fn(async (..._args: unknown[]) => ({ canceled: false, filePath: 'C:/art/poster.pdf' }));
    const writeBinary = vi.fn(async (..._args: unknown[]) => 'C:/art/poster.pdf');
    (window as unknown as { desktopApi?: unknown }).desktopApi = { saveBinary, chooseSavePath, writeBinary };
    exportFile.mockResolvedValue({ content: 'JVBERi0=', mime: 'application/pdf', filename: 'vector-studio.pdf', encoding: 'base64' });
    renderTopBar();
    openMenu();
    fireEvent.click(screen.getByRole('menuitem', { name: 'SVG — original' }));
    await waitFor(() => expect(writeBinary).toHaveBeenCalled());
    // The dialog lists every format (15 + All files) with the requested one first.
    const filters = (chooseSavePath.mock.calls[0][0] as unknown as { filters: Array<{ name: string }> }).filters;
    expect(filters[0].name).toContain('SVG');
    expect(filters).toHaveLength(16);
    expect(filters[filters.length - 1].name).toBe('All files');
    // Changing "Save as type" to PDF re-encodes as PDF.
    expect(exportFile.mock.calls[0][1]).toBe('pdf');
    expect(writeBinary.mock.calls[0][0]).toBe('C:/art/poster.pdf');
  });

  it('never saves an extension-less file when the dialog path has no extension', async () => {
    const chooseSavePath = vi.fn(async (..._args: unknown[]) => ({ canceled: false, filePath: 'C:/art/poster' }));
    const writeBinary = vi.fn(async (..._args: unknown[]) => 'C:/art/poster.svg');
    (window as unknown as { desktopApi?: unknown }).desktopApi = { saveBinary, chooseSavePath, writeBinary };
    exportFile.mockResolvedValue({ content: '<svg/>', mime: 'image/svg+xml', filename: 'vector-studio.svg' });
    renderTopBar();
    openMenu();
    fireEvent.click(screen.getByRole('menuitem', { name: 'SVG — original' }));
    await waitFor(() => expect(writeBinary).toHaveBeenCalled());
    expect(writeBinary.mock.calls[0][0]).toBe('C:/art/poster.svg');
  });

  it('stays quiet when the dialog is canceled', async () => {
    const chooseSavePath = vi.fn(async (..._args: unknown[]) => ({ canceled: true }));
    const writeBinary = vi.fn(async (..._args: unknown[]) => 'x');
    (window as unknown as { desktopApi?: unknown }).desktopApi = { saveBinary, chooseSavePath, writeBinary };
    exportFile.mockResolvedValue({ content: '<svg/>', mime: 'image/svg+xml', filename: 'vector-studio.svg' });
    renderTopBar();
    openMenu();
    fireEvent.click(screen.getByRole('menuitem', { name: 'SVG — original' }));
    await waitFor(() => expect(chooseSavePath).toHaveBeenCalled());
    expect(writeBinary).not.toHaveBeenCalled();
    expect(exportFile).not.toHaveBeenCalled();
    expect(useStudio.getState().notifications.some((n) => n.message.includes('saved'))).toBe(false);
  });

  it('offers every format from the quick Download SVG button too (regression)', async () => {
    const chooseSavePath = vi.fn(async (..._args: unknown[]) => ({ canceled: false, filePath: 'C:/art/logo.svg' }));
    const writeBinary = vi.fn(async (..._args: unknown[]) => 'C:/art/logo.svg');
    (window as unknown as { desktopApi?: unknown }).desktopApi = { saveBinary, chooseSavePath, writeBinary };
    exportFile.mockResolvedValue({ content: '<svg/>', mime: 'image/svg+xml', filename: 'vector-studio.svg' });
    renderTopBar();
    fireEvent.click(screen.getByRole('button', { name: 'Download SVG' }));
    await waitFor(() => expect(chooseSavePath).toHaveBeenCalled());
    const filters = (chooseSavePath.mock.calls[0][0] as unknown as { filters: Array<{ name: string }> }).filters;
    expect(filters).toHaveLength(16);
    const names = filters.map((filter) => filter.name);
    for (const wanted of ['EPS', 'TIFF', 'PSD', 'PDF', 'PNG', 'SVGZ']) {
      expect(names.some((name) => name.includes(wanted))).toBe(true);
    }
    await waitFor(() => expect(writeBinary).toHaveBeenCalled());
  });

  it('still lists every format on a shell without the dialog-first IPC', async () => {
    // Legacy desktopApi: only saveBinary exists.
    (window as unknown as { desktopApi?: unknown }).desktopApi = { saveBinary };
    exportFile.mockResolvedValue({ content: '<svg/>', mime: 'image/svg+xml', filename: 'vector-studio.svg' });
    renderTopBar();
    fireEvent.click(screen.getByRole('button', { name: 'Download SVG' }));
    await waitFor(() => expect(saveBinary).toHaveBeenCalled());
    const options = saveBinary.mock.calls[0][0] as unknown as { defaultName: string; filters: Array<{ name: string }> };
    expect(options.defaultName).toBe('sunrise-logo.svg');
    expect(options.filters).toHaveLength(16);
  });
});