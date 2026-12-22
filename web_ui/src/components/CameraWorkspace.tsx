import { useEffect, useId, useRef, useState } from 'react';
import type { CSSProperties, MouseEvent } from 'react';
import { Alert, Button, Card, Empty, Form, Input, InputNumber, Modal, Spin, Tag } from 'antd';
import { EditOutlined, PlayCircleOutlined, PlusOutlined, ReloadOutlined, VideoCameraOutlined } from '@ant-design/icons';
import {
  analyzeCameraClip, cameraClipPageSize, createCamera, fetchCameraClips, fetchCameraHealth, fetchCameraPreview, fetchCameras, updateCamera,
} from '../lib/cameras';
import type { Camera, CameraClip, CameraConfig, CameraHealth, RoiPoint } from '../lib/cameras';
import './CameraWorkspace.css';

type CameraWorkspaceProps = { onOpenStream: (id: string) => void };
type Frame = { url: string; ratio: number };
type CameraFields = Omit<CameraConfig, 'roi'>;
type ClipAnalysis = { status: 'pending' } | { status: 'done'; streamId: string } | { status: 'error'; message: string };
type NewCamera = { id?: string; name: string; location: string; previousIds: Set<string> };

const healthLabels = {
  offline: { color: 'error', title: 'Ngoại tuyến', preview: 'Camera ngoại tuyến.' },
  connecting: { color: 'processing', title: 'Đang kết nối', preview: 'Đang chờ camera gửi hình ảnh…' },
  online: { color: 'success', title: 'Trực tuyến', preview: 'Đang tải ảnh xem trước…' },
};

const dateFormat = new Intl.DateTimeFormat('vi-VN', { dateStyle: 'short', timeStyle: 'medium' });
const numberFormat = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 2 });
const maxRoiPoints = 20;
const errorMessage = (error: unknown, fallback: string) => error instanceof Error ? error.message : fallback;
const analysisKey = (cameraId: string, clipId: string) => JSON.stringify([cameraId, clipId]);

function formatDate(value: string | null): string {
  const timestamp = value ? Date.parse(value) : NaN;
  return Number.isFinite(timestamp) ? dateFormat.format(timestamp) : '—';
}

