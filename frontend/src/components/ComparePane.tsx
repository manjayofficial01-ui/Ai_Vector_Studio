import { useEffect, useMemo, useState } from 'react';
import { Columns2, GitCompareArrows, Layers2, ScanLine, Sparkles } from 'lucide-react';
import { Button, EmptyState, IconButton } from './ui';
import { useStudio } from '../store/useStudio';
import { canvasDataUrl } from '../engines/export';
import { api } from '../api/client';

type Mode = 'side' | 'slider' | 'overlay' | 'difference';

export function ComparePane() {
  const { image, finalSvg, previewSvg, compareMetrics, setCompareMetrics, notify } = useStudio();
  const [mode, setMode] = useState<Mode>('side');
  const [slider, setSlider] = useState(50);
  const [rendered, setRendered] = useState('');
  const [analyzing, setAnalyzing] = useState(false);
  const source = finalSvg || previewSvg;
  const originalUrl = useMemo(
    () => (image ? `/api/v1/images/${image.id}/file` : ''),
    [image],
  );

  useEffect(() => {
    let active = true;
    if (!source || !image) return;
    const width = Math.min(1024, image.width);
    const height = Math.max(1, Math.round((width * image.height) / image.width));
    void canvasDataUrl(source, width, height)
      .then((value) => { if (active) setRendered(value); })
      .catch(() => { if (active) setRendered(''); });
    return () => { active = false; };
  }, [source, image]);

  const analyze = async () => {
    if (!originalUrl || !rendered) return;
    setAnalyzing(true);
    try {
      const originalData = await new Promise<string>((resolve, reject) => {
        const reader = new FileReader();
        fetch(originalUrl)
          .then((response) => response.blob())
          .then((blob) => {
            reader.onload = () => resolve(String(reader.result));
            reader.onerror = () => reject(new Error('Could not read original image'));
            reader.readAsDataURL(blob);
          })
          .catch(reject);
      });
      const result = await api.compare(originalData, rendered);
      setCompareMetrics(result.metrics);
      notify('info', result.notes[0]);
    } catch (error) {
      notify('error', (error as Error).message);
    } finally {
      setAnalyzing(false);
    }
  };

  if (!image || !source) {
    return (
      <EmptyState
        icon={<GitCompareArrows size={24} strokeWidth={1.75} />}
        title="Nothing to compare"
        body="Comparison becomes available after a vector document exists. Upload an image and generate a result."
      />
    );
  }

  const modes: Array<[Mode, React.ReactNode, string]> = [
    ['side', <Columns2 size={16} strokeWidth={1.75} />, 'Side by side'],
    ['slider', <ScanLine size={16} strokeWidth={1.75} />, 'Before / after slider'],
    ['overlay', <Layers2 size={16} strokeWidth={1.75} />, 'Opacity overlay'],
    ['difference', <Sparkles size={16} strokeWidth={1.75} />, 'Difference view'],
  ];

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex h-10 shrink-0 items-center gap-2 border-b border-border px-3">
        {modes.map(([value, icon, label]) => (
          <IconButton key={value} label={label} active={mode === value} onClick={() => setMode(value)}>
            {icon}
          </IconButton>
        ))}
        <Button className="ml-auto" onClick={() => void analyze()} disabled={analyzing || !rendered}>
          {analyzing ? 'Analyzing…' : 'Analyze fidelity'}
        </Button>
      </div>

      {mode === 'slider' && (
        <input
          aria-label="Comparison slider"
          type="range"
          min={0}
          max={100}
          value={slider}
          onChange={(event) => setSlider(Number(event.target.value))}
          className="mx-4 mt-2 w-[calc(100%-2rem)] accent-[var(--accent)]"
        />
      )}

      <div className="relative min-h-0 flex-1 overflow-hidden p-4">
        {mode === 'side' && (
          <div className="grid h-full grid-cols-2 gap-4">
            <figure className="flex min-h-0 flex-col items-center justify-center rounded-md border border-border bg-canvas">
              <img src={originalUrl} alt="Original raster" className="max-h-[90%] max-w-[90%] object-contain" />
              <figcaption className="pb-3 pt-1 text-caption text-muted">Original</figcaption>
            </figure>
            <figure className="flex min-h-0 flex-col items-center justify-center rounded-md border border-border bg-canvas">
              {rendered && <img src={rendered} alt="Rasterized SVG" className="max-h-[90%] max-w-[90%] object-contain" />}
              <figcaption className="pb-3 pt-1 text-caption text-muted">Reconstructed SVG</figcaption>
            </figure>
          </div>
        )}
        {mode !== 'side' && (
          <div className="relative mx-auto h-full w-full max-w-[900px] overflow-hidden rounded-md border border-border bg-canvas">
            <img src={originalUrl} alt="Original reference" className="absolute inset-0 h-full w-full object-contain" />
            {rendered && (
              <img
                src={rendered}
                alt="Reconstructed overlay"
                className={`absolute inset-0 h-full w-full object-contain ${
                  mode === 'difference' ? 'mix-blend-difference' : mode === 'overlay' ? 'opacity-50' : ''
                }`}
                style={mode === 'slider' ? { clipPath: `inset(0 0 0 ${slider}%)` } : undefined}
              />
            )}
            {mode === 'slider' && (
              <div className="pointer-events-none absolute inset-y-0 w-px bg-accent" style={{ left: `${slider}%` }} />
            )}
          </div>
        )}
      </div>

      <div className="max-h-32 shrink-0 overflow-y-auto border-t border-border bg-panel px-4 py-2">
        {compareMetrics ? (
          <div className="flex flex-wrap gap-x-6 gap-y-1">
            {Object.entries(compareMetrics).map(([key, value]) => (
              <div key={key} className="text-caption">
                <span className="text-muted">{key}: </span>
                <span className="vs-numeric text-ink">{value.toFixed(4)}</span>
              </div>
            ))}
            <p className="w-full text-micro text-muted">
              Descriptive diagnostics only — these metrics do not establish semantic fidelity.
            </p>
          </div>
        ) : (
          <p className="text-micro text-muted">Run Analyze fidelity for SSIM, edge, color and pixel diagnostics.</p>
        )}
      </div>
    </div>
  );
}
