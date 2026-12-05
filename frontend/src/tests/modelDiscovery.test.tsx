import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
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

  it('reuses the stored key when testing a saved provider', async () => {
    const calls: Array<{ url: string; body: Record<string, unknown> | null }> = [];
    const saved = {
      id: 'prov-saved',
      name: 'Saved provider',
      type: 'openai-compatible',
      base_url: 'https://api.example.com/v1',
      model_id: 'model-a',
      api_key_masked: 'sk-…abc',
      api_key_env: 'MY_API_KEY',
      timeout_seconds: 120,
      system_prompt: null,
      preprocessing_profile: 'aspect',
      extra: {},
      capabilities: {
        image_input: true, streaming: true, context_window: 1000, max_output_tokens: 1000,
        max_image_edge: 1024, max_images: 1, temperature: true, assistant_prefill: false,
        continuation: true, structured_output: true, seed: false, native_svg: false, mock: false,
      },
      created_at: '',
      updated_at: '',
    };
    useStudio.setState({ providers: [saved] });

    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const body = init?.body ? JSON.parse(String(init.body)) : null;
      calls.push({ url, body });
      if (url.endsWith('/providers/test')) return jsonResponse({ ok: true, message: 'connected' });
      if (url.endsWith('/providers')) return jsonResponse([saved]);
      return jsonResponse([]);
    }));

    render(<SettingsDialog open onClose={() => undefined} />);
    fireEvent.click(await waitFor(() => screen.getByText('Saved provider')));

    // The env reference is visible; the raw secret is never sent or rendered.
    expect(screen.getByText('from MY_API_KEY')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: /Test connection/i }));

    await waitFor(() => {
      expect(calls.some((call) => call.url.endsWith('/providers/test'))).toBe(true);
    });
    const testCall = calls.find((call) => call.url.endsWith('/providers/test'));
    expect(testCall?.body?.provider_id).toBe('prov-saved');
    expect(testCall?.body?.api_key).toBeUndefined();
  });

  it('supports local-tracer and selects aspect preprocessing for vision providers', () => {
    render(<SettingsDialog open onClose={() => undefined} />);

    const typeSelect = screen.getByRole('combobox', { name: /provider type/i }) as HTMLSelectElement;
    expect(Array.from(typeSelect.options).some((opt) => opt.value === 'local-tracer')).toBe(true);

    fireEvent.change(typeSelect, { target: { value: 'openai-compatible' } });
    const profileSelect = screen.getByRole('combobox', { name: /preprocessing profile/i }) as HTMLSelectElement;
    expect(profileSelect.value).toBe('aspect');
  });

  it('prefills the local-model base URL and detects loopback runtimes', async () => {
    const calls: string[] = [];

    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      calls.push(url);
      if (url.endsWith('/providers/local-runtimes')) {
        return jsonResponse({
          ok: true,
          runtimes: [
            {
              kind: 'ollama',
              base_url: 'http://127.0.0.1:11434',
              models: [{ id: 'qwen2.5-7b', display_name: null, modality: null, owned_by: null }],
              latency_ms: 15,
            },
          ],
          message: '1 local runtime(s) found: ollama (1 models)',
          scanned: ['127.0.0.1:11434'],
        });
      }
      if (url.endsWith('/providers/discover-models')) {
        return jsonResponse({ ok: true, models: [], message: '0 models available', latency_ms: 5 });
      }
      return jsonResponse([]);
    }));

    render(<SettingsDialog open onClose={() => undefined} />);

    const typeSelect = screen.getByRole('combobox', { name: /provider type/i }) as HTMLSelectElement;
    expect(Array.from(typeSelect.options).some((opt) => opt.value === 'local-model')).toBe(true);

    fireEvent.change(typeSelect, { target: { value: 'local-model' } });

    // Choosing the type pre-fills the Ollama default base URL.
    const baseInput = screen.getByPlaceholderText('http://127.0.0.1:11434/v1') as HTMLInputElement;
    expect(baseInput.value).toBe('http://127.0.0.1:11434/v1');

    fireEvent.click(screen.getByRole('button', { name: /detect local ai runtimes/i }));

    await waitFor(() => {
      expect(calls.some((url) => url.endsWith('/providers/local-runtimes'))).toBe(true);
    });
    await waitFor(() => {
      expect((document.querySelector('#provider-model-options option') as HTMLOptionElement | null)?.value).toBe(
        'qwen2.5-7b',
      );
    });

    const scanCall = calls.find((url) => url.endsWith('/providers/local-runtimes'));
    expect(scanCall).toBeTruthy();
    // The scan targets the server's own loopback; no user-supplied host is sent.
    expect(scanCall).not.toContain('ports=');
  });
});
