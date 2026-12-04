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
  geometry: {
    elements: 8,
    groups: 1,
    paths: 1,
    nodes: 12,
    primitives: 2,
    text: 0,
    path_commands: 3,
    viewbox: '0 0 512 512',
    viewbox_consistent: true,
    overlap_index: 1.14,
    stacked_pairs: 2,
    stacking: 'stacked',
  },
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
    mean_delta_e_2000: 9.7,
    max_delta_e_2000: 24.1,
    divergence: null,
  },
  output: null,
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

describe('vectorization controls', () => {
  it('defaults to neutral so pre-existing output is unchanged', () => {
    expect(DEFAULT_SETTINGS.shape_density).toBeNull();
    expect(DEFAULT_SETTINGS.color_variety).toBeNull();
    expect(DEFAULT_SETTINGS.curve_policy).toBe('auto');
    expect(DEFAULT_SETTINGS.line_fit_tolerance).toBeNull();
    expect(DEFAULT_SETTINGS.seam_fill).toBe(true);
    expect(DEFAULT_SETTINGS.shape_stacking).toBe('auto');
    expect(DEFAULT_SETTINGS.group_by).toBe('none');
    expect(DEFAULT_SETTINGS.output_mode).toBe('color');
    expect(DEFAULT_SETTINGS.snap_to_axis).toBe(false);
    expect(DEFAULT_SETTINGS.target_palette).toBeNull();
    expect(DEFAULT_SETTINGS.palette_tolerance).toBe(1);
    expect(DEFAULT_SETTINGS.palette_remap).toBeNull();
  });

  it('threads density, curve policy and output mode into settings', () => {
    render(<LeftSidebar onFile={() => undefined} onVectorize={() => undefined} onStop={() => undefined} onResume={() => undefined} />);
    fireEvent.click(screen.getByText('Advanced settings'));

    const density = screen.getByLabelText('Shape density') as HTMLSelectElement;
    expect(density.value).toBe('');
    fireEvent.change(density, { target: { value: '12' } });
    expect(useStudio.getState().settings.shape_density).toBe(12);

    const variety = screen.getByLabelText('Colour variety') as HTMLSelectElement;
    fireEvent.change(variety, { target: { value: '3' } });
    expect(useStudio.getState().settings.color_variety).toBe(3);

    const curve = screen.getByLabelText('Curve policy') as HTMLSelectElement;
    fireEvent.change(curve, { target: { value: 'polygon' } });
    expect(useStudio.getState().settings.curve_policy).toBe('polygon');

    const tolerance = screen.getByLabelText('Line fit tolerance') as HTMLSelectElement;
    fireEvent.change(tolerance, { target: { value: '0.3' } });
    expect(useStudio.getState().settings.line_fit_tolerance).toBe(0.3);

    const outputMode = screen.getByLabelText('Output mode') as HTMLSelectElement;
    fireEvent.change(outputMode, { target: { value: 'grayscale' } });
    expect(useStudio.getState().settings.output_mode).toBe('grayscale');

    fireEvent.click(screen.getByLabelText('Snap edges to axes'));
    expect(useStudio.getState().settings.snap_to_axis).toBe(true);

    const stacking = screen.getByLabelText('Shape stacking') as HTMLSelectElement;
    fireEvent.change(stacking, { target: { value: 'cutouts' } });
    expect(useStudio.getState().settings.shape_stacking).toBe('cutouts');
  });

  it('only commits a brand palette once two valid hex colours are typed', () => {
    render(<LeftSidebar onFile={() => undefined} onVectorize={() => undefined} onStop={() => undefined} onResume={() => undefined} />);
    fireEvent.click(screen.getByText('Advanced settings'));

    const input = screen.getByLabelText('Brand palette') as HTMLInputElement;
    fireEvent.change(input, { target: { value: '#1a73e8' } });
    expect(useStudio.getState().settings.target_palette).toBeNull();

    fireEvent.change(input, { target: { value: '#1a73e8, #e8453c' } });
    expect(useStudio.getState().settings.target_palette).toEqual(['#1a73e8', '#e8453c']);

    fireEvent.change(input, { target: { value: 'not-a-colour' } });
    expect(useStudio.getState().settings.target_palette).toBeNull();
  });

  it('reveals the B&W threshold only in monochrome mode', () => {
    render(<LeftSidebar onFile={() => undefined} onVectorize={() => undefined} onStop={() => undefined} onResume={() => undefined} />);
    fireEvent.click(screen.getByText('Advanced settings'));

    expect(screen.queryByLabelText('Monochrome threshold')).toBeNull();
    fireEvent.change(screen.getByLabelText('Output mode'), { target: { value: 'monochrome' } });
    expect(screen.getByLabelText('Monochrome threshold')).toBeTruthy();

    fireEvent.change(screen.getByLabelText('Monochrome threshold'), { target: { value: '0.7' } });
    expect(useStudio.getState().settings.monochrome_threshold).toBe(0.7);
  });

  it('renders stacking, viewbox and ΔE2000 in the certificate panel', () => {
    useStudio.getState().setCertificate(CERTIFICATE);
    render(<RightSidebar />);
    expect(screen.getByText('stacked · 1.14×')).toBeTruthy();
    expect(screen.getByText('0 0 512 512')).toBeTruthy();
    expect(screen.getByText('9.70')).toBeTruthy();
  });
});
