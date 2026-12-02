import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { SettingsDialog } from '../components/SettingsDialog';
import { useStudio } from '../store/useStudio';

function jsonResponse(body: unknown, status = 200) {
  return {
    ok: status < 400,
    status,
    json: async () => body,
  } as Response;
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  useStudio.setState({ providers: [], generation: null });
});

describe('model discovery in settings', () => {
  it('fetches the catalogue once a base URL is entered', async () => {
    const calls: Array<{ url: string; body: Record<string, unknown> | null }> = [];

    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const body = init?.body ? JSON.parse(String(init.body)) : null;
      calls.push({ url, body });

      if (url.endsWith('/providers/discover-models')) {
        return jsonResponse({
          ok: true,
          models: [
            { id: 'qwen-max', display_name: null, modality: 'chat', owned_by: null },
            { id: 'gpt-4o-mini', display_name: null, modality: null, owned_by: 'openai' },
          ],
          message: '2 models available',
          latency_ms: 12,
        });
      }
      return jsonResponse([]);
    }));

    render(<SettingsDialog open onClose={() => undefined} />);

    fireEvent.change(screen.getByRole('combobox', { name: /provider type/i }), {
      target: { value: 'openai-compatible' },
    });
    fireEvent.change(screen.getByPlaceholderText('https://api.example.com/v1'), {
      target: { value: 'https://api.example.com/v1' },
    });

    await waitFor(
      () => expect(document.querySelectorAll('#provider-model-options option').length).toBe(2),
      { timeout: 4000 },
    );

    const ids = Array.from(document.querySelectorAll('#provider-model-options option')).map(
      (option) => (option as HTMLOptionElement).value,
    );
    expect(ids).toEqual(['qwen-max', 'gpt-4o-mini']);
    expect(screen.getByText('2 available')).toBeTruthy();

    const discovery = calls.find((call) => call.url.endsWith('/providers/discover-models'));
    expect(discovery?.body?.base_url).toBe('https://api.example.com/v1');
    // A blank key must not be sent as an empty credential.
    expect(discovery?.body?.api_key).toBeUndefined();
  });

  it('surfaces a discovery failure without hiding manual entry', async () => {
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL) => {
      if (String(input).endsWith('/providers/discover-models')) {
        return jsonResponse({ ok: false, models: [], message: 'Model catalogue returned HTTP 401: bad key', latency_ms: 8 });
      }
      return jsonResponse([]);
    }));

    render(<SettingsDialog open onClose={() => undefined} />);

    fireEvent.change(screen.getByRole('combobox', { name: /provider type/i }), {
      target: { value: 'openai-compatible' },
    });
    fireEvent.change(screen.getByPlaceholderText('https://api.example.com/v1'), {
      target: { value: 'https://api.example.com/v1' },
    });

    await waitFor(
      () => expect(screen.getByText(/HTTP 401/)).toBeTruthy(),
      { timeout: 4000 },
    );

    // The identifier stays a free-text field so an endpoint without /models is usable.
    const field = screen.getByPlaceholderText('model-id') as HTMLInputElement;
    fireEvent.change(field, { target: { value: 'manual-model' } });
    expect(field.value).toBe('manual-model');
  });

  it('does not probe a mock provider', async () => {
    const fetchMock = vi.fn(async () => jsonResponse([]));
    vi.stubGlobal('fetch', fetchMock);

    render(<SettingsDialog open onClose={() => undefined} />);

    fireEvent.change(screen.getByPlaceholderText('https://api.example.com/v1'), {
      target: { value: 'https://api.example.com/v1' },
    });

    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 1200));
    });

    const probed = fetchMock.mock.calls.some((call) =>
      String((call as unknown[])[0]).endsWith('/providers/discover-models'),
    );
    expect(probed).toBe(false);
    expect(screen.getByRole('button', { name: 'Fetch model list' })).toBeTruthy();
  });
});
