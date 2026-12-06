import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import { Code2, Columns2, GitCompareArrows, Menu, PanelRight, PenTool, PlayCircle, Skull, X } from 'lucide-react';
import { TopBar } from './components/TopBar';
import { LeftSidebar } from './components/LeftSidebar';
import { RightSidebar } from './components/RightSidebar';
import { StatusBar } from './components/StatusBar';
import { PreviewPane } from './components/PreviewPane';

const EditPane = lazy(() => import('./components/EditPane').then((module) => ({ default: module.EditPane })));
const CodePane = lazy(() => import('./components/CodePane').then((module) => ({ default: module.CodePane })));
const ReplayPane = lazy(() => import('./components/ReplayPane').then((module) => ({ default: module.ReplayPane })));
const ComparePane = lazy(() => import('./components/ComparePane').then((module) => ({ default: module.ComparePane })));
const HeadPane = lazy(() => import('./components/HeadPane').then((module) => ({ default: module.HeadPane })));
import { SettingsDialog } from './components/SettingsDialog';
import { IconButton } from './components/ui';
import { api } from './api/client';
import { useDialogFocus } from './hooks/useDialogFocus';
import { subscribeEvents } from './api/stream';
import { fileFromDesktopImage, isDesktop } from './engines/desktop';
import {
  DEFAULT_MAX_UPLOAD_BYTES,
  describeUploadFailure,
  validateImageFile,
} from './engines/imageInput';
import { useStudio } from './store/useStudio';
import type { StudioEvent, WorkspaceTab } from './types';

let uploadLimit: Promise<number> | null = null;

/** Fetch the backend's upload limit once and remember it for the session. */
function maxUploadBytes(): Promise<number> {
  if (!uploadLimit) {
    uploadLimit = api
      .publicConfig()
      .then((config) => config.maxUploadBytes || DEFAULT_MAX_UPLOAD_BYTES)
      .catch(() => DEFAULT_MAX_UPLOAD_BYTES);
  }
  return uploadLimit;
}

const TABS: Array<[WorkspaceTab, string, ReactNode]> = [
  ['preview', 'Preview', <PlayCircle size={16} strokeWidth={1.75} />],
  ['edit', 'Edit', <PenTool size={16} strokeWidth={1.75} />],
  ['code', 'Code', <Code2 size={16} strokeWidth={1.75} />],
  ['replay', 'Replay', <Columns2 size={16} strokeWidth={1.75} />],
  ['compare', 'Compare', <GitCompareArrows size={16} strokeWidth={1.75} />],
  ['head', 'Head', <Skull size={16} strokeWidth={1.75} />],
];

function HelpDialog({ onClose }: { onClose: () => void }) {
  useDialogFocus(true);
  return (
    <div className="vs-scrim fixed inset-0 z-50 flex items-center justify-center p-4" role="dialog" aria-modal="true" aria-label="Help and about">
      <div className="max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-lg border border-border bg-panel p-5 shadow-e3">
        <div className="flex items-center justify-between">
          <h2 className="text-h3 font-bold">About Ai_Vector_Studio</h2>
          <IconButton label="Close" onClick={onClose}><X size={16} strokeWidth={1.75} /></IconButton>
        </div>
        <p className="mt-3 text-dense leading-relaxed text-muted">
          Ai_Vector_Studio reconstructs raster images as structured, editable SVG using any configured multimodal model.
          The model adapter is server-side and replaceable; the editor and renderer never depend on a specific provider.
        </p>
        <h3 className="vs-label mt-5">Workflow</h3>
        <p className="mt-1 text-dense text-ink">Upload → configure model → Vectorize → inspect stream → edit → compare → export.</p>
        <h3 className="vs-label mt-5">Shortcuts</h3>
        <ul className="mt-1 space-y-1 text-dense text-ink">
          <li><span className="vs-mono text-accent">Ctrl/⌘ + Enter</span> — Vectorize</li>
          <li><span className="vs-mono text-accent">Ctrl/⌘ + ,
          </span> — Settings</li>
          <li><span className="vs-mono text-accent">Esc</span> — Close dialogs</li>
          <li><span className="vs-mono text-accent">Paste</span> — Clipboard image</li>
        </ul>
        <h3 className="vs-label mt-5">Honest limitations</h3>
        <p className="mt-1 text-dense leading-relaxed text-muted">
          Mock mode is deterministic and not AI. Photographic reconstruction is intentionally approximate.
          Fidelity metrics are descriptive, not a semantic accuracy score. No model weights are bundled;
          real inference requires a configured endpoint. WebM export depends on browser codec support.
        </p>
        <h3 className="vs-label mt-5">Author and license</h3>
        <dl className="mt-1 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-dense">
          <dt className="text-muted">Author</dt>
          <dd className="text-ink">Manjay Dongol</dd>
          <dt className="text-muted">Country</dt>
          <dd className="text-ink">Nepal</dd>
          <dt className="text-muted">License</dt>
          <dd className="text-ink">MIT</dd>
          <dt className="text-muted">Website</dt>
          <dd>
            <a
              href="https://github.com/manjayofficial01-ui/Ai_Vector_Studio"
              target="_blank"
              rel="noreferrer"
              className="break-all text-accent underline decoration-accent/40 underline-offset-2"
            >
              github.com/manjayofficial01-ui/Ai_Vector_Studio
            </a>
          </dd>
        </dl>
        <p className="mt-3 text-caption text-muted">© 2026 Manjay Dongol. Released under the MIT License.</p>
      </div>
    </div>
  );
}

