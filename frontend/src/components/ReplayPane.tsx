import { useEffect, useMemo, useRef, useState } from 'react';
import { Download, Pause, Play, RotateCcw } from 'lucide-react';
import { Button, EmptyState, IconButton } from './ui';
import { useStudio } from '../store/useStudio';
import { buildReplayFrames, frameAtTime, replayDuration } from '../engines/replay';
import { exportReplayWebM, svgToDataUrl, webmSupported } from '../engines/export';
import { Film } from 'lucide-react';

type Mode = 'drawing' | 'code' | 'combined';

export function ReplayPane() {
  const { events, replay, setReplay, notify } = useStudio();
  const [mode, setMode] = useState<Mode>('combined');
  const [exporting, setExporting] = useState(false);
  const startRef = useRef(0);
  const baseRef = useRef(0);

  const frames = useMemo(() => buildReplayFrames(events), [events]);
  const duration = useMemo(() => replayDuration(frames), [frames]);
  const frame = frameAtTime(frames, replay.positionMs);

  useEffect(() => {
    if (!replay.playing) return;
    startRef.current = performance.now();
    baseRef.current = replay.positionMs;
    let handle = 0;
    const tick = () => {
      const elapsed = performance.now() - startRef.current;
      const next = baseRef.current + elapsed * replay.speed;
      if (next >= duration) {
        setReplay({ positionMs: duration, playing: false });
        return;
      }
      setReplay({ positionMs: next });
      handle = requestAnimationFrame(tick);
    };
    handle = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(handle);
  }, [replay.playing, replay.speed, duration, setReplay]);

  if (!frames.length) {
    return (
      <EmptyState
        icon={<Film size={24} strokeWidth={1.75} />}
        title="No recorded generation"
        body="Replay uses the actual streamed deltas from a generation. Run Vectorize to create a record."
      />
    );
  }

  const runExport = async () => {
    setExporting(true);
    try {
      await exportReplayWebM(frames, duration, 1024, 1024, (ratio) => {
        if (Math.floor(ratio * 10) !== Math.floor(((ratio - 0.001) * 10))) {
          setReplay({ positionMs: ratio * duration });
        }
      });
      notify('success', 'WebM replay exported');
    } catch (error) {
      notify('error', (error as Error).message);
    } finally {
      setExporting(false);
    }
  };

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex h-10 shrink-0 items-center gap-2 border-b border-border px-3">
        <IconButton
          label={replay.playing ? 'Pause replay' : 'Play replay'}
          onClick={() => setReplay({ playing: !replay.playing, positionMs: replay.positionMs >= duration ? 0 : replay.positionMs })}
        >
          {replay.playing ? <Pause size={16} strokeWidth={1.75} /> : <Play size={16} strokeWidth={1.75} />}
        </IconButton>
        <IconButton label="Restart replay" onClick={() => setReplay({ playing: false, positionMs: 0 })}>
          <RotateCcw size={16} strokeWidth={1.75} />
        </IconButton>
        <span className="text-caption text-muted vs-numeric">{(replay.positionMs / 1000).toFixed(1)}s / {(duration / 1000).toFixed(1)}s</span>
        <div className="ml-4 flex gap-1">
          {(['drawing', 'code', 'combined'] as Mode[]).map((option) => (
            <button
              key={option}
              type="button"
              onClick={() => setMode(option)}
              className={`h-8 rounded-sm px-2 text-caption capitalize ${mode === option ? 'bg-accent text-accent-ink' : 'text-muted hover:text-ink'}`}
            >
              {option}
            </button>
          ))}
        </div>
        <select
          aria-label="Playback speed"
          value={replay.speed}
          onChange={(event) => setReplay({ speed: Number(event.target.value) })}
          className="ml-auto h-10 rounded-sm border border-control bg-canvas px-2 text-dense"
        >
          {[0.5, 1, 2, 4].map((speed) => <option key={speed} value={speed}>{speed}×</option>)}
        </select>
        <Button
          icon={<Download size={16} strokeWidth={1.75} />}
          onClick={() => void runExport()}
          disabled={exporting || !webmSupported()}
          title={webmSupported() ? 'Export drawing process as WebM' : 'WebM recording is unsupported in this browser'}
        >
          {exporting ? 'Recording…' : 'WebM'}
        </Button>
      </div>

      <input
        aria-label="Replay timeline"
        type="range"
        min={0}
        max={duration}
        value={Math.min(replay.positionMs, duration)}
        onChange={(event) => setReplay({ positionMs: Number(event.target.value), playing: false })}
        className="mx-4 mt-2 w-[calc(100%-2rem)] accent-[var(--accent)]"
      />

      <div className={`grid min-h-0 flex-1 gap-2 p-4 ${mode === 'combined' ? 'grid-cols-2' : 'grid-cols-1'}`}>
        {mode !== 'code' && (
          <div className="flex items-center justify-center overflow-hidden rounded-md border border-border bg-canvas">
            {frame?.svg ? (
              <img src={svgToDataUrl(frame.svg)} alt="Replay frame" className="max-h-full max-w-full object-contain" />
            ) : (
              <span className="text-dense text-muted">No vector elements yet at this point</span>
            )}
          </div>
        )}
        {mode !== 'drawing' && (
          <pre className="vs-mono overflow-auto rounded-md border border-border bg-canvas p-3 text-caption leading-relaxed text-ink">
            {frame?.code?.slice(-8000) || '// waiting for first delta'}
          </pre>
        )}
      </div>
      <div className="flex h-8 shrink-0 items-center justify-between border-t border-border px-4 text-micro text-muted">
        <span>{frames.length} recorded deltas · take {frame?.take ?? 1}</span>
        <span>{frame?.offset ?? 0} chars at this frame</span>
      </div>
    </div>
  );
}