export function CameraWorkspace({ onOpenStream }: CameraWorkspaceProps) {
  const titleId = useId();
  const listTitleId = useId();
  const [cameras, setCameras] = useState<Camera[]>([]);
  const [selectedId, setSelectedId] = useState<string>();
  const [listLoading, setListLoading] = useState(true);
  const [listError, setListError] = useState<string>();
  const [listVersion, setListVersion] = useState(0);
  const [adding, setAdding] = useState(false);
  const [notice, setNotice] = useState('');
  const [analyses, setAnalyses] = useState<Record<string, ClipAnalysis>>({});
  const pendingCamera = useRef<NewCamera | null>(null);
  const pendingAnalyses = useRef(new Set<string>());
  const camera = cameras.find((item) => item.id === selectedId) ?? cameras[0];

  useEffect(() => {
    const controller = new AbortController();
    setListLoading(true);
    setListError(undefined);

    fetchCameras(controller.signal).then((items) => {
      if (controller.signal.aborted) return;
      const pending = pendingCamera.current;
      let created: Camera | undefined;
      if (pending) {
        created = pending.id
          ? items.find((item) => item.id === pending.id)
          : items.find((item) => !pending.previousIds.has(item.id) && item.name === pending.name && item.location === pending.location);
        pendingCamera.current = null;
      }
      setCameras(items);
      setSelectedId((current) => created?.id ?? (items.find((item) => item.id === current) ?? items[0])?.id);
    }).catch((error: unknown) => {
      if (!controller.signal.aborted) setListError(errorMessage(error, 'Không tải được danh sách camera.'));
    }).finally(() => {
      if (!controller.signal.aborted) setListLoading(false);
    });

    return () => controller.abort();
  }, [listVersion]);

  function savedCamera(id: string | undefined, input: CameraConfig) {
    pendingCamera.current = { id, name: input.name, location: input.location, previousIds: new Set(cameras.map((item) => item.id)) };
    setAdding(false);
    setNotice('Đã thêm camera.');
    setListVersion((version) => version + 1);
  }

  async function analyzeClip(cameraId: string, clipId: string) {
    const key = analysisKey(cameraId, clipId);
    if (pendingAnalyses.current.has(key)) return;
    pendingAnalyses.current.add(key);
    setAnalyses((current) => ({ ...current, [key]: { status: 'pending' } }));

    try {
      const streamId = await analyzeCameraClip(cameraId, clipId);
      setAnalyses((current) => ({ ...current, [key]: { status: 'done', streamId } }));
    } catch (error) {
      const message = errorMessage(error, 'Không phân tích được đoạn ghi.');
      setAnalyses((current) => ({ ...current, [key]: { status: 'error', message } }));
    } finally {
      pendingAnalyses.current.delete(key);
    }
  }

  return (
    <section className="camera-workspace" aria-labelledby={titleId}>
      <header className="cw-header">
        <h2 id={titleId}>Camera</h2>
        <div className="cw-actions">
          <Button icon={<ReloadOutlined />} loading={listLoading} onClick={() => setListVersion((version) => version + 1)}>
            Tải lại danh sách
          </Button>
          <Button type="primary" icon={<PlusOutlined />} onClick={() => { setNotice(''); setAdding(true); }}>
            Thêm camera
          </Button>
        </div>
      </header>
      {notice && <Alert type="success" showIcon message={notice} closable onClose={() => setNotice('')} />}
      {listError && <Alert type="error" showIcon message={listError} />}

      <div className="cw-layout">
        <aside aria-labelledby={listTitleId}>
          <Card size="small" title={<h3 id={listTitleId}>Danh sách camera</h3>}>
            {cameras.length > 0 ? (
              <ul className="cw-camera-list">
                {cameras.map((item) => (
                  <li key={item.id}>
                    <button type="button" className="cw-camera-button" aria-current={item.id === camera?.id}
                      onClick={() => { pendingCamera.current = null; setSelectedId(item.id); }}>
                      <VideoCameraOutlined aria-hidden="true" />
                      <span><strong>{item.name}</strong><span className="cw-muted">{item.location || item.host}</span></span>
                    </button>
                  </li>
                ))}
              </ul>
            ) : listLoading ? (
              <div className="cw-loading" role="status"><Spin size="small" /> Đang tải camera…</div>
            ) : listError ? (
              <p className="cw-muted">Tải lại danh sách để thử lại.</p>
            ) : (
              <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="Chưa có camera" />
            )}
          </Card>
        </aside>

        {camera && (
          <div className="cw-detail" key={camera.id}>
            <CameraLive camera={camera} onSaved={() => {
              setNotice('Đã lưu cấu hình camera.');
              setListVersion((version) => version + 1);
            }} />
            <CameraClips cameraId={camera.id} analyses={analyses} onAnalyze={(clipId) => analyzeClip(camera.id, clipId)}
              onOpenStream={onOpenStream} />
          </div>
        )}
      </div>

      {adding && <CameraEditor onCancel={() => setAdding(false)} onSaved={savedCamera} />}
    </section>
  );
}

function useCameraHealth(id: string) {
  const [health, setHealth] = useState<CameraHealth | null>(null);
  const [healthError, setHealthError] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    let timer: number;

    async function poll() {
      try {
        const next = await fetchCameraHealth(id, controller.signal);
        if (controller.signal.aborted) return;
        setHealth(next);
        setHealthError('');
      } catch (error) {
        if (controller.signal.aborted) return;
        setHealth(null);
        setHealthError(errorMessage(error, 'Không đọc được trạng thái camera.'));
      }
      timer = window.setTimeout(poll, 2000);
    }

    void poll();
    return () => { controller.abort(); window.clearTimeout(timer); };
  }, [id]);

  return { health, healthError };
}

