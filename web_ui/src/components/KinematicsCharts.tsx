import React, { useEffect, useMemo, useRef } from 'react';
import * as echarts from 'echarts';
import { StreamDetail } from '../types';

interface ChartProps {
  stream: StreamDetail;
  frameIdx: number;
  mode: 'speed' | 'risk';
  height?: number;
}

/**
 * Biểu đồ Động học & Trường Rủi ro bằng Apache ECharts:
 * Thiết kế nền sáng trung tính, chú thích nằm gọn trên đỉnh (không che khuất đường cong biểu đồ),
 * có vạch con trỏ thời gian chạy đồng bộ theo từng khung hình Video & 3D.
 */
export const KinematicsCharts: React.FC<ChartProps> = ({
  stream,
  frameIdx,
  mode,
  height = 235,
}) => {
  const chartDivRef = useRef<HTMLDivElement | null>(null);
  const instanceRef = useRef<echarts.ECharts | null>(null);

  const seriesBundle = useMemo(() => {
    const times = stream.timestamps.map((t) => t.toFixed(2));
    const primaryId =
      stream.crashed_pair && stream.crashed_pair.length > 0
        ? stream.crashed_pair[0]
        : stream.frames[0]?.[0]?.id;

    const rtsSpeed: Array<number | null> = [];
    const naiveSpeed: Array<number | null> = [];
    for (const fVehs of stream.frames) {
      const target = fVehs.find((v) => v.id === primaryId) || fVehs[0];
      const metricSpeed = target?.speed_mps;
      const naiveMetric = target?.naive_speed_mps ?? metricSpeed;
      rtsSpeed.push(metricSpeed == null ? null : +(metricSpeed * 3.6).toFixed(1));
      naiveSpeed.push(naiveMetric == null ? null : +(naiveMetric * 3.6).toFixed(1));
    }

    const whatIfSpeed = stream.what_if
      ? stream.what_if.ghost_frames_a.map((g) => +g.speed_kmh.toFixed(1))
      : null;

    return { times, primaryId, rtsSpeed, naiveSpeed, whatIfSpeed };
  }, [stream]);

  useEffect(() => {
    if (!chartDivRef.current) return;
    const chart = echarts.init(chartDivRef.current);
    instanceRef.current = chart;

    const onResize = () => chart.resize();
    window.addEventListener('resize', onResize);
    return () => {
      window.removeEventListener('resize', onResize);
      chart.dispose();
      instanceRef.current = null;
    };
  }, []);

  useEffect(() => {
    const chart = instanceRef.current;
    if (!chart) return;

    const clampedIdx = Math.min(Math.max(0, frameIdx), seriesBundle.times.length - 1);
    const curLabel = seriesBundle.times[clampedIdx] || '0.00';

    if (mode === 'speed') {
      const series: any[] = [
        {
          name: 'Lọc tách nhánh RTS (Bảo toàn Δv)',
          type: 'line',
          data: seriesBundle.rtsSpeed,
          smooth: false,
          showSymbol: false,
          lineStyle: { width: 2.5, color: '#B94A48' },
          itemStyle: { color: '#B94A48' },
          markLine: {
            symbol: 'none',
            animation: false,
            lineStyle: { color: '#B47A3C', width: 1.5, type: 'dashed' },
            label: { show: false },
            data: [{ xAxis: curLabel }],
          },
        },
        {
          name: 'Lọc thường (Bị tù mất Δv)',
          type: 'line',
          data: seriesBundle.naiveSpeed,
          smooth: true,
          showSymbol: false,
          lineStyle: { width: 1.5, type: 'dotted', color: '#879398' },
          itemStyle: { color: '#879398' },
        },
      ];

      if (seriesBundle.whatIfSpeed) {
        series.push({
          name: `Giả định What-If (${stream.what_if?.speed_limit_kmh ?? 50} km/h)`,
          type: 'line',
          data: seriesBundle.whatIfSpeed,
          smooth: false,
          showSymbol: false,
          lineStyle: { width: 2.2, color: '#4F8793' },
          itemStyle: { color: '#4F8793' },
        });
      }

      chart.setOption(
        {
          backgroundColor: 'transparent',
          tooltip: {
            trigger: 'axis',
            backgroundColor: 'rgba(255,255,255,0.96)',
            borderColor: '#DCE2E3',
            textStyle: { color: '#1F292D', fontSize: 13 },
          },
          legend: {
            top: 2,
            left: 'center',
            textStyle: { color: '#526167', fontSize: 12 },
            itemWidth: 12,
            itemHeight: 8,
          },
          grid: { top: 46, left: 46, right: 16, bottom: 24 },
          xAxis: {
            type: 'category',
            data: seriesBundle.times,
            axisLabel: { color: '#758186', fontSize: 11 },
            axisLine: { lineStyle: { color: '#D5DDDF' } },
          },
          yAxis: {
            type: 'value',
            axisLabel: { color: '#758186', fontSize: 11, formatter: '{value}' },
            splitLine: { lineStyle: { color: '#E9EDEE' } },
          },
          series,
        },
        true
      );
    } else {
      chart.setOption(
        {
          backgroundColor: 'transparent',
          tooltip: {
            trigger: 'axis',
            backgroundColor: 'rgba(255,255,255,0.96)',
            borderColor: '#DCE2E3',
            textStyle: { color: '#1F292D', fontSize: 13 },
          },
          legend: {
            top: 2,
            left: 'center',
            textStyle: { color: '#526167', fontSize: 12 },
            itemWidth: 14,
          },
          grid: { top: 34, left: 42, right: 16, bottom: 26 },
          xAxis: {
            type: 'category',
            data: seriesBundle.times,
            axisLabel: { color: '#758186', fontSize: 11 },
            axisLine: { lineStyle: { color: '#D5DDDF' } },
          },
          yAxis: {
            type: 'value',
            min: 0,
            max: 1.05,
            axisLabel: { color: '#758186', fontSize: 11 },
            splitLine: { lineStyle: { color: '#E9EDEE' } },
          },
          series: [
            {
              name: 'Năng lượng Trường rủi ro DRPF',
              type: 'line',
              data: stream.timeline_drpf,
              smooth: true,
              showSymbol: false,
              areaStyle: {
                color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
                  { offset: 0, color: 'rgba(180, 122, 60, 0.30)' },
                  { offset: 1, color: 'rgba(180, 122, 60, 0.02)' },
                ]),
              },
              lineStyle: { width: 2.4, color: '#B47A3C' },
              itemStyle: { color: '#B47A3C' },
              markLine: {
                symbol: 'none',
                animation: false,
                data: [
                  {
                    yAxis: 0.62,
                    lineStyle: { color: '#B94A48', width: 1.3, type: 'dashed' },
                    label: {
                      position: 'insideEndTop',
                      formatter: 'Ngưỡng 0.62',
                      color: '#9B3E3C',
                      fontSize: 11,
                    },
                  },
                  {
                    xAxis: curLabel,
                    lineStyle: { color: '#B47A3C', width: 1.5, type: 'dashed' },
                    label: { show: false },
                  },
                ],
              },
            },
          ],
        },
        true
      );
    }
  }, [stream, frameIdx, mode, seriesBundle]);

  return <div ref={chartDivRef} style={{ width: '100%', height }} />;
};
