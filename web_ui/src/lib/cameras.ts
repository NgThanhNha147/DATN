export type RoiPoint = [number, number];

export type Camera = {
  id: string;
  name: string;
  location: string;
  host: string;
  retention_hours: number;
  roi: RoiPoint[];
};

export type CameraConfig = Pick<Camera, 'name' | 'location' | 'retention_hours' | 'roi'> & {
  url: string;
};

export type CameraHealth = {
  status: 'offline' | 'connecting' | 'online';
  last_frame_at: string | null;
  fps: number | null;
  error: string | null;
};

export type CameraClip = {
  id: string;
  started_at: string;
  duration_s: number;
  video_url: string;
  analyzed_stream_id?: string | null;
};

const camerasPath = '/api/cameras';
const cameraPath = (id: string) => `${camerasPath}/${encodeURIComponent(id)}`;
export const cameraClipPageSize = 20;

async function requestCamera(path: string, failure: string, init?: RequestInit): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(path, { cache: 'no-store', ...init });
  } catch (cause) {
    if (init?.signal?.aborted) throw cause;
    throw new Error(`${failure} Kiểm tra kết nối với máy chủ.`, { cause });
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail = typeof body?.detail === 'string' ? body.detail : '';
    throw new Error(detail || `${failure} (HTTP ${response.status})`);
  }
  return response;
}

async function readCamera<T>(path: string, failure: string, init?: RequestInit): Promise<T> {
  const response = await requestCamera(path, failure, init);
  return response.json().catch(() => { throw new Error(failure); });
}

function configRequest(method: 'POST' | 'PATCH', input: Partial<CameraConfig>): RequestInit {
  return { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(input) };
}

export function fetchCameras(signal: AbortSignal): Promise<Camera[]> {
  return readCamera(camerasPath, 'Không tải được danh sách camera.', { signal });
}

export async function createCamera(input: CameraConfig): Promise<string | undefined> {
  const response = await requestCamera(camerasPath, 'Không thêm được camera.', configRequest('POST', input));
  const body = await response.json().catch(() => null);
  return typeof body?.id === 'string' ? body.id : undefined;
}

export async function updateCamera(id: string, input: Partial<CameraConfig>): Promise<void> {
  await requestCamera(`${cameraPath(id)}/config`, 'Không lưu được cấu hình.', configRequest('PATCH', input));
}

export function fetchCameraHealth(id: string, signal: AbortSignal): Promise<CameraHealth> {
  return readCamera(`${cameraPath(id)}/health`, 'Không đọc được trạng thái camera.', { signal });
}

export async function fetchCameraPreview(id: string, signal: AbortSignal): Promise<Blob> {
  const response = await requestCamera(`${cameraPath(id)}/preview`, 'Không tải được ảnh xem trước.', { signal });
  return response.blob();
}

export function fetchCameraClips(id: string, signal: AbortSignal, before?: string): Promise<CameraClip[]> {
  const filters = new URLSearchParams({ limit: String(cameraClipPageSize) });
  if (before) filters.set('before', before);
  return readCamera(`${cameraPath(id)}/clips?${filters}`, 'Không tải được đoạn ghi.', { signal });
}

export async function analyzeCameraClip(cameraId: string, clipId: string): Promise<string> {
  const failure = 'Không phân tích được đoạn ghi.';
  const path = `${cameraPath(cameraId)}/clips/${encodeURIComponent(clipId)}/analyze`;
  const result = await readCamera<{ stream_id: string }>(path, failure, { method: 'POST' });
  if (!result?.stream_id) throw new Error(failure);
  return result.stream_id;
}
