import React, { useState } from 'react';
import { Alert, Button, Empty, Input, Select, Space, Tag } from 'antd';
import { ArrowRightOutlined, CameraOutlined, FileAddOutlined, SearchOutlined, VideoCameraOutlined } from '@ant-design/icons';
import type { StreamDetail, StreamSummary } from '../types';
import { eventKindLabel, eventStatusLabel } from '../lib/operationalEvents';
import type { OperationalEvent } from '../lib/operationalEvents';

export function sourceTitle(title: string): string {
  return title.replace(/^DEMO\s*[•·-]\s*/i, '').replace(/^Video Tải Lên\s*[•·-]\s*/i, '');
}

type SourceListProps = {
  streams: StreamSummary[];
  events: OperationalEvent[];
  selectedId: string;
  onSelect: (id: string) => void;
  overview?: boolean;
};

export function VideoSources({ streams, events, selectedId, onSelect, overview = false }: SourceListProps) {
  const [query, setQuery] = useState('');
  const [availability, setAvailability] = useState('all');
  const filtered = streams.filter((stream) => {
    const match = sourceTitle(stream.title).toLocaleLowerCase('vi').includes(query.trim().toLocaleLowerCase('vi'));
    return match && (availability === 'all' || (availability === 'ready') === (stream.video_available !== false));
  });

  return (
    <section className={overview ? 'vf-source-overview' : 'vf-source-sidebar'} aria-label="Nguồn video">
      <div className="vf-source-heading">
        <h2>{overview ? 'Nguồn video' : 'Nguồn'}</h2>
        <span>{streams.length} video</span>
      </div>
      <div className="vf-source-filters">
        <Input prefix={<SearchOutlined />} aria-label="Tìm nguồn video" placeholder="Tìm video" allowClear value={query} onChange={(event) => setQuery(event.target.value)} />
        {overview && (
          <Select aria-label="Tình trạng tệp video" value={availability} onChange={setAvailability} options={[
            { value: 'all', label: 'Tất cả nguồn' },
            { value: 'ready', label: 'Có video' },
            { value: 'missing', label: 'Thiếu tệp' },
          ]} />
        )}
      </div>
      <div className="vf-source-list">
        {filtered.length === 0 && <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="Không tìm thấy video" />}
        {filtered.map((stream) => {
          const pending = events.filter((event) => event.stream_id === stream.stream_id && (event.status === 'new' || event.status === 'in_review')).length;
          const title = sourceTitle(stream.title);
          return (
            <button key={stream.stream_id} type="button" className="vf-source-item" aria-current={!overview && stream.stream_id === selectedId ? 'true' : undefined}
              aria-label={overview ? `Mở giám sát ${title}` : title} onClick={() => onSelect(stream.stream_id)}>
              {overview && (
                <div className="vf-source-thumbnail">
                  {stream.thumbnail_url ? <img src={stream.thumbnail_url} alt="" loading="lazy" /> : <VideoCameraOutlined />}
                </div>
              )}
              <div className="vf-source-item-body">
                <strong title={title}>{title}</strong>
                <span>{stream.video_available === false ? 'Thiếu tệp video' : `MP4 · ${stream.duration_s.toFixed(1)} giây`}{pending > 0 ? ` · ${pending} cần xem` : ''}</span>
              </div>
              {overview && <ArrowRightOutlined aria-hidden="true" />}
            </button>
          );
        })}
      </div>
    </section>
  );
}

type MonitoringProps = SourceListProps & {
  detail: StreamDetail;
  sourceUrl: string;
  videoRef: React.RefObject<HTMLVideoElement>;
  frameIdx: number;
  timeS: number;
  onTime: (timeS: number) => void;
  onSeek: (timeS: number) => void;
  onEnded: () => void;
  onModeChange: (original: boolean) => void;
  onOpenEvent: (id: string) => void;
  onCreateEvent: () => void;
  onOpenQueue: () => void;
  creatingEvent: boolean;
  eventsError: string | null;
};

