import React, { useEffect, useRef, useState } from 'react';
import {
  Badge,
  Button,
  Card,
  ConfigProvider,
  Drawer,
  Empty,
  Progress,
  Segmented,
  Select,
  Slider,
  Space,
  Switch,
  Tabs,
  Tag,
  Tooltip,
  Upload,
  message,
} from 'antd';
import {
  AlertOutlined,
  BarChartOutlined,
  CaretRightOutlined,
  CompassOutlined,
  FileSearchOutlined,
  PauseOutlined,
  ReloadOutlined,
  StepBackwardOutlined,
  UploadOutlined,
  VideoCameraOutlined,
} from '@ant-design/icons';
import { BenchmarkData, IncidentRecord, StreamDetail, StreamSummary } from './types';
const ForensicScene3D = React.lazy(() =>
  import('./components/ForensicScene3D').then((module) => ({ default: module.ForensicScene3D })),
);
const KinematicsCharts = React.lazy(() =>
  import('./components/KinematicsCharts').then((module) => ({ default: module.KinematicsCharts })),
);
const ReportAndBenchmarks = React.lazy(() =>
  import('./components/ReportAndBenchmarks').then((module) => ({ default: module.ReportAndBenchmarks })),
);
import { showroomTheme } from './theme';

type WorkspaceTab = 'monitoring' | 'forensics' | 'report';

