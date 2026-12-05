import { useEffect, useRef, useState } from 'react';
import { Columns2, GitCompareArrows, Layers2, ScanLine, Skull, SlidersHorizontal, Sparkles } from 'lucide-react';
import { Button, EmptyState, IconButton } from './ui';
import { HeadQuickBar } from './HeadQuickBar';
import { useStudio } from '../store/useStudio';
import { useHeadController } from '../hooks/useHeadController';
import { canvasDataUrl, svgToDataUrl } from '../engines/export';
import { api } from '../api/client';

type Mode = 'side' | 'slider' | 'overlay' | 'difference';

export function ComparePane() {
  const { image, finalSvg, previewSvg, compareMetrics, setCompareMetrics, notify } = useStudio();
  const { headRig, busy: headBusy, ensureRig, renderRig } = useHeadController();
  const [mode, setMode] = useState<Mode>('side');
  const [slider, setSlider] = useState(50);
  const [rendered, setRendered] = useState('');
  const [analyzing, setAnalyzing] = useState(false);
  const [headBarOpen, setHeadBarOpen] = useState(false);
  const source = finalSvg || previewSvg;
  // The API requires a Bearer token when configured (the desktop always sets
  // one), and an <img> cannot send headers — so fetch the bytes with auth and
  // hand the DOM a blob: URL instead of a bare API URL.
  const originalBlob = useRef<Blob | null>(null);
  const [originalUrl, setOriginalUrl] = useState('');

  useEffect(() => {
    let active = true;
    let objectUrl = '';
    if (!image) {
      setOriginalUrl('');
      originalBlob.current = null;
      return;
    }
    api
      .imageBlob(image.id)
      .then((blob) => {
        if (!active) return;
        originalBlob.current = blob;
        objectUrl = URL.createObjectURL(blob);
        setOriginalUrl(objectUrl);
      })
      .catch(() => {
        if (active) {
          originalBlob.current = null;
          setOriginalUrl('');
        }
      });
    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [image]);

  useEffect(() => {
    let active = true;
    if (!source || !image) {
      setRendered('');
      return;
    }
    const width = Math.min(1024, image.width);
    const height = Math.max(1, Math.round((width * image.height) / image.width));
    void canvasDataUrl(source, width, height, true)
      .then((value) => { if (active) setRendered(value); })
      .catch(() => { if (active) setRendered(''); });
    return () => { active = false; };
  }, [source, image]);

  const renderHeadHere = async () => {
    setHeadBarOpen(true);
    await renderRig();
  };

  const toggleHeadBar = async () => {
    if (!headBarOpen) {
      await ensureRig();
    }
    setHeadBarOpen((open) => !open);
  };

  const updateHeadAndRender = (mutate: (rig: NonNullable<typeof headRig>) => NonNullable<typeof headRig>) => {
    if (!headRig) return;
    const next = mutate(headRig);
    useStudio.getState().setHeadRig(next);
    void renderRig(next, { silent: true });
  };

  const analyze = async () => {
    if (!originalBlob.current || !rendered) return;
    setAnalyzing(true);
    try {
      const originalData = await new Promise<string>((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result));
        reader.onerror = () => reject(new Error('Could not read original image'));
        reader.readAsDataURL(originalBlob.current!);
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

  const modes: Array<[Mode, React.ReactNode, string]> = [
    ['side', <Columns2 size={16} strokeWidth={1.75} />, 'Side by side'],
    ['slider', <ScanLine size={16} strokeWidth={1.75} />, 'Before / after slider'],
    ['overlay', <Layers2 size={16} strokeWidth={1.75} />, 'Opacity overlay'],
    ['difference', <Sparkles size={16} strokeWidth={1.75} />, 'Difference view'],
  ];

  const vectorPreviewUrl = source ? svgToDataUrl(source) : '';

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex h-10 shrink-0 items-center gap-2 border-b border-border px-3">
        {modes.map(([value, icon, label]) => (
          <IconButton key={value} label={label} active={mode === value} onClick={() => setMode(value)}>
            {icon}
          </IconButton>
        ))}
        <div className="mx-1 h-4 w-px bg-border" />
        <Button
          size="sm"
          icon={<Skull size={16} strokeWidth={1.75} />}
          onClick={() => void renderHeadHere()}
          disabled={headBusy}
        >
          {headBusy ? 'Rendering…' : 'Render head'}
        </Button>
        <IconButton label="Head pose controls" active={headBarOpen} onClick={() => void toggleHeadBar()}>
          <SlidersHorizontal size={16} strokeWidth={1.75} />
        </IconButton>
        <Button className="ml-auto" onClick={() => void analyze()} disabled={analyzing || !rendered || !image}>
          {analyzing ? 'Analyzing…' : 'Analyze fidelity'}
        </Button>
      </div>

      {headBarOpen && headRig && (
        <HeadQuickBar
          headRig={headRig}
          busy={headBusy}
          onPose={(changes) =>
            updateHeadAndRender((rig) => ({
              ...rig,
              pose: { ...rig.pose, eulerDeg: { ...rig.pose.eulerDeg, ...changes } },
            }))
          }
          onJaw={(jawDropDeg) =>
            updateHeadAndRender((rig) => ({
              ...rig,
              loomisScaffold: { ...rig.loomisScaffold, jawDropDeg },
            }))
          }
          onPreset={(preset) =>
            updateHeadAndRender((rig) => ({
              ...rig,
              proportions: { ...rig.proportions, preset },
            }))
          }
          onRender={() => void renderRig()}
        />
      )}

      {!source && !image ? (
        <EmptyState
          icon={<GitCompareArrows size={24} strokeWidth={1.75} />}
          title="Nothing to compare"
          body="Upload an image and vectorize it, or render the parametric head directly onto this canvas."
          action={
            <Button variant="primary" icon={<Skull size={16} strokeWidth={1.75} />} onClick={() => void renderHeadHere()} disabled={headBusy}>
              {headBusy ? 'Rendering…' : 'Render parametric head'}
            </Button>
          }
        />
      ) : (
        <>
          {mode === 'slider' && image && source && (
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
            {mode === 'side' || !image || !source ? (
              <div className={`grid h-full gap-4 ${image && source ? 'grid-cols-2' : 'grid-cols-1'}`}>
                {image && (
                  <figure className="flex min-h-0 flex-col items-center justify-center rounded-md border border-border bg-canvas">
                    <img src={originalUrl} alt="Original raster" className="max-h-[90%] max-w-[90%] object-contain" />
                    <figcaption className="pb-3 pt-1 text-caption text-muted">Original</figcaption>
                  </figure>
                )}
                {source ? (
                  <figure className="flex min-h-0 flex-col items-center justify-center rounded-md border border-border bg-canvas">
                    <img src={vectorPreviewUrl} alt="Reconstructed SVG" className="max-h-[90%] max-w-[90%] object-contain" />
                    <figcaption className="pb-3 pt-1 text-caption text-muted">Reconstructed SVG</figcaption>
                  </figure>
                ) : (
                  <div className="flex min-h-0 flex-col items-center justify-center gap-3 rounded-md border border-dashed border-border bg-canvas p-6 text-center">
                    <p className="text-dense text-muted">No SVG rendered yet. Vectorize the image or render the parametric head right here.</p>
                    <Button variant="primary" icon={<Skull size={16} strokeWidth={1.75} />} onClick={() => void renderHeadHere()} disabled={headBusy}>
                      {headBusy ? 'Rendering…' : 'Render head here'}
                    </Button>
                  </div>
                )}
              </div>
            ) : (
              <div className="relative mx-auto h-full w-full max-w-[900px] overflow-hidden rounded-md border border-border bg-canvas">
                <img src={originalUrl} alt="Original reference" className="absolute inset-0 h-full w-full object-contain" />
                {vectorPreviewUrl && (
                  <img
                    src={vectorPreviewUrl}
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
        </>
      )}
    </div>
  );
}
