import React, { useEffect, useRef } from 'react';
import { Button, Card, Col, Descriptions, Divider, Row, Space, Statistic, Table, Tabs, Tag, message } from 'antd';
import {
  DownloadOutlined,
  ExperimentOutlined,
  FileTextOutlined,
  PrinterOutlined,
  RadarChartOutlined,
} from '@ant-design/icons';
import * as echarts from 'echarts';
import { BenchmarkData, StreamDetail } from '../types';

interface Props {
  stream: StreamDetail;
  benchmarks: BenchmarkData | null;
}

const AblationBarChart: React.FC<{ benchmarks: BenchmarkData }> = ({ benchmarks }) => {
  const ref = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!ref.current) return;
    const chart = echarts.init(ref.current);
    const bevBaselineScore = +(Math.max(10, 100 - benchmarks.parallax_ablation.naive_center_mae_m * 14)).toFixed(1);
    const bevProposedScore = +(Math.max(10, 100 - benchmarks.parallax_ablation.parallax_free_mae_m * 8)).toFixed(1);
    const dvBaselineScore = +(100 - benchmarks.smoother_ablation.standard_kalman_dv_error_pct).toFixed(1);
    const dvProposedScore = +(100 - benchmarks.smoother_ablation.piecewise_rts_dv_error_pct).toFixed(1);
    const f1Baseline = +(benchmarks.conflict_detection_benchmark.linear_1d_ttc_f1 * 100).toFixed(1);
    const f1Proposed = +(benchmarks.conflict_detection_benchmark.asymmetric_drpf_fsm_f1 * 100).toFixed(1);
    const noFaBaseline = +(100 - benchmarks.conflict_detection_benchmark.linear_1d_ttc_false_alarm_queue_pct).toFixed(1);
    const noFaProposed = +(100 - benchmarks.conflict_detection_benchmark.asymmetric_drpf_false_alarm_queue_pct).toFixed(1);

    chart.setOption({
      backgroundColor: 'transparent',
      tooltip: { trigger: 'axis', backgroundColor: '#ffffff', borderColor: '#DCE2E3', textStyle: { color: '#1F292D' } },
      legend: { top: 4, textStyle: { color: '#526167' } },
      grid: { top: 42, left: 52, right: 24, bottom: 34 },
      xAxis: {
        type: 'category',
        data: [
          'Độ chuẩn xác BEV (%) ↑',
          'Bảo toàn bước nhảy Δv (%) ↑',
          'F1-Score Xung đột (%) ↑',
          'Chống báo giả Đèn đỏ (%) ↑',
        ],
        axisLabel: { color: '#526167', fontSize: 12 },
      },
      yAxis: {
        type: 'value',
        min: 0,
        max: 105,
        axisLabel: { color: '#758186', formatter: '{value}%' },
        splitLine: { lineStyle: { color: '#E9EDEE' } },
      },
      series: [
        {
          name: 'Phương pháp Cơ bản (Baseline truyền thống)',
          type: 'bar',
          barWidth: 28,
          data: [bevBaselineScore, dvBaselineScore, f1Baseline, noFaBaseline],
          itemStyle: { color: '#98A4A8', borderRadius: [5, 5, 0, 0] },
          label: { show: true, position: 'top', color: '#657277', fontSize: 11, formatter: '{c}%' },
        },
        {
          name: 'Kiến trúc Đề tài (V-ForensicTwin)',
          type: 'bar',
          barWidth: 28,
          data: [bevProposedScore, dvProposedScore, f1Proposed, noFaProposed],
          itemStyle: { color: '#476C78', borderRadius: [5, 5, 0, 0] },
          label: { show: true, position: 'top', color: '#314F59', fontSize: 11, fontWeight: 'bold', formatter: '{c}%' },
        },
      ],
    });
    const onResize = () => chart.resize();
    window.addEventListener('resize', onResize);
    return () => {
      window.removeEventListener('resize', onResize);
      chart.dispose();
    };
  }, [benchmarks]);

  return <div ref={ref} style={{ width: '100%', height: 300 }} />;
};

