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
  timeout_seconds: number | null;
  system_prompt: string | null;
  preprocessing_profile: string;
  extra: Record<string, unknown>;
  capabilities: Capabilities;
  created_at: string;
  updated_at: string;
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

export type WorkspaceTab = 'preview' | 'code' | 'replay' | 'compare';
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
