import { useEffect, useRef, useState } from 'react';
import {
  CircleHelp,
  Copy,
  Download,
  FilePlus2,
  Moon,
  Settings2,
  Sun,
} from 'lucide-react';
import { IconButton, StatusDot } from './ui';
import { useStudio } from '../store/useStudio';
import { copyText } from '../engines/export';
import { saveExport } from '../engines/saveAs';
import pkg from '../../package.json';

interface Props {
  onNewProject: () => void;
  onOpenSettings: () => void;
  onOpenHelp: () => void;
}

const LABELS: Record<string, string> = {
  copy: 'Copy SVG source',
  svg: 'SVG — original',
  'svg-browser': 'SVG — browser optimized',
  'svg-editor': 'SVG — design editor',
  'svg-compact': 'SVG — compact',
  svgz: 'SVGZ — compressed',
  dxf: 'DXF — CAD / laser (mm)',
  ase: 'ASE — Adobe swatches',
  eps: 'EPS — PostScript vector',
  pdf: 'PDF — true vector',
  png: 'PNG — 2048px',
  jpeg: 'JPEG — 2048px',
  webp: 'WebP — web raster',
  tiff: 'TIFF — print (300 DPI)',
  bmp: 'BMP — uncompressed',
  psd: 'PSD — Photoshop (layered)',
  ico: 'ICO — favicon 256px',
  raw: 'Raw generation text',
  project: 'Project JSON',
};

/** Short name for toasts: "SVG — original" -> "SVG". */
function nameOf(kind: string): string {
  return (LABELS[kind] ?? kind).split(' — ')[0];
}

function slugify(title: string | undefined): string {
  return title?.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '') ?? '';
}

export function TopBar({ onNewProject, onOpenSettings, onOpenHelp }: Props) {
  const {
    theme,
    setTheme,
    project,
    providers,
    providerId,
    setProviderId,
    status,
    finalSvg,
    previewSvg,
    notify,
    image,
    generation,
  } = useStudio();
  const [exporting, setExporting] = useState(false);
  const [exportProgress, setExportProgress] = useState<string | null>(null);
  const downloadRef = useRef<HTMLButtonElement | null>(null);

  const active = providers.find((provider) => provider.id === providerId);
  const document = finalSvg || previewSvg;
  const busy = status === 'generating' || status === 'connecting' || status === 'validating' || status === 'continuing';
  const appVersion = pkg.version;

  useEffect(() => {
    window.document.title = `Ai_Vector_Studio v${appVersion}`;
  }, [appVersion]);

  const baseName = slugify(project?.title) || 'vector-studio';

  /** The trigger re-enables on the next paint; focus after that. */
  const focusTriggerLater = (): void => {
    setTimeout(() => downloadRef.current?.focus(), 0);
  };

  const quickDownload = async () => {
    if (!document) return;
    setExporting(true);
    try {
      // The quick button offers the full "Save as type" list in the native save dialog.
      const outcome = await saveExport(document, 'svg', baseName, {
        project: { id: project?.id, title: project?.title, imageId: image?.id },
        generationId: generation?.id,
        onProgress: (done, total) => setExportProgress(`Layer ${Math.min(done + 1, total)}/${total}`),
      });
      if (!outcome.canceled) notify('success', `${nameOf(outcome.format)} saved as ${outcome.filename}`);
    } catch (error) {
      notify('error', (error as Error).message);
    } finally {
      setExporting(false);
      setExportProgress(null);
      focusTriggerLater();
    }
  };

  const copySvg = async () => {
    if (!document) {
      notify('warning', 'Generate a vector document first');
      return;
    }
    try {
      await copyText(document);
      notify('success', 'SVG source copied');
    } catch (error) {
      notify('error', (error as Error).message);
    }
  };

  return (
    <header className="flex h-12 shrink-0 items-center gap-2 overflow-x-auto border-b border-border bg-panel px-2 md:gap-3 md:px-3">
      <div className="flex items-center gap-2">
        <svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true">
          <rect x="1.5" y="1.5" width="21" height="21" rx="4" fill="var(--accent)" />
          <path d="M6 16.5 10 8l3.2 5.2L15.5 10l2.8 6.5" fill="none" stroke="var(--accent-ink)" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
        <span className="whitespace-nowrap text-body font-medium tracking-[-0.02em] max-sm:hidden">Ai_Vector_Studio</span>
        <span className="whitespace-nowrap text-micro text-muted vs-numeric max-sm:hidden">v{appVersion}</span>
      </div>

      <div className="h-5 w-px bg-border" />

      <div className="flex min-w-0 items-center gap-2">
        <span className="max-w-[180px] truncate text-dense text-muted max-md:hidden">{project?.title ?? 'No project'}</span>
        <IconButton label="New project" className="max-sm:hidden" onClick={onNewProject}>
          <FilePlus2 size={16} strokeWidth={1.75} />
        </IconButton>
      </div>

      <div className="ml-auto flex items-center gap-2">
        <div className="flex items-center gap-2 rounded-sm border border-control bg-canvas px-2">
          <StatusDot tone={busy ? 'busy' : active && status === 'error' ? 'error' : active ? 'success' : 'idle'} />
          <select
            aria-label="Model"
            value={providerId ?? ''}
            onChange={(event) => setProviderId(event.target.value || null)}
            className="h-10 max-w-[96px] bg-transparent text-dense text-ink sm:max-w-[140px] md:max-w-[220px]"
          >
            <option value="">No model configured</option>
            {providers.map((provider) => (
              <option key={provider.id} value={provider.id}>
                {provider.name}
                {provider.capabilities.mock ? ' · mock' : ''}
              </option>
            ))}
          </select>
        </div>

        <IconButton label="Copy SVG" onClick={() => void copySvg()} disabled={!document}>
          <Copy size={16} strokeWidth={1.75} />
        </IconButton>
        <IconButton
          ref={downloadRef}
          label="Download SVG"
          aria-busy={exporting}
          title={exporting && exportProgress ? exportProgress : 'Download SVG'}
          onClick={() => void quickDownload()}
          disabled={!document || exporting}
        >
          <Download size={16} strokeWidth={1.75} />
        </IconButton>
        <IconButton label="Settings" onClick={onOpenSettings}>
          <Settings2 size={16} strokeWidth={1.75} />
        </IconButton>
        <IconButton
          label={theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'}
          className="max-sm:hidden"
          onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
        >
          {theme === 'dark' ? <Sun size={16} strokeWidth={1.75} /> : <Moon size={16} strokeWidth={1.75} />}
        </IconButton>
        <IconButton label="Help and about" onClick={onOpenHelp}>
          <CircleHelp size={16} strokeWidth={1.75} />
        </IconButton>
      </div>
    </header>
  );
}