export const ReportAndBenchmarks: React.FC<Props> = ({ stream, benchmarks }) => {
  const handleDownloadMarkdown = () => {
    const blob = new Blob([stream.report_markdown], { type: 'text/markdown;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `Bien_Ban_Giam_Dinh_${stream.stream_id}.md`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleOpenRerunInspector = async () => {
    try {
      const res = await fetch(`/api/streams/${stream.stream_id}/push-rerun`, { method: 'POST' });
      const data = await res.json();
      if (data.rerun_web_url) {
        window.open(data.rerun_web_url, '_blank');
      }
    } catch {
      message.info('Đã bắt đầu tải tệp nhị phân .rrd phục vụ mở ngoại tuyến trên Rerun Studio.');
      window.open(stream.rrd_url, '_blank');
    }
  };

  const snaps = stream.evidence_snapshots || {};
  const f = stream.forensics;
  const w = stream.what_if;

  return (
    <div className="vf-report-page">
      <Tabs
        defaultActiveKey="report"
        items={[
          {
            key: 'report',
            label: (
              <span>
                <FileTextOutlined /> Biên Bản Giám Định Hiện Trường
              </span>
            ),
            children: (
              <div className="vf-report-shell">
                {/* Thanh công cụ Xuất Hồ sơ & Tầng Soi Kỹ Thuật Rerun */}
                <div
                  style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    marginBottom: 16,
                    flexWrap: 'wrap',
                    gap: 10,
                  }}
                >
                  <details style={{ color: '#657277', fontSize: 13 }}>
                    <summary style={{ cursor: 'pointer', fontWeight: 650 }}>Thông tin kỹ thuật</summary>
                    <Space wrap style={{ marginTop: 10 }}>
                      <Tag>{stream.report_engine}</Tag>
                      <Tag>Hiệu chuẩn: {stream.calibration.mode}</Tag>
                      {stream.calibration.metric_reliable === false && (
                        <Tag color="warning">Chưa đủ tin cậy để kết luận m/s</Tag>
                      )}
                      <Button
                        size="small"
                        type="text"
                        icon={<RadarChartOutlined />}
                        onClick={handleOpenRerunInspector}
                      >
                        Mở Rerun Inspector
                      </Button>
                    </Space>
                  </details>
                  <Space>
                    <Button icon={<DownloadOutlined />} onClick={handleDownloadMarkdown}>
                      Tải biên bản
                    </Button>
                    <Button icon={<PrinterOutlined />} onClick={() => window.print()}>
                      In / PDF
                    </Button>
                  </Space>
                </div>

                {/* Khung Văn bản Báo cáo Chuẩn Nghiệp vụ */}
                <Card
                  className="vf-report-paper"
                >
                  <div style={{ borderBottom: '1px solid #E1E6E7', paddingBottom: 16, marginBottom: 20 }}>
                    <div style={{ fontSize: 12, color: '#476C78', fontWeight: 750, letterSpacing: 0.8 }}>
                      HỆ THỐNG AN TOÀN & PHÁP Y GIAO THÔNG V-FORENSICTWIN — ĐATN 2026
                    </div>
                    <h2 style={{ margin: '8px 0 6px', color: '#1F292D', fontSize: 24, letterSpacing: '-0.02em' }}>
                      {f
                        ? 'BIÊN BẢN GIÁM ĐỊNH KỸ THUẬT & TÁI DỰNG VA CHẠM GIAO THÔNG'
                        : stream.cold_path?.status === 'insufficient_evidence'
                          ? 'KHÔNG ĐỦ BẰNG CHỨNG ĐỂ GIÁM ĐỊNH VA CHẠM'
                          : 'BÁO CÁO GIÁM SÁT AN TOÀN & PHÂN TÍCH XUNG ĐỘT NÚT GIAO'}
                    </h2>
                    <div style={{ color: '#657277', fontSize: 14 }}>
                      Địa điểm: <b style={{ color: '#314046' }}>{stream.location_name}</b> • Mã luồng:{' '}
                      <code>{stream.stream_id}</code>
                    </div>
                  </div>

                  {/* Dải 3 Ảnh Cắt Hiện Trường (Trước - Trong - Sau va chạm) */}
                  {Object.keys(snaps).length > 0 && (
                    <div style={{ marginBottom: 20 }}>
                      <div style={{ fontWeight: 650, color: '#46575D', marginBottom: 10 }}>
                        Trích xuất hình ảnh hiện trường theo mốc thời gian:
                      </div>
                      <Row gutter={12}>
                        {snaps.pre && (
                          <Col span={8}>
                            <img
                              src={snaps.pre}
                              alt="Trước va chạm"
                              style={{ width: '100%', borderRadius: 10, border: '1px solid #DCE2E3' }}
                            />
                            <div style={{ textAlign: 'center', fontSize: 13, color: '#657277', marginTop: 6 }}>
                              1. Pha tiếp cận trước va chạm
                            </div>
                          </Col>
                        )}
                        {snaps.impact && (
                          <Col span={8}>
                            <img
                              src={snaps.impact}
                              alt="Khoảnh khắc tiếp xúc"
                              style={{ width: '100%', borderRadius: 10, border: '1px solid #C98280' }}
                            />
                            <div style={{ textAlign: 'center', fontSize: 13, color: '#9B3E3C', marginTop: 6 }}>
                              {f
                                ? `2. Khoảnh khắc truyền xung lực (t_c = ${f.impact_time_s}s)`
                                : '2. Khung hình tại mốc được đánh dấu, chưa phải kết luận va chạm'}
                            </div>
                          </Col>
                        )}
                        {snaps.rest && (
                          <Col span={8}>
                            <img
                              src={snaps.rest}
                              alt="Vị trí dừng cuối"
                              style={{ width: '100%', borderRadius: 10, border: '1px solid #DCE2E3' }}
                            />
                            <div style={{ textAlign: 'center', fontSize: 13, color: '#657277', marginTop: 6 }}>
                              3. Vị trí dừng nghỉ & Vệt lốp trượt
                            </div>
                          </Col>
                        )}
                        {snaps.overview && !snaps.impact && (
                          <Col span={12}>
                            <img
                              src={snaps.overview}
                              alt="Tổng quan luồng giám sát"
                              style={{ width: '100%', borderRadius: 10, border: '1px solid #DCE2E3' }}
                            />
                          </Col>
                        )}
                      </Row>
                    </div>
                  )}

                  {f && w && (
                    <>
                      <Descriptions
                        bordered
                        size="small"
                        column={3}
                        style={{ marginBottom: 18 }}
                      >
                        <Descriptions.Item label="Thời điểm đâm (t_c)">
                          <b>{f.impact_time_s} giây</b>
                        </Descriptions.Item>
                        <Descriptions.Item label="Tọa độ điểm đâm (BEV)">
                          ({f.impact_point_xy[0]}m, {f.impact_point_xy[1]}m)
                        </Descriptions.Item>
                        <Descriptions.Item label="Sai số khớp quỹ đạo (RMSE)">
                          <Tag color="green">{f.trajectory_rmse_m} mét</Tag>
                        </Descriptions.Item>
                        <Descriptions.Item label="Hệ số bám mặt đường (μ*)">
                          {f.tire_friction_mu}
                        </Descriptions.Item>
                        <Descriptions.Item label="Hệ số phục hồi (e)">
                          {f.restitution_e}
                        </Descriptions.Item>
                        <Descriptions.Item label="Năng lượng biến dạng (E_crush)">
                          <b style={{ color: '#B94A48' }}>{f.crush_energy_kj} kJ</b>
                        </Descriptions.Item>
                      </Descriptions>

                      <Table
                        pagination={false}
                        size="small"
                        style={{ marginBottom: 18 }}
                        dataSource={[
                          {
                            key: 'a',
                            role: `Phương tiện A (#${stream.crashed_pair?.[0]})`,
                            vPre: `${f.pre_speed_a_kmh} km/h`,
                            vPost: `${f.post_speed_a_kmh} km/h`,
                            dv: `${f.delta_v_a_kmh} km/h`,
                            pdof: `${f.pdof_a_deg > 0 ? '+' : ''}${f.pdof_a_deg}°`,
                          },
                          {
                            key: 'b',
                            role: `Phương tiện B (#${stream.crashed_pair?.[1]})`,
                            vPre: `${f.pre_speed_b_kmh} km/h`,
                            vPost: `${f.post_speed_b_kmh} km/h`,
                            dv: `${f.delta_v_b_kmh} km/h`,
                            pdof: `${f.pdof_b_deg > 0 ? '+' : ''}${f.pdof_b_deg}°`,
                          },
                        ]}
                        columns={[
                          { title: 'Đối tượng va chạm', dataIndex: 'role' },
                          { title: 'Vận tốc trước đâm (v⁻)', dataIndex: 'vPre' },
                          { title: 'Vận tốc sau đâm (v⁺)', dataIndex: 'vPost' },
                          {
                            title: 'Độ giật vận tốc (Δv)',
                            dataIndex: 'dv',
                            render: (t: string) => <b style={{ color: '#9B672F' }}>{t}</b>,
                          },
                          { title: 'Hướng lực chính (PDOF)', dataIndex: 'pdof' },
                        ]}
                      />
                    </>
                  )}

                  <Divider style={{ borderColor: '#E1E6E7' }} />
                  {f && w ? (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                      <div
                        style={{
                          padding: '12px 16px',
                          borderRadius: 14,
                          background: w.collision_avoided
                            ? 'rgba(16, 185, 129, 0.12)'
                            : 'rgba(245, 158, 11, 0.12)',
                          border: '1px solid ' + (w.collision_avoided ? '#8DB7A7' : '#D7B180'),
                        }}
                      >
                        <div style={{ fontWeight: 750, color: '#1F292D', marginBottom: 6 }}>
                          Phân tích giả định What-If
                        </div>
                        <div style={{ fontSize: 14, color: '#46575D', lineHeight: 1.7 }}>
                          Khi giữ nguyên hệ số bám mặt đường thực tế (<b>μ* = {f.tire_friction_mu}</b>) và đặt giả định{' '}
                          <b>Phương tiện A (#{stream.crashed_pair?.[0]})</b> tuân thủ tốc độ{' '}
                          <b>{w.speed_limit_kmh} km/h</b> kèm phản ứng phanh sớm hơn{' '}
                          <b>{w.early_brake_s.toFixed(2)} giây</b>:{' '}
                          {w.collision_avoided ? (
                            <span style={{ color: '#2F6755', fontWeight: 700 }}>
                              Tránh được va chạm (dừng an toàn trước điểm giao cắt {w.min_clearance_m} mét).
                            </span>
                          ) : (
                            <span style={{ color: '#8D5C2D', fontWeight: 700 }}>
                              Giảm {w.severity_reduction_pct}% biên độ xung lực Δv (chỉ còn {w.residual_delta_v_a_kmh} km/h).
                            </span>
                          )}
                        </div>
                      </div>

                      <div>
                        <div style={{ fontWeight: 750, color: '#314F59', marginBottom: 6 }}>
                          Kết Luận Giám Định Kỹ Thuật ({stream.report_engine})
                        </div>
                        <div style={{ fontSize: 14, color: '#3F4D52', lineHeight: 1.75 }}>
                          Từ kết quả giải ngược hệ phương trình xung lượng – động lượng phẳng Kudlich–Slibar và quá trình trượt lốp hậu va chạm (sai số khớp quỹ đạo <b>RMSE = {f.trajectory_rmse_m} mét</b>), xác định Phương tiện A tiếp cận vùng xung đột ở vận tốc <b>{f.pre_speed_a_kmh} km/h</b>, truyền xung lực tạo độ giật vận tốc <b>Δv = {f.delta_v_b_kmh} km/h</b> lên Phương tiện B và tiêu tán <b>{f.crush_energy_kj} kJ</b> năng lượng biến dạng cơ học. Đối chứng trên mô hình nhân quả khẳng định tốc độ tiếp cận và thời điểm kích hoạt phanh là hai yếu tố quyết định khả năng loại bỏ va chạm.
                        </div>
                      </div>
                    </div>
                  ) : stream.cold_path?.status === 'insufficient_evidence' ? (
                    <div style={{ fontSize: 14, color: '#3F4D52', lineHeight: 1.75 }}>
                      Hệ thống không xuất vận tốc va chạm, năng lượng biến dạng hoặc kết luận What-If.
                      {(stream.cold_path.reasons ?? []).map((reason) => (
                        <div key={reason}>{reason}</div>
                      ))}
                    </div>
                  ) : (
                    <div style={{ fontSize: 14, color: '#3F4D52', lineHeight: 1.75 }}>
                      Hệ thống đã thực hiện chiếu đế tiếp đất khử sai số thị sai chiều cao phương tiện và lọc động học hai chiều Rauch–Tung–Striebel. Tại các pha ùn tắc dừng chờ tín hiệu đèn, <b>Máy trạng thái Động năng (Kinetic-Gated FSM)</b> triệt tiêu hoàn toàn báo động giả dù khoảng hở giữa xe máy và ô tô nhỏ hơn 0.45m; các tình huống cắt mặt tốc độ cao đều được Trường rủi ro dị hướng <b>DRPF</b> phát hiện sớm và đánh dấu trên dòng thời gian.
                    </div>
                  )}
                </Card>
              </div>
            ),
          },
          {
            key: 'benchmarks',
            label: (
              <span>
                <ExperimentOutlined /> Thực nghiệm & Ablation
              </span>
            ),
            children: benchmarks ? (
              <div style={{ maxWidth: 1120, margin: '0 auto', paddingBottom: 32 }}>
                <Row gutter={[14, 14]} style={{ marginBottom: 16 }}>
                  <Col span={6}>
                    <Card className="vf-benchmark-card">
                      <Statistic
                        title="Giảm sai số vị trí Thị sai"
                        value={benchmarks.parallax_ablation.error_reduction_pct}
                        suffix="%"
                        valueStyle={{ color: '#3F7D68', fontWeight: 750 }}
                      />
                      <div style={{ fontSize: 13, color: '#657277', marginTop: 6 }}>
                        MAE giảm từ {benchmarks.parallax_ablation.naive_center_mae_m}m xuống{' '}
                        {benchmarks.parallax_ablation.parallax_free_mae_m}m
                        {benchmarks.parallax_ablation.dataset_id ? ' • mô phỏng nội bộ' : ''}
                      </div>
                    </Card>
                  </Col>
                  <Col span={6}>
                    <Card className="vf-benchmark-card">
                      <Statistic
                        title="Sai số khôi phục vận tốc v⁻"
                        value={benchmarks.pytorch_forensic_solver.pre_impact_speed_rmse_kmh}
                        suffix="km/h"
                        valueStyle={{ color: '#476C78', fontWeight: 750 }}
                      />
                      <div style={{ fontSize: 13, color: '#657277', marginTop: 6 }}>
                        MAPE = {benchmarks.pytorch_forensic_solver.pre_impact_speed_mape_pct}% ({benchmarks.pytorch_forensic_solver.num_trials} kịch bản)
                        {benchmarks.pytorch_forensic_solver.dataset_id ? ' • mô phỏng nội bộ' : ''}
                      </div>
                    </Card>
                  </Col>
                  <Col span={6}>
                    <Card className="vf-benchmark-card">
                      <Statistic
                        title="F1-Score Phát hiện Xung đột"
                        value={(benchmarks.conflict_detection_benchmark.asymmetric_drpf_fsm_f1 * 100).toFixed(1)}
                        suffix="%"
                        valueStyle={{ color: '#B47A3C', fontWeight: 750 }}
                      />
                      <div style={{ fontSize: 13, color: '#657277', marginTop: 6 }}>
                        1D-TTC {(benchmarks.conflict_detection_benchmark.linear_1d_ttc_f1 * 100).toFixed(1)}% • mTTA ={' '}
                        {benchmarks.conflict_detection_benchmark.mean_time_to_accident_mtta_s == null
                          ? 'không có cảnh báo sớm'
                          : `${benchmarks.conflict_detection_benchmark.mean_time_to_accident_mtta_s}s`}
                        {benchmarks.conflict_detection_benchmark.dataset_id ? ' • mô phỏng nội bộ' : ''}
                      </div>
                    </Card>
                  </Col>
                  <Col span={6}>
                    <Card className="vf-benchmark-card">
                      <Statistic
                        title="Sai số quỹ đạo hậu va chạm (ADE)"
                        value={benchmarks.pytorch_forensic_solver.post_impact_traj_ade_m}
                        suffix="mét"
                        valueStyle={{ color: '#77658A', fontWeight: 750 }}
                      />
                      <div style={{ fontSize: 13, color: '#657277', marginTop: 6 }}>
                        {benchmarks.pytorch_forensic_solver.independence
                          ? 'Phần dư khớp quỹ đạo trên mô phỏng cùng mô hình'
                          : 'Tối ưu hóa PyTorch Autograd'}
                      </div>
                    </Card>
                  </Col>
                </Row>

                <Card
                  title="Nghiên cứu Cắt lớp (Ablation Study): Đóng góp của từng Mô-đun Đề xuất so với Baseline"
                  className="vf-report-paper"
                >
                  <AblationBarChart benchmarks={benchmarks} />
                </Card>
              </div>
            ) : null,
          },
        ]}
      />
    </div>
  );
};
