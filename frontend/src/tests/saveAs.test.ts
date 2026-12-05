import { describe, expect, it, vi } from 'vitest';
import { dialogFilters, extensionFor, formatFromPath, saveExport, SAVE_TYPES } from '../engines/saveAs';

vi.mock('../api/client', () => ({
  api: {
    exportFile: vi.fn(async () => ({
      content: '<svg/>',
      mime: 'image/svg+xml',
      filename: 'vector-studio.svg',
    })),
  },
}));

// Build Windows paths without literal backslashes in source.
const BS = String.fromCharCode(92);
const winPath = (...parts: string[]): string => parts.join(BS);

describe('save dialog format mapping', () => {
  it('lists every format with the requested one first and All files last', () => {
    const filters = dialogFilters('png');
    expect(filters).toHaveLength(SAVE_TYPES.length + 1);
    expect(filters[0].name).toContain('PNG');
    expect(filters[0].extensions).toEqual(['png']);
    expect(filters[filters.length - 1]).toEqual({ name: 'All files', extensions: ['*'] });
  });

  it('offers all the export extensions in one dialog', () => {
    const extensions = dialogFilters('svg')
      .flatMap((filter) => filter.extensions)
      .filter((extension) => extension !== '*');
    for (const wanted of ['svg', 'svgz', 'pdf', 'eps', 'dxf', 'ase', 'png', 'jpg', 'webp', 'tiff', 'psd', 'ico', 'txt', 'json']) {
      expect(extensions).toContain(wanted);
    }
  });

  it('resolves the format from the path the user saved', () => {
    expect(formatFromPath(winPath('C:', 'art', 'poster.psd'), 'svg')).toBe('psd');
    expect(formatFromPath(winPath('C:', 'art', 'poster.TIF'), 'svg')).toBe('tiff');
    expect(formatFromPath('/home/me/poster.jpeg', 'svg')).toBe('jpeg');
    expect(formatFromPath('/home/me/notes.txt', 'svg')).toBe('raw');
    expect(formatFromPath('/home/me/project.json', 'png')).toBe('project');
  });

  it('keeps the requested SVG profile when the extension stays .svg', () => {
    expect(formatFromPath(winPath('C:', 'art', 'poster.svg'), 'svg-compact')).toBe('svg-compact');
    expect(formatFromPath(winPath('C:', 'art', 'poster.svg'), 'svg')).toBe('svg');
  });

  it('returns null for unknown or missing extensions', () => {
    expect(formatFromPath(winPath('C:', 'art', 'poster.unknown'), 'svg')).toBeNull();
    expect(formatFromPath(winPath('C:', 'art', 'poster'), 'svg')).toBeNull();
  });

  it('reports only the file name for Windows paths on the legacy fallback', async () => {
    (window as unknown as { desktopApi?: unknown }).desktopApi = {
      saveBinary: async () => winPath('C:', 'art', 'sunrise-logo.svg'),
    };
    const outcome = await saveExport('<svg xmlns="http://www.w3.org/2000/svg"/>', 'svg', 'sunrise-logo');
    expect(outcome.filename).toBe('sunrise-logo.svg');
    delete (window as unknown as { desktopApi?: unknown }).desktopApi;
  });

  it('treats a canceled legacy save as canceled, not saved', async () => {
    (window as unknown as { desktopApi?: unknown }).desktopApi = {
      saveBinary: async () => null,
    };
    const outcome = await saveExport('<svg xmlns="http://www.w3.org/2000/svg"/>', 'svg', 'sunrise-logo');
    expect(outcome.canceled).toBe(true);
    delete (window as unknown as { desktopApi?: unknown }).desktopApi;
  });

  it('maps every format to a stable extension', () => {
    expect(extensionFor('svg-browser')).toBe('svg');
    expect(extensionFor('jpeg')).toBe('jpg');
    expect(extensionFor('raw')).toBe('txt');
    expect(extensionFor('project')).toBe('json');
  });
});