export function MonitoringWorkspace(props: MonitoringProps) {
  const { detail, sourceUrl, videoRef, timeS, onTime, onEnded, onModeChange, frameIdx, events } = props;
  const original = sourceUrl === detail.original_video_url;
  const [roi, setRoi] = useState(false);
  const [boxes, setBoxes] = useState(true);
  const [geometry, setGeometry] = useState<{ width: number; height: number } | null>(null);
  const [videoError, setVideoError] = useState(false);
  const storedBoxes = detail.frames[frameIdx] ?? [];
  const sourceEvents = events.filter((event) => event.stream_id === detail.stream_id);
  const available = props.streams.find((stream) => stream.stream_id === detail.stream_id)?.video_available !== false;
  const roiData = detail.perception_roi;

  function saveFrame() {
    const video = videoRef.current;
    if (!video || video.readyState < 2) return;
    const canvas = document.createElement('canvas');
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    canvas.getContext('2d')?.drawImage(video, 0, 0);
    canvas.toBlob((blob) => {
      if (!blob) return;
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `${detail.stream_id}-${timeS.toFixed(2)}s.png`;
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    }, 'image/png');
  }

  return (
    <div className="vf-monitoring vf-operating-monitor">
      <VideoSources {...props} />
      <section className="vf-monitoring-stage" aria-label="Giám sát video">
        <div className="vf-player-heading">
          <div><h1>{sourceTitle(detail.title)}</h1><span>Video ghi sẵn · {detail.duration_s.toFixed(1)} giây</span></div>
          <Button type="primary" icon={<FileAddOutlined />} onClick={props.onCreateEvent} loading={props.creatingEvent} disabled={!available || videoError}>
            Đánh dấu sự kiện
          </Button>
        </div>
        <div className="vf-media-grid">
          <div className="vf-media-card">
            <video key={sourceUrl} ref={videoRef} className="vf-source-video" src={sourceUrl} muted playsInline preload="metadata"
              onLoadStart={() => { setGeometry(null); setVideoError(false); }}
              onLoadedMetadata={(event) => {
                const video = event.currentTarget;
                setGeometry({ width: video.videoWidth, height: video.videoHeight });
                setVideoError(false);
                if (Number.isFinite(video.duration)) video.currentTime = Math.min(timeS, video.duration);
              }}
              onTimeUpdate={(event) => onTime(event.currentTarget.currentTime)}
              onEnded={onEnded} onError={() => { setVideoError(true); onEnded(); }} />
            {(videoError || !available) && <div className="vf-media-error">Không mở được video. Kiểm tra tệp hoặc chọn nguồn khác.</div>}
            {geometry && !videoError && ((roi && roiData) || (original && boxes)) && (
              <svg className="vf-roi-overlay" aria-hidden="true" viewBox={`0 0 ${geometry.width} ${geometry.height}`} preserveAspectRatio="xMidYMid meet">
                <svg width="100%" height="100%" viewBox={`0 0 ${roiData?.image_size.join(' ') ?? '960 540'}`} preserveAspectRatio="none">
                  {roi && roiData && <>
                    <polygon points={roiData.road_roi.map((point) => point.join(',')).join(' ')} fill="none" stroke="#64e2f2" strokeWidth="2" />
                    {roiData.ignore_rois.map((polygon, index) => <polygon key={index} points={polygon.map((point) => point.join(',')).join(' ')} fill="#ff5454" fillOpacity=".18" stroke="#ff5454" strokeWidth="2" />)}
                  </>}
                  {original && boxes && storedBoxes.map((vehicle) => {
                    if (!vehicle.bbox) return null;
                    const [left, top, right, bottom] = vehicle.bbox;
                    return <g key={vehicle.id}>
                      <rect x={left} y={top} width={right - left} height={bottom - top} fill="none" stroke="#7df5ca" strokeWidth="2" />
                      <text x={left + 2} y={Math.max(top - 4, 16)} fill="#e2fff1" stroke="#111b20" strokeWidth="2" paintOrder="stroke" fontSize="15">#{vehicle.id} {vehicle.cls_label}</text>
                    </g>;
                  })}
                </svg>
              </svg>
            )}
          </div>
        </div>
        <div className="vf-player-tools">
          <Space wrap size={6}>
            <Button size="small" type={!original ? 'primary' : 'default'} onClick={() => onModeChange(false)}>Có nhận diện</Button>
            {detail.original_video_url && <Button size="small" type={original ? 'primary' : 'default'} onClick={() => onModeChange(true)}>Video gốc</Button>}
            {original && <Button size="small" aria-pressed={boxes} onClick={() => setBoxes((value) => !value)}>Khung xe và ID</Button>}
            {roiData && <Button size="small" aria-pressed={roi} onClick={() => setRoi((value) => !value)}>Vùng quan sát</Button>}
          </Space>
          <Button size="small" icon={<CameraOutlined />} disabled={!geometry || videoError} onClick={saveFrame}>Lưu ảnh</Button>
        </div>
      </section>
      <aside className="vf-event-panel" aria-label="Sự kiện của video">
        <div className="vf-source-heading"><h2>Sự kiện</h2><span>{sourceEvents.length}</span></div>
        {props.eventsError && <Alert type="warning" message={props.eventsError} />}
        {detail.manual_reference && (
          <div className="vf-reference-item">
            <strong>Đoạn tham chiếu</strong>
            <span>{detail.manual_reference.start_s.toFixed(1)}–{detail.manual_reference.end_s.toFixed(1)} giây · mốc xem thủ công</span>
            <Button size="small" onClick={() => props.onSeek(detail.manual_reference!.start_s)}>Tới đoạn tham chiếu</Button>
          </div>
        )}
        {sourceEvents.length ? sourceEvents.map((event) => (
          <button type="button" className="vf-monitor-event" key={event.id} onClick={() => props.onOpenEvent(event.id)}>
            <span><strong>{eventKindLabel(event.kind, event.status)}</strong><small>{event.time_s.toFixed(2)} giây</small></span>
            <Tag color={event.status === 'confirmed' ? 'green' : undefined}>{eventStatusLabel(event.status)}</Tag>
          </button>
        )) : <p className="vf-empty-events">Chưa có sự kiện trong hàng đợi.</p>}
        <Button onClick={props.onOpenQueue} icon={<ArrowRightOutlined />}>Mở hàng đợi</Button>
      </aside>
    </div>
  );
}
