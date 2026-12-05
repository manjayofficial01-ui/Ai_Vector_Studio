import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen, waitFor } from '@testing-library/react';
import { ComparePane } from '../components/ComparePane';
import { useStudio } from '../store/useStudio';

const imageBlob = vi.fn(async (..._args: unknown[]) => new Blob(['original-bytes'], { type: 'image/png' }));
vi.mock('../api/client', () => ({
  api: {
    imageBlob: (...args: unknown[]) => imageBlob(...args),
    compare: vi.fn(async () => ({ metrics: {}, notes: [] })),
  },
}));

const SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect id="a" fill="#ff0000"/></svg>';

beforeEach(() => {
  imageBlob.mockClear();
  vi.stubGlobal('URL', Object.assign(Object.create(URL), {
    createObjectURL: vi.fn(() => 'blob:original-preview'),
    revokeObjectURL: vi.fn(),
  }));
  useStudio.setState({
    finalSvg: SVG,
    previewSvg: undefined,
    image: {
      id: 'img_1',
      project_id: 'prj_1',
      filename: 'source.png',
      mime: 'image/png',
      size: 128,
      width: 64,
      height: 64,
      created_at: '',
    },
  });
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe('compare pane original raster', () => {
  it('loads the original through the authorized blob fetch, not a bare API URL', async () => {
    render(<ComparePane />);
    // The bytes must be fetched with the API token (desktop rejects header-less
    // requests) and the <img> gets the resulting blob: URL.
    await waitFor(() => expect(imageBlob).toHaveBeenCalledWith('img_1'));
    const image = await waitFor(() => screen.getByAltText('Original raster'));
    await waitFor(() => expect(image.getAttribute('src')).toBe('blob:original-preview'));
  });

  it('never points the preview at the raw API path', async () => {
    render(<ComparePane />);
    await waitFor(() => expect(imageBlob).toHaveBeenCalled());
    const image = await waitFor(() => screen.getByAltText('Original raster'));
    expect(image.getAttribute('src') ?? '').not.toContain('/api/v1/images');
  });
});