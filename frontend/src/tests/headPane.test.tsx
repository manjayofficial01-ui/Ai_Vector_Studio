import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { HeadPane } from '../components/HeadPane';
import { api } from '../api/client';
import { useStudio } from '../store/useStudio';
import type { ArtifactCertificate, HeadRenderResult, HeadRig } from '../types';

const rig = {
  schemaVersion: '1.0.0',
  rigId: 'canonical_adult_hybrid_v1',
  units: 'normalized_sphere_radius_R',
  camera: {
    projectionMode: 'perspective',
    focalLengthMm: 85,
    distanceOverRadius: 14,
    viewport: { width: 1000, height: 1000, cx: 500, cy: 460, scalePxPerR: 240 },
  },
  pose: { eulerDeg: { yaw: -28, pitch: -6, roll: 3.5 }, lightDirection: [0.58, 0.65, 0.49] },
  loomisScaffold: { jawDropDeg: 0 },
  proportions: {
    preset: 'realistic_canon',
    styleMultipliers: { jawBezierTension: 0.55, caricatureExaggerationK: 1 },
  },
  demographicMorphs: { ageYears: 28, sexDimorphism: 0 },
  expressionFACS: {},
  landmarks3D: [],
  reillySplines: [],
  snappingConstraints: {},
  goldenRatioOverlay: { enabled: false, mode: 'aesthetic_caliper_only', showDecagonMask: false },
} as unknown as HeadRig;

const certificate = {
  colors: { actual: 4, opaque: 4, translucent: 0, palette: [], unresolvable_paints: 0, policy: 'counts-opaque' },
  geometry: { elements: 12, groups: 3, paths: 7, nodes: 12, primitives: 36, text: 0, path_commands: 40 },
  vector: { true_vector: true, raster_images: 0, embedded_data: 0 },
  warnings: [],
} as unknown as ArtifactCertificate;

const output: HeadRenderResult = {
  svg: '<svg xmlns="http://www.w3.org/2000/svg" id="node-svg-1" role="img" aria-label="Parametric head" />',
  digest: 'sha256:test-digest',
  geometry: { landmarkCount: 36, splineCount: 6 },
  certificate,
  warnings: [],
};

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  useStudio.setState({ headRig: null, finalSvg: '', certificate: null });
});

describe('parametric head pane', () => {
  it('loads the canonical rig, renders it and publishes the measured certificate', async () => {
    const defaultRig = vi.spyOn(api.head, 'defaultRig').mockResolvedValue(rig);
    const renderHead = vi.spyOn(api.head, 'render').mockResolvedValue(output);
    render(<HeadPane />);

    const yaw = await screen.findByRole('slider', { name: /Yaw/i });
    expect(defaultRig).toHaveBeenCalledTimes(1);
    fireEvent.change(yaw, { target: { value: '20' } });
    fireEvent.click(screen.getByRole('button', { name: 'Render head' }));

    await waitFor(() => expect(renderHead).toHaveBeenCalledTimes(1));
    expect(renderHead.mock.calls[0][0].pose.eulerDeg.yaw).toBe(20);
    // The preview's XML serializer drops the space before "/>"; counts and
    // element identity are unchanged, so compare on that normalised form.
    const normalise = (svg: string) => svg.replace(/\s*\/>/g, '/>');
    await waitFor(() => expect(normalise(useStudio.getState().finalSvg)).toBe(normalise(output.svg)));
    expect(useStudio.getState().certificate).toBe(certificate);
    expect(screen.getByText('sha256:test-digest')).toBeTruthy();
    expect(screen.getByText('4 / 12')).toBeTruthy();
  });

  it('invalidates the published artifact when the rig is edited', async () => {
    vi.spyOn(api.head, 'defaultRig').mockResolvedValue(rig);
    vi.spyOn(api.head, 'render').mockResolvedValue(output);
    render(<HeadPane />);
    const yaw = await screen.findByRole('slider', { name: /Yaw/i });
    fireEvent.click(screen.getByRole('button', { name: 'Render head' }));
    // The preview's XML serializer drops the space before "/>"; counts and
    // element identity are unchanged, so compare on that normalised form.
    const normalise = (svg: string) => svg.replace(/\s*\/>/g, '/>');
    await waitFor(() => expect(normalise(useStudio.getState().finalSvg)).toBe(normalise(output.svg)));

    fireEvent.change(yaw, { target: { value: '45' } });
    expect(useStudio.getState().finalSvg).toBe('');
    expect(useStudio.getState().certificate).toBeNull();
  });
});
