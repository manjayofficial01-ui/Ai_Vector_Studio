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
});
