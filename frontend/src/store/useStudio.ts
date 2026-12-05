import { create } from 'zustand';
import { buildPreviewSvg } from '../engines/incrementalSvg';
import { api } from '../api/client';
import { buildSceneTree, ensureStableIds, hasElement } from './editor';
import { commit, redo as redoHistory, undo as undoHistory } from './history';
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
  spot_colors: [],
  knockout: false,
  overprint_fill: false,
  overprint_stroke: false,
  min_stroke_mm: null,
  min_gap_mm: null,
  preflight: true,
  trace_mode: 'outline',
  kerf_mm: 0,
  cut_layers: false,
  fit_primitives: true,
  fit_gradients: true,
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
  historyPast: string[];
  historyFuture: string[];
  saveState: 'idle' | 'saving' | 'saved' | 'error';
  savedAt: string | null;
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
  /** CodeMirror edits: record history and autosave without a layer refetch. */
  recordCodeEdit: (svg: string) => void;
  undo: () => void;
  redo: () => void;
  saveEdits: () => Promise<void>;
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

let lastCommitAt = 0;

interface AutosaveRequest {
  id: number;
  generationId: string;
  svg: string;
  resolve: () => void;
  timer?: ReturnType<typeof setTimeout>;
}

let autosaveSequence = 0;
let pendingAutosave: AutosaveRequest | null = null;
let autosaveChain: Promise<void> = Promise.resolve();

function cancelPendingAutosave(): void {
  if (!pendingAutosave) return;
  if (pendingAutosave.timer) clearTimeout(pendingAutosave.timer);
  pendingAutosave.resolve();
  pendingAutosave = null;
}

async function persistSvg(generationId: string, svg: string): Promise<void> {
  // A response from a reset generation must not repaint save state.
  if (useStudio.getState().generation?.id !== generationId) return;
  useStudio.setState({ saveState: 'saving' });
  try {
    await api.saveSvg(generationId, svg);
    if (useStudio.getState().generation?.id === generationId) {
      useStudio.setState({ saveState: 'saved', savedAt: new Date().toISOString() });
    }
  } catch {
    if (useStudio.getState().generation?.id === generationId) {
      useStudio.setState({ saveState: 'error' });
    }
  }
}

/** Serialise writes so a slow earlier PATCH cannot overwrite a newer edit. */
function enqueueAutosave(generationId: string, svg: string, delayMs: number): Promise<void> {
  cancelPendingAutosave();
  const id = ++autosaveSequence;
  let done!: () => void;
  const completion = new Promise<void>((resolve) => {
    done = resolve;
  });
  const request: AutosaveRequest = { id, generationId, svg, resolve: done };
  pendingAutosave = request;

  const dispatch = (): void => {
    if (pendingAutosave?.id !== id) {
      done();
      return;
    }
    pendingAutosave = null;
    autosaveChain = autosaveChain.then(async () => {
      await persistSvg(generationId, svg);
      done();
    });
  };

  if (delayMs > 0) request.timer = setTimeout(dispatch, delayMs);
  else dispatch();
  return completion;
}

function scheduleAutosave(svg: string): void {
  const generationId = useStudio.getState().generation?.id;
  if (!generationId) return;
  void enqueueAutosave(generationId, svg, 1500);
}

/** Apply an SVG document with an optional undo-stack entry. */
function applyDocument(
  svg: string,
  nextSelectedId?: string,
  recordHistory = true,
  refreshLayers = true,
): void {
  const store = useStudio.getState();
  const current = store.finalSvg || store.previewSvg;
  if (!svg || svg === current) return;
  store.setFinalSvg(svg);
  const canonical = useStudio.getState().finalSvg;
  if (recordHistory) {
    const now = Date.now();
    const next = commit(
      { past: store.historyPast, present: current, future: store.historyFuture },
      canonical,
      now,
      lastCommitAt,
    );
    lastCommitAt = now;
    useStudio.setState({ historyPast: next.past, historyFuture: next.future });
  }

  const wanted = nextSelectedId ?? useStudio.getState().selectedLayerId;
  if (wanted) {
    useStudio.setState({
      selectedLayerId: hasElement(canonical, wanted) ? wanted : null,
    });
  }

  if (refreshLayers) {
    const seq = ++layerRefreshSeq;
    void api
      .layers(canonical)
      .then((tree) => {
        if (seq !== layerRefreshSeq) return;
        const selected = useStudio.getState().selectedLayerId;
        useStudio.setState({
          layers: tree,
          selectedLayerId: selected && findLayer(tree.tree, selected) ? selected : null,
        });
      })
      .catch(() => undefined);
  }
  scheduleAutosave(canonical);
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
  historyPast: [],
  historyFuture: [],
  saveState: 'idle',
  savedAt: null,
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
  applySvg: (svg, nextSelectedId) => applyDocument(svg, nextSelectedId),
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
  recordCodeEdit: (svg) => applyDocument(svg, undefined, true, false),
  undo: () => {
    const state = get();
    const next = undoHistory({
      past: state.historyPast,
      present: state.finalSvg || state.previewSvg,
      future: state.historyFuture,
    });
    if (next.past.length === state.historyPast.length && next.future.length === state.historyFuture.length) {
      return;
    }
    set({ historyPast: next.past, historyFuture: next.future });
    lastCommitAt = 0;
    applyDocument(next.present, undefined, false);
  },
  redo: () => {
    const state = get();
    const next = redoHistory({
      past: state.historyPast,
      present: state.finalSvg || state.previewSvg,
      future: state.historyFuture,
    });
    if (next.past.length === state.historyPast.length && next.future.length === state.historyFuture.length) {
      return;
    }
    set({ historyPast: next.past, historyFuture: next.future });
    lastCommitAt = 0;
    applyDocument(next.present, undefined, false);
  },
  saveEdits: async () => {
    const state = get();
    const generationId = state.generation?.id;
    if (!generationId || !state.finalSvg) return;
    await enqueueAutosave(generationId, state.finalSvg, 0);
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

  resetGeneration: () => {
    cancelPendingAutosave();
    lastCommitAt = 0;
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
      historyPast: [],
      historyFuture: [],
      saveState: 'idle',
      savedAt: null,
    });
  },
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
