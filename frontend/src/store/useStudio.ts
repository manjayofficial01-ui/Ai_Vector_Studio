import { create } from 'zustand';
import { buildPreviewSvg } from '../engines/incrementalSvg';
import { api } from '../api/client';
import { buildSceneTree, ensureStableIds, hasElement } from './editor';
import type {
  AppStatus,
  ArtifactCertificate,
  Generation,
  GenerationSettings,
  HeadRig,
  ImageRecord,
  LayerNode,
  Notification,
  Project,
  Provider,
  SceneTree,
  StudioEvent,
  TransformMetadata,
  ValidationResult,
  WorkspaceTab,
} from '../types';

export const DEFAULT_SETTINGS: GenerationSettings = {
  mode: 'auto',
  temperature: null,
  max_output_tokens: null,
  complexity: null,
  detail_preservation: null,
  color_simplification: null,
  text_preservation: null,
  semantic_grouping: null,
  background_treatment: null,
  coordinate_precision: null,
  continuation_limit: null,
  auto_repair: true,
  scene_plan: false,
  high_resolution_detail: false,
  seed: null,
  color_mode: 'unlimited',
  color_count: null,
  count_transparency: false,
  optimize_preset: 'none',
  accessible: true,
  shape_density: null,
  color_variety: null,
  curve_policy: 'auto',
  line_fit_tolerance: null,
  seam_fill: true,
  shape_stacking: 'auto',
  group_by: 'none',
  output_mode: 'color',
  monochrome_threshold: null,
  snap_to_axis: false,
  target_palette: null,
  palette_tolerance: 1,
  palette_remap: null,
};

interface Stats {
  chars: number;
  tokens: number | null;
  tokensEstimated: boolean;
  elapsedMs: number;
  charsPerSecond: number;
  take: number;
  elementCount: number;
}

interface StudioState {
  theme: 'dark' | 'light';
  project: Project | null;
  image: ImageRecord | null;
  imagePreviewUrl: string | null;
  metadata: TransformMetadata | null;
  providers: Provider[];
  providerId: string | null;
  settings: GenerationSettings;
  status: AppStatus;
  generation: Generation | null;
  rawOutput: string;
  previewSvg: string;
  finalSvg: string;
  events: StudioEvent[];
  validation: ValidationResult | null;
  certificate: ArtifactCertificate | null;
  layers: SceneTree | null;
  selectedLayerId: string | null;
  stats: Stats;
  warnings: string[];
  errorMessage: string | null;
  tab: WorkspaceTab;
  zoom: number;
  pan: { x: number; y: number };
  showCheckerboard: boolean;
  splitView: 'single' | 'source-result' | 'code-preview';
  notifications: Notification[];
  replay: { playing: boolean; positionMs: number; speed: number };
  compareMetrics: Record<string, number> | null;
  optimizedSvg: string | null;
  headRig: HeadRig | null;

  setTheme: (theme: 'dark' | 'light') => void;
  setProject: (project: Project | null) => void;
  setImage: (image: ImageRecord | null, previewUrl?: string | null) => void;
  setMetadata: (metadata: TransformMetadata | null) => void;
  setProviders: (providers: Provider[]) => void;
  setProviderId: (id: string | null) => void;
  updateSettings: (changes: Partial<GenerationSettings>) => void;
  setStatus: (status: AppStatus) => void;
  setGeneration: (generation: Generation | null) => void;
  addEvent: (event: StudioEvent) => void;
  pushDelta: (delta: string, meta: Partial<Stats>) => void;
  flushDeltas: () => void;
  setFinalSvg: (svg: string) => void;
  /** Write an edited document and rebuild the layer tree from that exact SVG. */
  applySvg: (svg: string, nextSelectedId?: string) => void;
  setValidation: (validation: ValidationResult | null) => void;
  setCertificate: (certificate: ArtifactCertificate | null) => void;
  setLayers: (layers: SceneTree | null) => void;
  selectLayer: (id: string | null) => void;
  applyEdit: (edit: (svg: string) => string, nextSelectedId?: string) => void;
  setTab: (tab: WorkspaceTab) => void;
  setZoom: (zoom: number) => void;
  setPan: (pan: { x: number; y: number }) => void;
  toggleCheckerboard: () => void;
  setSplitView: (view: StudioState['splitView']) => void;
  notify: (kind: Notification['kind'], message: string) => void;
  dismissNotification: (id: number) => void;
  setReplay: (changes: Partial<StudioState['replay']>) => void;
  setCompareMetrics: (metrics: Record<string, number> | null) => void;
  setOptimizedSvg: (svg: string | null) => void;
  setHeadRig: (rig: HeadRig | null) => void;
  resetGeneration: () => void;
}

