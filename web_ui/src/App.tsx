import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  Alert,
  Button,
  Card,
  ConfigProvider,
  Empty,
  Segmented,
  Slider,
  Space,
  Spin,
  Switch,
  Tabs,
  Tooltip,
  Upload,
  message,
} from 'antd';
import {
  AlertOutlined,
  ApiOutlined,
  CaretRightOutlined,
  CompassOutlined,
  FileSearchOutlined,
  PauseOutlined,
  ReloadOutlined,
  StepBackwardOutlined,
  UploadOutlined,
  VideoCameraOutlined,
} from '@ant-design/icons';
import { BenchmarkData, StreamDetail, StreamSummary } from './types';
import { MonitoringWorkspace, VideoSources } from './components/MonitoringWorkspace';
import { ForensicLibrary } from './components/ForensicLibrary';
import { createOperationalEvent, fetchOperationalEvents } from './lib/operationalEvents';
import type { OperationalEvent } from './lib/operationalEvents';
const ForensicScene3D = React.lazy(() =>
  import('./components/ForensicScene3D').then((module) => ({ default: module.ForensicScene3D })),
);
const KinematicsCharts = React.lazy(() =>
  import('./components/KinematicsCharts').then((module) => ({ default: module.KinematicsCharts })),
);
const ReportAndBenchmarks = React.lazy(() =>
  import('./components/ReportAndBenchmarks').then((module) => ({ default: module.ReportAndBenchmarks })),
);
const EventWorkspace = React.lazy(() =>
  import('./components/EventWorkspace').then((module) => ({ default: module.EventWorkspace })),
);
const CameraWorkspace = React.lazy(() =>
  import('./components/CameraWorkspace').then((module) => ({ default: module.CameraWorkspace })),
);
import { showroomTheme } from './theme';

type WorkspaceTab = 'sources' | 'cameras' | 'monitoring' | 'events' | 'forensics' | 'report';

/** Deep-link aliases for `?tab=` (demo: `/?stream=demo_cadp_ptz423&tab=phap-y`). */
const TAB_QUERY_ALIASES: Record<string, WorkspaceTab> = {
  sources: 'sources',
  'nguon-video': 'sources',
  cameras: 'cameras',
  camera: 'cameras',
  monitoring: 'monitoring',
  'giam-sat': 'monitoring',
  giamsat: 'monitoring',
  events: 'events',
  'su-kien': 'events',
  forensics: 'forensics',
  forensic: 'forensics',
  'phap-y': 'forensics',
  phapy: 'forensics',
  report: 'report',
  'ho-so': 'report',
  hoso: 'report',
};

function workspaceTabFromQuery(raw: string | null): WorkspaceTab | null {
  if (!raw) return null;
  return TAB_QUERY_ALIASES[raw.trim().toLowerCase()] ?? null;
}

function initialTabFromLocation(): WorkspaceTab {
  if (typeof window === 'undefined') return 'sources';
  const params = new URLSearchParams(window.location.search);
  return workspaceTabFromQuery(params.get('tab')) ?? (params.has('stream') ? 'monitoring' : 'sources');
}

function closestTimestampIndex(timestamps: readonly number[], timeSec: number): number {
  if (timestamps.length < 2 || timeSec <= timestamps[0]) return 0;
  const lastIndex = timestamps.length - 1;
  if (timeSec >= timestamps[lastIndex]) return lastIndex;
  let low = 1;
  let high = lastIndex;
  while (low < high) {
    const mid = Math.floor((low + high) / 2);
    if (timestamps[mid] < timeSec) low = mid + 1;
    else high = mid;
  }
  return timeSec - timestamps[low - 1] <= timestamps[low] - timeSec ? low - 1 : low;
}

