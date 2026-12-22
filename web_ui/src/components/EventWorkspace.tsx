import { useEffect, useId, useMemo, useRef, useState } from 'react';
import type { ComponentProps } from 'react';
import { Alert, Button, Card, DatePicker, Empty, Form, Input, InputNumber, Modal, Select, Slider, Spin, Tabs, Tag } from 'antd';
import { CloseOutlined, DownloadOutlined, PlusOutlined, ReloadOutlined, SearchOutlined, VideoCameraOutlined } from '@ant-design/icons';
import viVN from 'antd/locale/vi_VN';
import {
  createOperationalEvent,
  downloadOperationalEvent,
  eventKindLabel,
  eventSourceLabel,
  eventStatusLabel,
  formatEventDate,
  formatEventTime,
  reviewOperationalEvent,
} from '../lib/operationalEvents';
import type {
  CreateOperationalEventInput,
  OperationalEvent,
  OperationalEventKind,
  OperationalEventSource,
  OperationalEventStatus,
  OperationalReviewStatus,
  ReviewOperationalEventInput,
} from '../lib/operationalEvents';
import type { StreamSummary } from '../types';
import './EventWorkspace.css';

export type EventWorkspaceProps = {
  events: OperationalEvent[];
  streams: StreamSummary[];
  selectedEventId: string | null;
  onSelectEvent: (id: string | null) => void;
  onEventSaved: (event: OperationalEvent) => void;
  onOpenMonitoring: (streamId: string, timeS: number) => void;
  error?: string | null;
  onReload: () => void;
  loading?: boolean;
};

const reviewStatuses: OperationalReviewStatus[] = ['in_review', 'confirmed', 'dismissed', 'insufficient_evidence'];
const statusOptions = (['new', ...reviewStatuses] as const).map((value) => ({ value, label: eventStatusLabel(value) }));
const reviewOptions = reviewStatuses.map((value) => ({ value, label: eventStatusLabel(value) }));
const sourceOptions = (['system', 'manual'] as const).map((value) => ({ value, label: eventSourceLabel(value) }));
const kindOptions = (['collision', 'near_miss', 'manual'] as const).map((value) => ({ value, label: eventKindLabel(value) }));
const statusColors: Record<OperationalEventStatus, string> = {
  new: 'blue',
  in_review: 'gold',
  confirmed: 'green',
  dismissed: 'default',
  insufficient_evidence: 'orange',
};

const streamTitle = (event: OperationalEvent) => event.stream_title || event.stream_id;
const timestamp = (value?: string | null) => (value ? Date.parse(value) || 0 : 0);
const searchText = (value: string) => value.toLocaleLowerCase('vi').normalize('NFD').replace(/\p{M}/gu, '').replace(/đ/g, 'd');
const errorMessage = (error: unknown, fallback: string) => error instanceof Error ? error.message : fallback;
const timeRule = { type: 'number' as const, required: true, min: 0, message: 'Nhập thời điểm từ 0 giây trở lên.' };

function reviewFields(event: OperationalEvent): ReviewOperationalEventInput {
  return {
    time_s: event.time_s,
    status: event.status === 'new' ? 'in_review' : event.status,
    reviewer: event.reviewer ?? '',
    note: event.note ?? '',
  };
}

function StatusTag({ status }: { status: OperationalEventStatus }) {
  return <Tag color={statusColors[status]}>{eventStatusLabel(status)}</Tag>;
}

