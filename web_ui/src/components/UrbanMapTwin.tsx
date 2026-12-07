import React, { useEffect, useRef } from 'react';
import maplibregl from 'maplibre-gl';
import { MapLibreOverlay } from '@deck.gl/maplibre';
import { PolygonLayer, PathLayer, ScatterplotLayer } from '@deck.gl/layers';
import { StreamDetail, VehicleFrameState } from '../types';

interface UrbanMapTwinProps {
  stream: StreamDetail;
  frameIdx: number;
}

const STATE_RGB: Record<string, [number, number, number, number]> = {
  SAFE: [16, 185, 129, 230],
  DENSE_QUEUE: [56, 189, 248, 230],
  NEAR_MISS: [245, 158, 11, 245],
  COLLISION: [239, 68, 68, 255],
  POST_CRASH: [220, 38, 38, 245],
};

function buildVehicleFootprintLonLat(v: VehicleFrameState, originLat: number): [number, number][] {
  const hl = v.length / 2;
  const hw = v.width / 2;
  const corners = [
    [-hl, -hw],
    [hl, -hw],
    [hl, hw],
    [-hl, hw],
  ];
  const c = Math.cos(v.heading);
  const s = Math.sin(v.heading);
  const mPerLat = 111132.92;
  const mPerLon = 111412.84 * Math.cos((originLat * Math.PI) / 180);

  return corners.map(([lx, ly]) => {
    const dx = lx * c - ly * s;
    const dy = lx * s + ly * c;
    return [v.lon + dx / mPerLon, v.lat + dy / mPerLat];
  });
}

/**
 * Bản Sao Số Đô Thị GIS 3D (MapLibre GL JS nền đường phố Việt Nam thật + Uber deck.gl 3D Extrusions & Trails).
 */
export const UrbanMapTwin: React.FC<UrbanMapTwinProps> = ({ stream, frameIdx }) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const overlayRef = useRef<any>(null);

  useEffect(() => {
    if (!containerRef.current) return;
    const map = new maplibregl.Map({
      container: containerRef.current,
      style: 'https://basemaps.cartocdn.com/gl/positron-gl-style/style.json',
      center: [stream.origin_lon, stream.origin_lat],
      zoom: 18.4,
      pitch: 56,
      bearing: -24,
      attributionControl: false,
    });

    const overlay = new MapLibreOverlay({ interleaved: false, layers: [] });
    map.addControl(overlay as any);
    map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), 'bottom-right');

    mapRef.current = map;
    overlayRef.current = overlay;

    return () => {
      map.remove();
      mapRef.current = null;
      overlayRef.current = null;
    };
  }, [stream.stream_id]);

  useEffect(() => {
    if (!overlayRef.current) return;
    const idx = Math.min(Math.max(0, frameIdx), stream.frames.length - 1);
    const vehs = stream.frames[idx] || [];

    // Xây dựng vệt quỹ đạo lịch sử trên bản đồ số
    const trailMap: Record<number, { path: [number, number][]; color: [number, number, number, number] }> = {};
    const startHistory = Math.max(0, idx - 35);
    for (let k = startHistory; k <= idx; k++) {
      for (const v of stream.frames[k] || []) {
        if (!trailMap[v.id]) {
          trailMap[v.id] = { path: [], color: STATE_RGB[v.fsm_state] || STATE_RGB.SAFE };
        }
        trailMap[v.id].path.push([v.lon, v.lat]);
        trailMap[v.id].color = STATE_RGB[v.fsm_state] || STATE_RGB.SAFE;
      }
    }

    const layers = [
      new ScatterplotLayer({
        id: 'drpf-risk-aura',
        data: vehs.filter((v) => v.fsm_state !== 'SAFE' && v.fsm_state !== 'DENSE_QUEUE'),
        getPosition: (d: VehicleFrameState) => [d.lon, d.lat],
        getRadius: (d: VehicleFrameState) => Math.max(3.5, (d.speed_mps ?? 0) * 0.45 + 2.5),
        radiusUnits: 'meters',
        getFillColor: (d: VehicleFrameState) =>
          d.fsm_state === 'NEAR_MISS' ? [245, 158, 11, 75] : [239, 68, 68, 95],
        stroked: true,
        getLineColor: [248, 113, 113, 180],
        lineWidthMinPixels: 1,
      }),
      new PathLayer({
        id: 'vehicle-trails-gis',
        data: Object.values(trailMap).filter((t) => t.path.length >= 2),
        getPath: (d: any) => d.path,
        getColor: (d: any) => d.color,
        getWidth: 0.42,
        widthUnits: 'meters',
        capRounded: true,
        jointRounded: true,
      }),
      new PolygonLayer({
        id: 'vehicles-3d-gis',
        data: vehs,
        extruded: true,
        wireframe: true,
        getPolygon: (d: VehicleFrameState) => buildVehicleFootprintLonLat(d, stream.origin_lat),
        getElevation: (d: VehicleFrameState) => d.height,
        getFillColor: (d: VehicleFrameState) => STATE_RGB[d.fsm_state] || STATE_RGB.SAFE,
        getLineColor: [255, 255, 255, 160],
        pickable: true,
      }),
    ];

    overlayRef.current.setProps({ layers });
  }, [stream, frameIdx]);

  return (
    <div style={{ position: 'relative', width: '100%', height: '100%' }}>
      <div ref={containerRef} style={{ width: '100%', height: '100%' }} />
      <div
        style={{
          position: 'absolute',
          top: 14,
          left: 14,
          background: 'rgba(255, 255, 255, 0.88)',
          border: '1px solid rgba(255, 255, 255, 0.7)',
          borderRadius: 14,
          padding: '8px 12px',
          color: '#1F292D',
          boxShadow: '0 10px 24px rgba(29, 47, 54, 0.12)',
          backdropFilter: 'blur(12px)',
          pointerEvents: 'none',
        }}
      >
        <div style={{ fontWeight: 720, fontSize: 14, color: '#314F59' }}>Bản đồ hiện trường</div>
        <div style={{ marginTop: 2, fontSize: 12, color: '#657277' }}>{stream.location_name}</div>
      </div>
    </div>
  );
};
