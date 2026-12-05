import type { StudioEvent } from '../types';
import { apiToken } from './client';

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
  const token = apiToken();
  const params = new URLSearchParams();
  if (afterSeq > 0) params.set('lastEventId', String(afterSeq));
  // EventSource cannot set headers, so the same short-lived token travels in
  // the query string for this same-origin SSE stream.
  if (token) params.set('token', token);
  const query = params.toString();
  const source = new EventSource(
    `/api/v1/generations/${jobId}/events${query ? `?${query}` : ''}`,
  );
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