export function EventWorkspace({
  events, streams, selectedEventId, onSelectEvent, onEventSaved, onOpenMonitoring, error, onReload, loading = false,
}: EventWorkspaceProps) {
  const titleId = useId();
  const queueTitleId = useId();
  const queueRef = useRef<HTMLElement>(null);
  const detailRef = useRef<HTMLDivElement>(null);
  const [query, setQuery] = useState('');
  const [status, setStatus] = useState<OperationalEventStatus>();
  const [source, setSource] = useState<OperationalEventSource>();
  const [kind, setKind] = useState<OperationalEventKind>();
  const [createdRange, setCreatedRange] = useState<ComponentProps<typeof DatePicker.RangePicker>['value']>(null);
  const [creating, setCreating] = useState(false);
  const selectedEvent = events.find((event) => event.id === selectedEventId);
  const playableStreams = streams.filter((stream) => stream.video_available !== false);

  const visibleEvents = useMemo(() => {
    const terms = searchText(query).trim().split(/\s+/).filter(Boolean);
    const createdFrom = createdRange?.[0]?.startOf('day').valueOf();
    const createdThrough = createdRange?.[1]?.endOf('day').valueOf();
    return events.filter((event) => {
      if ((status && status !== event.status) || (source && source !== event.source) || (kind && kind !== event.kind)) return false;
      if (createdFrom !== undefined && createdThrough !== undefined) {
        const createdAt = Date.parse(event.created_at ?? '');
        if (!Number.isFinite(createdAt) || createdAt < createdFrom || createdAt > createdThrough) return false;
      }
      const searchable = searchText(`${event.id} ${event.stream_id} ${streamTitle(event)}`);
      return terms.every((term) => searchable.includes(term));
    }).sort((a, b) => timestamp(b.created_at) - timestamp(a.created_at));
  }, [events, query, status, source, kind, createdRange]);

  function selectEvent(id: string | null) {
    onSelectEvent(id);
    if ((queueRef.current?.parentElement?.clientWidth ?? Infinity) <= 760) {
      const target = id ? detailRef.current : queueRef.current;
      window.requestAnimationFrame(() => target?.scrollIntoView?.({ block: 'start' }));
    }
  }

  return (
    <section className="event-workspace" aria-labelledby={titleId}>
      <header className="ew-header">
        <h2 id={titleId}>Sự kiện</h2>
        <div className="ew-actions">
          <Button icon={<ReloadOutlined />} loading={loading} onClick={onReload}>Tải lại</Button>
          <Button type="primary" icon={<PlusOutlined />} disabled={!playableStreams.length} onClick={() => setCreating(true)}>Tạo sự kiện</Button>
        </div>
      </header>
      {error && <Alert type="error" showIcon message={error} />}

      <div className="ew-layout">
        <aside className="ew-queue" ref={queueRef} aria-labelledby={queueTitleId}>
          <Card size="small" title={<h3 id={queueTitleId}>Hàng đợi sự kiện</h3>}>
            <div className="ew-filters">
              <Input
                aria-label="Tìm theo camera hoặc mã sự kiện"
                placeholder="Tìm camera hoặc mã sự kiện"
                prefix={<SearchOutlined />}
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                allowClear
              />
              <Select aria-label="Trạng thái" placeholder="Trạng thái" options={statusOptions} value={status} onChange={setStatus} allowClear />
              <Select aria-label="Nguồn sự kiện" placeholder="Nguồn" options={sourceOptions} value={source} onChange={setSource} allowClear />
              <Select aria-label="Loại sự kiện" placeholder="Loại sự kiện" options={kindOptions} value={kind} onChange={setKind} allowClear />
              <DatePicker.RangePicker
                className="ew-date-filter"
                locale={viVN.DatePicker}
                format="DD/MM/YYYY"
                placeholder={['Từ ngày tạo', 'Đến ngày tạo']}
                value={createdRange}
                onChange={setCreatedRange}
              />
            </div>
            <Spin spinning={loading}>
              {visibleEvents.length > 0 ? (
                <ul className="ew-event-list">
                  {visibleEvents.map((event) => (
                    <li key={event.id}>
                      <button type="button" className="ew-event-row" aria-current={selectedEventId === event.id ? 'true' : undefined} onClick={() => selectEvent(event.id)}>
                        <span className="ew-row-main">
                          <strong>{streamTitle(event)}</strong>
                          <span className="ew-time">{formatEventTime(event.time_s, true)}</span>
                        </span>
                  <span className="ew-row-meta">{eventKindLabel(event.kind, event.status)} · {eventSourceLabel(event.source)}</span>
                        <span className="ew-row-meta">{event.id}</span>
                        <span className="ew-row-status"><StatusTag status={event.status} /></span>
                      </button>
                    </li>
                  ))}
                </ul>
              ) : (
                <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={
                  loading ? 'Đang tải sự kiện…' : error && !events.length ? 'Chưa tải được sự kiện' : events.length ? 'Không có sự kiện phù hợp' : 'Chưa có sự kiện'
                } />
              )}
            </Spin>
          </Card>
        </aside>

        <div className="ew-detail" ref={detailRef}>
          {selectedEvent ? (
            <EventDetail key={selectedEvent.id} event={selectedEvent} onEventSaved={onEventSaved} onOpenMonitoring={onOpenMonitoring} onClose={() => selectEvent(null)} />
          ) : (
            <Card className="ew-detail-empty">
              <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={selectedEventId && !loading && !error ? 'Sự kiện không còn trong hàng đợi' : 'Chọn một sự kiện để xem hồ sơ'} />
            </Card>
          )}
        </div>
      </div>

      {creating && (
        <CreateEventModal
          streams={playableStreams}
          streamId={playableStreams.find((stream) => stream.stream_id === selectedEvent?.stream_id)?.stream_id}
          onCancel={() => setCreating(false)}
          onCreated={(event) => {
            onEventSaved(event);
            setCreating(false);
            setQuery('');
            setStatus(undefined);
            setSource(undefined);
            setKind(undefined);
            setCreatedRange(null);
            selectEvent(event.id);
          }}
        />
      )}
    </section>
  );
}