function useCameraPreview(id: string, online: boolean) {
  const [frame, setFrame] = useState<Frame | null>(null);
  const [previewError, setPreviewError] = useState('');

  useEffect(() => {
    setFrame(null);
    setPreviewError('');
    if (!online) return;

    const controller = new AbortController();
    let timer: number;
    let currentUrl: string | undefined;

    async function poll() {
      const started = performance.now();
      let nextUrl: string | undefined;
      try {
        const blob = await fetchCameraPreview(id, controller.signal);
        if (controller.signal.aborted) return;
        nextUrl = URL.createObjectURL(blob);
        const image = new Image();
        image.src = nextUrl;
        await image.decode();
        if (controller.signal.aborted) return;
        if (currentUrl) URL.revokeObjectURL(currentUrl);
        currentUrl = nextUrl;
        nextUrl = undefined;
        setFrame({ url: currentUrl, ratio: image.naturalWidth / image.naturalHeight });
        setPreviewError('');
      } catch {
        if (!controller.signal.aborted) setPreviewError('Không tải được ảnh mới. Đang thử lại…');
      } finally {
        if (nextUrl) URL.revokeObjectURL(nextUrl);
        if (!controller.signal.aborted) timer = window.setTimeout(poll, Math.max(0, 500 - (performance.now() - started)));
      }
    }

    void poll();
    return () => {
      controller.abort();
      window.clearTimeout(timer);
      if (currentUrl) URL.revokeObjectURL(currentUrl);
    };
  }, [id, online]);

  return { frame: online ? frame : null, previewError: online ? previewError : '' };
}

