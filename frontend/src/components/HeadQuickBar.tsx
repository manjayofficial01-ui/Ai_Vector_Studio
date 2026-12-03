import { Skull } from 'lucide-react';
import { Button } from './ui';
import type { HeadEuler, HeadRig } from '../types';

interface Props {
  headRig: HeadRig;
  busy: boolean;
  onPose: (changes: Partial<HeadEuler>) => void;
  onJaw: (jawDropDeg: number) => void;
  onPreset: (preset: string) => void;
  onRender: () => void;
}

export function HeadQuickBar({ headRig, busy, onPose, onJaw, onPreset, onRender }: Props) {
  const { yaw, pitch, roll } = headRig.pose.eulerDeg;
  const jaw = headRig.loomisScaffold.jawDropDeg;

  return (
    <div
      className="flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-border bg-panel px-3 py-2 text-caption"
      aria-label="Direct head canvas controls"
    >
      <label className="flex items-center gap-2 text-muted">
        <span>Yaw</span>
        <input
          aria-label="Canvas head yaw"
          type="range"
          min={-90}
          max={90}
          step={1}
          value={yaw}
          onChange={(event) => onPose({ yaw: Number(event.target.value) })}
          className="w-20 accent-[var(--accent)]"
        />
        <span className="w-8 vs-numeric text-ink">{yaw.toFixed(0)}°</span>
      </label>
      <label className="flex items-center gap-2 text-muted">
        <span>Pitch</span>
        <input
          aria-label="Canvas head pitch"
          type="range"
          min={-45}
          max={45}
          step={1}
          value={pitch}
          onChange={(event) => onPose({ pitch: Number(event.target.value) })}
          className="w-20 accent-[var(--accent)]"
        />
        <span className="w-8 vs-numeric text-ink">{pitch.toFixed(0)}°</span>
      </label>
      <label className="flex items-center gap-2 text-muted">
        <span>Roll</span>
        <input
          aria-label="Canvas head roll"
          type="range"
          min={-30}
          max={30}
          step={1}
          value={roll}
          onChange={(event) => onPose({ roll: Number(event.target.value) })}
          className="w-16 accent-[var(--accent)]"
        />
        <span className="w-8 vs-numeric text-ink">{roll.toFixed(0)}°</span>
      </label>
      <label className="flex items-center gap-2 text-muted">
        <span>Jaw</span>
        <input
          aria-label="Canvas head jaw drop"
          type="range"
          min={0}
          max={30}
          step={1}
          value={jaw}
          onChange={(event) => onJaw(Number(event.target.value))}
          className="w-16 accent-[var(--accent)]"
        />
        <span className="w-7 vs-numeric text-ink">{jaw.toFixed(0)}°</span>
      </label>
      <select
        aria-label="Canvas head preset"
        value={headRig.proportions.preset}
        onChange={(event) => onPreset(event.target.value)}
        className="h-8 rounded-sm border border-control bg-canvas px-2 text-caption text-ink"
      >
        <option value="realistic_canon">Realistic canon</option>
        <option value="stylized">Stylized</option>
        <option value="caricature">Caricature</option>
      </select>
      <Button
        size="sm"
        variant="primary"
        icon={<Skull size={14} strokeWidth={1.75} />}
        onClick={onRender}
        disabled={busy}
        className="ml-auto"
      >
        {busy ? 'Rendering…' : 'Render head'}
      </Button>
    </div>
  );
}