function EventDetail({ event, onEventSaved, onOpenMonitoring, onClose }: Pick<EventWorkspaceProps, 'onEventSaved' | 'onOpenMonitoring'> & {
  event: OperationalEvent;
  onClose: () => void;
}) {
  const [form] = Form.useForm<ReviewOperationalEventInput>();
  const reviewEdited = useRef(false);
  const draftTime = Form.useWatch('time_s', form);
  const eventTime = typeof draftTime === 'number' && Number.isFinite(draftTime) && draftTime >= 0 ? draftTime : event.time_s;
  const [saving, setSaving] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [saveError, setSaveError] = useState<string>();
  const [exportError, setExportError] = useState<string>();
  const [saved, setSaved] = useState(false);
  const createdAt = formatEventDate(event.created_at);
  const updatedAt = formatEventDate(event.updated_at);
  const history = [...(event.history ?? [])].reverse().sort((a, b) => timestamp(b.updated_at) - timestamp(a.updated_at));

  useEffect(() => {
    if (!reviewEdited.current) form.setFieldsValue(reviewFields(event));
  }, [event, form]);

  function markReviewEdited() {
    reviewEdited.current = true;
    setSaved(false);
  }

  async function saveReview(values: ReviewOperationalEventInput) {
    if (saving || exporting) return;
    setSaving(true);
    setSaved(false);
    setSaveError(undefined);
    setExportError(undefined);
    try {
      const updated = await reviewOperationalEvent(event.id, {
        status: values.status,
        reviewer: values.reviewer.trim(),
        note: values.note?.trim() ?? '',
        ...(values.time_s === event.time_s ? {} : { time_s: values.time_s }),
      });
      reviewEdited.current = false;
      form.setFieldsValue(reviewFields(updated));
      onEventSaved(updated);
      setSaved(true);
    } catch (error) {
      setSaveError(errorMessage(error, 'Không lưu được kết quả duyệt.'));
    } finally {
      setSaving(false);
    }
  }

  async function exportEvent() {
    if (saving || exporting) return;
    setExporting(true);
    setExportError(undefined);
    try {
      await downloadOperationalEvent(event.id);
    } catch (error) {
      setExportError(errorMessage(error, 'Không xuất được hồ sơ sự kiện.'));
    } finally {
      setExporting(false);
    }
  }

  return (
    <div className="ew-detail-content">
      <Card size="small">
        <div className="ew-detail-header">
          <div className="ew-heading">
            <h3>{streamTitle(event)}</h3>
            <p className="ew-muted">{event.id} · <span className="ew-time">{formatEventTime(event.time_s, true)}</span></p>
            <div className="ew-tags">
              <StatusTag status={event.status} />
              <Tag>{eventKindLabel(event.kind, event.status)}</Tag>
              <Tag>{eventSourceLabel(event.source)}</Tag>
            </div>
          </div>
          <div className="ew-actions">
            <Button icon={<VideoCameraOutlined />} onClick={() => onOpenMonitoring(event.stream_id, event.time_s)}>Mở giám sát</Button>
            <Button icon={<DownloadOutlined />} loading={exporting} disabled={saving} onClick={exportEvent}>Xuất hồ sơ ZIP</Button>
            <Button type="text" icon={<CloseOutlined />} aria-label="Đóng hồ sơ" onClick={onClose} />
          </div>
        </div>
        {exportError && <Alert className="ew-inline-alert" type="error" showIcon message={exportError} />}
      </Card>

      <div className="ew-evidence-layout">
        <Card size="small" title={<h4>Video sự kiện</h4>}>
          <EventVideo event={event} eventTime={eventTime} onUsePlayhead={(time) => {
            form.setFieldValue('time_s', time);
            markReviewEdited();
          }} usePlayheadDisabled={saving || exporting} />
          <dl className="ew-metadata">
            <div><dt>Mã camera</dt><dd>{event.stream_id}</dd></div>
            {createdAt && <div><dt>Ngày tạo</dt><dd>{createdAt}</dd></div>}
            {updatedAt && <div><dt>Cập nhật</dt><dd>{updatedAt}</dd></div>}
            {event.detector && <div><dt>Mô hình nhận diện</dt><dd>{event.detector}</dd></div>}
            {event.tracker && <div><dt>Bộ theo dõi</dt><dd>{event.tracker}</dd></div>}
            <div><dt>Số đo</dt><dd>{event.metric_reliable ? 'Đủ độ tin cậy' : 'Chưa đủ độ tin cậy'}</dd></div>
          </dl>
        </Card>

        <Card size="small" title={<h4>Duyệt sự kiện</h4>}>
          <Form
            form={form}
            name="event-review"
            layout="vertical"
            disabled={saving || exporting}
            initialValues={reviewFields(event)}
            onValuesChange={markReviewEdited}
            onFinish={saveReview}
          >
            <Form.Item label="Thời điểm sự kiện (giây)" name="time_s" rules={[timeRule]}>
              <InputNumber min={0} step={0.001} />
            </Form.Item>
            <Form.Item label="Người duyệt" name="reviewer" rules={[{ required: true, whitespace: true, message: 'Nhập tên người duyệt.' }]}>
              <Input autoComplete="name" />
            </Form.Item>
            <Form.Item label="Kết quả duyệt" name="status" rules={[{ required: true, message: 'Chọn kết quả duyệt.' }]}>
              <Select options={reviewOptions} />
            </Form.Item>
            <Form.Item label="Ghi chú" name="note">
              <Input.TextArea autoSize={{ minRows: 2, maxRows: 5 }} />
            </Form.Item>
            {saveError && <Alert className="ew-form-alert" type="error" showIcon message={saveError} />}
            {saved && <Alert className="ew-form-alert" type="success" showIcon message="Đã lưu kết quả duyệt." />}
            <Button type="primary" htmlType="submit" loading={saving}>Lưu kết quả duyệt</Button>
          </Form>
        </Card>
      </div>

      <Card size="small" title={<h4>Lịch sử duyệt</h4>}>
        {history.length ? (
          <ol className="ew-history">
            {history.map((entry, index) => {
              const reviewedAt = formatEventDate(entry.updated_at);
              return (
                <li key={`${entry.updated_at ?? ''}-${index}`}>
                  <div className="ew-history-entry">
                    <StatusTag status={entry.status} />
                    {entry.reviewer && <strong>{entry.reviewer}</strong>}
                    {reviewedAt && <time className="ew-muted" dateTime={entry.updated_at ?? undefined}>{reviewedAt}</time>}
                  </div>
                  {entry.time_s != null && <p className="ew-muted">Mốc video <span className="ew-time">{formatEventTime(entry.time_s, true)}</span></p>}
                  {entry.note && <p className="ew-history-note">{entry.note}</p>}
                </li>
              );
            })}
          </ol>
        ) : <p className="ew-muted">Chưa có lịch sử duyệt.</p>}
      </Card>
    </div>
  );
}

