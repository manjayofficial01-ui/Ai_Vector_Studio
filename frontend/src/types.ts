export interface Capabilities {
  image_input: boolean;
  streaming: boolean;
  context_window: number;
  max_output_tokens: number;
  max_image_edge: number;
  max_images: number;
  temperature: boolean;
  assistant_prefill: boolean;
  continuation: boolean;
  structured_output: boolean;
  seed: boolean;
  native_svg: boolean;
  mock: boolean;
}

export interface Provider {
  id: string;
  name: string;
  type: string;
  base_url: string | null;
  model_id: string;
  api_key_masked: string | null;
  api_key_env: string | null;
  timeout_seconds: number | null;
  system_prompt: string | null;
  preprocessing_profile: string;
  extra: Record<string, unknown>;
  capabilities: Capabilities;
  created_at: string;
  updated_at: string;
}

export interface ModelOption {
  id: string;
  display_name: string | null;
  modality: string | null;
  owned_by: string | null;
}

export interface ModelDiscoveryResult {
  ok: boolean;
  models: ModelOption[];
  message: string | null;
  latency_ms: number | null;
}

export interface LocalRuntime {
  kind: string;
  base_url: string;
  models: ModelOption[];
  latency_ms: number | null;
}

export interface LocalRuntimeScanResult {
  ok: boolean;
  runtimes: LocalRuntime[];
  message: string | null;
  scanned: string[];
}

