export type OperationalEventKind = 'collision' | 'near_miss' | 'manual';
export type OperationalEventSource = 'system' | 'manual';
export type OperationalReviewStatus = 'in_review' | 'confirmed' | 'dismissed' | 'insufficient_evidence';
export type OperationalEventStatus = 'new' | OperationalReviewStatus;

export type OperationalEvent = {
  id: string;
  stream_id: string;
  stream_title: string;
  kind: OperationalEventKind;
  source: OperationalEventSource;
  status: OperationalEventStatus;
  time_s: number;
  duration_s: number;
  video_url: string;
  original_video_url?: string | null;
  thumbnail_url?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
  reviewer?: string | null;
  note?: string | null;
  detector?: string | null;
  tracker?: string | null;
  metric_reliable: boolean;
  history?: Array<{
    status: OperationalEventStatus;
    reviewer?: string | null;
    note?: string | null;
    time_s?: number | null;
    updated_at?: string | null;
  }>;
};

export type CreateOperationalEventInput = {
  stream_id: string;
  time_s: number;
  note?: string;
};

export type ReviewOperationalEventInput = {
  status: OperationalReviewStatus;
  reviewer: string;
  note: string;
  time_s?: number;
};

const kindLabels: Record<OperationalEventKind, string> = {
  collision: 'Va chạm',
  near_miss: 'Suýt va chạm',
  manual: 'Đánh dấu thủ công',
};

const sourceLabels: Record<OperationalEventSource, string> = {
  system: 'Hệ thống',
  manual: 'Thủ công',
};

const statusLabels: Record<OperationalEventStatus, string> = {
  new: 'Mới',
  in_review: 'Đang xem',
  confirmed: 'Đã xác nhận',
  dismissed: 'Không phải sự kiện',
  insufficient_evidence: 'Chưa đủ bằng chứng',
};

export const eventKindLabel = (kind: OperationalEventKind, status?: OperationalEventStatus) =>
  kind === 'collision' && status !== 'confirmed' ? 'Nghi va chạm' : kindLabels[kind];
export const eventSourceLabel = (source: OperationalEventSource) => sourceLabels[source];
export const eventStatusLabel = (status: OperationalEventStatus) => statusLabels[status];

export function formatEventTime(timeS: number | null | undefined, precise = false): string {
  if (timeS == null || !Number.isFinite(timeS) || timeS < 0) return '—';
  const milliseconds = precise ? Math.round(timeS * 1000) : Math.floor(timeS) * 1000;
  const seconds = Math.floor(milliseconds / 1000);
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor(seconds / 60) % 60;
  const clock = `${String(minutes).padStart(2, '0')}:${String(seconds % 60).padStart(2, '0')}`;
  const fraction = precise && milliseconds % 1000
    ? `.${String(milliseconds % 1000).padStart(3, '0').replace(/0+$/, '')}`
    : '';
  return `${hours ? `${String(hours).padStart(2, '0')}:` : ''}${clock}${fraction}`;
}

const dateFormatter = new Intl.DateTimeFormat('vi-VN', { dateStyle: 'short', timeStyle: 'medium' });

export function formatEventDate(value: string | null | undefined): string | null {
  if (!value) return null;
  const timestamp = Date.parse(value);
  return Number.isFinite(timestamp) ? dateFormatter.format(timestamp) : null;
}

const eventsPath = '/api/events';

async function requestEvent(path: string, failureMessage: string, init?: RequestInit): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(path, init);
  } catch (cause) {
    if (init?.signal?.aborted) throw cause;
    throw new Error(failureMessage, { cause });
  }
  if (response.ok) return response;

  const body = await response.json().catch(() => null);
  const detail = body?.detail ?? body?.message;
  const description = Array.isArray(detail)
    ? detail.map((issue) => issue?.msg).filter((msg) => typeof msg === 'string').join(', ')
    : typeof detail === 'string' ? detail.trim() : '';
  throw new Error(description ? `${failureMessage} ${description}` : `${failureMessage} (HTTP ${response.status})`);
}

export async function fetchOperationalEvents(signal?: AbortSignal): Promise<OperationalEvent[]> {
  const failureMessage = 'Không tải được danh sách sự kiện.';
  const response = await requestEvent(eventsPath, failureMessage, { signal });
  const events = await response.json().catch(() => null);
  if (!Array.isArray(events)) throw new Error(failureMessage);
  return events;
}

async function saveOperationalEvent(
  path: string,
  input: CreateOperationalEventInput | ReviewOperationalEventInput,
  failureMessage: string,
): Promise<OperationalEvent> {
  const response = await requestEvent(path, failureMessage, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(input),
  });
  const event = await response.json().catch(() => null);
  if (typeof event?.id !== 'string') throw new Error(failureMessage);
  return event;
}

export function createOperationalEvent(input: CreateOperationalEventInput): Promise<OperationalEvent> {
  return saveOperationalEvent(eventsPath, input, 'Không tạo được sự kiện.');
}

export function reviewOperationalEvent(id: string, input: ReviewOperationalEventInput): Promise<OperationalEvent> {
  return saveOperationalEvent(`${eventsPath}/${encodeURIComponent(id)}/review`, input, 'Không lưu được kết quả duyệt.');
}

function zipFileName(disposition: string | null, id: string): string {
  const utf8Name = disposition?.match(/(?:^|;)\s*filename\*=UTF-8'[^']*'([^;]+)/i)?.[1];
  const plainName = disposition?.match(/(?:^|;)\s*filename\s*=\s*(?:"([^"]+)"|([^;]+))/i);
  let name = plainName?.[1] ?? plainName?.[2] ?? '';
  if (utf8Name) {
    try {
      name = decodeURIComponent(utf8Name.trim());
    } catch {
      // A malformed extended filename can still have a valid plain filename.
    }
  }
  name = name.split(/[/\\]/).pop()?.trim() ?? '';
  return name.toLowerCase().endsWith('.zip') ? name : `event-${encodeURIComponent(id)}.zip`;
}

export async function downloadOperationalEvent(id: string): Promise<void> {
  const failureMessage = 'Không xuất được hồ sơ sự kiện.';
  const response = await requestEvent(`${eventsPath}/${encodeURIComponent(id)}/export`, failureMessage, { method: 'POST' });
  const blob = await response.blob();
  if (!blob.size || /text\/html|json/i.test(blob.type)) throw new Error(failureMessage);

  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = zipFileName(response.headers.get('Content-Disposition'), id);
  document.body.appendChild(link);
  try {
    link.click();
  } finally {
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
}