function EventVideo({ event, eventTime, onUsePlayhead, usePlayheadDisabled }: {
  event: OperationalEvent;
  eventTime: number;
  onUsePlayhead: (time: number) => void;
  usePlayheadDisabled: boolean;
}) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const playhead = useRef(event.time_s);
  const [time, setTime] = useState(event.time_s);
  const [source, setSource] = useState('processed');
  const [media, setMedia] = useState<{ url: string; duration?: number; failed?: boolean }>();
  const showingOriginal = source === 'original' && Boolean(event.original_video_url);
  const videoUrl = showingOriginal ? event.original_video_url : event.video_url;
  const currentMedia = media?.url === videoUrl ? media : undefined;
  const duration = Math.min(currentMedia?.duration ?? event.duration_s, event.duration_s);
  const hasDuration = Number.isFinite(duration) && duration > 0;
  const canSeek = Boolean(videoUrl) && !currentMedia?.failed;
  const limit = (value: number) => Math.max(0, hasDuration ? Math.min(duration, value) : value);

  function updatePlayhead(value: number) {
    playhead.current = limit(value);
    setTime(playhead.current);
  }

  function seek(value: number) {
    const target = limit(value);
    const video = videoRef.current;
    if (video && video.readyState >= 1) video.currentTime = target;
    updatePlayhead(target);
  }

  function changeSource(next: string) {
    const video = videoRef.current;
    if (video && video.readyState >= 1) updatePlayhead(video.currentTime);
    setMedia(undefined);
    setSource(next);
  }

  return (
    <div className="ew-video-panel">
      {event.original_video_url && (
        <Tabs className="ew-video-tabs" size="small" activeKey={showingOriginal ? 'original' : 'processed'} onChange={changeSource} items={[
          { key: 'processed', label: 'Video xử lý' },
          { key: 'original', label: 'Video gốc' },
        ]} />
      )}
      {videoUrl ? (
        <video
          key={`${source}:${videoUrl}`}
          ref={videoRef}
          className="ew-video"
          aria-label={showingOriginal ? 'Video gốc' : 'Video xử lý'}
          src={videoUrl}
          poster={showingOriginal ? undefined : event.thumbnail_url ?? undefined}
          preload="auto"
          controls
          playsInline
          onLoadedMetadata={(e) => {
            const video = e.currentTarget;
            const actualDuration = Number.isFinite(video.duration) && video.duration > 0 ? video.duration : undefined;
            setMedia({ url: videoUrl, duration: actualDuration });
            const target = Math.min(actualDuration ?? event.duration_s, limit(playhead.current));
            video.currentTime = target;
            updatePlayhead(target);
          }}
          onTimeUpdate={(e) => {
            if (e.currentTarget.readyState >= 1) updatePlayhead(e.currentTarget.currentTime);
          }}
          onError={() => setMedia({ url: videoUrl, failed: true })}
        />
      ) : <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="Chưa có video cho nguồn này" />}
      {currentMedia?.failed && <Alert type="error" showIcon message="Không tải được video." />}

      {canSeek && (
        <>
          <div className="ew-playback">
            <span className="ew-time">{formatEventTime(limit(time), true)}{hasDuration && ` / ${formatEventTime(duration, true)}`}</span>
            <span>Mốc sự kiện <strong className="ew-time">{formatEventTime(eventTime, true)}</strong></span>
          </div>
          {hasDuration && <Slider
            ariaLabelForHandle="Thời gian video (giây)"
            min={0}
            max={duration}
            step={0.001}
            value={limit(time)}
            marks={eventTime >= 0 && eventTime <= duration ? { [eventTime]: 'Mốc' } : undefined}
            tooltip={{ formatter: (value) => formatEventTime(value, true) }}
            onChange={seek}
          />}
          <div className="ew-actions">
            <Button size="small" onClick={() => seek(eventTime - 5)}>Trước 5 giây</Button>
            <Button size="small" onClick={() => seek(eventTime)}>Đến mốc</Button>
            <Button size="small" onClick={() => seek(eventTime + 5)}>Sau 5 giây</Button>
            <Button size="small" disabled={usePlayheadDisabled || currentMedia?.duration == null} onClick={() => onUsePlayhead(limit(Math.round(playhead.current * 1000) / 1000))}>
              Dùng mốc đang phát
            </Button>
          </div>
        </>
      )}
    </div>
  );
}