export default function App() {
  const {
    tab,
    setTab,
    splitView,
    setSplitView,
    theme,
    status,
    setStatus,
    notify,
    notifications,
    dismissNotification,
  } = useStudio();
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);
  const [leftOpen, setLeftOpen] = useState(false);
  const [rightOpen, setRightOpen] = useState(false);
  const subscription = useRef<(() => void) | null>(null);

  useEffect(() => {
    const state = useStudio.getState();
    const savedTheme = localStorage.getItem('vector-studio-theme');
    if (savedTheme === 'light' || savedTheme === 'dark') state.setTheme(savedTheme);
    void Promise.all([api.listProviders(), api.listProjects()])
      .then(([providers, projects]) => {
        const next = useStudio.getState();
        next.setProviders(providers);
        if (projects.length) next.setProject(projects[0]);
        if (!next.providerId && providers.length) {
          const hostedDefault =
            import.meta.env.VITE_HOSTED_DEMO === 'true'
              ? providers.find((item) => item.type === 'openai-compatible')
              : undefined;
          const preferred =
            hostedDefault ??
            providers.find((item) => item.type === 'local-tracer') ??
            providers.find((item) => !item.capabilities.mock) ??
            providers[0];
          next.setProviderId(preferred.id);
        }
      })
      .catch((error) => notify('error', `Initialization failed: ${(error as Error).message}`));
    return () => subscription.current?.();
  }, [notify]);

  useEffect(() => {
    localStorage.setItem('vector-studio-theme', useStudio.getState().theme);
  }, []);

  useEffect(() => {
    if (isDesktop()) void window.desktopApi?.setTheme?.(theme);
  }, [theme]);

  const ensureProject = useCallback(async () => {
    const current = useStudio.getState().project;
    if (current) return current;
    const project = await api.createProject('Untitled project');
    useStudio.getState().setProject(project);
    return project;
  }, []);

  const newProject = useCallback(() => {
    void api.createProject('Untitled project').then((project) => {
      useStudio.getState().setProject(project);
      useStudio.getState().resetGeneration();
      useStudio.getState().setImage(null);
      notify('success', 'New project created');
    });
  }, [notify]);

  const handleFile = useCallback(
    async (file: File) => {
      const state = useStudio.getState();
      const invalid = validateImageFile(file, await maxUploadBytes());
      if (invalid) {
        state.notify('error', invalid);
        return;
      }
      let image;
      try {
        const project = await ensureProject();
        image = await api.uploadImage(project.id, file);
      } catch (error) {
        state.notify('error', `Upload failed: ${describeUploadFailure(error)}`);
        return;
      }
      try {
        const profile = state.providers.find((item) => item.id === state.providerId)?.preprocessing_profile ?? 'reference';
        const processed = await api.preprocess(image.id, profile);
        state.setImage(image, processed.previewDataUrl);
        state.setMetadata(processed.metadata);
        state.notify('success', `${image.filename} loaded · ${image.width}×${image.height}`);
      } catch (error) {
        // The original is stored; only the derived preview failed.
        state.setImage(image, null);
        state.notify('warning', `Uploaded, but the preview could not be prepared: ${describeUploadFailure(error)}`);
      }
    },
    [ensureProject],
  );

  useEffect(() => {
    const onPaste = (event: ClipboardEvent) => {
      const file = Array.from(event.clipboardData?.files ?? []).find((item) => item.type.startsWith('image/'));
      if (file) {
        event.preventDefault();
        void handleFile(file);
      }
    };
    window.addEventListener('paste', onPaste);
    return () => window.removeEventListener('paste', onPaste);
  }, [handleFile]);

  const handleEvent = useCallback((event: StudioEvent) => {
    const state = useStudio.getState();
    state.addEvent(event);
    const data = event.data ?? {};
    if (event.type === 'image.preprocessed' && data.preview) {
      state.setImage(state.image, String(data.preview));
      state.setMetadata(data.metadata as typeof state.metadata);
    }
    if (event.type === 'generation.delta') {
      state.pushDelta(String(data.delta ?? ''), {
        charsPerSecond: Number(data.charsPerSecond ?? 0),
        take: Number(data.take ?? 1),
        tokens: data.tokens != null ? Number(data.tokens) : null,
      });
    }
    if (event.type === 'generation.completed' || event.type === 'generation.failed' || event.type === 'generation.cancelled') {
      state.flushDeltas();
      void api.getGeneration(event.jobId).then(async (generation) => {
        const next = useStudio.getState();
        next.setGeneration(generation);
        if (generation.svg) {
          next.setFinalSvg(generation.svg);
          next.setValidation(generation.validation);
          void api.layers(generation.svg)
            .then(next.setLayers)
            .catch(() => undefined);
        }
        next.setCertificate(generation.certificate ?? null);
      }).catch((error) => notify('error', (error as Error).message));
      const message = String(data.message ?? '');
      if (event.type === 'generation.completed') {
        state.notify(data.status === 'incomplete' ? 'warning' : 'success',
          data.status === 'incomplete' ? 'Generation finished with incomplete output' : 'Vector reconstruction complete');
      } else if (message) {
        state.notify('error', message);
      }
    }
  }, [notify]);

  const startGeneration = useCallback(async () => {
    const state = useStudio.getState();
    if (!state.image || !state.providerId) {
      state.notify('warning', 'Upload an image and select a model first');
      return;
    }
    try {
      state.flushDeltas();
      state.resetGeneration();
      setStatus('queued');
      const generation = await api.createGeneration({
        project_id: state.project!.id,
        image_id: state.image.id,
        provider_id: state.providerId,
        settings: state.settings,
      });
      useStudio.getState().setGeneration(generation);
      subscription.current?.();
      subscription.current = subscribeEvents(generation.id, handleEvent);
    } catch (error) {
      useStudio.getState().notify('error', `Generation failed to start: ${(error as Error).message}`);
    }
  }, [handleEvent, setStatus]);

  const stopGeneration = useCallback(() => {
    const generation = useStudio.getState().generation;
    if (!generation) return;
    void api.cancelGeneration(generation.id).catch((error) => notify('error', (error as Error).message));
  }, [notify]);

  const resumeGeneration = useCallback(() => {
    const state = useStudio.getState();
    if (!state.generation) return;
    void api.resumeGeneration(state.generation.id).then((generation) => {
      const next = useStudio.getState();
      next.setGeneration(generation);
      setStatus('queued');
      subscription.current?.();
      subscription.current = subscribeEvents(generation.id, handleEvent);
    }).catch((error) => notify('error', (error as Error).message));
  }, [handleEvent, notify, setStatus]);

  useEffect(() => {
    if (!isDesktop()) return;
    const api = window.desktopApi!;
    const unsubscribers = [
      api.on('menu:vectorize', () => void startGeneration()),
      api.on('menu:stop', stopGeneration),
      api.on('menu:new-project', newProject),
      api.on('menu:open-image', () => {
        void (async () => {
          try {
            const payload = await api.openImage();
            if (!payload) return;
            const file = await fileFromDesktopImage(payload);
            await handleFile(file);
          } catch (error) {
            notify('error', `Could not read the image: ${describeUploadFailure(error)}`);
          }
        })();
      }),
    ];
    return () => unsubscribers.forEach((unsubscribe) => unsubscribe());
  }, [startGeneration, stopGeneration, newProject, handleFile]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setSettingsOpen(false);
        setHelpOpen(false);
      }
      if (!isDesktop() && (event.metaKey || event.ctrlKey) && event.key === 'Enter') {
        event.preventDefault();
        void startGeneration();
      }
      if ((event.metaKey || event.ctrlKey) && event.key === ',') {
        event.preventDefault();
        setSettingsOpen(true);
      }
      const target = event.target as HTMLElement | null;
      const inTextEditor = Boolean(
        target?.closest('input, textarea, [contenteditable="true"], .cm-editor'),
      );
      if (
        (event.metaKey || event.ctrlKey) &&
        event.key.toLowerCase() === 'z' &&
        !inTextEditor
      ) {
        event.preventDefault();
        if (event.shiftKey) useStudio.getState().redo();
        else useStudio.getState().undo();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [startGeneration]);

  return (
    <div className="flex h-full flex-col overflow-hidden">
      <TopBar
        onNewProject={newProject}
        onOpenSettings={() => setSettingsOpen(true)}
        onOpenHelp={() => setHelpOpen(true)}
      />

      <div className="flex min-h-0 flex-1">
        <div className="hidden md:flex">
          <LeftSidebar onFile={(file) => void handleFile(file)} onVectorize={() => void startGeneration()} onStop={stopGeneration} onResume={resumeGeneration} />
        </div>
        {leftOpen && (
          <>
            <button type="button" aria-label="Close input panel" className="vs-scrim fixed inset-0 z-30 md:hidden" onClick={() => setLeftOpen(false)} />
            <div className="fixed inset-y-12 left-0 z-40 flex md:hidden">
            <LeftSidebar onFile={(file) => { void handleFile(file); setLeftOpen(false); }} onVectorize={() => { void startGeneration(); setLeftOpen(false); }} onStop={stopGeneration} onResume={resumeGeneration} />
            </div>
          </>
        )}

        <main className="flex min-w-0 flex-1 flex-col">
          <div className="flex h-10 shrink-0 items-center gap-1 overflow-x-auto border-b border-border bg-panel px-2" role="tablist" aria-label="Workspace view">
            <IconButton label="Input panel" className="md:hidden" onClick={() => setLeftOpen((value) => !value)}><Menu size={16} strokeWidth={1.75} /></IconButton>
            {TABS.map(([value, label, icon]) => (
              <button
                key={value}
                id={`tab-${value}`}
                type="button"
                onClick={() => setTab(value)}
                role="tab"
                aria-selected={tab === value}
                aria-label={label}
                className={`flex h-8 items-center gap-2 rounded-sm px-2 text-dense transition-colors sm:px-3 ${
                  tab === value ? 'bg-surface text-ink' : 'text-muted hover:bg-surface-hover hover:text-ink'
                }`}
              >
                {icon}
                <span className="max-sm:hidden">{label}</span>
              </button>
            ))}
            <div className="ml-auto flex items-center gap-1">
              <button
                type="button"
                onClick={() => setSplitView(splitView === 'source-result' ? 'single' : 'source-result')}
                title="Toggle source and result split"
                aria-label="Toggle source and result split"
                className={`flex h-8 items-center gap-2 rounded-sm px-2 text-caption ${splitView === 'source-result' ? 'bg-accent text-accent-ink' : 'text-muted hover:text-ink'}`}
              >
                <Columns2 size={16} strokeWidth={1.75} /> <span className="max-sm:hidden">Split</span>
              </button>
              <IconButton label="Layers panel" className="xl:hidden" onClick={() => setRightOpen((value) => !value)}><PanelRight size={16} strokeWidth={1.75} /></IconButton>
            </div>
          </div>

          <div className="min-h-0 flex-1" role="tabpanel" aria-labelledby={`tab-${tab}`}>
            <Suspense fallback={<div className="flex h-full items-center justify-center text-dense text-muted">Loading workspace…</div>}>
              {tab === 'preview' && <PreviewPane />}
              {tab === 'edit' && <EditPane />}
              {tab === 'code' && <CodePane />}
              {tab === 'replay' && <ReplayPane />}
              {tab === 'compare' && <ComparePane />}
              {tab === 'head' && <HeadPane />}
            </Suspense>
          </div>
        </main>

        <div className="hidden xl:flex">
          <RightSidebar />
        </div>
        {rightOpen && (
          <>
            <button type="button" aria-label="Close layers panel" className="vs-scrim fixed inset-0 z-30 xl:hidden" onClick={() => setRightOpen(false)} />
            <div className="fixed inset-y-12 right-0 z-40 flex xl:hidden">
              <RightSidebar />
            </div>
          </>
        )}
      </div>

      <StatusBar />
      <SettingsDialog open={settingsOpen} onClose={() => setSettingsOpen(false)} />
      {helpOpen && <HelpDialog onClose={() => setHelpOpen(false)} />}

      <div role="log" aria-live="polite" className="pointer-events-none fixed bottom-12 right-4 z-50 space-y-2">
        {notifications.map((notification) => (
          <div
            key={notification.id}
            className={`pointer-events-auto flex max-w-sm items-start gap-2 rounded-md border bg-surface px-3 py-2 text-dense shadow-e2 ${
              notification.kind === 'error' ? 'border-danger text-danger' :
              notification.kind === 'warning' ? 'border-warning text-warning' :
              notification.kind === 'success' ? 'border-success text-success' : 'border-border text-ink'
            }`}
          >
            <span className="flex-1">{notification.message}</span>
            <IconButton label="Dismiss" onClick={() => dismissNotification(notification.id)}><X size={16} strokeWidth={1.75} /></IconButton>
          </div>
        ))}
      </div>

      <span className="sr-only" aria-live="polite">{status}</span>
    </div>
  );
}
