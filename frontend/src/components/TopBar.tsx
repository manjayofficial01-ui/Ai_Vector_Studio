import { useState } from 'react';
import {
  ChevronDown,
  CircleHelp,
  Copy,
  Download,
  FilePlus2,
  Moon,
  Settings2,
  Sun,
} from 'lucide-react';
import { Button, IconButton, StatusDot } from './ui';
import { useStudio } from '../store/useStudio';
import { copyText, downloadExportResult, downloadText, exportRaster, type RasterFormat } from '../engines/export';
import { exportLayeredPsd } from '../engines/psd';
import { api } from '../api/client';
import { COLOR } from '../styles/colorTokens';

interface Props {
  onNewProject: () => void;
  onOpenSettings: () => void;
  onOpenHelp: () => void;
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
  const [menuOpen, setMenuOpen] = useState(false);
  const [exporting, setExporting] = useState(false);

  const active = providers.find((provider) => provider.id === providerId);
  const document = finalSvg || previewSvg;
  const busy = status === 'generating' || status === 'connecting' || status === 'validating' || status === 'continuing';

  const quickDownload = async () => {
    if (!document) return;
    try {
      const result = await api.exportFile(document, 'svg', undefined, generation?.id);
      downloadText(result.content, result.filename, result.mime);
      notify('success', 'SVG downloaded');
    } catch (error) {
      notify('error', (error as Error).message);
    }
  };

  const runExport = async (kind: string) => {
    setMenuOpen(false);
    if (!document) {
      notify('warning', 'Generate a vector document first');
      return;
    }
    setExporting(true);
    try {
      if (kind === 'copy') {
        await copyText(document);
        notify('success', 'SVG source copied');
        return;
      }
      if (kind === 'svg' || kind === 'svg-browser' || kind === 'svg-editor' || kind === 'svg-compact' || kind === 'svgz' || kind === 'pdf' || kind === 'eps' || kind === 'dxf' || kind === 'ase' || kind === 'raw' || kind === 'project') {
        const result = await api.exportFile(
          document,
          kind,
          {
            id: project?.id,
            title: project?.title,
            imageId: image?.id,
          },
          generation?.id,
        );
        downloadExportResult(result);
        notify('success', `${kind} exported`);
        return;
      }
      if (kind === 'png') {
        await exportRaster(document, 'vector-studio.png', { width: 2048, height: 2048, format: 'png' });
        notify('success', 'PNG exported at 2048px');
        return;
      }
      if (kind === 'jpeg') {
        await exportRaster(document, 'vector-studio.jpg', {
          width: 2048,
          height: 2048,
          format: 'jpeg',
          background: COLOR.neutral50,
          quality: 0.92,
        });
        notify('success', 'JPEG exported at 2048px');
        return;
      }
      if (kind === 'psd') {
        try {
          const layerCount = await exportLayeredPsd(document, 'vector-studio.psd', {
            width: 2048,
            height: 2048,
            dpi: 300,
          });
          if (layerCount !== null) {
            notify('success', `PSD exported at 2048px (${layerCount} layer${layerCount === 1 ? '' : 's'})`);
            return;
          }
        } catch {
          // No separable layers or rasterization failed — fall through to flat.
        }
        await exportRaster(document, 'vector-studio.psd', {
          width: 2048,
          height: 2048,
          format: 'psd',
          dpi: 300,
        });
        notify('success', 'PSD exported at 2048px (flattened)');
        return;
      }
      if (kind === 'webp' || kind === 'tiff' || kind === 'bmp' || kind === 'ico') {
        const size = kind === 'ico' ? { width: 256, height: 256 } : { width: 2048, height: 2048 };
        await exportRaster(document, `vector-studio.${kind}`, {
          ...size,
          format: kind as RasterFormat,
          // 24-bit BMP has no alpha channel; JPEG/WebP flatten too. TIFF
          // and ICO keep the transparent background.
          background: kind === 'bmp' ? COLOR.neutral50 : undefined,
          dpi: 300,
          quality: 0.92,
        });
        notify('success', `${kind.toUpperCase()} exported at ${size.width}px`);
        return;
      }
    } catch (error) {
      notify('error', (error as Error).message);
    } finally {
      setExporting(false);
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

        <div className="relative">
          <Button aria-label="Export" onClick={() => setMenuOpen((open) => !open)} icon={<Download size={16} strokeWidth={1.75} />} disabled={!document || exporting}>
            <span className="max-md:hidden">Export</span>
            <ChevronDown size={16} strokeWidth={1.75} className="max-md:hidden" />
          </Button>
          {menuOpen && (
            <div
              role="menu"
              className="absolute right-0 top-10 z-30 max-h-[70vh] w-56 overflow-y-auto rounded-md border border-control bg-surface p-1 shadow-e2"
              onMouseLeave={() => setMenuOpen(false)}
              onKeyDown={(event) => {
                if (event.key === 'Escape') {
                  setMenuOpen(false);
                  return;
                }
                if (!['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(event.key)) return;
                event.preventDefault();
                const items = Array.from(event.currentTarget.querySelectorAll<HTMLButtonElement>('[role="menuitem"]'));
                const current = items.indexOf(window.document.activeElement as HTMLButtonElement);
                const next = event.key === 'Home' ? 0 : event.key === 'End' ? items.length - 1
                  : event.key === 'ArrowDown' ? (current + 1) % items.length
                  : (current - 1 + items.length) % items.length;
                items[next]?.focus();
              }}
            >
              {[
                ['copy', 'Copy SVG source'],
                ['svg', 'SVG — original'],
                ['svg-browser', 'SVG — browser optimized'],
                ['svg-editor', 'SVG — design editor'],
                ['svg-compact', 'SVG — compact'],
                ['svgz', 'SVGZ — compressed'],
                ['dxf', 'DXF — CAD / laser (mm)'],
                ['ase', 'ASE — Adobe swatches'],
                ['eps', 'EPS — PostScript vector'],
                ['pdf', 'PDF — true vector'],
                ['png', 'PNG — 2048px'],
                ['jpeg', 'JPEG — 2048px'],
                ['webp', 'WebP — web raster'],
                ['tiff', 'TIFF — print (300 DPI)'],
                ['bmp', 'BMP — uncompressed'],
                ['psd', 'PSD — Photoshop (layered)'],
                ['ico', 'ICO — favicon 256px'],
                ['raw', 'Raw generation text'],
                ['project', 'Project JSON'],
              ].map(([kind, label], index) => (
                <button
                  key={kind}
                  role="menuitem"
                  autoFocus={index === 0}
                  type="button"
                  onClick={() => void runExport(kind)}
                  className="flex h-8 w-full items-center rounded-sm px-2 text-left text-dense text-ink hover:bg-surface-hover"
                >
                  {label}
                </button>
              ))}
            </div>
          )}
        </div>

        <IconButton label="Copy SVG" className="max-md:hidden" onClick={() => void runExport('copy')} disabled={!document}>
          <Copy size={16} strokeWidth={1.75} />
        </IconButton>
        <IconButton label="Download SVG" className="max-md:hidden" onClick={() => void quickDownload()} disabled={!document}>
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
