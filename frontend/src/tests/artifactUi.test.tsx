import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { LeftSidebar } from '../components/LeftSidebar';
import { RightSidebar } from '../components/RightSidebar';
import { api } from '../api/client';
import { DEFAULT_SETTINGS, useStudio } from '../store/useStudio';
import type { ArtifactCertificate, StudioEvent } from '../types';

const CERTIFICATE: ArtifactCertificate = {
  schema: 'vector-studio/artifact/1',
  size_bytes: 1234,
  colors: {
    actual: 4,
    opaque: 3,
    translucent: 1,
    palette: [
      { hex: '#ff0000', uses: 2, roles: ['fill'] },
      { hex: '#0000ff', uses: 1, roles: ['stroke'], translucent: true },
    ],
    unresolvable_paints: 0,
    policy: 'counts-translucent',
  },
  geometry: { elements: 8, groups: 1, paths: 1, nodes: 12, primitives: 2, text: 0, path_commands: 3 },
  effects: { gradients: 1, stops: 2, masks: 0, clip_paths: 0, patterns: 0, filters: 0, translucent_elements: 1, paint_servers_used: 1 },
  vector: { true_vector: true, raster_images: 0, embedded_data: 0 },
  optimization: { preset: 'balanced', before_nodes: 14, after_nodes: 12, before_bytes: 900, after_bytes: 800, changes: [] },
  palette: {
    requested: 3,
    mode: 'max',
    before: 6,
    after: 3,
    before_opaque: 6,
    after_opaque: 3,
    merged: [],
    collapsed_gradients: 1,
    redundant_boundaries: 0,
    mean_delta_e: 12.4,
    max_delta_e: 30.2,
    divergence: null,
  },
  fidelity: { method: 'palette-cie76', palette_delta_e_mean: 8.1, reference_colors: 4, note: 'descriptive only' },
  warnings: [],
};

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  useStudio.setState({ settings: DEFAULT_SETTINGS, certificate: null, generation: null });
});

describe('artifact contract controls', () => {
  it('defaults preserve existing output and accessibility', () => {
    expect(DEFAULT_SETTINGS.color_mode).toBe('unlimited');
    expect(DEFAULT_SETTINGS.color_count).toBeNull();
    expect(DEFAULT_SETTINGS.optimize_preset).toBe('none');
    expect(DEFAULT_SETTINGS.accessible).toBe(true);
  });

  it('exposes colour count and optimisation controls in advanced settings', () => {
    render(<LeftSidebar onFile={() => undefined} onVectorize={() => undefined} onStop={() => undefined} onResume={() => undefined} />);
    fireEvent.click(screen.getByText('Advanced settings'));

    const mode = screen.getByLabelText('Colour count mode') as HTMLSelectElement;
    expect(mode.value).toBe('unlimited');
    fireEvent.change(mode, { target: { value: 'max' } });
    expect(useStudio.getState().settings.color_mode).toBe('max');
    expect(useStudio.getState().settings.color_count).toBe(8);

    fireEvent.click(screen.getByLabelText('4 colours'));
    expect(useStudio.getState().settings.color_count).toBe(4);
    fireEvent.click(screen.getByLabelText('Count transparency separately'));
    expect(useStudio.getState().settings.count_transparency).toBe(true);

    const preset = screen.getByLabelText('Optimisation preset') as HTMLSelectElement;
    fireEvent.change(preset, { target: { value: 'balanced' } });
    expect(useStudio.getState().settings.optimize_preset).toBe('balanced');
  });

  it('captures a certificate from the metrics event and clears it on reset', () => {
    const event: StudioEvent = {
      jobId: 'gen-1',
      seq: 1,
      ts: '2026-01-01T00:00:00Z',
      type: 'generation.metrics',
      data: { certificate: CERTIFICATE },
    };
    useStudio.getState().addEvent(event);
    expect(useStudio.getState().certificate?.schema).toBe('vector-studio/artifact/1');
    useStudio.getState().resetGeneration();
    expect(useStudio.getState().certificate).toBeNull();
  });

  it('invalidates the certificate when the published SVG is edited', () => {
    useStudio.getState().setCertificate(CERTIFICATE);
    useStudio.getState().setFinalSvg('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"><rect width="1" height="1" fill="#ff0000"/></svg>');
    expect(useStudio.getState().certificate).toBeNull();
  });

  it('renders measured properties in the certificate panel', () => {
    useStudio.getState().setCertificate(CERTIFICATE);
    render(<RightSidebar />);
    expect(screen.getByText('Artifact certificate')).toBeTruthy();
    expect(screen.getByText('4 · 3 opaque')).toBeTruthy();
    expect(screen.getByText('12.4')).toBeTruthy();
    expect(screen.getByTitle(/#ff0000/)).toBeTruthy();
  });

  it('sends the generation id so export provenance is server-authored', async () => {
    const bodies: string[] = [];
    vi.stubGlobal('fetch', vi.fn(async (_url: string, init: RequestInit) => {
      bodies.push(String(init.body));
      return {
        ok: true,
        status: 200,
        json: async () => ({ content: '<svg/>', mime: 'image/svg+xml', filename: 'x.svg' }),
      };
    }));

    await api.exportFile('<svg/>', 'svg', undefined, 'gen-42');
    expect(JSON.parse(bodies[0])).toMatchObject({ generation_id: 'gen-42', format: 'svg' });

    await api.exportFile('<svg/>', 'raw');
    expect(JSON.parse(bodies[1]).generation_id).toBeUndefined();
  });
});
