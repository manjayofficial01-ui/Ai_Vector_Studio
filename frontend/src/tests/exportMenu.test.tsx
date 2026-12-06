import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { TopBar } from '../components/TopBar';
import { useStudio } from '../store/useStudio';

const SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect id="a" fill="#ff0000"/></svg>';

const exportFile = vi.fn();
vi.mock('../api/client', () => ({
  api: { exportFile: (...args: unknown[]) => exportFile(...args) },
}));

const saveBinary = vi.fn(async (..._args: unknown[]) => 'C:/art/sunrise-logo.svg');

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

beforeEach(() => {
  exportFile.mockReset();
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

describe('TopBar export controls', () => {
  it('omits the removed Export dropdown trigger', () => {
    renderTopBar();
    expect(screen.queryByRole('button', { name: 'Export' })).toBeNull();
    expect(screen.getByRole('button', { name: 'Download SVG' })).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Copy SVG' })).toBeTruthy();
  });

  it('exports with the project title as filename and a friendly toast', async () => {
    exportFile.mockResolvedValue({ content: '<svg/>', mime: 'image/svg+xml', filename: 'vector-studio.svg' });
    renderTopBar();
    const trigger = screen.getByRole('button', { name: 'Download SVG' });
    fireEvent.click(trigger);
    await waitFor(() => expect(saveBinary).toHaveBeenCalled());
    const options = saveBinary.mock.calls[0][0] as unknown as {
      defaultName: string;
      filters: Array<{ name: string; extensions: string[] }>;
    };
    expect(options.defaultName).toBe('sunrise-logo.svg');
    expect(options.filters).toHaveLength(16);
    expect(options.filters[0].extensions).toEqual(['svg']);
    await waitFor(() =>
      expect(
        useStudio.getState().notifications.some((n) => n.message === 'SVG saved as sunrise-logo.svg'),
      ).toBe(true),
    );
    await waitFor(() => expect(document.activeElement).toBe(trigger));
  });

  it('marks Download SVG busy while an export runs and restores focus after', async () => {
    let resolveExport: (value: unknown) => void = () => undefined;
    exportFile.mockImplementation(() => new Promise((resolve) => { resolveExport = resolve; }));
    renderTopBar();
    const trigger = screen.getByRole('button', { name: 'Download SVG' });
    fireEvent.click(trigger);
    await waitFor(() => expect(trigger.getAttribute('aria-busy')).toBe('true'));
    resolveExport({ content: '<svg/>', mime: 'image/svg+xml', filename: 'vector-studio.svg' });
    await waitFor(() => expect(trigger.getAttribute('aria-busy')).toBe('false'));
    await waitFor(() => expect(document.activeElement).toBe(trigger));
  });

  it('surfaces export failures as an error toast and stays recoverable', async () => {
    exportFile.mockRejectedValue(new Error('boom'));
    renderTopBar();
    const trigger = screen.getByRole('button', { name: 'Download SVG' }) as HTMLButtonElement;
    fireEvent.click(trigger);
    await waitFor(() =>
      expect(useStudio.getState().notifications.some((n) => n.kind === 'error' && n.message === 'boom')).toBe(true),
    );
    expect(trigger.disabled).toBe(false);
  });

  it('uses the native save dialog with every format and honors the chosen type', async () => {
    const chooseSavePath = vi.fn(async (..._args: unknown[]) => ({ canceled: false, filePath: 'C:/art/poster.pdf' }));
    const writeBinary = vi.fn(async (..._args: unknown[]) => 'C:/art/poster.pdf');
    (window as unknown as { desktopApi?: unknown }).desktopApi = { saveBinary, chooseSavePath, writeBinary };
    exportFile.mockResolvedValue({ content: 'JVBERi0=', mime: 'application/pdf', filename: 'vector-studio.pdf', encoding: 'base64' });
    renderTopBar();
    fireEvent.click(screen.getByRole('button', { name: 'Download SVG' }));
    await waitFor(() => expect(writeBinary).toHaveBeenCalled());
    const filters = (chooseSavePath.mock.calls[0][0] as unknown as { filters: Array<{ name: string }> }).filters;
    expect(filters[0].name).toContain('SVG');
    expect(filters).toHaveLength(16);
    expect(filters[filters.length - 1].name).toBe('All files');
    expect(exportFile.mock.calls[0][1]).toBe('pdf');
    expect(writeBinary.mock.calls[0][0]).toBe('C:/art/poster.pdf');
  });

  it('never saves an extension-less file when the dialog path has no extension', async () => {
    const chooseSavePath = vi.fn(async (..._args: unknown[]) => ({ canceled: false, filePath: 'C:/art/poster' }));
    const writeBinary = vi.fn(async (..._args: unknown[]) => 'C:/art/poster.svg');
    (window as unknown as { desktopApi?: unknown }).desktopApi = { saveBinary, chooseSavePath, writeBinary };
    exportFile.mockResolvedValue({ content: '<svg/>', mime: 'image/svg+xml', filename: 'vector-studio.svg' });
    renderTopBar();
    fireEvent.click(screen.getByRole('button', { name: 'Download SVG' }));
    await waitFor(() => expect(writeBinary).toHaveBeenCalled());
    expect(writeBinary.mock.calls[0][0]).toBe('C:/art/poster.svg');
  });

  it('stays quiet when the dialog is canceled', async () => {
    const chooseSavePath = vi.fn(async (..._args: unknown[]) => ({ canceled: true }));
    const writeBinary = vi.fn(async (..._args: unknown[]) => 'x');
    (window as unknown as { desktopApi?: unknown }).desktopApi = { saveBinary, chooseSavePath, writeBinary };
    exportFile.mockResolvedValue({ content: '<svg/>', mime: 'image/svg+xml', filename: 'vector-studio.svg' });
    renderTopBar();
    fireEvent.click(screen.getByRole('button', { name: 'Download SVG' }));
    await waitFor(() => expect(chooseSavePath).toHaveBeenCalled());
    expect(writeBinary).not.toHaveBeenCalled();
    expect(exportFile).not.toHaveBeenCalled();
    expect(useStudio.getState().notifications.some((n) => n.message.includes('saved'))).toBe(false);
  });

  it('offers every format from Download SVG', async () => {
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
