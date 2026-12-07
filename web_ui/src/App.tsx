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
const UrbanMapTwin = React.lazy(() =>
  import('./components/UrbanMapTwin').then((module) => ({ default: module.UrbanMapTwin })),
);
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

export const App: React.FC = () => {
  const [streams, setStreams] = useState<StreamSummary[]>([]);
  const [selectedId, setSelectedId] = useState<string>('');
  const [detail, setDetail] = useState<StreamDetail | null>(null);
  const [benchmarks, setBenchmarks] = useState<BenchmarkData | null>(null);
  const [activeTab, setActiveTab] = useState<WorkspaceTab>('monitoring');

  // Trạng thái đồng bộ Video & 3D Timeline
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const [isPlaying, setIsPlaying] = useState<boolean>(false);
  const [frameIdx, setFrameIdx] = useState<number>(0);
  const [uploading, setUploading] = useState<boolean>(false);
  const [showAnalytics, setShowAnalytics] = useState<boolean>(false);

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
    if (autoSelectId) {
      setSelectedId(autoSelectId);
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
    if (activeTab === 'monitoring' && videoRef.current) {
      videoRef.current.play().catch(() => {});
      return;
    }
    const intervalMs = 1000 / (detail.fps || 25);
    const timer = window.setInterval(() => {
      setFrameIdx((prev) => {
        if (prev + 1 >= detail.frames.length) {
          setIsPlaying(false);
          return prev;
        }
        return prev + 1;
      });
    }, intervalMs);
    return () => window.clearInterval(timer);
  }, [isPlaying, activeTab, detail]);

  const seekToTime = (timeSec: number) => {
    if (!detail) return;
    const fps = detail.fps || 25;
    const idx = Math.min(Math.max(0, Math.round(timeSec * fps)), detail.frames.length - 1);
    setFrameIdx(idx);
    if (videoRef.current) {
      videoRef.current.currentTime = timeSec;
    }
  };

  const togglePlay = () => {
    if (!detail) return;
    if (isPlaying) {
      setIsPlaying(false);
      videoRef.current?.pause();
    } else {
      if (frameIdx >= detail.frames.length - 1) {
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
          enable_vlm: true,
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

  const currentTime = detail ? detail.timestamps[frameIdx] || 0 : 0;
  const hasCollision = Boolean(detail?.forensics);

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

            <Upload
              accept=".mp4,.avi,.mov,.mkv"
              showUploadList={false}
              beforeUpload={(file) => {
                const formData = new FormData();
                formData.append('file', file);
                setUploading(true);
                message.loading({ content: 'Đang phân tích video và khôi phục quỹ đạo...', key: 'up', duration: 0 });
                fetch('/api/upload-mp4', { method: 'POST', body: formData })
                  .then((r) => r.json())
                  .then((res) => {
                    message.success({ content: 'Phân tích video hoàn tất!', key: 'up' });
                    fetchStreamsList(res.stream_id);
                  })
                  .catch(() => message.error({ content: 'Lỗi khi xử lý tệp video.', key: 'up' }))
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
              {/* Khung trái + giữa: Chia đôi cân đối Video CCTV Thực tế & Bản đồ Số Đô thị 3D */}
              <div className="vf-monitoring-stage">
                <div className="vf-media-grid">
                  {/* Ô Trái: Video Giám sát */}
                  <div className="vf-media-card">
                    <div className="vf-media-label">
                      <VideoCameraOutlined />
                      Camera hiện trường
                    </div>
                    <video
                      ref={videoRef}
                      src={detail.video_url}
                      style={{ width: '100%', height: '100%', objectFit: 'contain' }}
                      muted
                      playsInline
                      onTimeUpdate={(e) => {
                        const t = e.currentTarget.currentTime;
                        const idx = Math.min(
                          Math.max(0, Math.round(t * (detail.fps || 25))),
                          detail.frames.length - 1
                        );
                        setFrameIdx(idx);
                      }}
                      onEnded={() => setIsPlaying(false)}
                    />
                  </div>

                  {/* Ô Phải: Bản đồ Số Đô thị GIS 3D (MapLibre GL + deck.gl) */}
                  <div className="vf-media-card">
                    <React.Suspense fallback={<div className="vf-loading-panel">Đang mở bản đồ…</div>}>
                      <UrbanMapTwin stream={detail} frameIdx={frameIdx} />
                    </React.Suspense>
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

                {detail.incidents.length === 0 ? (
                  <Card size="small" className="vf-event-card">
                    <Tag color="success">Lưu thông an toàn</Tag>
                    <div style={{ fontSize: 14, color: '#657277', marginTop: 8, lineHeight: 1.55 }}>
                      Chưa ghi nhận tình huống cần điều tra trong đoạn video này.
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
              {!detail.forensics ? (
                <div style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 32 }}>
                  <Empty
                    description={
                      <span style={{ color: '#657277' }}>
                        {detail.cold_path?.status === 'insufficient_evidence'
                          ? 'Chưa đủ bằng chứng để tái dựng va chạm.'
                          : 'Luồng hiện tại không có sự kiện va chạm cần tái dựng.'}
                      </span>
                    }
                  >
                    {detail.cold_path?.status === 'insufficient_evidence' ? (
                      <div style={{ maxWidth: 460, color: '#46575D', fontSize: 14, lineHeight: 1.6 }}>
                        {(detail.cold_path.reasons ?? []).map((reason) => (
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
                      showSightline={showSightline}
                      showCameraFrustum={showFrustum}
                      showWhatIfGhost={showGhost}
                    />
                    </React.Suspense>

                    {/* Cụm nút Nhảy Nhanh Tới 3 Mốc Pháp Y Quan Trọng Nhất */}
                    <div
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
              {currentTime.toFixed(2)}s / {detail.duration_s.toFixed(2)}s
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
