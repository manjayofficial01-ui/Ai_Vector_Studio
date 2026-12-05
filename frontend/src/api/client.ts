import type {
  Capabilities,
  Generation,
  GenerationSettings,
  HeadRenderResult,
  HeadRig,
  ImageRecord,
  LocalRuntimeScanResult,
  ModelDiscoveryResult,
  Project,
  Provider,
  PublicConfig,
  SceneTree,
  TransformMetadata,
  ValidationResult,
} from '../types';

const BASE = '/api/v1';

/** The desktop bridge supplies a per-launch token; hosted pages may inject one. */
export function apiToken(): string | undefined {
  if (typeof window === 'undefined') return undefined;
  const bridge = (window as unknown as { desktopApi?: { token?: string } }).desktopApi;
  const injected = (window as unknown as { __VECTOR_STUDIO_TOKEN__?: string }).__VECTOR_STUDIO_TOKEN__;
  return bridge?.token || injected || undefined;
}

export class ApiError extends Error {
  constructor(message: string, readonly status: number, readonly details?: unknown) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${BASE}${path}`, {
    ...init,
    headers: {
      ...(init?.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
      ...(apiToken() ? { Authorization: `Bearer ${apiToken()}` } : {}),
      ...init?.headers,
    },
  });
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    let details: unknown;
    try {
      const payload = await response.json();
      message = payload?.error?.message ?? message;
      details = payload?.error?.details;
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(message, response.status, details);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

const json = (method: string) => (body?: unknown): RequestInit => ({
  method,
  body: body === undefined ? undefined : JSON.stringify(body),
});

export const api = {
  publicConfig: () => request<PublicConfig>('/config/public'),
  providerTypes: () => request<string[]>('/provider-types'),

  listProviders: () => request<Provider[]>('/providers'),
  createProvider: (body: Partial<Provider> & { name: string; type: string }) =>
    request<Provider>('/providers', { method: 'POST', body: JSON.stringify(body) }),
  // The raw key is only ever written, never returned to the browser.
  updateProvider: (id: string, body: Partial<Provider> & { api_key?: string }) =>
    request<Provider>(`/providers/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  deleteProvider: (id: string) => request<{ deleted: boolean }>(`/providers/${id}`, { method: 'DELETE' }),
  discoverModels: (body: Record<string, unknown>) =>
    request<ModelDiscoveryResult>('/providers/discover-models', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  testProvider: (body: Record<string, unknown>) =>
    request<{ ok: boolean; message: string; capabilities?: Capabilities; latency_ms?: number }>(
      '/providers/test',
      { method: 'POST', body: JSON.stringify(body) },
    ),
  scanLocalRuntimes: (ports?: string) =>
    request<LocalRuntimeScanResult>(
      `/providers/local-runtimes${ports ? `?ports=${encodeURIComponent(ports)}` : ''}`,
    ),

  listProjects: () => request<Project[]>('/projects'),
  createProject: (title: string) => request<Project>('/projects', json('POST')({ title })),
  renameProject: (id: string, title: string) =>
    request<Project>(`/projects/${id}`, json('PATCH')({ title })),
  getProject: (id: string) => request<Project & { images: ImageRecord[]; generations: Generation[] }>(`/projects/${id}`),

  uploadImage: (projectId: string, file: File) => {
    const form = new FormData();
    form.append('project_id', projectId);
    form.append('file', file);
    return request<ImageRecord>('/images', { method: 'POST', body: form });
  },
  preprocess: (imageId: string, profile: string) =>
    request<{ metadata: TransformMetadata; previewDataUrl: string }>(
      `/images/${imageId}/preprocess?profile=${encodeURIComponent(profile)}`,
      json('POST')(),
    ),

  createGeneration: (body: {
    project_id: string;
    image_id: string;
    provider_id: string;
    settings: GenerationSettings;
  }) => request<Generation>('/generations', json('POST')(body)),
  getGeneration: (id: string) => request<Generation>(`/generations/${id}`),
  saveSvg: (id: string, svg: string, label = 'manual-edit') =>
    request<{ svg: string }>('/generations/' + id + '/svg', {
      method: 'PATCH',
      body: JSON.stringify({ svg, label }),
    }),
  listRevisions: (id: string) =>
    request<Array<{ id: string; label: string; createdAt: string }>>(
      `/generations/${id}/revisions`,
    ),
  restoreRevision: (id: string, revisionId: string) =>
    request<{ svg: string }>(`/generations/${id}/revisions/${revisionId}/restore`, {
      method: 'POST',
    }),
  listGenerations: (projectId?: string) =>
    request<Generation[]>(`/generations${projectId ? `?project_id=${projectId}` : ''}`),
  getReplay: (id: string) =>
    request<{ frames: Array<{ seq: number; ts: string; offset: number; delta: string; take: number }>; totalChars: number; frameCount: number }>(
      `/generations/${id}/replay`,
    ),
  cancelGeneration: (id: string) => request<{ cancelled: boolean }>(`/generations/${id}/cancel`, json('POST')()),
  resumeGeneration: (id: string, lastValidSvg?: string) =>
    request<Generation>(`/generations/${id}/resume`, json('POST')({ last_valid_svg: lastValidSvg })),

  validate: (svg: string, repair = false) =>
    request<ValidationResult>('/svg/validate', json('POST')({ svg, repair })),
  repair: (svg: string) => request<ValidationResult>('/svg/repair', json('POST')({ svg, repair: true })),
  optimize: (svg: string, preset: 'preserve' | 'balanced' | 'minimize') =>
    request<{ svg: string; original_bytes: number; optimized_bytes: number; changes: string[] }>(
      '/svg/optimize',
      json('POST')({ svg, preset }),
    ),
  layers: (svg: string) => request<SceneTree>('/svg/layers', json('POST')({ svg })),
  compare: (original: string, rendered: string) =>
    request<{ metrics: Record<string, number>; notes: string[] }>(
      '/svg/compare',
      json('POST')({ original_data_url: original, rendered_data_url: rendered }),
    ),
  head: {
    defaultRig: () => request<HeadRig>('/head/default'),
    render: (rig: HeadRig) =>
      request<HeadRenderResult>('/head/render', json('POST')({ rig })),
  },
  imageBlob: (imageId: string) =>
    fetch(`${BASE}/images/${encodeURIComponent(imageId)}/file`, {
      headers: apiToken() ? { Authorization: `Bearer ${apiToken()}` } : {},
    }).then(async (response) => {
      if (!response.ok) throw new ApiError('Could not load the original image', response.status);
      return response.blob();
    }),
  exportFile: (
    svg: string,
    format: string,
    project?: Record<string, unknown>,
    generationId?: string | null,
    bleedMm?: number,
  ) =>
    request<{ content: string; mime: string; filename: string; encoding?: 'base64' }>(
      '/export',
      json('POST')({
        svg,
        format,
        project,
        generation_id: generationId ?? undefined,
        bleed_mm: bleedMm ?? undefined,
      }),
    ),
};