const EMPTY_STATS: Stats = {
  chars: 0,
  tokens: null,
  tokensEstimated: true,
  elapsedMs: 0,
  charsPerSecond: 0,
  take: 1,
  elementCount: 0,
};

let pendingDeltas: Array<{ delta: string; meta: Partial<Stats> }> = [];
let flushTimer: ReturnType<typeof setTimeout> | null = null;
let notificationId = 0;
let layerRefreshSeq = 0;

export const NOTIFICATION_TTL_MS: Record<Notification['kind'], number> = {
  info: 6000,
  success: 6000,
  warning: 10000,
  error: 12000,
};

const notificationTimers = new Map<number, ReturnType<typeof setTimeout>>();

function clearNotificationTimer(id: number) {
  const timer = notificationTimers.get(id);
  if (timer !== undefined) {
    clearTimeout(timer);
    notificationTimers.delete(id);
  }
}

function scheduleNotificationDismiss(id: number, kind: Notification['kind']) {
  clearNotificationTimer(id);
  notificationTimers.set(
    id,
    setTimeout(() => {
      notificationTimers.delete(id);
      useStudio.getState().dismissNotification(id);
    }, NOTIFICATION_TTL_MS[kind]),
  );
}

export const useStudio = create<StudioState>((set, get) => ({
  theme: 'dark',
  project: null,
  image: null,
  imagePreviewUrl: null,
  metadata: null,
  providers: [],
  providerId: null,
  settings: DEFAULT_SETTINGS,
  status: 'empty',
  generation: null,
  rawOutput: '',
  previewSvg: '',
  finalSvg: '',
  events: [],
  validation: null,
  certificate: null,
  layers: null,
  selectedLayerId: null,
  stats: EMPTY_STATS,
  warnings: [],
  errorMessage: null,
  tab: 'preview',
  zoom: 1,
  pan: { x: 0, y: 0 },
  showCheckerboard: false,
  splitView: 'single',
  notifications: [],
  replay: { playing: false, positionMs: 0, speed: 1 },
  compareMetrics: null,
  optimizedSvg: null,
  headRig: null,

  setTheme: (theme) => {
    document.documentElement.dataset.theme = theme;
    set({ theme });
  },
  setProject: (project) => set({ project }),
  setImage: (image, previewUrl = null) =>
    set({ image, imagePreviewUrl: previewUrl, status: image ? 'image-loaded' : 'empty' }),
  setMetadata: (metadata) => set({ metadata }),
  setProviders: (providers) => set({ providers }),
  setProviderId: (providerId) => set({ providerId }),
  updateSettings: (changes) => set((state) => ({ settings: { ...state.settings, ...changes } })),
  setStatus: (status) => set({ status }),
  setGeneration: (generation) => set({ generation }),

  addEvent: (event) => {
    const state = get();
    const data = event.data ?? {};
    const statusByType: Partial<Record<string, AppStatus>> = {
      'job.queued': 'queued',
      'image.preprocessed': 'connecting',
      'model.connected': 'connecting',
      'validation.started': 'validating',
      'continuation.started': 'continuing',
      'generation.completed': 'completed',
      'generation.cancelled': 'cancelled',
      'generation.failed': 'error',
    };
    if (event.type === 'generation.delta' && state.status !== 'generating') {
      set({ status: 'generating' });
    }
    const nextStatus = statusByType[event.type];
    const warnings = event.type === 'validation.warning'
      ? [...state.warnings, String(data.message ?? 'Validation warning')].slice(-40)
      : state.warnings;
    const errorMessage = event.type === 'generation.failed'
      ? String(data.message ?? 'Generation failed')
      : state.errorMessage;
    const certificate = event.type === 'generation.metrics' && data.certificate
      ? (data.certificate as ArtifactCertificate)
      : state.certificate;
    set({
      events: [...state.events, event].slice(-20_000),
      warnings,
      certificate,
      errorMessage,
      status: nextStatus ?? state.status,
      stats: {
        ...state.stats,
        elapsedMs: Number(data.elapsedMs ?? state.stats.elapsedMs),
        take: Number(data.take ?? state.stats.take),
        tokens: data.tokens != null ? Number(data.tokens) : state.stats.tokens,
        tokensEstimated: data.tokensEstimated != null
          ? Boolean(data.tokensEstimated)
          : state.stats.tokensEstimated,
      },
    });
  },

  pushDelta: (delta, meta) => {
    if (!delta) return;
    pendingDeltas.push({ delta, meta });
    if (flushTimer !== null) return;
    flushTimer = setTimeout(() => {
      flushTimer = null;
      get().flushDeltas();
    }, 150);
  },

  flushDeltas: () => {
    if (!pendingDeltas.length) return;
    const batch = pendingDeltas;
    pendingDeltas = [];
    const appended = batch.map((item) => item.delta).join('');
    const state = get();
    const rawOutput = state.rawOutput + appended;
    const preview = buildPreviewSvg(rawOutput);
    const last = batch[batch.length - 1].meta;
    set({
      rawOutput,
      previewSvg: preview.svg || state.previewSvg,
      stats: {
        ...state.stats,
        chars: rawOutput.length,
        elementCount: preview.elementCount,
        charsPerSecond: Number(last.charsPerSecond ?? state.stats.charsPerSecond),
        take: Number(last.take ?? state.stats.take),
      },
    });
  },

  setFinalSvg: (svg) => {
    const canonical = ensureStableIds(svg);
    const preview = buildPreviewSvg(canonical);
    const localTree = canonical ? buildSceneTree(canonical) : null;
    set({
      finalSvg: canonical,
      previewSvg: preview.svg || svg,
      ...(localTree ? { layers: localTree } : canonical ? {} : { layers: null }),
      // A measured certificate describes the generation output, not an edited
      // document. Clear it so the panel never reports stale counts.
      certificate: null,
      stats: { ...get().stats, elementCount: preview.elementCount },
    });
  },
  applySvg: (svg, nextSelectedId) => {
    const current = get().finalSvg || get().previewSvg;
    if (!svg || svg === current) return;
    get().setFinalSvg(svg);
    // setFinalSvg canonicalises ids, so derive selection from the stored copy.
    const canonical = get().finalSvg;
    const wanted = nextSelectedId ?? get().selectedLayerId;
    if (wanted) set({ selectedLayerId: hasElement(canonical, wanted) ? wanted : null });

    // The layer tree is generated by the backend. Without this refresh the UI
    // keeps showing the pre-edit tree: hide/show flips the same value twice and
    // reorder/property changes appear to do nothing.
    const seq = ++layerRefreshSeq;
    void api
      .layers(canonical)
      .then((tree) => {
        if (seq !== layerRefreshSeq) return;
        const selected = get().selectedLayerId;
        set({
          layers: tree,
          selectedLayerId: selected && findLayer(tree.tree, selected) ? selected : null,
        });
      })
      .catch(() => undefined);
  },
  setValidation: (validation) => set({ validation }),
  setCertificate: (certificate) => set({ certificate }),
  setLayers: (layers) => set({ layers }),
  selectLayer: (selectedLayerId) => set({ selectedLayerId }),
  applyEdit: (edit, nextSelectedId) => {
    const current = get().finalSvg || get().previewSvg;
    if (!current) return;
    const next = edit(current);
    if (next !== current) get().applySvg(next, nextSelectedId);
  },
  setTab: (tab) => set({ tab }),
  setZoom: (zoom) => set({ zoom: Math.min(8, Math.max(0.1, zoom)) }),
  setPan: (pan) => set({ pan }),
  toggleCheckerboard: () => set((state) => ({ showCheckerboard: !state.showCheckerboard })),
  setSplitView: (splitView) => set({ splitView }),
  notify: (kind, message) => {
    // A repeated completion (for example, a replayed SSE event) should refresh
    // the existing toast instead of stacking identical messages forever.
    const duplicate = get().notifications.find(
      (item) => item.kind === kind && item.message === message,
    );
    if (duplicate) clearNotificationTimer(duplicate.id);

    const id = ++notificationId;
    set((state) => {
      const next = [...state.notifications.filter((item) => item.id !== duplicate?.id),
        { id, kind, message }].slice(-5);
      for (const item of state.notifications) {
        if (!next.some((candidate) => candidate.id === item.id)) clearNotificationTimer(item.id);
      }
      return { notifications: next };
    });
    scheduleNotificationDismiss(id, kind);
  },
  dismissNotification: (id) => {
    clearNotificationTimer(id);
    set((state) => ({ notifications: state.notifications.filter((item) => item.id !== id) }));
  },
  setReplay: (changes) => set((state) => ({ replay: { ...state.replay, ...changes } })),
  setCompareMetrics: (compareMetrics) => set({ compareMetrics }),
  setOptimizedSvg: (optimizedSvg) => set({ optimizedSvg }),
  setHeadRig: (headRig) => set({ headRig }),

  resetGeneration: () =>
    set({
      status: get().image ? 'image-loaded' : 'empty',
      generation: null,
      rawOutput: '',
      previewSvg: '',
      finalSvg: '',
      events: [],
      validation: null,
      certificate: null,
      layers: null,
      selectedLayerId: null,
      warnings: [],
      errorMessage: null,
      stats: EMPTY_STATS,
      compareMetrics: null,
      optimizedSvg: null,
    }),
}));

export function findLayer(node: LayerNode | null, id: string | null): LayerNode | null {
  if (!node || !id) return null;
  if (node.id === id) return node;
  for (const child of node.children) {
    const found = findLayer(child, id);
    if (found) return found;
  }
  return null;
}