function CreateEventModal({ streams, streamId, onCancel, onCreated }: {
  streams: StreamSummary[];
  streamId?: string;
  onCancel: () => void;
  onCreated: (event: OperationalEvent) => void;
}) {
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string>();
  const options = streams.map((stream) => ({ value: stream.stream_id, label: stream.title }));

  async function createEvent(fields: CreateOperationalEventInput) {
    if (saving) return;
    setSaving(true);
    setError(undefined);
    try {
      const note = fields.note?.trim();
      const event = await createOperationalEvent({ stream_id: fields.stream_id, time_s: fields.time_s, ...(note ? { note } : {}) });
      onCreated(event);
    } catch (error) {
      setError(errorMessage(error, 'Không tạo được sự kiện.'));
    } finally {
      setSaving(false);
    }
  }

  return (
    <Modal title="Tạo sự kiện thủ công" open onCancel={onCancel} footer={null} closable={!saving} maskClosable={!saving} keyboard={!saving}>
      <Form name="event-create" layout="vertical" disabled={saving} initialValues={{ stream_id: streamId }} onFinish={createEvent}>
        <Form.Item label="Nguồn video" name="stream_id" rules={[{ required: true, message: 'Chọn nguồn video.' }]}>
          <Select
            showSearch
            options={options}
            placeholder="Chọn video"
            filterOption={(input, option) => searchText(option?.label ?? '').includes(searchText(input.trim()))}
          />
        </Form.Item>
        <Form.Item label="Thời điểm trong video (giây)" name="time_s" rules={[timeRule]}>
          <InputNumber min={0} step={0.001} style={{ width: '100%' }} />
        </Form.Item>
        <Form.Item label="Ghi chú" name="note">
          <Input.TextArea autoSize={{ minRows: 2, maxRows: 5 }} />
        </Form.Item>
        {error && <Alert className="ew-form-alert" type="error" showIcon message={error} />}
        <div className="ew-actions ew-modal-actions">
          <Button onClick={onCancel}>Hủy</Button>
          <Button type="primary" htmlType="submit" loading={saving}>Tạo sự kiện</Button>
        </div>
      </Form>
    </Modal>
  );
}
