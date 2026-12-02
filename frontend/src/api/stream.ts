import type { StudioEvent } from '../types';

export const EVENT_TYPES = [
  'job.started',
  'job.queued',
  'image.preprocessed',
  'model.connected',
  'generation.delta',
  'generation.metrics',
  'generation.checkpoint',
  'preview.updated',
  'continuation.started',
  'validation.started',
  'validation.warning',
  'repair.started',
  'generation.completed',
  'generation.cancelled',
  'generation.failed',
] as const;

/**
 * SSE subscription using the browser's native reconnect. The server assigns
 * `id: <seq>` to each event, so Last-Event-ID is sent automatically on
 * reconnection and the client deduplicates by (jobId, seq).
 */
export function subscribeEvents(
  jobId: string,
  onEvent: (event: StudioEvent) => void,
  afterSeq = 0,
): () => void {
  const query = afterSeq > 0 ? `?lastEventId=${afterSeq}` : '';
  const source = new EventSource(`/api/v1/generations/${jobId}/events${query}`);
  const seen = new Set<number>();

  const handler = (raw: MessageEvent) => {
    try {
      const event = JSON.parse(raw.data) as StudioEvent;
      if (event.seq <= 0 || seen.has(event.seq)) return;
      seen.add(event.seq);
      onEvent(event);
      if (
        event.type === 'generation.completed' ||
        event.type === 'generation.cancelled' ||
        event.type === 'generation.failed'
      ) {
        source.close();
      }
    } catch {
      /* ignore malformed event payload */
    }
  };

  for (const type of EVENT_TYPES) source.addEventListener(type, handler as EventListener);
  return () => source.close();
}
