import React, { useEffect, useRef, useState } from 'react';
import {
  Badge,
  Button,
  Card,
  ConfigProvider,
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
  theme,
} from 'antd';
import {
  AlertOutlined,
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
import { UrbanMapTwin } from './components/UrbanMapTwin';
import { ForensicScene3D } from './components/ForensicScene3D';
import { KinematicsCharts } from './components/KinematicsCharts';
import { ReportAndBenchmarks } from './components/ReportAndBenchmarks';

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
    <ConfigProvider
      theme={{
        algorithm: theme.darkAlgorithm,
        token: {
          colorPrimary: '#2563eb',
          colorBgBase: '#090d16',
          colorBgContainer: '#111827',
          borderRadius: 8,
          fontFamily: "'Segoe UI', system-ui, -apple-system, sans-serif",
        },
      }}
    >
      <div style={{ display: 'flex', flexDirection: 'column', height: '100vh', width: '100vw', background: '#090d16' }}>
        {/* THANH ĐIỀU HƯỚNG HỆ THỐNG ĐỒNG NHẤT (0% lạc quẻ, không bày nút bài mẫu) */}
        <header
          style={{
            height: 54,
            background: '#0f172a',
            borderBottom: '1px solid #1e293b',
            padding: '0 14px',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 10,
            flexShrink: 0,
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, minWidth: 0 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, whiteSpace: 'nowrap', flexShrink: 0 }}>
              <div
                style={{
                  width: 28,
                  height: 28,
                  borderRadius: 7,
                  background: 'linear-gradient(135deg, #2563eb, #06b6d4)',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  fontWeight: 800,
                  color: '#fff',
                  fontSize: 13,
                }}
              >
                VF
              </div>
              <div>
                <div style={{ fontWeight: 700, fontSize: 13.5, color: '#f8fafc', lineHeight: 1.15 }}>
                  V-ForensicTwin
                </div>
                <div style={{ fontSize: 10, color: '#94a3b8' }}>ĐATN 2026 • Thanh Nhã</div>
              </div>
            </div>

            <Select
              style={{ width: 325 }}
              value={selectedId}
              onChange={(val) => setSelectedId(val)}
              placeholder="Chọn nguồn luồng Camera giám sát..."
              options={streams.map((s) => ({
                value: s.stream_id,
                label: (
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <span style={{ overflow: 'hidden', textOverflow: 'ellipsis' }}>
                      <VideoCameraOutlined style={{ marginRight: 6, color: '#60a5fa' }} />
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
                message.loading({ content: 'Đang chạy YOLO11 + BoostTrack trên GPU GTX 1650...', key: 'up', duration: 0 });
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
                Tải Video (.MP4)
              </Button>
            </Upload>
          </div>

          {/* 3 KHÔNG GIAN NGHIỆP VỤ THEO NGỮ CẢNH */}
          <Segmented
            size="middle"
            style={{ flexShrink: 0 }}
            value={activeTab}
            onChange={(v) => setActiveTab(v as WorkspaceTab)}
            options={[
              {
                value: 'monitoring',
                label: (
                  <Space size={5}>
                    <CompassOutlined />
                    <span>1. Giám Sát 3D</span>
                  </Space>
                ),
              },
              {
                value: 'forensics',
                label: (
                  <Space size={5}>
                    <AlertOutlined style={{ color: hasCollision ? '#f87171' : undefined }} />
                    <span>2. Pháp Y Va Chạm 3D</span>
                    {hasCollision && <Badge status="error" />}
                  </Space>
                ),
              },
              {
                value: 'report',
                label: (
                  <Space size={5}>
                    <FileSearchOutlined />
                    <span>3. Biên Bản & Thực Nghiệm</span>
                  </Space>
                ),
              },
            ]}
          />
        </header>

        {/* PHẦN THÂN CHÍNH */}
        <main style={{ flex: 1, overflow: 'hidden', display: 'flex', flexDirection: 'column' }}>
          {!detail ? (
            <div style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              <Progress type="circle" percent={75} status="active" />
            </div>
          ) : activeTab === 'report' ? (
            <ReportAndBenchmarks stream={detail} benchmarks={benchmarks} />
          ) : activeTab === 'monitoring' ? (
            /* ================= KHÔNG GIAN 1: TRUNG TÂM GIÁM SÁT & BẢN ĐỒ SỐ 3D ================= */
            <div style={{ flex: 1, display: 'flex', overflow: 'hidden' }}>
              {/* Khung trái + giữa: Chia đôi cân đối Video CCTV Thực tế & Bản đồ Số Đô thị 3D */}
              <div style={{ flex: 1, display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
                <div style={{ flex: 1, display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10, padding: 10, overflow: 'hidden' }}>
                  {/* Ô Trái: Video Giám sát */}
                  <div
                    style={{
                      background: '#05080f',
                      borderRadius: 10,
                      border: '1px solid #1e293b',
                      overflow: 'hidden',
                      display: 'flex',
                      flexDirection: 'column',
                      position: 'relative',
                    }}
                  >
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
                  <div
                    style={{
                      background: '#0b0f19',
                      borderRadius: 10,
                      border: '1px solid #1e293b',
                      overflow: 'hidden',
                    }}
                  >
                    <UrbanMapTwin stream={detail} frameIdx={frameIdx} />
                  </div>
                </div>

                {/* Dải Đồ thị Giám sát Trực tiếp gọn thoáng dưới đáy (Không bị đè Legend) */}
                <div
                  style={{
                    height: 195,
                    margin: '0 10px 10px',
                    background: '#111827',
                    borderRadius: 10,
                    border: '1px solid #1e293b',
                    display: 'grid',
                    gridTemplateColumns: '1fr 1fr',
                    padding: '4px 8px',
                  }}
                >
                  <KinematicsCharts stream={detail} frameIdx={frameIdx} mode="risk" height={182} />
                  <KinematicsCharts stream={detail} frameIdx={frameIdx} mode="speed" height={182} />
                </div>
              </div>

              {/* Cột Phải (310px): Nhật ký Sự kiện Tự động Phát hiện trên Dòng thời gian */}
              <aside
                style={{
                  width: 320,
                  background: '#0f172a',
                  borderLeft: '1px solid #1e293b',
                  padding: 12,
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 10,
                  overflowY: 'auto',
                }}
              >
                <div style={{ fontWeight: 700, fontSize: 13, color: '#e2e8f0' }}>
                  Sự Kiện Xung Đột Phát Hiện Tự Động ({detail.incidents.length})
                </div>

                {detail.incidents.length === 0 ? (
                  <Card size="small" style={{ background: '#111827', borderColor: '#1e293b' }}>
                    <Tag color="success">Lưu thông an toàn</Tag>
                    <div style={{ fontSize: 12, color: '#94a3b8', marginTop: 6 }}>
                      Không phát hiện xung đột vượt ngưỡng rủi ro DRPF (0.62) trong luồng này.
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
                        style={{
                          background: isCrash ? 'rgba(127, 29, 29, 0.22)' : '#111827',
                          borderColor: isCrash ? '#ef4444' : '#f59e0b',
                        }}
                      >
                        <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 6 }}>
                          <Tag color={isCrash ? 'error' : 'warning'}>
                            {isCrash ? 'VA CHẠM CƠ HỌC' : 'SUÝT VA CHẠM'}
                          </Tag>
                          <span style={{ fontSize: 12, color: '#cbd5e1', fontWeight: 600 }}>
                            t = {inc.timestamp_s.toFixed(2)}s
                          </span>
                        </div>
                        <div style={{ fontSize: 12.5, color: '#f1f5f9', marginBottom: 8 }}>
                          {inc.summary_vi}
                        </div>
                        <div style={{ fontSize: 11.5, color: '#94a3b8', marginBottom: isCrash ? 10 : 0 }}>
                          Đỉnh DRPF: <b style={{ color: '#fbbf24' }}>{inc.peak_drpf}</b>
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
                            Điều tra tại Phòng Pháp y 3D →
                          </Button>
                        )}
                      </Card>
                    );
                  })
                )}

                <Card size="small" style={{ marginTop: 'auto', background: '#111827', borderColor: '#1e293b' }}>
                  <div style={{ fontSize: 11.5, color: '#94a3b8', lineHeight: 1.6 }}>
                    <div>
                      <b style={{ color: '#10b981' }}>● Xanh lá:</b> Lưu thông an toàn
                    </div>
                    <div>
                      <b style={{ color: '#38bdf8' }}>● Xanh dương:</b> Chờ đèn đỏ sát nhau (0% báo giả)
                    </div>
                    <div>
                      <b style={{ color: '#f59e0b' }}>● Vàng cam:</b> Xung đột suýt đâm (Near-Miss)
                    </div>
                    <div>
                      <b style={{ color: '#ef4444' }}>● Đỏ khóa cứng:</b> Phương tiện tai nạn & hậu tai nạn
                    </div>
                  </div>
                </Card>
              </aside>
            </div>
          ) : (
            /* ================= KHÔNG GIAN 2: PHÒNG TÁI DỰNG PHÁP Y VA CHẠM 3D & WHAT-IF ================= */
            <div style={{ flex: 1, display: 'flex', overflow: 'hidden' }}>
              {!detail.forensics ? (
                <div style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                  <Empty
                    description={
                      <span style={{ color: '#94a3b8' }}>
                        Luồng giám sát hiện tại chỉ có lưu thông thường / Near-Miss, không có sự kiện Va chạm cơ học cần tái dựng pháp y.
                      </span>
                    }
                  >
                    <Button
                      type="primary"
                      onClick={() => {
                        const crashStream = streams.find((s) => s.has_collision);
                        if (crashStream) setSelectedId(crashStream.stream_id);
                      }}
                    >
                      Chuyển sang Hồ sơ Có Va chạm để Điều tra 3D
                    </Button>
                  </Empty>
                </div>
              ) : (
                <>
                  {/* Sân khấu Pháp y 3D Chi tiết Cao (67% bên trái) */}
                  <div style={{ flex: 1, position: 'relative', overflow: 'hidden' }}>
                    <ForensicScene3D
                      stream={detail}
                      frameIdx={frameIdx}
                      showSightline={showSightline}
                      showCameraFrustum={showFrustum}
                      showWhatIfGhost={showGhost}
                    />

                    {/* Cụm nút Nhảy Nhanh Tới 3 Mốc Pháp Y Quan Trọng Nhất */}
                    <div
                      style={{
                        position: 'absolute',
                        bottom: 14,
                        left: '50%',
                        transform: 'translateX(-50%)',
                        display: 'flex',
                        gap: 8,
                        background: 'rgba(15, 23, 42, 0.9)',
                        padding: '6px 12px',
                        borderRadius: 8,
                        border: '1px solid #334155',
                      }}
                    >
                      <Button
                        size="small"
                        onClick={() => {
                          setIsPlaying(false);
                          seekToTime(Math.max(0, detail.forensics!.impact_time_s - 1.2));
                        }}
                      >
                        ⏪ Trước lúc đâm (-1.2s)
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
                        💥 Đúng Điểm Va Chạm ({detail.forensics.impact_time_s}s)
                      </Button>
                      <Button
                        size="small"
                        onClick={() => {
                          setIsPlaying(false);
                          seekToTime(detail.duration_s);
                        }}
                      >
                        ⏹ Vị trí Văng Dừng Cuối
                      </Button>
                    </div>
                  </div>

                  {/* Ngăn Inspector Điều Tra Pháp Y & Mô Phỏng Nhân Quả What-If (33% bên phải — ĐÚNG NGỮ CẢNH!) */}
                  <aside
                    style={{
                      width: 410,
                      background: '#0f172a',
                      borderLeft: '1px solid #1e293b',
                      padding: '10px 14px',
                      overflowY: 'auto',
                      display: 'flex',
                      flexDirection: 'column',
                      gap: 10,
                    }}
                  >
                    <Tabs
                      size="small"
                      items={[
                        {
                          key: 'inspector',
                          label: 'Thông Số & What-If',
                          children: (
                            <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                              {/* 4 Thẻ KPI Vật lý Khôi phục */}
                              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
                                <Card size="small" style={{ background: '#111827', borderColor: '#1e293b' }}>
                                  <div style={{ fontSize: 11, color: '#94a3b8' }}>Vận tốc trước đâm (Xe A / B)</div>
                                  <div style={{ fontSize: 17, fontWeight: 700, color: '#f87171' }}>
                                    {detail.forensics.pre_speed_a_kmh} / {detail.forensics.pre_speed_b_kmh}{' '}
                                    <span style={{ fontSize: 11, fontWeight: 400 }}>km/h</span>
                                  </div>
                                </Card>
                                <Card size="small" style={{ background: '#111827', borderColor: '#1e293b' }}>
                                  <div style={{ fontSize: 11, color: '#94a3b8' }}>Độ giật vận tốc Δv (Xe A / B)</div>
                                  <div style={{ fontSize: 17, fontWeight: 700, color: '#fbbf24' }}>
                                    {detail.forensics.delta_v_a_kmh} / {detail.forensics.delta_v_b_kmh}{' '}
                                    <span style={{ fontSize: 11, fontWeight: 400 }}>km/h</span>
                                  </div>
                                </Card>
                                <Card size="small" style={{ background: '#111827', borderColor: '#1e293b' }}>
                                  <div style={{ fontSize: 11, color: '#94a3b8' }}>Năng lượng biến dạng E_crush</div>
                                  <div style={{ fontSize: 16, fontWeight: 700, color: '#e2e8f0' }}>
                                    {detail.forensics.crush_energy_kj} kJ • μ={detail.forensics.tire_friction_mu}
                                  </div>
                                </Card>
                                <Card size="small" style={{ background: '#111827', borderColor: '#1e293b' }}>
                                  <div style={{ fontSize: 11, color: '#94a3b8' }}>Hướng xung lực PDOF & RMSE</div>
                                  <div style={{ fontSize: 16, fontWeight: 700, color: '#34d399' }}>
                                    {detail.forensics.pdof_a_deg}° • {detail.forensics.trajectory_rmse_m}m
                                  </div>
                                </Card>
                              </div>

                              {/* Công cụ Mô phỏng Phản thực tế Nhân quả "What-If" (Chỉ đặt tại Phòng Pháp y!) */}
                              <Card
                                size="small"
                                title={
                                  <span style={{ color: '#22d3ee', fontSize: 13 }}>
                                    Mô Phỏng Phản Thực Tế Nhân Quả ("What-If")
                                  </span>
                                }
                                style={{ background: '#0b192c', borderColor: '#0e7490' }}
                              >
                                <div style={{ fontSize: 12, color: '#cbd5e1', marginBottom: 4 }}>
                                  Giả sử Xe A tuân thủ tốc độ tối đa: <b>{whatIfSpeed} km/h</b>
                                </div>
                                <Slider
                                  min={30}
                                  max={75}
                                  step={5}
                                  value={whatIfSpeed}
                                  onChange={(val) => setWhatIfSpeed(val)}
                                />

                                <div style={{ fontSize: 12, color: '#cbd5e1', marginBottom: 4 }}>
                                  Giả sử phản ứng đạp phanh sớm hơn: <b>{whatIfBrake.toFixed(2)} giây</b>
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
                                  style={{ background: '#0891b2', marginTop: 4 }}
                                >
                                  Tính Toán Lại Phương Trình Vật Lý 200 Hz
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
                                        (detail.what_if.collision_avoided ? '#10b981' : '#f59e0b'),
                                      fontSize: 12,
                                    }}
                                  >
                                    {detail.what_if.collision_avoided ? (
                                      <span style={{ color: '#6ee7b7', fontWeight: 600 }}>
                                        ✓ TRÁNH ĐƯỢC 100% VA CHẠM — Xe dừng an toàn cách vùng giao cắt{' '}
                                        {detail.what_if.min_clearance_m} mét!
                                      </span>
                                    ) : (
                                      <span style={{ color: '#fcd34d', fontWeight: 600 }}>
                                        ⚡ Vẫn chạm nhẹ nhưng giảm {detail.what_if.severity_reduction_pct}% xung lực Δv (còn {detail.what_if.residual_delta_v_a_kmh} km/h).
                                      </span>
                                    )}
                                  </div>
                                )}
                              </Card>

                              {/* Công tắc bật/tắt Lớp hỗ trợ Pháp y trên Sân khấu 3D */}
                              <Card size="small" title="Lớp Hiển Thị Kỹ Thuật 3D" style={{ background: '#111827', borderColor: '#1e293b' }}>
                                <div style={{ display: 'flex', flexDirection: 'column', gap: 8, fontSize: 12 }}>
                                  <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                                    <span>Hiển thị bản sao giả định What-If (Xanh ngọc)</span>
                                    <Switch size="small" checked={showGhost} onChange={setShowGhost} />
                                  </div>
                                  <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                                    <span>Đường kiểm tra tầm nhìn tài xế (Sightline)</span>
                                    <Switch size="small" checked={showSightline} onChange={setShowSightline} />
                                  </div>
                                  <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                                    <span>Chóp tia chiếu Camera CCTV (Frustum)</span>
                                    <Switch size="small" checked={showFrustum} onChange={setShowFrustum} />
                                  </div>
                                </div>
                              </Card>

                              <Button block onClick={() => setActiveTab('report')}>
                                Mở Xem Biên Bản Giám Định Hoàn Chỉnh →
                              </Button>
                            </div>
                          ),
                        },
                        {
                          key: 'charts',
                          label: 'Đồ Thị Động Học',
                          children: (
                            <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                              <Card size="small" style={{ background: '#111827', borderColor: '#1e293b' }}>
                                <KinematicsCharts stream={detail} frameIdx={frameIdx} mode="speed" height={225} />
                              </Card>
                              <Card size="small" style={{ background: '#111827', borderColor: '#1e293b' }}>
                                <KinematicsCharts stream={detail} frameIdx={frameIdx} mode="risk" height={215} />
                              </Card>
                            </div>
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
        {detail && activeTab !== 'report' && (
          <footer
            style={{
              height: 48,
              background: '#0f172a',
              borderTop: '1px solid #1e293b',
              padding: '0 18px',
              display: 'flex',
              alignItems: 'center',
              gap: 14,
              flexShrink: 0,
            }}
          >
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

            <span style={{ fontSize: 12, fontFamily: 'Consolas, monospace', color: '#cbd5e1', width: 115 }}>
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

            <span style={{ fontSize: 11.5, color: '#94a3b8' }}>
              Frame {frameIdx + 1}/{detail.frames.length} ({detail.fps} FPS)
            </span>
          </footer>
        )}
      </div>
    </ConfigProvider>
  );
};
