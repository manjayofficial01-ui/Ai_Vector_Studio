import { afterEach, describe, expect, it, vi } from 'vitest';
import { api } from '../api/client';

describe('API authentication', () => {
  afterEach(() => {
    delete (window as unknown as { desktopApi?: unknown }).desktopApi;
    delete (window as unknown as { __VECTOR_STUDIO_TOKEN__?: string }).__VECTOR_STUDIO_TOKEN__;
    vi.restoreAllMocks();
  });

  it('sends the per-launch desktop token on REST calls', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => [],
    });
    vi.stubGlobal('fetch', fetchMock);
    (window as unknown as { desktopApi?: unknown }).desktopApi = { token: 'launch-token' };

    await api.listProviders();

    const init = fetchMock.mock.calls[0][1] as RequestInit;
    expect((init.headers as Record<string, string>).Authorization).toBe('Bearer launch-token');
  });

  it('carries the token when fetching image bytes for the preview', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      blob: async () => new Blob(['x']),
    });
    vi.stubGlobal('fetch', fetchMock);
    (window as unknown as { desktopApi?: unknown }).desktopApi = { token: 'launch-token' };

    await api.imageBlob('img_123');

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe('/api/v1/images/img_123/file');
    expect((init.headers as Record<string, string>).Authorization).toBe('Bearer launch-token');
  });

  it('fails image loads loudly instead of showing a broken preview', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false, status: 401 }));
    await expect(api.imageBlob('img_123')).rejects.toThrow('Could not load the original image');
  });
});
