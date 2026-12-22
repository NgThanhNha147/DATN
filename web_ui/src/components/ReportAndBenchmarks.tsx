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

function calibrationLabel(mode: string | undefined): string {
  const labels: Record<string, string> = {
    hybrid_satellite_geocalib: 'Camera thiết kế cho mô phỏng',
    designed_simulation_camera: 'Camera thiết kế cho mô phỏng',
    unresolved_metric_withheld: 'Chưa đủ điểm tụ',
    auto_vanishing_point_semantic_prior: 'Điểm tụ và chiều dài xe',
    manual_ground_reference: 'Điểm đối chiếu thủ công',
  };
  if (!mode) return 'Không rõ';
  return labels[mode] ?? mode;
}

const AblationBarChart: React.FC<{ benchmarks: BenchmarkData }> = ({ benchmarks }) => {
  const ref = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!ref.current) return;
    const chart = echarts.init(ref.current);
    const dvBaseline = benchmarks.smoother_ablation.standard_kalman_dv_error_pct;
    const dvProposed = benchmarks.smoother_ablation.piecewise_rts_dv_error_pct;
    const f1Baseline = +(benchmarks.conflict_detection_benchmark.linear_1d_ttc_f1 * 100).toFixed(1);
    const f1Proposed = +(benchmarks.conflict_detection_benchmark.asymmetric_drpf_fsm_f1 * 100).toFixed(1);
    const falseAlarmBaseline = benchmarks.conflict_detection_benchmark.linear_1d_ttc_false_alarm_queue_pct;
    const falseAlarmProposed = benchmarks.conflict_detection_benchmark.asymmetric_drpf_false_alarm_queue_pct;

    chart.setOption({
      backgroundColor: 'transparent',
      tooltip: { trigger: 'axis', backgroundColor: '#ffffff', borderColor: '#DCE2E3', textStyle: { color: '#1F292D' } },
      legend: { top: 4, textStyle: { color: '#526167' } },
      grid: { top: 42, left: 52, right: 24, bottom: 34 },
      xAxis: {
        type: 'category',
        data: ['Sai số Δv (%)', 'F1 xung đột (%)', 'Báo giả hàng chờ (%)'],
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
          name: 'Đối chiếu',
          type: 'bar',
          barWidth: 28,
          data: [dvBaseline, f1Baseline, falseAlarmBaseline],
          itemStyle: { color: '#98A4A8', borderRadius: [5, 5, 0, 0] },
          label: { show: true, position: 'top', color: '#657277', fontSize: 11, formatter: '{c}%' },
        },
        {
          name: 'Mô-đun trong repo',
          type: 'bar',
          barWidth: 28,
          data: [dvProposed, f1Proposed, falseAlarmProposed],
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

  return (
    <div>
      <div ref={ref} style={{ width: '100%', height: 300 }} />
      <div style={{ fontSize: 13, color: '#657277', lineHeight: 1.55 }}>
        Cùng đơn vị phần trăm, lấy trực tiếp từ bảng mô phỏng. Sai số và báo giả càng thấp càng tốt; F1 càng cao càng tốt. Sai số vị trí thị sai ở mét, nên nằm ở thẻ phía trên, không đổi thành phần trăm.
      </div>
    </div>
  );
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
                      <Tag>Hiệu chuẩn: {calibrationLabel(stream.calibration.mode)}</Tag>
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
                          : 'BÁO CÁO GIÁM SÁT'}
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
                        Khung hình theo mốc trong hồ sơ:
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
                          Trong cùng mô hình, giữ hệ số bám đã giải (<b>μ = {f.tire_friction_mu}</b>) và đặt{' '}
                          <b>Phương tiện A (#{stream.crashed_pair?.[0]})</b> ở{' '}
                          <b>{w.speed_limit_kmh} km/h</b>, phanh sớm{' '}
                          <b>{w.early_brake_s.toFixed(2)} giây</b>:{' '}
                          {w.collision_avoided ? (
                            <span style={{ color: '#2F6755', fontWeight: 700 }}>
                              Mô hình không còn va chạm, khoảng hở nhỏ nhất {w.min_clearance_m} mét.
                            </span>
                          ) : (
                            <span style={{ color: '#8D5C2D', fontWeight: 700 }}>
                              Delta-v còn {w.residual_delta_v_a_kmh} km/h, giảm {w.severity_reduction_pct}% so với nghiệm gốc trong mô hình.
                            </span>
                          )}
                        </div>
                      </div>

                      <div>
                        <div style={{ fontWeight: 750, color: '#314F59', marginBottom: 6 }}>
                          Kết Luận Giám Định Kỹ Thuật ({stream.report_engine})
                        </div>
                        <div style={{ fontSize: 14, color: '#3F4D52', lineHeight: 1.75 }}>
                          Nghiệm khớp quỹ đạo đã làm mượt với RMSE <b>{f.trajectory_rmse_m} mét</b>. Vận tốc trước va chạm của phương tiện A là <b>{f.pre_speed_a_kmh} km/h</b>, Delta-v của phương tiện B là <b>{f.delta_v_b_kmh} km/h</b>, năng lượng biến dạng <b>{f.crush_energy_kj} kJ</b>. What-If chỉ đổi tốc độ và thời điểm phanh trong cùng mô hình. Các số này không phải kết luận pháp lý của một vụ hiện trường.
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
                      Hồ sơ này không có nghiệm va chạm. Không suy ra thời gian cảnh báo sớm hay tỷ lệ báo động giả từ câu chữ cố định.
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
                {benchmarks.night_cctv_tracking && (
                  <Card className="vf-benchmark-card" style={{ marginBottom: 14 }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', gap: 12, flexWrap: 'wrap' }}>
                      <div>
                        <div style={{ fontWeight: 700, color: '#314046', fontSize: 16 }}>Tracking VIVU — nhãn đã duyệt</div>
                        <div style={{ color: '#657277', fontSize: 13, marginTop: 5 }}>
                          {benchmarks.night_cctv_tracking.coverage?.frames_ready_for_scoring ?? 0}/
                          {benchmarks.night_cctv_tracking.coverage?.required_frames ?? 0} khung • kết quả độc lập trên clip ban đêm
                        </div>
                      </div>
                      <Tag color={benchmarks.night_cctv_tracking.status === 'evaluated' ? 'blue' : 'warning'}>
                        {benchmarks.night_cctv_tracking.status}
                      </Tag>
                    </div>
                    {benchmarks.night_cctv_tracking.metrics && (
                      <Row gutter={[12, 12]} style={{ marginTop: 14 }}>
                        <Col xs={12} sm={6}><Statistic title="IDF1" value={benchmarks.night_cctv_tracking.metrics.idf1_iou_0_5 ?? '—'} precision={3} /></Col>
                        <Col xs={12} sm={6}><Statistic title="HOTA" value={benchmarks.night_cctv_tracking.metrics.hota ?? '—'} precision={3} /></Col>
                        <Col xs={12} sm={6}><Statistic title="MOTA" value={benchmarks.night_cctv_tracking.metrics.mota_iou_0_5 ?? '—'} precision={3} /></Col>
                        <Col xs={12} sm={6}><Statistic title="ID switch" value={benchmarks.night_cctv_tracking.metrics.id_switches_iou_0_5 ?? '—'} /></Col>
                      </Row>
                    )}
                    <div style={{ color: '#657277', fontSize: 12, marginTop: 10 }}>
                      Không dùng số này để kết luận camera khác hoặc chất lượng pháp y.
                    </div>
                  </Card>
                )}
                {benchmarks.event_benchmark && (
                  <Card className="vf-benchmark-card" style={{ marginBottom: 14 }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', gap: 12, flexWrap: 'wrap' }}>
                      <div>
                        <div style={{ fontWeight: 700, color: '#314046', fontSize: 16 }}>Event benchmark</div>
                        <div style={{ color: '#657277', fontSize: 13, marginTop: 5 }}>
                          {benchmarks.event_benchmark.coverage?.eligible_samples ?? 0}/
                          {benchmarks.event_benchmark.coverage?.total_samples ?? 0} mẫu đủ điều kiện chấm
                        </div>
                      </div>
                      <Tag color={benchmarks.event_benchmark.status === 'evaluated' ? 'blue' : 'warning'}>
                        {benchmarks.event_benchmark.status}
                      </Tag>
                    </div>
                    <div style={{ color: '#657277', fontSize: 13, marginTop: 12 }}>
                      Event Precision: {benchmarks.event_benchmark.metrics?.event_precision ?? '—'} • Event Recall:{' '}
                      {benchmarks.event_benchmark.metrics?.event_recall ?? '—'} • Pair accuracy:{' '}
                      {benchmarks.event_benchmark.metrics?.correct_crash_pair_accuracy ?? '—'}
                    </div>
                    <div style={{ color: '#657277', fontSize: 12, marginTop: 8 }}>
                      Chỉ công bố chỉ số sau khi có nhãn thời điểm và cặp xe được duyệt độc lập.
                    </div>
                  </Card>
                )}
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
