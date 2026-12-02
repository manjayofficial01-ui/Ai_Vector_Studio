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
import { copyText, downloadText, exportPdf, exportRaster } from '../engines/export';
import { api } from '../api/client';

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
      if (kind === 'svg' || kind === 'svg-browser' || kind === 'svg-editor' || kind === 'svg-compact' || kind === 'raw' || kind === 'project') {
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
        downloadText(result.content, result.filename, result.mime);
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
          background: '#ffffff',
          quality: 0.92,
        });
        notify('success', 'JPEG exported at 2048px');
        return;
      }
      if (kind === 'pdf') {
        exportPdf(document, project?.title ?? 'Vector Studio');
        notify('info', 'Print dialog opened — choose Save as PDF');
      }
    } catch (error) {
      notify('error', (error as Error).message);
    } finally {
      setExporting(false);
    }
  };

  return (
    <header className="flex h-12 shrink-0 items-center gap-3 border-b border-border bg-panel px-3">
      <div className="flex items-center gap-2">
        <svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true">
          <rect x="1.5" y="1.5" width="21" height="21" rx="4" fill="var(--accent)" />
          <path d="M6 16.5 10 8l3.2 5.2L15.5 10l2.8 6.5" fill="none" stroke="var(--accent-ink)" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
        <span className="text-dense font-semibold tracking-[-0.01em]">Vector Studio</span>
      </div>

      <div className="h-5 w-px bg-border" />

      <div className="flex min-w-0 items-center gap-1.5">
        <span className="max-w-[180px] truncate text-dense text-muted">{project?.title ?? 'No project'}</span>
        <IconButton label="New project" onClick={onNewProject}>
          <FilePlus2 size={16} strokeWidth={1.75} />
        </IconButton>
      </div>

      <div className="ml-auto flex items-center gap-2">
        <div className="flex items-center gap-1.5 rounded-sm border border-border bg-canvas px-2">
          <StatusDot tone={busy ? 'busy' : active && status === 'error' ? 'error' : active ? 'success' : 'idle'} />
          <select
            aria-label="Model"
            value={providerId ?? ''}
            onChange={(event) => setProviderId(event.target.value || null)}
            className="h-8 max-w-[220px] bg-transparent text-dense text-ink outline-none"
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
          <Button onClick={() => setMenuOpen((open) => !open)} icon={<Download size={15} strokeWidth={1.75} />} disabled={!document || exporting}>
            Export
            <ChevronDown size={13} strokeWidth={1.75} />
          </Button>
          {menuOpen && (
            <div
              role="menu"
              className="absolute right-0 top-9 z-30 w-56 rounded-md border border-border bg-surface p-1 shadow-e2"
              onMouseLeave={() => setMenuOpen(false)}
            >
              {[
                ['copy', 'Copy SVG source'],
                ['svg', 'SVG — original'],
                ['svg-browser', 'SVG — browser optimized'],
                ['svg-editor', 'SVG — design editor'],
                ['svg-compact', 'SVG — compact'],
                ['png', 'PNG — 2048px'],
                ['jpeg', 'JPEG — 2048px'],
                ['pdf', 'PDF — via print (vector)'],
                ['raw', 'Raw generation text'],
                ['project', 'Project JSON'],
              ].map(([kind, label]) => (
                <button
                  key={kind}
                  role="menuitem"
                  type="button"
                  onClick={() => void runExport(kind)}
                  className="flex h-8 w-full items-center rounded-sm px-2 text-left text-dense text-ink hover:bg-border"
                >
                  {label}
                </button>
              ))}
            </div>
          )}
        </div>

        <IconButton label="Copy SVG" onClick={() => void runExport('copy')} disabled={!document}>
          <Copy size={16} strokeWidth={1.75} />
        </IconButton>
        <IconButton label="Download SVG" onClick={() => void quickDownload()} disabled={!document}>
          <Download size={16} strokeWidth={1.75} />
        </IconButton>
        <IconButton label="Settings" onClick={onOpenSettings}>
          <Settings2 size={16} strokeWidth={1.75} />
        </IconButton>
        <IconButton
          label={theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'}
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
