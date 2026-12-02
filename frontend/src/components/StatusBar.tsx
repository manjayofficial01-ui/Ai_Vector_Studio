import { useStudio } from '../store/useStudio';
import { StatusDot } from './ui';

const LABELS: Record<string, string> = {
  empty: 'Ready',
  'image-loaded': 'Image loaded',
  'model-not-configured': 'Model not configured',
  connecting: 'Connecting',
  queued: 'Queued',
  generating: 'Generating',
  continuing: 'Continuing',
  validating: 'Validating',
  completed: 'Completed',
  cancelled: 'Cancelled',
  incomplete: 'Incomplete output',
  error: 'Error',
};

function tone(status: string): 'idle' | 'busy' | 'success' | 'warning' | 'error' {
  if (status === 'error') return 'error';
  if (status === 'incomplete' || status === 'cancelled') return 'warning';
  if (status === 'completed') return 'success';
  if (['generating', 'connecting', 'queued', 'continuing', 'validating'].includes(status)) return 'busy';
  return 'idle';
}

export function StatusBar() {
  const { providers, providerId, status, stats, validation, finalSvg, previewSvg, image } = useStudio();
  const provider = providers.find((item) => item.id === providerId);
  const document = finalSvg || previewSvg;
  const seconds = stats.elapsedMs / 1000;

  const item = (label: string, value: string) => (
    <span className="flex items-center gap-2 whitespace-nowrap">
      <span className="text-muted">{label}</span>
      <span className="vs-numeric text-ink">{value}</span>
    </span>
  );

  return (
    <footer className="flex h-8 shrink-0 items-center gap-4 overflow-x-auto border-t border-border bg-panel px-3 text-micro">
      <span className="flex items-center gap-2 whitespace-nowrap text-ink">
        <StatusDot tone={tone(status)} />
        {LABELS[status] ?? status}
      </span>
      {item('model', provider ? `${provider.model_id || provider.name}${provider.capabilities.mock ? ' · mock' : ''}` : '—')}
      {item('elapsed', `${seconds.toFixed(1)}s`)}
      {item('chars', stats.chars.toLocaleString())}
      {item('speed', stats.tokens != null && seconds > 0
        ? `${(stats.tokens / seconds).toFixed(1)} tok/s${stats.tokensEstimated ? '~' : ''}`
        : `${stats.charsPerSecond.toFixed(0)} ch/s`)}
      {item('take', String(stats.take))}
      {item('validation', validation ? (validation.valid ? 'valid' : 'invalid') : 'pending')}
      {item('svg', `${(document.length / 1024).toFixed(1)} KB`)}
      {item('canvas', image ? `${image.width}×${image.height}` : '—')}
      <span className="ml-auto whitespace-nowrap text-muted">Ai_Vector_Studio · local-first · MIT</span>
    </footer>
  );
}
