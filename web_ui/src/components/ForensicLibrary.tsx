import { Button, Card, Empty, Tag } from 'antd';
import { ArrowRightOutlined, CarOutlined } from '@ant-design/icons';
import type { StreamSummary } from '../types';
import './ForensicLibrary.css';

type ForensicLibraryProps = {
  cases: StreamSummary[];
  onOpenCase: (streamId: string) => void;
};

export function ForensicLibrary({ cases, onOpenCase }: ForensicLibraryProps) {
  const available = cases.filter((item) => item.forensics_available);
  return (
    <section className="forensic-library" aria-labelledby="forensic-library-title">
      <header className="forensic-library-header">
        <div>
          <h1 id="forensic-library-title">Thư viện tái dựng Pháp y 3D</h1>
          <p>Case mô phỏng nội bộ dùng để trình bày đầy đủ quỹ đạo, tốc độ, điểm va chạm và What-If.</p>
        </div>
        <Tag color="gold">Mô phỏng nội bộ</Tag>
      </header>
      {available.length ? (
        <div className="forensic-library-grid">
          {available.map((item) => (
            <Card key={item.stream_id} className="forensic-case-card" size="small">
              <div className="forensic-case-media">
                {item.thumbnail_url ? <img src={item.thumbnail_url} alt="" loading="lazy" /> : <CarOutlined aria-hidden="true" />}
              </div>
              <div className="forensic-case-copy">
                <Tag color="gold">Mô phỏng nội bộ</Tag>
                <h2>{item.title}</h2>
                <p>{item.location_name}</p>
                <dl>
                  <div><dt>Mốc va chạm</dt><dd>{item.forensic_impact_time_s != null ? `${item.forensic_impact_time_s.toFixed(2)} giây` : 'Có dữ liệu'}</dd></div>
                  <div><dt>Cặp xe</dt><dd>{item.forensic_pair?.length === 2 ? `${item.forensic_pair[0]} / ${item.forensic_pair[1]}` : 'Có dữ liệu'}</dd></div>
                </dl>
                <Button type="primary" icon={<ArrowRightOutlined />} onClick={() => onOpenCase(item.stream_id)}>Mở tái dựng 3D</Button>
              </div>
            </Card>
          ))}
        </div>
      ) : <Empty description="Chưa có case Pháp y đủ dữ liệu" />}
    </section>
  );
}
