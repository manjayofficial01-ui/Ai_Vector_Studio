import { describe, expect, it } from 'vitest';
import { dialogFilters, extensionFor, formatFromPath, SAVE_TYPES } from '../engines/saveAs';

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
    expect(formatFromPath('C:\\art\\poster.psd', 'svg')).toBe('psd');
    expect(formatFromPath('C:\\art\\poster.TIF', 'svg')).toBe('tiff');
    expect(formatFromPath('/home/me/poster.jpeg', 'svg')).toBe('jpeg');
    expect(formatFromPath('/home/me/notes.txt', 'svg')).toBe('raw');
    expect(formatFromPath('/home/me/project.json', 'png')).toBe('project');
  });

  it('keeps the requested SVG profile when the extension stays .svg', () => {
    expect(formatFromPath('C:\\art\\poster.svg', 'svg-compact')).toBe('svg-compact');
    expect(formatFromPath('C:\\art\\poster.svg', 'svg')).toBe('svg');
  });

  it('returns null for unknown or missing extensions', () => {
    expect(formatFromPath('C:\\art\\poster.unknown', 'svg')).toBeNull();
    expect(formatFromPath('C:\\art\\poster', 'svg')).toBeNull();
  });

  it('maps every format to a stable extension', () => {
    expect(extensionFor('svg-browser')).toBe('svg');
    expect(extensionFor('jpeg')).toBe('jpg');
    expect(extensionFor('raw')).toBe('txt');
    expect(extensionFor('project')).toBe('json');
  });
});