function CameraLive({ camera, onSaved }: { camera: Camera; onSaved: () => void }) {
  const [editing, setEditing] = useState(false);
  const { health, healthError } = useCameraHealth(camera.id);
  const { frame, previewError } = useCameraPreview(camera.id, health?.status === 'online');
  const status = health ? healthLabels[health.status] : null;
  const deviceError = health?.error?.replace(/\brtsps?:\/\/[^\s"'<>]+/gi, '[địa chỉ RTSP]');

  return (
    <Card size="small" className="cw-live-card">
      <div className="cw-header cw-camera-heading">
        <div>
          <h3>{camera.name}</h3>
          <p className="cw-muted">{[camera.location, camera.host].filter(Boolean).join(' · ')}</p>
        </div>
        <div className="cw-actions">
          <span role="status"><Tag color={status?.color}>{status?.title ?? (healthError ? 'Mất trạng thái' : 'Đang kiểm tra')}</Tag></span>
          <Button icon={<EditOutlined />} onClick={() => setEditing(true)}>Cấu hình</Button>
        </div>
      </div>

      <div className="cw-live-content">
        {frame ? (
          <CameraFrame frame={frame} points={camera.roi} />
        ) : (
          <div className="cw-preview-placeholder">
            <VideoCameraOutlined aria-hidden="true" />
            <span>{previewError || status?.preview || (healthError ? 'Tạm dừng xem trực tiếp.' : 'Đang kiểm tra kết nối…')}</span>
          </div>
        )}
        {frame && previewError && <Alert type="warning" showIcon message={previewError} />}
        {(healthError || deviceError) && <Alert type={healthError ? 'error' : 'warning'} showIcon message={healthError || deviceError} />}
        <dl className="cw-camera-facts">
          <div><dt>Khung hình cuối</dt><dd>{formatDate(health?.last_frame_at ?? null)}</dd></div>
          <div><dt>Tốc độ khung hình</dt><dd>{health?.fps != null ? `${numberFormat.format(health.fps)} FPS` : '—'}</dd></div>
          <div><dt>Thời gian lưu</dt><dd>{numberFormat.format(camera.retention_hours)} giờ</dd></div>
          <div><dt>Vùng phân tích</dt><dd>{camera.roi.length ? `${camera.roi.length} điểm` : 'Toàn khung'}</dd></div>
        </dl>
      </div>

      {editing && <CameraEditor camera={camera} frame={frame} onCancel={() => setEditing(false)}
        onSaved={() => { setEditing(false); onSaved(); }} />}
    </Card>
  );
}

function CameraFrame({ frame, points, onAddPoint }: {
  frame?: Frame | null;
  points: RoiPoint[];
  onAddPoint?: (point: RoiPoint) => void;
}) {
  const coordinates = points.map(([x, y]) => `${x},${y}`).join(' ');

  function drawPoint(event: MouseEvent<HTMLDivElement>) {
    const bounds = event.currentTarget.getBoundingClientRect();
    const normalize = (value: number) => Math.round(Math.max(0, Math.min(1, value)) * 10000) / 10000;
    onAddPoint?.([normalize((event.clientX - bounds.left) / bounds.width), normalize((event.clientY - bounds.top) / bounds.height)]);
  }

  return (
    <div className={`cw-frame${onAddPoint ? ' cw-frame-editor' : ''}`}>
      <div className="cw-frame-surface" style={{ '--cw-frame-ratio': frame?.ratio ?? 16 / 9 } as CSSProperties}
        onClick={onAddPoint ? drawPoint : undefined}>
        {frame && <img src={frame.url} alt={onAddPoint ? 'Ảnh camera để chọn vùng phân tích' : 'Ảnh trực tiếp từ camera'} draggable={false} />}
        {points.length >= 2 && (
          <svg viewBox="0 0 1 1" preserveAspectRatio="none" aria-hidden="true">
            {points.length >= 3 ? <polygon points={coordinates} vectorEffect="non-scaling-stroke" />
              : <polyline points={coordinates} vectorEffect="non-scaling-stroke" />}
          </svg>
        )}
        {onAddPoint && points.map(([x, y], index) => (
          <span className="cw-roi-point" key={index} style={{ left: `${x * 100}%`, top: `${y * 100}%` }} aria-hidden="true" />
        ))}
      </div>
    </div>
  );
}

function CameraEditor({ camera, frame, onCancel, onSaved }: {
  camera?: Camera;
  frame?: Frame | null;
  onCancel: () => void;
  onSaved: (id: string | undefined, input: CameraConfig) => void;
}) {
  const [form] = Form.useForm<CameraFields>();
  const [open, setOpen] = useState(true);
  const [roi, setRoi] = useState<RoiPoint[]>(camera?.roi ?? []);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const savingRef = useRef(false);
  const saved = useRef<{ id?: string; input: CameraConfig }>();

  async function save(values: CameraFields) {
    if (savingRef.current) return;
    const roiChanged = JSON.stringify(roi) !== JSON.stringify(camera?.roi ?? []);
    if (roiChanged && roi.length) {
      const area = roi.reduce((sum, [x, y], index) => {
        const [nextX, nextY] = roi[(index + 1) % roi.length];
        return sum + x * nextY - nextX * y;
      }, 0);
      if (roi.length < 3 || Math.abs(area) < 1e-6) {
        setError('Chọn ít nhất 3 điểm tạo thành vùng có diện tích hoặc dùng toàn khung.');
        return;
      }
    }

    savingRef.current = true;
    setSaving(true);
    setError('');
    const input = { ...values, name: values.name.trim(), location: values.location.trim(), url: values.url.trim(), roi };

    let id = camera?.id;
    try {
      if (camera) {
        const patch: Partial<CameraConfig> = {};
        if (input.name !== camera.name) patch.name = input.name;
        if (input.location !== camera.location) patch.location = input.location;
        if (input.url) patch.url = input.url;
        if (input.retention_hours !== camera.retention_hours) patch.retention_hours = input.retention_hours;
        if (roiChanged) patch.roi = roi;
        if (!Object.keys(patch).length) {
          setOpen(false);
          return;
        }
        await updateCamera(camera.id, patch);
      } else {
        id = await createCamera(input);
      }
    } catch (cause) {
      setError(errorMessage(cause, 'Không lưu được cấu hình camera.'));
      return;
    } finally {
      savingRef.current = false;
      setSaving(false);
    }
    saved.current = { id, input };
    setOpen(false);
  }

  return (
    <Modal className="cw-modal" open={open} title={camera ? 'Cấu hình camera' : 'Thêm camera'} width={660} okText="Lưu" cancelText="Hủy"
      confirmLoading={saving} cancelButtonProps={{ disabled: saving }} closable={!saving} keyboard={!saving}
      maskClosable={false} onCancel={() => setOpen(false)} onOk={() => form.submit()} afterClose={() => {
        if (saved.current) onSaved(saved.current.id, saved.current.input);
        else onCancel();
      }}>
      <Form form={form} name={camera ? 'editCamera' : 'addCamera'} layout="vertical" requiredMark={false} disabled={saving}
        initialValues={{ name: camera?.name ?? '', location: camera?.location ?? '', url: '', retention_hours: camera?.retention_hours ?? 24 }}
        onFinish={save}>
        <div className="cw-form-grid">
          <Form.Item name="name" label="Tên camera" rules={[{ required: true, whitespace: true, message: 'Nhập tên camera.' }]}>
            <Input maxLength={100} />
          </Form.Item>
          <Form.Item name="location" label="Vị trí"><Input maxLength={150} /></Form.Item>
        </div>
        <Form.Item name="url" label="Địa chỉ RTSP" extra={camera ? 'Để trống để giữ địa chỉ hiện tại.' : undefined}
          rules={[{ validator: async (_, value?: string) => {
            const url = value?.trim() ?? '';
            if (!url && camera) return;
            if (!url) throw new Error('Nhập địa chỉ RTSP.');
            try {
              const parsed = new URL(url);
              if (parsed.hostname && parsed.protocol === 'rtsp:' && !/\s|#/.test(url)) return;
            } catch {
              // Invalid URL syntax is handled by the same validation message.
            }
            throw new Error('Nhập địa chỉ rtsp:// hợp lệ.');
          } }]}>
          <Input.Password placeholder="rtsp://…" visibilityToggle={false} autoComplete="new-password" spellCheck={false} maxLength={2048} />
        </Form.Item>
        <Form.Item name="retention_hours" label="Thời gian lưu (giờ)"
          rules={[{ required: true, type: 'integer', min: 1, max: 720, message: 'Nhập số nguyên từ 1 đến 720 giờ.' }]}>
          <InputNumber min={1} max={720} />
        </Form.Item>
        <RoiEditor frame={frame} points={roi} disabled={saving} onChange={(points) => { setRoi(points); setError(''); }} />
        {error && <Alert className="cw-form-error" type="error" showIcon message={error} />}
      </Form>
    </Modal>
  );
}

function RoiEditor({ frame, points, disabled, onChange }: {
  frame?: Frame | null;
  points: RoiPoint[];
  disabled: boolean;
  onChange: (points: RoiPoint[]) => void;
}) {
  const labelId = useId();
  const xId = useId();
  const yId = useId();
  const [x, setX] = useState<number | null>(null);
  const [y, setY] = useState<number | null>(null);
  const atLimit = points.length >= maxRoiPoints;
  const canAdd = x !== null && y !== null && x >= 0 && x <= 1 && y >= 0 && y <= 1;

  function addPoint(point: RoiPoint) {
    if (disabled || atLimit || points.some(([px, py]) => px === point[0] && py === point[1])) return;
    onChange([...points, point]);
  }

  return (
    <section className="cw-roi" aria-labelledby={labelId}>
      <div className="cw-header">
        <h4 id={labelId}>Vùng phân tích (ROI)</h4>
        <span className="cw-muted" role="status">{atLimit ? `Tối đa ${maxRoiPoints} điểm` : points.length ? `${points.length} điểm` : 'Toàn khung'}</span>
      </div>
      <p className="cw-muted">Chọn ít nhất 3 điểm theo thứ tự quanh vùng. Gốc tọa độ ở góc trên bên trái.</p>
      {!frame && <p className="cw-muted">Chưa có ảnh camera. Có thể chọn điểm trên lưới.</p>}
      <CameraFrame frame={frame} points={points} onAddPoint={addPoint} />
      <div className="cw-roi-controls">
        <div className="cw-actions">
          <Button size="small" disabled={disabled || !points.length} onClick={() => onChange(points.slice(0, -1))}>Bỏ điểm cuối</Button>
          <Button size="small" disabled={disabled || !points.length} onClick={() => onChange([])}>Dùng toàn khung</Button>
        </div>
        <details>
          <summary>Nhập tọa độ</summary>
          <div className="cw-roi-coordinates">
            <label htmlFor={xId}>X (0–1)<InputNumber id={xId} min={0} max={1} step={0.01} value={x} onChange={setX} /></label>
            <label htmlFor={yId}>Y (0–1)<InputNumber id={yId} min={0} max={1} step={0.01} value={y} onChange={setY} /></label>
            <Button disabled={disabled || atLimit || !canAdd} onClick={() => {
              if (!canAdd) return;
              addPoint([x, y]);
              setX(null);
              setY(null);
            }}>Thêm điểm</Button>
          </div>
        </details>
      </div>
    </section>
  );
}

function CameraClips({ cameraId, analyses, onAnalyze, onOpenStream }: {
  cameraId: string;
  analyses: Record<string, ClipAnalysis>;
  onAnalyze: (id: string) => void;
  onOpenStream: CameraWorkspaceProps['onOpenStream'];
}) {
  const [clips, setClips] = useState<CameraClip[]>([]);
  const [pages, setPages] = useState<string[]>([]);
  const [version, setVersion] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [playing, setPlaying] = useState<CameraClip | null>(null);
  const [videoError, setVideoError] = useState(false);
  const before = pages[pages.length - 1];

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError('');

    fetchCameraClips(cameraId, controller.signal, before).then((items) => {
      if (!controller.signal.aborted) setClips(items);
    }).catch((cause: unknown) => {
      if (!controller.signal.aborted) setError(errorMessage(cause, 'Không tải được đoạn ghi.'));
    }).finally(() => {
      if (!controller.signal.aborted) setLoading(false);
    });

    return () => controller.abort();
  }, [cameraId, version, before]);

  return (
    <Card size="small" className="cw-clips">
      <div className="cw-header">
        <h3>Đoạn ghi đã lưu</h3>
        <Button icon={<ReloadOutlined />} loading={loading} onClick={() => setVersion((value) => value + 1)}>Tải lại đoạn ghi</Button>
      </div>
      {error && <Alert type="error" showIcon message={error} />}
      {clips.length === 0 && (loading ? (
        <div className="cw-loading" role="status"><Spin size="small" /> Đang tải đoạn ghi…</div>
      ) : !error && (
        <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="Chưa có đoạn ghi" />
      ))}
      {clips.length > 0 && (
        <ul className="cw-clip-list">
          {clips.map((clip) => {
            const date = formatDate(clip.started_at);
            const analysis = analyses[analysisKey(cameraId, clip.id)];
            const streamId = clip.analyzed_stream_id || (analysis?.status === 'done' ? analysis.streamId : null);
            return (
              <li key={clip.id}>
                <div className="cw-clip-row">
                  <div><strong>{date}</strong><p className="cw-muted">{numberFormat.format(clip.duration_s)} giây</p></div>
                  <div className="cw-actions">
                    <Button icon={<PlayCircleOutlined />} aria-label={`Xem video ${date}`}
                      onClick={() => { setVideoError(false); setPlaying(clip); }}>Xem video</Button>
                    {streamId ? (
                      <Button type="primary" aria-label={`Mở kết quả ${date}`} onClick={() => onOpenStream(streamId)}>Mở kết quả</Button>
                    ) : (
                      <Button loading={analysis?.status === 'pending'} onClick={() => onAnalyze(clip.id)}
                        aria-label={`${analysis?.status === 'pending' ? 'Đang phân tích' : 'Phân tích'} ${date}`}>
                        {analysis?.status === 'pending' ? 'Đang phân tích…' : 'Phân tích'}
                      </Button>
                    )}
                  </div>
                </div>
                {!streamId && analysis?.status === 'error' && <Alert type="error" showIcon message={analysis.message} />}
              </li>
            );
          })}
        </ul>
      )}
      {(before || clips.length === cameraClipPageSize) && (
        <div className="cw-actions">
          <Button disabled={!before || loading} onClick={() => setPages((current) => current.slice(0, -1))}>Mới hơn</Button>
          <Button disabled={loading || clips.length < cameraClipPageSize}
            onClick={() => setPages((current) => [...current, clips[clips.length - 1].id])}>Cũ hơn</Button>
        </div>
      )}
      <Modal className="cw-modal" title={playing ? `Đoạn ghi · ${formatDate(playing.started_at)}` : 'Đoạn ghi'}
        open={Boolean(playing)} width={800} footer={null} onCancel={() => setPlaying(null)}>
        {playing && <video className="cw-clip-video" src={playing.video_url} controls playsInline preload="metadata"
          aria-label="Video đoạn ghi" onError={() => setVideoError(true)} />}
        {playing && videoError && <Alert type="error" showIcon message="Không phát được đoạn ghi. Hãy tải lại danh sách và thử lại." />}
      </Modal>
    </Card>
  );
}