export interface Project {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface ImageRecord {
  id: string;
  project_id: string;
  filename: string;
  mime: string;
  size: number;
  width: number;
  height: number;
  created_at: string;
}

export interface TransformMetadata {
  profile: string;
  original_width: number;
  original_height: number;
  processed_width: number;
  processed_height: number;
  scale: number;
  offset_x: number;
  offset_y: number;
  feature_width: number;
  feature_height: number;
  orientation: string;
  alpha_handling: string;
  padding: number[];
}

export const COLOR_COUNT_PRESETS = [2, 4, 6, 8, 12, 16, 32, 64, 128, 256] as const;

export type ColorMode = 'unlimited' | 'max' | 'exact';
export type OptimizePreset = 'none' | 'preserve' | 'balanced' | 'minimize';
export type CurvePolicy = 'auto' | 'polygon' | 'smooth';
export type ShapeStacking = 'auto' | 'stacked' | 'cutouts';
export type GroupBy = 'none' | 'color' | 'semantic';
export type OutputMode = 'color' | 'grayscale' | 'monochrome';

export interface GenerationSettings {
  mode: 'auto' | 'precision' | 'illustration' | 'photo' | 'custom';
  temperature: number | null;
  max_output_tokens: number | null;
  complexity: string | null;
  detail_preservation: string | null;
  color_simplification: boolean | null;
  text_preservation: boolean | null;
  semantic_grouping: boolean | null;
  background_treatment: string | null;
  coordinate_precision: number | null;
  continuation_limit: number | null;
  auto_repair: boolean;
  scene_plan: boolean;
  high_resolution_detail: boolean;
  seed: number | null;
  // Artifact contract — enforced on the server after generation.
  color_mode: ColorMode;
  color_count: number | null;
  count_transparency: boolean;
  optimize_preset: OptimizePreset;
  accessible: boolean;
  // Vectorization controls (2026 competitive parity).
  shape_density: number | null;
  color_variety: number | null;
  curve_policy: CurvePolicy;
  line_fit_tolerance: number | null;
  seam_fill: boolean;
  shape_stacking: ShapeStacking;
  group_by: GroupBy;
  output_mode: OutputMode;
  monochrome_threshold: number | null;
  snap_to_axis: boolean;
  target_palette: string[] | null;
  palette_tolerance: number;
  palette_remap: Record<string, string> | null;
  // Production / print preparation (spot colours, preflight, cutting).
  spot_colors: SpotColor[];
  knockout: boolean;
  overprint_fill: boolean;
  overprint_stroke: boolean;
  min_stroke_mm: number | null;
  min_gap_mm: number | null;
  preflight: boolean;
  trace_mode: 'outline' | 'centerline';
  kerf_mm: number;
  cut_layers: boolean;
  fit_primitives: boolean;
  fit_gradients: boolean;
}

export interface SpotColor {
  name: string;
  hex: string;
  pantone?: string | null;
}

export interface ArtifactCertificate {
  schema: string;
  size_bytes: number;
  colors: {
    actual: number;
    opaque: number;
    translucent: number;
    palette: Array<{ hex: string; uses: number; roles: string[]; translucent?: boolean }>;
    unresolvable_paints: number;
    policy: string;
  };
  geometry: {
    elements: number;
    groups: number;
    paths: number;
    nodes: number;
    primitives: number;
    text: number;
    path_commands: number;
    viewbox: string | null;
    viewbox_consistent: boolean;
    overlap_index: number;
    stacked_pairs: number;
    stacking: string;
  };
  effects: {
    gradients: number;
    stops: number;
    masks: number;
    clip_paths: number;
    patterns: number;
    filters: number;
    translucent_elements: number;
    paint_servers_used: number;
  };
  vector: { true_vector: boolean; raster_images: number; embedded_data: number };
  optimization: {
    preset: string;
    before_nodes: number;
    after_nodes: number;
    before_bytes: number;
    after_bytes: number;
    changes: string[];
  } | null;
  palette: {
    requested: number | null;
    mode: string;
    before: number;
    after: number;
    before_opaque: number;
    after_opaque: number;
    merged: Array<{ from: string; to: string; uses: number; deltaE: number }>;
    collapsed_gradients: number;
    redundant_boundaries: number;
    mean_delta_e: number;
    max_delta_e: number;
    mean_delta_e_2000: number;
    max_delta_e_2000: number;
    divergence: string | null;
  } | null;
  output?: {
    mode: string;
    converted: number;
    target_palette: string[];
    target_snapped: number;
    target_remapped: number;
    target_unmatched: number;
    target_delta_e_mean: number;
    target_delta_e_max: number;
    tolerance: number | null;
  } | null;
  fidelity: {
    method: string;
    palette_delta_e_mean: number;
    reference_colors: number;
    note: string;
  } | null;
  warnings: string[];
}

export interface Generation {
  id: string;
  project_id: string;
  image_id: string;
  provider_id: string;
  status: string;
  mode: string;
  take_count: number;
  raw_output: string | null;
  svg: string | null;
  validation: ValidationResult | null;
  certificate: ArtifactCertificate | null;
  settings: Record<string, unknown> | null;
  error: string | null;
  created_at: string;
  updated_at: string;
}

export interface StudioEvent {
  jobId: string;
  seq: number;
  type: string;
  ts: string;
  data: Record<string, unknown>;
}

export interface Issue {
  severity: 'error' | 'warning';
  code: string;
  message: string;
  line: number | null;
}

export interface ValidationResult {
  valid: boolean;
  complete: boolean;
  sanitized_svg: string | null;
  issues: Issue[];
  stats: Record<string, number>;
}

export interface LayerNode {
  id: string;
  name: string;
  tag: string;
  attributes: Record<string, string>;
  text: string;
  visible: boolean;
  locked: boolean;
  children: LayerNode[];
}

export interface SceneTree {
  tree: LayerNode;
  stats: Record<string, number | Record<string, number>>;
}

export interface HeadEuler {
  yaw: number;
  pitch: number;
  roll: number;
}

export interface HeadRig {
  schemaVersion: string;
  rigId: string;
  units: string;
  camera: {
    projectionMode: 'perspective' | 'orthographic';
    focalLengthMm: number;
    distanceOverRadius: number;
    viewport: { width: number; height: number; cx: number; cy: number; scalePxPerR: number; [key: string]: unknown };
    [key: string]: unknown;
  };
  pose: { eulerDeg: HeadEuler; lightDirection: number[]; [key: string]: unknown };
  loomisScaffold: { jawDropDeg: number; [key: string]: unknown };
  proportions: {
    preset: string;
    styleMultipliers: { jawBezierTension: number; caricatureExaggerationK: number; [key: string]: unknown };
    [key: string]: unknown;
  };
  demographicMorphs: { ageYears: number; sexDimorphism: number; [key: string]: unknown };
  expressionFACS: Record<string, number>;
  landmarks3D: Array<{ id: string; zone: string; pos: number[] }>;
  reillySplines: Array<Record<string, unknown>>;
  snappingConstraints: Record<string, unknown>;
  goldenRatioOverlay: { enabled: boolean; mode: string; showDecagonMask: boolean };
  [key: string]: unknown;
}

export interface HeadRenderResult {
  svg: string;
  digest: string;
  geometry: Record<string, number | string>;
  certificate: ArtifactCertificate;
  warnings: string[];
}

export type WorkspaceTab = 'preview' | 'edit' | 'code' | 'replay' | 'compare' | 'head';
export type AppStatus =
  | 'empty'
  | 'image-loaded'
  | 'model-not-configured'
  | 'connecting'
  | 'queued'
  | 'generating'
  | 'continuing'
  | 'validating'
  | 'completed'
  | 'cancelled'
  | 'incomplete'
  | 'error';

export interface Notification {
  id: number;
  kind: 'info' | 'success' | 'warning' | 'error';
  message: string;
}

export interface PublicConfig {
  maxUploadBytes: number;
  maxPixels: number;
  previewIntervalMs: number;
  maxTakes: number;
  providerTypes: string[];
}
