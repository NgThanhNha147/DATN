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
 * Thiết kế nền tối đồng bộ, chú thích nằm gọn trên đỉnh (tuyệt đối không che khuất đường cong biểu đồ),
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

    const rtsSpeed: number[] = [];
    const naiveSpeed: number[] = [];
    for (const fVehs of stream.frames) {
      const target = fVehs.find((v) => v.id === primaryId) || fVehs[0];
      rtsSpeed.push(target ? +(target.speed_mps * 3.6).toFixed(1) : 0);
      naiveSpeed.push(
        target
          ? +(((target.naive_speed_mps ?? target.speed_mps) * 3.6).toFixed(1))
          : 0
      );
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
          lineStyle: { width: 2.5, color: '#f87171' },
          itemStyle: { color: '#f87171' },
          markLine: {
            symbol: 'none',
            animation: false,
            lineStyle: { color: '#facc15', width: 1.5, type: 'dashed' },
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
          lineStyle: { width: 1.5, type: 'dotted', color: '#94a3b8' },
          itemStyle: { color: '#94a3b8' },
        },
      ];

      if (seriesBundle.whatIfSpeed) {
        series.push({
          name: `Giả định What-If (${stream.what_if?.speed_limit_kmh ?? 50} km/h)`,
          type: 'line',
          data: seriesBundle.whatIfSpeed,
          smooth: false,
          showSymbol: false,
          lineStyle: { width: 2.2, color: '#22d3ee' },
          itemStyle: { color: '#22d3ee' },
        });
      }

      chart.setOption(
        {
          backgroundColor: 'transparent',
          tooltip: {
            trigger: 'axis',
            backgroundColor: '#0f172a',
            borderColor: '#334155',
            textStyle: { color: '#f1f5f9', fontSize: 12 },
          },
          legend: {
            top: 2,
            left: 'center',
            textStyle: { color: '#cbd5e1', fontSize: 10.5 },
            itemWidth: 12,
            itemHeight: 8,
          },
          grid: { top: 46, left: 46, right: 16, bottom: 24 },
          xAxis: {
            type: 'category',
            data: seriesBundle.times,
            axisLabel: { color: '#94a3b8', fontSize: 10 },
            axisLine: { lineStyle: { color: '#334155' } },
          },
          yAxis: {
            type: 'value',
            axisLabel: { color: '#94a3b8', fontSize: 10, formatter: '{value}' },
            splitLine: { lineStyle: { color: '#1e293b' } },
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
            backgroundColor: '#0f172a',
            borderColor: '#334155',
            textStyle: { color: '#f1f5f9', fontSize: 12 },
          },
          legend: {
            top: 2,
            left: 'center',
            textStyle: { color: '#cbd5e1', fontSize: 11 },
            itemWidth: 14,
          },
          grid: { top: 34, left: 42, right: 16, bottom: 26 },
          xAxis: {
            type: 'category',
            data: seriesBundle.times,
            axisLabel: { color: '#94a3b8', fontSize: 10.5 },
            axisLine: { lineStyle: { color: '#334155' } },
          },
          yAxis: {
            type: 'value',
            min: 0,
            max: 1.05,
            axisLabel: { color: '#94a3b8', fontSize: 10.5 },
            splitLine: { lineStyle: { color: '#1e293b' } },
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
                  { offset: 0, color: 'rgba(245, 158, 11, 0.42)' },
                  { offset: 1, color: 'rgba(245, 158, 11, 0.02)' },
                ]),
              },
              lineStyle: { width: 2.4, color: '#f59e0b' },
              itemStyle: { color: '#f59e0b' },
              markLine: {
                symbol: 'none',
                animation: false,
                data: [
                  {
                    yAxis: 0.62,
                    lineStyle: { color: '#ef4444', width: 1.3, type: 'dashed' },
                    label: {
                      position: 'insideEndTop',
                      formatter: 'Ngưỡng 0.62',
                      color: '#fca5a5',
                      fontSize: 10,
                    },
                  },
                  {
                    xAxis: curLabel,
                    lineStyle: { color: '#facc15', width: 1.5, type: 'dashed' },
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