/** Deep-link aliases for `?tab=` (demo: `/?stream=demo_cadp_ptz423&tab=phap-y`). */
const TAB_QUERY_ALIASES: Record<string, WorkspaceTab> = {
  monitoring: 'monitoring',
  'giam-sat': 'monitoring',
  giamsat: 'monitoring',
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
  if (typeof window === 'undefined') return 'monitoring';
  return workspaceTabFromQuery(new URLSearchParams(window.location.search).get('tab')) ?? 'monitoring';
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

  // Trạng thái đồng bộ Video & 3D Timeline
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const playbackTimeRef = useRef(0);
  const playbackOriginRef = useRef({ clockMs: 0, timeSec: 0 });
  const lastUiUpdateRef = useRef(0);
  const [isPlaying, setIsPlaying] = useState<boolean>(false);
  const [frameIdx, setFrameIdx] = useState<number>(0);
  const [playbackTimeSec, setPlaybackTimeSec] = useState<number>(0);
  const [uploading, setUploading] = useState<boolean>(false);
  const [useAssumedLanePrior, setUseAssumedLanePrior] = useState<boolean>(true);
  const [showAnalytics, setShowAnalytics] = useState<boolean>(false);
  const [showRoiDebug, setShowRoiDebug] = useState(false);
  const [videoGeometry, setVideoGeometry] = useState<{ url: string; width: number; height: number } | null>(null);

  // Điều khiển riêng cho Phòng Pháp y 3D (Chỉ xuất hiện trong Không gian 2!)
  const [whatIfSpeed, setWhatIfSpeed] = useState<number>(50);
  const [whatIfBrake, setWhatIfBrake] = useState<number>(0.5);
  const [solvingWhatIf, setSolvingWhatIf] = useState<boolean>(false);
  const [showSightline, setShowSightline] = useState<boolean>(true);
  const [showFrustum, setShowFrustum] = useState<boolean>(false);
  const [showGhost, setShowGhost] = useState<boolean>(true);

  const fetchStreamsList = async (autoSelectId?: string) => {
    const res = await fetch('/api/streams');
    const list: StreamSummary[] = await res.json();
    setStreams(list);
    const queryStream =
      typeof window !== 'undefined'
        ? new URLSearchParams(window.location.search).get('stream') || undefined
        : undefined;
    const preferred = autoSelectId || queryStream;
    if (preferred && list.some((s) => s.stream_id === preferred)) {
      setSelectedId(preferred);
    } else if (list.length > 0 && !selectedId) {
      setSelectedId(list[0].stream_id);
    }
  };

  useEffect(() => {
    fetchStreamsList();
    fetch('/api/benchmarks')
      .then((r) => r.json())
      .then(setBenchmarks)
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (!selectedId) return;
    setIsPlaying(false);
    fetch(`/api/streams/${selectedId}`)
      .then((r) => r.json())
      .then((d: StreamDetail) => {
        setDetail(d);
        setFrameIdx(0);
        playbackTimeRef.current = 0;
        setPlaybackTimeSec(0);
        if (d.what_if) {
          setWhatIfSpeed(d.what_if.speed_limit_kmh);
          setWhatIfBrake(d.what_if.early_brake_s);
        }
        if (videoRef.current) {
          videoRef.current.currentTime = 0;
        }
      });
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
    if (videoRef.current) {
      videoRef.current.currentTime = clampedTime;
    }
  };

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
  const hasCollision = Boolean(detail?.forensics);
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
              <div className="vf-brand-subtitle">An toàn giao thông & pháp y số</div>
            </div>
          </div>

          <div className="vf-topbar-tools">
            <Select
              style={{ width: 360 }}
              value={selectedId}
              onChange={(val) => setSelectedId(val)}
              placeholder="Chọn nguồn camera hoặc hồ sơ"
              options={streams.map((s) => ({
                value: s.stream_id,
                label: (
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <span style={{ overflow: 'hidden', textOverflow: 'ellipsis' }}>
                      <VideoCameraOutlined style={{ marginRight: 8, color: '#476C78' }} />
                      {s.title}
                    </span>
                    {s.has_collision ? (
                      <Tag color="error" style={{ marginLeft: 6, marginRight: 0 }}>
                        Va chạm
                      </Tag>
                    ) : s.near_miss_count > 0 ? (
                      <Tag color="warning" style={{ marginLeft: 6, marginRight: 0 }}>
                        {s.near_miss_count} Near-Miss
                      </Tag>
                    ) : (
                      <Tag color="processing" style={{ marginLeft: 6, marginRight: 0 }}>
                        Ổn định
                      </Tag>
                    )}
                  </div>
                ),
              }))}
            />

            <Tooltip title="Prior bề rộng làn 3,5 m giả định (không phải GCP khảo sát). Tắt nếu chỉ muốn auto-calibrate.">
              <Space size={6} style={{ marginRight: 4 }}>
                <Switch
                  size="small"
                  checked={useAssumedLanePrior}
                  onChange={setUseAssumedLanePrior}
                  disabled={uploading}
                />
                <span style={{ fontSize: 12, color: '#5A6A70', whiteSpace: 'nowrap' }}>Prior 3,5 m</span>
              </Space>
            </Tooltip>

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
                    ? 'Đang phân tích (prior 3,5 m giả định)...'
                    : 'Đang phân tích video và khôi phục quỹ đạo...',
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
                    fetchStreamsList(res.stream_id);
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
                Phân tích video
              </Button>
            </Upload>
          </div>

          {/* 3 KHÔNG GIAN NGHIỆP VỤ THEO NGỮ CẢNH */}
          <Segmented
            size="middle"
            className="vf-workspace-switch"
            value={activeTab}
            onChange={(v) => setActiveTab(v as WorkspaceTab)}
            options={[
              {
                value: 'monitoring',
                label: (
                  <Space size={5}>
                    <CompassOutlined />
                    <span>Giám sát</span>
                  </Space>
                ),
              },
              {
                value: 'forensics',
                label: (
                  <Space size={5}>
                    <AlertOutlined style={{ color: hasCollision ? '#B94A48' : undefined }} />
                    <span>Pháp y</span>
                    {hasCollision && <Badge status="error" />}
                  </Space>
                ),
              },
              {
                value: 'report',
                label: (
                  <Space size={5}>
                    <FileSearchOutlined />
                    <span>Hồ sơ</span>
                  </Space>
                ),
              },
            ]}
          />
        </header>

        {/* PHẦN THÂN CHÍNH */}
        <main className="vf-main">
          {!detail ? (
            <div style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              <Progress type="circle" percent={75} status="active" />
            </div>
          ) : activeTab === 'report' ? (
            <React.Suspense fallback={<div className="vf-loading-panel">Đang mở hồ sơ…</div>}>
              <ReportAndBenchmarks stream={detail} benchmarks={benchmarks} />
            </React.Suspense>
          ) : activeTab === 'monitoring' ? (
            /* ================= KHÔNG GIAN 1: TRUNG TÂM GIÁM SÁT & BẢN ĐỒ SỐ 3D ================= */
            <div className="vf-monitoring">
              {/* Khung chính: video nguồn; ENU/GIS đã được loại khỏi runtime giao diện. */}
              <div className="vf-monitoring-stage">
                <div className="vf-media-grid">
                  {/* Ô Trái: Video Giám sát */}
                  <div className="vf-media-card">
                    <div className="vf-media-label">
                      <VideoCameraOutlined />
                      {detail.title.includes('Mô phỏng') ? 'Video mô phỏng' : 'Video nguồn'}
                    </div>
                    <video
                      key={detail.video_url}
                      ref={videoRef}
                      src={detail.video_url}
                      className="vf-source-video"
                      muted
                      playsInline
                      onLoadedMetadata={(e) => setVideoGeometry({
                        url: detail.video_url,
                        width: e.currentTarget.videoWidth,
                        height: e.currentTarget.videoHeight,
                      })}
                      onTimeUpdate={(e) => {
                        const t = e.currentTarget.currentTime;
                        playbackTimeRef.current = t;
                        setPlaybackTimeSec(t);
                        setFrameIdx(closestTimestampIndex(detail.timestamps, t));
                      }}
                      onEnded={() => setIsPlaying(false)}
                    />
                    {detail.perception_roi && (
                      <Button className="vf-roi-toggle" size="small" aria-pressed={showRoiDebug}
                        onClick={() => setShowRoiDebug((visible) => !visible)}>
                        Debug ROI
                      </Button>
                    )}
                    {showRoiDebug && detail.perception_roi && videoGeometry?.url === detail.video_url
                      && videoGeometry.width > 0 && videoGeometry.height > 0 && (
                      <svg className="vf-roi-overlay" role="img" aria-label="Vùng đường và vùng bỏ qua"
                        viewBox={`0 0 ${videoGeometry.width} ${videoGeometry.height}`}
                        preserveAspectRatio="xMidYMid meet">
                        <svg width="100%" height="100%"
                          viewBox={`0 0 ${detail.perception_roi.image_size.join(' ')}`}
                          preserveAspectRatio="none">
                          <polygon points={detail.perception_roi.road_roi.map((point) => point.join(',')).join(' ')}
                            fill="none" stroke="#53e5ff" strokeWidth="2" vectorEffect="non-scaling-stroke" />
                          {detail.perception_roi.ignore_rois.map((polygon, index) => (
                            <polygon key={index} points={polygon.map((point) => point.join(',')).join(' ')}
                              fill="#ff5454" fillOpacity="0.18" stroke="#ff5454"
                              strokeWidth="2" vectorEffect="non-scaling-stroke" />
                          ))}
                        </svg>
                      </svg>
                    )}
                  </div>

                </div>
              </div>

              {/* Cột Phải (310px): Nhật ký Sự kiện Tự động Phát hiện trên Dòng thời gian */}
              <aside className="vf-event-panel">
                <div>
                  <h2 className="vf-panel-heading">Sự kiện gần đây</h2>
                  <div className="vf-panel-caption">
                    {detail.calibration.metric_reliable === false
                      ? 'Chưa đủ hiệu chuẩn để kết luận vận tốc theo mét/giây'
                      : detail.incidents.length > 0
                        ? `${detail.incidents.length} tình huống cần xem lại`
                        : 'Luồng đang vận hành ổn định'}
                  </div>
                </div>

                {detail.manual_reference && (
                  <Card size="small" className="vf-event-card">
                    <Tag color="blue">Mốc xem thủ công</Tag>
                    <div style={{ fontSize: 14, color: '#46575D', marginTop: 8, lineHeight: 1.55 }}>
                      Đoạn {detail.manual_reference.start_s.toFixed(1)}–{detail.manual_reference.end_s.toFixed(1)} giây do người xem đánh dấu; không phải kết quả AI.
                    </div>
                    <Button size="small" block style={{ marginTop: 10 }} onClick={() => seekToTime(detail.manual_reference!.start_s)}>
                      Xem đoạn tham chiếu
                    </Button>
                  </Card>
                )}

                {detail.incidents.length === 0 ? (
                  <Card size="small" className="vf-event-card">
                    <Tag color={detail.cold_path?.status === 'insufficient_evidence' ? 'default' : 'success'}>
                      {detail.cold_path?.status === 'insufficient_evidence' ? 'CHƯA ĐỦ BẰNG CHỨNG' : 'Lưu thông an toàn'}
                    </Tag>
                    <div style={{ fontSize: 14, color: '#657277', marginTop: 8, lineHeight: 1.55 }}>
                      {detail.cold_path?.status === 'insufficient_evidence'
                        ? 'AI không đủ bằng chứng để kết luận có hay không có va chạm.'
                        : 'Chưa ghi nhận tình huống cần điều tra trong đoạn video này.'}
                    </div>
                  </Card>
                ) : (
                  detail.incidents.map((inc: IncidentRecord) => {
                    const isCrash = inc.incident_type === 'COLLISION';
                    return (
                      <Card
                        key={inc.incident_id}
                        size="small"
                        hoverable
                        onClick={() => seekToTime(inc.timestamp_s)}
                        className={`vf-event-card ${isCrash ? 'vf-event-card--danger' : ''}`}
                      >
                        <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 6 }}>
                          <Tag color={isCrash ? 'error' : 'warning'}>
                            {isCrash ? 'VA CHẠM CƠ HỌC' : 'SUÝT VA CHẠM'}
                          </Tag>
                          <span style={{ fontSize: 13, color: '#657277', fontWeight: 650 }}>
                            {inc.timestamp_s.toFixed(2)} giây
                          </span>
                        </div>
                        <div style={{ fontSize: 14, color: '#1F292D', lineHeight: 1.5, marginBottom: 8 }}>
                          {inc.summary_vi}
                        </div>
                        <div style={{ fontSize: 13, color: '#657277', marginBottom: isCrash ? 12 : 0 }}>
                          Mức rủi ro: <b style={{ color: '#B47A3C' }}>{inc.peak_drpf}</b>
                          {inc.min_mttc_s !== null && ` • MTTC: ${inc.min_mttc_s}s`}
                        </div>
                        {isCrash && (
                          <Button
                            type="primary"
                            danger
                            block
                            size="small"
                            onClick={(e) => {
                              e.stopPropagation();
                              seekToTime(inc.timestamp_s);
                              setActiveTab('forensics');
                            }}
                          >
                            Mở hồ sơ điều tra
                          </Button>
                        )}
                      </Card>
                    );
                  })
                )}

                <Button
                  className="vf-analytics-trigger"
                  icon={<BarChartOutlined />}
                  onClick={() => setShowAnalytics(true)}
                  block
                >
                  Mở phân tích chi tiết
                </Button>
              </aside>
            </div>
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

        <Drawer
          title="Phân tích động học & rủi ro"
          placement="bottom"
          height="52vh"
          open={showAnalytics}
          onClose={() => setShowAnalytics(false)}
          className="vf-analytics-drawer"
          destroyOnClose
        >
          {detail && (
            <React.Suspense fallback={<div className="vf-loading-panel">Đang mở phân tích…</div>}>
            <div className="vf-analytics-grid">
              <div className="vf-chart-card">
                <KinematicsCharts stream={detail} frameIdx={frameIdx} mode="risk" height={300} />
              </div>
              <div className="vf-chart-card">
                <KinematicsCharts stream={detail} frameIdx={frameIdx} mode="speed" height={300} />
              </div>
            </div>
            </React.Suspense>
          )}
        </Drawer>

        {/* THANH TIMELINE ĐIỀU KHIỂN THỜI GIAN ĐỒNG BỘ CHUNG CHO KHÔNG GIAN 1 & 2 */}
        {detail && activeTab !== 'report' && (
          <footer className="vf-playback">
            <Space size={6}>
              <Tooltip title="Về đầu luồng">
                <Button
                  size="small"
                  icon={<StepBackwardOutlined />}
                  onClick={() => {
                    setIsPlaying(false);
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
                min={0}
                max={Math.max(1, detail.frames.length - 1)}
                value={frameIdx}
                tooltip={{ formatter: (idx) => `${(detail.timestamps[idx || 0] || 0).toFixed(2)}s` }}
                onChange={(idx) => {
                  setIsPlaying(false);
                  const t = detail.timestamps[idx] || 0;
                  seekToTime(t);
                }}
              />
            </div>

            <span className="vf-frame-meta">
              Frame {frameIdx + 1}/{detail.frames.length} ({detail.fps} FPS)
            </span>
          </footer>
        )}
      </div>
    </ConfigProvider>
  );
};