export const App: React.FC = () => {
  const [streams, setStreams] = useState<StreamSummary[]>([]);
  const [selectedId, setSelectedId] = useState<string>('');
  const [detail, setDetail] = useState<StreamDetail | null>(null);
  const [benchmarks, setBenchmarks] = useState<BenchmarkData | null>(null);
  const [activeTab, setActiveTab] = useState<WorkspaceTab>(initialTabFromLocation);
  const [events, setEvents] = useState<OperationalEvent[]>([]);
  const [eventsError, setEventsError] = useState<string | null>(null);
  const [loadingEvents, setLoadingEvents] = useState(true);
  const [creatingEvent, setCreatingEvent] = useState(false);
  const [activeEventId, setActiveEventId] = useState<string | null>(() => new URLSearchParams(window.location.search).get('event'));
  const [streamError, setStreamError] = useState<string | null>(null);
  const [originalMode, setOriginalMode] = useState(false);

  // Trạng thái đồng bộ Video & 3D Timeline
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const playbackTimeRef = useRef(0);
  const playbackOriginRef = useRef({ clockMs: 0, timeSec: 0 });
  const lastUiUpdateRef = useRef(0);
  const pendingSeekRef = useRef<{ streamId: string; timeS: number } | null>(null);
  const [isPlaying, setIsPlaying] = useState<boolean>(false);
  const [frameIdx, setFrameIdx] = useState<number>(0);
  const [playbackTimeSec, setPlaybackTimeSec] = useState<number>(0);
  const [uploading, setUploading] = useState<boolean>(false);
  const [useAssumedLanePrior, setUseAssumedLanePrior] = useState<boolean>(false);

  // Điều khiển riêng cho Phòng Pháp y 3D (Chỉ xuất hiện trong Không gian 2!)
  const [whatIfSpeed, setWhatIfSpeed] = useState<number>(50);
  const [whatIfBrake, setWhatIfBrake] = useState<number>(0.5);
  const [solvingWhatIf, setSolvingWhatIf] = useState<boolean>(false);
  const [showSightline, setShowSightline] = useState<boolean>(true);
  const [showFrustum, setShowFrustum] = useState<boolean>(false);
  const [showGhost, setShowGhost] = useState<boolean>(true);

  const fetchStreamsList = useCallback(async (autoSelectId?: string) => {
    setStreamError(null);
    try {
      const response = await fetch('/api/streams');
      if (!response.ok) throw new Error('Không tải được nguồn video.');
      const list: StreamSummary[] = await response.json();
      setStreams(list);
      const preferred = autoSelectId || new URLSearchParams(window.location.search).get('stream');
      setSelectedId((current) => list.find((stream) => stream.stream_id === preferred)?.stream_id || current || list[0]?.stream_id || '');
    } catch {
      setStreamError('Không tải được nguồn video.');
    }
  }, []);

  const fetchEvents = useCallback(async () => {
    setEventsError(null);
    setLoadingEvents(true);
    try {
      setEvents(await fetchOperationalEvents());
    } catch {
      setEventsError('Không tải được hàng đợi sự kiện.');
    } finally {
      setLoadingEvents(false);
    }
  }, []);

  useEffect(() => {
    void fetchStreamsList();
    void fetchEvents();
  }, [fetchStreamsList, fetchEvents]);

  useEffect(() => {
    if (activeTab !== 'report' || benchmarks) return;
    fetch('/api/benchmarks')
      .then((response) => {
        if (!response.ok) throw new Error('Không tải được dữ liệu kỹ thuật.');
        return response;
      })
      .then((r) => r.json())
      .then(setBenchmarks)
      .catch(() => {});
  }, [activeTab, benchmarks]);

  useEffect(() => {
    if (!selectedId) return;
    const abort = new AbortController();
    setIsPlaying(false);
    setDetail(null);
    setStreamError(null);
    setOriginalMode(false);
    fetch(`/api/streams/${encodeURIComponent(selectedId)}`, { signal: abort.signal })
      .then((response) => {
        if (!response.ok) throw new Error('Không mở được nguồn video.');
        return response.json();
      })
      .then((d: StreamDetail) => {
        if (abort.signal.aborted) return;
        const requestedTime = pendingSeekRef.current?.streamId === selectedId ? pendingSeekRef.current.timeS : 0;
        const timeS = Math.max(0, Math.min(requestedTime, d.duration_s));
        pendingSeekRef.current = null;
        setDetail(d);
        setFrameIdx(closestTimestampIndex(d.timestamps, timeS));
        playbackTimeRef.current = timeS;
        setPlaybackTimeSec(timeS);
        if (d.what_if) {
          setWhatIfSpeed(d.what_if.speed_limit_kmh);
          setWhatIfBrake(d.what_if.early_brake_s);
        }
      })
      .catch(() => {
        if (!abort.signal.aborted) setStreamError('Không mở được nguồn video.');
      });
    return () => abort.abort();
  }, [selectedId]);

  // Bộ đồng bộ nhịp thời gian khi đang ở Phòng Pháp y 3D (không có thẻ <video> đang chạy)
  useEffect(() => {
    if (!isPlaying || !detail) return;
    let animationFrame = 0;
    playbackOriginRef.current = { clockMs: performance.now(), timeSec: playbackTimeRef.current };
    lastUiUpdateRef.current = 0;
    const video = activeTab === 'monitoring' ? videoRef.current : null;
    video?.play().catch(() => {});

    const tick = (clockMs: number) => {
      const elapsedSec = (clockMs - playbackOriginRef.current.clockMs) / 1000;
      const rawTime = video && !video.paused
        ? video.currentTime
        : playbackOriginRef.current.timeSec + elapsedSec;
      const nextTime = Math.min(detail.duration_s, Math.max(0, rawTime));
      playbackTimeRef.current = nextTime;
      if (clockMs - lastUiUpdateRef.current >= 100 || nextTime >= detail.duration_s) {
        lastUiUpdateRef.current = clockMs;
        setPlaybackTimeSec(nextTime);
        setFrameIdx(closestTimestampIndex(detail.timestamps, nextTime));
      }
      if (nextTime >= detail.duration_s) {
        setIsPlaying(false);
        video?.pause();
        return;
      }
      animationFrame = window.requestAnimationFrame(tick);
    };
    animationFrame = window.requestAnimationFrame(tick);
    return () => window.cancelAnimationFrame(animationFrame);
  }, [isPlaying, activeTab, detail]);

  const seekToTime = (timeSec: number) => {
    if (!detail) return;
    const clampedTime = Math.min(detail.duration_s, Math.max(0, timeSec));
    const idx = closestTimestampIndex(detail.timestamps, clampedTime);
    playbackTimeRef.current = clampedTime;
    playbackOriginRef.current = { clockMs: performance.now(), timeSec: clampedTime };
    setPlaybackTimeSec(clampedTime);
    setFrameIdx(idx);
    if (videoRef.current && videoRef.current.readyState >= 1) {
      videoRef.current.currentTime = clampedTime;
    }
  };

  const onVideoTime = (timeSec: number) => {
    if (!detail) return;
    const timeS = Math.min(detail.duration_s, Math.max(0, timeSec));
    playbackTimeRef.current = timeS;
    setPlaybackTimeSec(timeS);
    setFrameIdx(closestTimestampIndex(detail.timestamps, timeS));
  };

  const selectWorkspace = (tab: WorkspaceTab, streamId = selectedId, eventId: string | null = activeEventId) => {
    setIsPlaying(false);
    videoRef.current?.pause();
    setActiveTab(tab);
    const url = new URL(window.location.href);
    url.searchParams.set('tab', tab);
    if (streamId) url.searchParams.set('stream', streamId);
    if (tab === 'events' && eventId) url.searchParams.set('event', eventId);
    else url.searchParams.delete('event');
    window.history.replaceState(null, '', url);
  };

  const openMonitoring = (streamId: string, timeS = 0) => {
    if (detail?.stream_id === streamId) seekToTime(timeS);
    else pendingSeekRef.current = { streamId, timeS };
    setSelectedId(streamId);
    selectWorkspace('monitoring', streamId);
  };

  const openForensicCase = (streamId: string) => {
    setSelectedId(streamId);
    pendingSeekRef.current = { streamId, timeS: 0 };
    selectWorkspace('forensics', streamId);
  };

  const openEvent = (eventId: string | null) => {
    setActiveEventId(eventId);
    selectWorkspace('events', selectedId, eventId);
  };

  const openCameraRecording = (streamId: string) => {
    void fetchStreamsList(streamId);
    void fetchEvents();
    openMonitoring(streamId);
  };

  function onEventSaved(event: OperationalEvent) {
    setEvents((current) => [event, ...current.filter((item) => item.id !== event.id)]);
  }

  async function createEvent() {
    if (!detail || creatingEvent) return;
    const timeS = Math.min(detail.duration_s, videoRef.current?.currentTime ?? playbackTimeRef.current);
    setCreatingEvent(true);
    setIsPlaying(false);
    videoRef.current?.pause();
    try {
      const event = await createOperationalEvent({ stream_id: detail.stream_id, time_s: timeS });
      onEventSaved(event);
      openEvent(event.id);
    } catch {
      message.error('Không lưu được sự kiện. Thử tải lại hàng đợi.');
    } finally {
      setCreatingEvent(false);
    }
  }

  const togglePlay = () => {
    if (!detail) return;
    if (isPlaying) {
      const pausedTime = videoRef.current && activeTab === 'monitoring'
        ? videoRef.current.currentTime
        : playbackTimeRef.current;
      playbackTimeRef.current = pausedTime;
      setPlaybackTimeSec(pausedTime);
      setFrameIdx(closestTimestampIndex(detail.timestamps, pausedTime));
      setIsPlaying(false);
      videoRef.current?.pause();
    } else {
      if (playbackTimeRef.current >= detail.duration_s) {
        seekToTime(0);
      }
      setIsPlaying(true);
    }
  };

  const handleRunWhatIf = async () => {
    if (!detail) return;
    setSolvingWhatIf(true);
    try {
      const res = await fetch(`/api/streams/${detail.stream_id}/what-if`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          speed_limit_kmh: whatIfSpeed,
          early_brake_s: whatIfBrake,
          enable_vlm: false,
        }),
      });
      const updated = await res.json();
      setDetail((prev) =>
        prev
          ? {
              ...prev,
              what_if: updated.what_if,
              report_markdown: updated.report_markdown,
              report_engine: updated.report_engine,
            }
          : null
      );
      message.success('Đã giải lại mô phỏng phản thực tế What-If (200 Hz) & cập nhật Biên bản!');
    } catch {
      message.error('Không thể cập nhật mô phỏng What-If.');
    } finally {
      setSolvingWhatIf(false);
    }
  };

  const currentTime = detail ? playbackTimeSec : 0;
  const canOpenForensicViewer = Boolean(
    detail?.forensics
    && detail.calibration.metric_reliable !== false
    && (!detail.cold_path || detail.cold_path.status === 'accepted'),
  );

  return (
    <ConfigProvider theme={showroomTheme}>
      <div className="vf-app">
        {/* THANH ĐIỀU HƯỚNG HỆ THỐNG ĐỒNG NHẤT (0% lạc quẻ, không bày nút bài mẫu) */}
        <header className="vf-topbar">
          <div className="vf-brand">
            <div className="vf-brand-mark">VF</div>
            <div>
              <div className="vf-brand-title">V-ForensicTwin</div>
            </div>
          </div>

          <div className="vf-topbar-tools">
            {activeTab === 'report' && (
              <Tooltip title="Dùng bề rộng làn giả định cho video tải lên">
                <Space size={6}>
                  <Switch size="small" aria-label="Giả định làn rộng 3,5 m" checked={useAssumedLanePrior} onChange={setUseAssumedLanePrior} disabled={uploading} />
                  <span className="vf-technical-upload">Giả định làn 3,5 m</span>
                </Space>
              </Tooltip>
            )}
            <Upload
              accept=".mp4"
              showUploadList={false}
              beforeUpload={(file) => {
                const formData = new FormData();
                formData.append('file', file);
                if (useAssumedLanePrior) {
                  formData.append(
                    'calibration_json',
                    JSON.stringify({
                      assumption:
                        'Assumed 3.5 m lane-width prior on 960x540 resize grid; not a surveyed control length.',
                      ground_references: [
                        { a: [250, 375], b: [360, 375], distance_m: 3.5 },
                        { a: [370, 375], b: [480, 375], distance_m: 3.5 },
                        { a: [490, 375], b: [600, 375], distance_m: 3.5 },
                      ],
                    }),
                  );
                }
                setUploading(true);
                message.loading({
                  content: useAssumedLanePrior
                    ? 'Đang xử lý video với giả định làn 3,5 m…'
                    : 'Đang xử lý video…',
                  key: 'up',
                  duration: 0,
                });
                fetch('/api/upload-mp4', { method: 'POST', body: formData })
                  .then(async (r) => {
                    const res = await r.json();
                    if (!r.ok) {
                      throw new Error(res?.detail?.message || res?.detail || 'Upload failed');
                    }
                    return res;
                  })
                  .then((res) => {
                    message.success({ content: 'Phân tích video hoàn tất!', key: 'up' });
                    void fetchStreamsList(res.stream_id);
                    void fetchEvents();
                    selectWorkspace('monitoring', res.stream_id);
                  })
                  .catch((err) =>
                    message.error({
                      content: typeof err?.message === 'string' ? err.message : 'Lỗi khi xử lý tệp video.',
                      key: 'up',
                    }),
                  )
                  .finally(() => setUploading(false));
                return false;
              }}
            >
              <Button icon={<UploadOutlined />} loading={uploading} size="middle">
                Tải video MP4
              </Button>
            </Upload>
          </div>

          <Segmented
            size="middle"
            className="vf-workspace-switch"
            aria-label="Khu vực làm việc"
            value={activeTab}
            onChange={(value) => selectWorkspace(value as WorkspaceTab)}
            options={[
              { value: 'sources', label: 'Nguồn video', icon: <VideoCameraOutlined /> },
              { value: 'cameras', label: 'Camera', icon: <ApiOutlined /> },
              { value: 'monitoring', label: 'Giám sát', icon: <CompassOutlined /> },
              { value: 'events', label: 'Sự kiện', icon: <AlertOutlined /> },
              { value: 'forensics', label: 'Pháp y 3D', icon: <CompassOutlined /> },
              { value: 'report', label: 'Kỹ thuật', icon: <FileSearchOutlined /> },
            ]}
          />
        </header>

        {/* PHẦN THÂN CHÍNH */}
        <main className="vf-main">
          {activeTab === 'cameras' ? (
            <React.Suspense fallback={<div className="vf-loading-panel">Đang mở camera…</div>}>
              <CameraWorkspace onOpenStream={openCameraRecording} />
            </React.Suspense>
          ) : activeTab === 'events' ? (
            <React.Suspense fallback={<div className="vf-loading-panel">Đang mở hàng đợi…</div>}>
              <EventWorkspace events={events} streams={streams} selectedEventId={activeEventId} onSelectEvent={openEvent}
                onEventSaved={onEventSaved} onOpenMonitoring={openMonitoring}
                error={eventsError} loading={loadingEvents} onReload={() => void fetchEvents()} />
            </React.Suspense>
          ) : streamError ? (
            <div className="vf-loading-panel">
              <Alert type="error" message={streamError} action={<Button size="small" onClick={() => window.location.reload()}>Thử lại</Button>} />
            </div>
          ) : activeTab === 'sources' ? (
            <VideoSources overview streams={streams} events={events} selectedId={selectedId} onSelect={openMonitoring} />
          ) : activeTab === 'forensics' && !detail?.stream_id.startsWith('demo_forensic_') ? (
            <ForensicLibrary cases={streams.filter((stream) => stream.is_forensic_demo)} onOpenCase={openForensicCase} />
          ) : !detail ? (
            <div className="vf-loading-panel">{streams.length > 0 ? <Spin /> : <Empty description="Chưa có nguồn video" />}</div>
          ) : activeTab === 'report' ? (
            <React.Suspense fallback={<div className="vf-loading-panel">Đang mở dữ liệu kỹ thuật…</div>}>
              <div className="vf-technical-nav">
                <Button size="small" onClick={() => selectWorkspace('forensics')}>Kiểm tra điều kiện dựng 3D</Button>
              </div>
              <ReportAndBenchmarks stream={detail} benchmarks={benchmarks} />
            </React.Suspense>
          ) : activeTab === 'monitoring' ? (
            <MonitoringWorkspace key={detail.stream_id} streams={streams} events={events} selectedId={selectedId} onSelect={openMonitoring}
              detail={detail} sourceUrl={(originalMode && detail.original_video_url) || detail.video_url}
              videoRef={videoRef} frameIdx={frameIdx} timeS={currentTime}
              onTime={onVideoTime} onSeek={seekToTime} onEnded={() => setIsPlaying(false)}
              onModeChange={(original) => { setIsPlaying(false); videoRef.current?.pause(); setOriginalMode(original); }}
              onOpenEvent={openEvent} onCreateEvent={() => void createEvent()}
              onOpenQueue={() => openEvent(null)} creatingEvent={creatingEvent} eventsError={eventsError}
            />
          ) : (
            /* ================= KHÔNG GIAN 2: PHÒNG TÁI DỰNG PHÁP Y VA CHẠM 3D & WHAT-IF ================= */
            <div className="vf-forensics">
              {!detail.forensics || !canOpenForensicViewer ? (
                <div style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 32 }}>
                  <Empty
                    description={
                      <span style={{ color: '#657277' }}>
                        {detail.cold_path?.status === 'insufficient_evidence' || detail.calibration.metric_reliable === false
                          ? 'Chưa đủ bằng chứng để tái dựng va chạm.'
                          : 'Luồng hiện tại không có sự kiện va chạm cần tái dựng.'}
                      </span>
                    }
                  >
                    {detail.cold_path?.status === 'insufficient_evidence' || detail.calibration.metric_reliable === false ? (
                      <div style={{ maxWidth: 460, color: '#46575D', fontSize: 14, lineHeight: 1.6 }}>
                        {(detail.cold_path?.reasons ?? ['Hieu chuan chua dat cong; viewer theo met duoc khoa.']).map((reason) => (
                          <div key={reason}>{reason}</div>
                        ))}
                      </div>
                    ) : (
                      <Button
                        type="primary"
                        onClick={() => {
                          const crashStream = streams.find((s) => s.has_collision);
                          if (crashStream) setSelectedId(crashStream.stream_id);
                        }}
                      >
                        Mở hồ sơ có va chạm
                      </Button>
                    )}
                  </Empty>
                </div>
              ) : (
                <>
                  {/* Sân khấu Pháp y 3D Chi tiết Cao (67% bên trái) */}
                  <div className="vf-forensic-stage">
                    <React.Suspense fallback={<div className="vf-loading-panel">Đang dựng hiện trường…</div>}>
                    <ForensicScene3D
                      stream={detail}
                      frameIdx={frameIdx}
                      playbackTimeSec={playbackTimeSec}
                      showSightline={showSightline}
                      showCameraFrustum={showFrustum}
                      showWhatIfGhost={showGhost}
                    />
                    </React.Suspense>

                    {/* Cụm nút Nhảy Nhanh Tới 3 Mốc Pháp Y Quan Trọng Nhất */}
                    <div
                      className="vf-forensic-jump-controls"
                      style={{
                        position: 'absolute',
                        bottom: 14,
                        left: '50%',
                        transform: 'translateX(-50%)',
                        display: 'flex',
                        gap: 8,
                        background: 'rgba(255, 255, 255, 0.88)',
                        padding: '8px 10px',
                        borderRadius: 14,
                        border: '1px solid rgba(225, 230, 231, 0.9)',
                        boxShadow: '0 12px 30px rgba(20, 32, 36, 0.14)',
                        backdropFilter: 'blur(12px)',
                      }}
                    >
                      <Button
                        size="small"
                        onClick={() => {
                          setIsPlaying(false);
                          seekToTime(Math.max(0, detail.forensics!.impact_time_s - 1.2));
                        }}
                      >
                        Trước va chạm
                      </Button>
                      <Button
                        size="small"
                        danger
                        type="primary"
                        onClick={() => {
                          setIsPlaying(false);
                          seekToTime(detail.forensics!.impact_time_s);
                        }}
                      >
                        Điểm va chạm
                      </Button>
                      <Button
                        size="small"
                        onClick={() => {
                          setIsPlaying(false);
                          seekToTime(detail.duration_s);
                        }}
                      >
                        Vị trí dừng
                      </Button>
                    </div>
                  </div>

                  {/* Ngăn Inspector Điều Tra Pháp Y & Mô Phỏng Nhân Quả What-If (33% bên phải — ĐÚNG NGỮ CẢNH!) */}
                  <aside className="vf-inspector">
                    <Tabs
                      size="small"
                      items={[
                        {
                          key: 'inspector',
                          label: 'Tóm tắt & What-If',
                          children: (
                            <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                              {/* 4 Thẻ KPI Vật lý Khôi phục */}
                              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
                                <Card size="small" className="vf-kpi-card">
                                  <div style={{ fontSize: 13, color: '#657277' }}>Vận tốc trước va chạm</div>
                                  <div style={{ fontSize: 20, fontWeight: 750, color: '#B94A48', marginTop: 4 }}>
                                    {detail.forensics.pre_speed_a_kmh} / {detail.forensics.pre_speed_b_kmh}{' '}
                                    <span style={{ fontSize: 12, fontWeight: 500 }}>km/h</span>
                                  </div>
                                </Card>
                                <Card size="small" className="vf-kpi-card">
                                  <div style={{ fontSize: 13, color: '#657277' }}>Biến thiên vận tốc Δv</div>
                                  <div style={{ fontSize: 20, fontWeight: 750, color: '#B47A3C', marginTop: 4 }}>
                                    {detail.forensics.delta_v_a_kmh} / {detail.forensics.delta_v_b_kmh}{' '}
                                    <span style={{ fontSize: 12, fontWeight: 500 }}>km/h</span>
                                  </div>
                                </Card>
                                <Card size="small" className="vf-kpi-card">
                                  <div style={{ fontSize: 13, color: '#657277' }}>Năng lượng biến dạng</div>
                                  <div style={{ fontSize: 18, fontWeight: 750, color: '#1F292D', marginTop: 4 }}>
                                    {detail.forensics.crush_energy_kj} kJ • μ={detail.forensics.tire_friction_mu}
                                  </div>
                                </Card>
                                <Card size="small" className="vf-kpi-card">
                                  <div style={{ fontSize: 13, color: '#657277' }}>Hướng lực & độ khớp</div>
                                  <div style={{ fontSize: 18, fontWeight: 750, color: '#3F7D68', marginTop: 4 }}>
                                    {detail.forensics.pdof_a_deg}° • {detail.forensics.trajectory_rmse_m}m
                                  </div>
                                </Card>
                              </div>

                              {/* Công cụ Mô phỏng Phản thực tế Nhân quả "What-If" (Chỉ đặt tại Phòng Pháp y!) */}
                              <Card
                                size="small"
                                title={
                                  <span style={{ color: '#314F59', fontSize: 15 }}>
                                    Mô phỏng giả định
                                  </span>
                                }
                                className="vf-whatif-card"
                              >
                                <div style={{ fontSize: 14, color: '#46575D', marginBottom: 4 }}>
                                  Tốc độ giới hạn của xe A: <b>{whatIfSpeed} km/h</b>
                                </div>
                                <Slider
                                  min={30}
                                  max={75}
                                  step={5}
                                  value={whatIfSpeed}
                                  onChange={(val) => setWhatIfSpeed(val)}
                                />

                                <div style={{ fontSize: 14, color: '#46575D', marginBottom: 4 }}>
                                  Phản ứng phanh sớm hơn: <b>{whatIfBrake.toFixed(2)} giây</b>
                                </div>
                                <Slider
                                  min={0}
                                  max={1.2}
                                  step={0.1}
                                  value={whatIfBrake}
                                  onChange={(val) => setWhatIfBrake(val)}
                                />

                                <Button
                                  type="primary"
                                  icon={<ReloadOutlined />}
                                  loading={solvingWhatIf}
                                  block
                                  onClick={handleRunWhatIf}
                                  style={{ marginTop: 6 }}
                                >
                                  Chạy lại mô phỏng
                                </Button>

                                {detail.what_if && (
                                  <div
                                    style={{
                                      marginTop: 10,
                                      padding: '8px 10px',
                                      borderRadius: 6,
                                      background: detail.what_if.collision_avoided
                                        ? 'rgba(16, 185, 129, 0.16)'
                                        : 'rgba(245, 158, 11, 0.16)',
                                      border:
                                        '1px solid ' +
                                        (detail.what_if.collision_avoided ? '#8DB7A7' : '#D7B180'),
                                      fontSize: 13,
                                      lineHeight: 1.5,
                                    }}
                                  >
                                    {detail.what_if.collision_avoided ? (
                                      <span style={{ color: '#2F6755', fontWeight: 650 }}>
                                        Tránh được va chạm — xe dừng cách vùng giao cắt{' '}
                                        {detail.what_if.min_clearance_m} mét!
                                      </span>
                                    ) : (
                                      <span style={{ color: '#8D5C2D', fontWeight: 650 }}>
                                        Vẫn còn va chạm, mức Δv giảm {detail.what_if.severity_reduction_pct}% (còn {detail.what_if.residual_delta_v_a_kmh} km/h).
                                      </span>
                                    )}
                                  </div>
                                )}
                              </Card>

                              {/* Công tắc bật/tắt Lớp hỗ trợ Pháp y trên Sân khấu 3D */}
                              <Card size="small" title="Lớp hiển thị" className="vf-kpi-card">
                                <div style={{ display: 'flex', flexDirection: 'column', gap: 10, fontSize: 14 }}>
                                  <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                                    <span>Bản sao giả định</span>
                                    <Switch size="small" checked={showGhost} onChange={setShowGhost} />
                                  </div>
                                  <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                                    <span>Tầm nhìn tài xế</span>
                                    <Switch size="small" checked={showSightline} onChange={setShowSightline} />
                                  </div>
                                  <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                                    <span>Chóp chiếu camera</span>
                                    <Switch size="small" checked={showFrustum} onChange={setShowFrustum} />
                                  </div>
                                </div>
                              </Card>

                              <Button block onClick={() => setActiveTab('report')}>
                                Mở biên bản đầy đủ
                              </Button>
                            </div>
                          ),
                        },
                        {
                          key: 'charts',
                          label: 'Động học',
                          children: (
                            <React.Suspense fallback={<div className="vf-loading-panel">Đang mở biểu đồ…</div>}>
                            <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                              <Card size="small" className="vf-kpi-card">
                                <KinematicsCharts stream={detail} frameIdx={frameIdx} mode="speed" height={225} />
                              </Card>
                              <Card size="small" className="vf-kpi-card">
                                <KinematicsCharts stream={detail} frameIdx={frameIdx} mode="risk" height={215} />
                              </Card>
                            </div>
                            </React.Suspense>
                          ),
                        },
                      ]}
                    />
                  </aside>
                </>
              )}
            </div>
          )}
        </main>

        {/* THANH TIMELINE ĐIỀU KHIỂN THỜI GIAN ĐỒNG BỘ CHUNG CHO KHÔNG GIAN 1 & 2 */}
        {detail && (activeTab === 'monitoring' || activeTab === 'forensics') && (
          <footer className="vf-playback">
            <Space size={6}>
              <Tooltip title="Về đầu luồng">
                <Button
                  size="small"
                  icon={<StepBackwardOutlined />}
                  onClick={() => {
                    setIsPlaying(false);
                    videoRef.current?.pause();
                    seekToTime(0);
                  }}
                />
              </Tooltip>
              <Button
                type="primary"
                size="small"
                icon={isPlaying ? <PauseOutlined /> : <CaretRightOutlined />}
                onClick={togglePlay}
              >
                {isPlaying ? 'Tạm dừng' : 'Phát'}
              </Button>
            </Space>

            <span className="vf-timecode">
              <span className="vf-playback-time">{currentTime.toFixed(2)}s / {detail.duration_s.toFixed(2)}s</span>
            </span>

            <div style={{ flex: 1 }}>
              <Slider
                aria-label="Thời điểm video"
                marks={activeTab === 'monitoring' ? Object.fromEntries(events
                  .filter((event) => event.stream_id === detail.stream_id)
                  .map((event) => [closestTimestampIndex(detail.timestamps, event.time_s), { label: '' }])) : undefined}
                min={0}
                max={Math.max(1, detail.frames.length - 1)}
                value={frameIdx}
                tooltip={{ formatter: (idx) => `${(detail.timestamps[idx || 0] || 0).toFixed(2)}s` }}
                onChange={(idx) => {
                  setIsPlaying(false);
                  videoRef.current?.pause();
                  const t = detail.timestamps[idx] || 0;
                  seekToTime(t);
                }}
              />
            </div>

            <span className="vf-frame-meta">
              Khung {frameIdx + 1}/{detail.frames.length}
            </span>
          </footer>
        )}
      </div>
    </ConfigProvider>
  );
};
