import { useRef, useState } from 'react';
import {
  Grid2X2,
  Hand,
  Image as ImageIcon,
  Maximize2,
  Minus,
  PenTool,
  Plus,
  RotateCcw,
  Scan,
  Skull,
  SlidersHorizontal,
  SquareDashed,
} from 'lucide-react';
import { Button, EmptyState, IconButton } from './ui';
import { HeadQuickBar } from './HeadQuickBar';
import { useStudio } from '../store/useStudio';
import { useHeadController } from '../hooks/useHeadController';
import { svgToDataUrl } from '../engines/export';

export function PreviewPane() {
  const {
    previewSvg,
    finalSvg,
    imagePreviewUrl,
    zoom,
    setZoom,
    pan,
    setPan,
    showCheckerboard,
    toggleCheckerboard,
    splitView,
    status,
    setTab,
  } = useStudio();
  const { headRig, busy: headBusy, ensureRig, renderRig } = useHeadController();
  const [panMode, setPanMode] = useState(false);
  const [headBarOpen, setHeadBarOpen] = useState(false);
  const dragging = useRef<{ x: number; y: number; panX: number; panY: number } | null>(null);
  const canvasRef = useRef<HTMLDivElement>(null);
  const source = finalSvg || previewSvg;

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

  const onPointerDown = (event: React.PointerEvent) => {
    if (!panMode && event.button !== 1) return;
    dragging.current = { x: event.clientX, y: event.clientY, panX: pan.x, panY: pan.y };
    event.currentTarget.setPointerCapture(event.pointerId);
  };
  const onPointerMove = (event: React.PointerEvent) => {
    if (!dragging.current) return;
    setPan({
      x: dragging.current.panX + event.clientX - dragging.current.x,
      y: dragging.current.panY + event.clientY - dragging.current.y,
    });
  };
  const onPointerUp = () => {
    dragging.current = null;
  };

  const artwork = source ? (
    <div
      className="flex h-full w-full items-center justify-center"
      style={{ transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`, transformOrigin: 'center' }}
    >
      <img
        src={svgToDataUrl(source)}
        alt="Reconstructed vector artwork"
        className="max-h-[88%] max-w-[88%] object-contain shadow-e1"
        draggable={false}
      />
    </div>
  ) : (
    <div className="flex h-full items-center justify-center text-dense text-muted">
      Waiting for the first vector elements…
    </div>
  );

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex h-10 shrink-0 items-center gap-1 border-b border-border px-2">
        <IconButton label="Zoom out" onClick={() => setZoom(zoom / 1.25)}><Minus size={16} strokeWidth={1.75} /></IconButton>
        <span className="w-12 text-center text-caption text-muted vs-numeric">{Math.round(zoom * 100)}%</span>
        <IconButton label="Zoom in" onClick={() => setZoom(zoom * 1.25)}><Plus size={16} strokeWidth={1.75} /></IconButton>
        <IconButton label="Fit to canvas" onClick={() => { setZoom(1); setPan({ x: 0, y: 0 }); }}><Scan size={16} strokeWidth={1.75} /></IconButton>
        <IconButton label="Actual size" onClick={() => setZoom(1)}><SquareDashed size={16} strokeWidth={1.75} /></IconButton>
        <div className="mx-1 h-4 w-px bg-border" />
        <IconButton label="Pan" active={panMode} onClick={() => setPanMode((value) => !value)}><Hand size={16} strokeWidth={1.75} /></IconButton>
        <IconButton label="Transparency checkerboard" active={showCheckerboard} onClick={toggleCheckerboard}><Grid2X2 size={16} strokeWidth={1.75} /></IconButton>
        <IconButton label="Reset viewport" onClick={() => { setZoom(1); setPan({ x: 0, y: 0 }); }}><RotateCcw size={16} strokeWidth={1.75} /></IconButton>
        <IconButton
          label="Fullscreen"
          onClick={() => void canvasRef.current?.requestFullscreen?.()}
        >
          <Maximize2 size={16} strokeWidth={1.75} />
        </IconButton>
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
        {source && (
          <Button
            size="sm"
            variant="secondary"
            icon={<PenTool size={15} strokeWidth={1.75} />}
            onClick={() => setTab('edit')}
          >
            Edit vector
          </Button>
        )}
        <span className="ml-auto text-micro text-muted">
          {status === 'generating' ? 'live preview · sanitized' : source ? 'final document' : ''}
        </span>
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

      {!source && !imagePreviewUrl ? (
        <EmptyState
          icon={<ImageIcon size={24} strokeWidth={1.75} />}
          title="Nothing to preview yet"
          body="Upload an image and run Vectorize, or render the parametric head directly on this canvas."
          action={
            <Button variant="primary" icon={<Skull size={16} strokeWidth={1.75} />} onClick={() => void renderHeadHere()} disabled={headBusy}>
              {headBusy ? 'Rendering…' : 'Render parametric head'}
            </Button>
          }
        />
      ) : (
        <div
          ref={canvasRef}
          onPointerDown={onPointerDown}
          onPointerMove={onPointerMove}
          onPointerUp={onPointerUp}
          className={`relative flex min-h-0 flex-1 overflow-hidden bg-canvas ${showCheckerboard ? 'vs-checker' : ''} ${panMode ? 'cursor-grab active:cursor-grabbing' : ''}`}
        >
          {splitView === 'source-result' && imagePreviewUrl ? (
            <div className="grid h-full w-full grid-cols-2 divide-x divide-border">
              <div className="flex items-center justify-center p-4">
                <img src={imagePreviewUrl} alt="Original reference" className="max-h-full max-w-full object-contain" />
              </div>
              <div>{artwork}</div>
            </div>
          ) : (
            artwork
          )}
        </div>
      )}
    </div>
  );
}
