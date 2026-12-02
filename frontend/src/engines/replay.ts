import { buildPreviewSvg } from './incrementalSvg';
import type { StudioEvent } from '../types';

export interface ReplayFrame {
  seq: number;
  time: number;
  offset: number;
  code: string;
  svg: string;
  take: number;
}

/** Reconstruct the genuine generation progression from recorded events. */
export function buildReplayFrames(events: StudioEvent[]): ReplayFrame[] {
  const ordered = [...events].filter((e) => e.type === 'generation.delta').sort((a, b) => a.seq - b.seq);
  const start = ordered.length ? Date.parse(ordered[0].ts) : 0;
  const frames: ReplayFrame[] = [];
  let code = '';
  for (const event of ordered) {
    code += String(event.data.delta ?? '');
    const preview = buildPreviewSvg(code);
    frames.push({
      seq: event.seq,
      time: Math.max(0, Date.parse(event.ts) - start),
      offset: code.length,
      code,
      svg: preview.svg,
      take: Number(event.data.take ?? 1),
    });
  }
  return frames;
}

export function frameAtTime(frames: ReplayFrame[], elapsedMs: number): ReplayFrame | null {
  if (!frames.length) return null;
  let low = 0;
  let high = frames.length - 1;
  let result = 0;
  while (low <= high) {
    const middle = (low + high) >> 1;
    if (frames[middle].time <= elapsedMs) {
      result = middle;
      low = middle + 1;
    } else {
      high = middle - 1;
    }
  }
  return frames[result];
}

export function replayDuration(frames: ReplayFrame[]): number {
  if (!frames.length) return 0;
  return Math.max(1000, frames[frames.length - 1].time);
}
