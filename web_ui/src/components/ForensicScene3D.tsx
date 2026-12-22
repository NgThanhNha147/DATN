import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Canvas, useFrame, useThree } from '@react-three/fiber';
import { Line, OrbitControls } from '@react-three/drei';
import * as THREE from 'three';
import { SceneProfile, StreamDetail, VehicleFrameState } from '../types';
import { sampleTrackAtTime } from '../lib/trackSampler';
import { buildStreamVehicleTracks, filterImpactRenderDuplicates, sampleVehicleTracksAtTime } from '../lib/vehicleTrackSampler';
import { ArticulatedVehicle3D, GhostWhatIfVehicle3D } from './Vehicles3DModels';
import { GenericForensicScene } from './scenes/GenericForensicScene';
import { HighwayScene } from './scenes/HighwayScene';
import { IntersectionScene } from './scenes/IntersectionScene';

type CameraPreset = 'free' | 'cctv' | 'driver_a' | 'driver_b' | 'bev' | 'impact_overview';
interface ForensicSceneProps { stream: StreamDetail; frameIdx: number; playbackTimeSec?: number; showSightline: boolean; showCameraFrustum: boolean; showWhatIfGhost: boolean; }

const inferProfile = (stream: StreamDetail): SceneProfile => {
  if (stream.scene_profile) return stream.scene_profile;
  const text = `${stream.stream_id} ${stream.title}`.toLowerCase();
  if (/ptz|highway|i-35|motor_weaving/.test(text)) return { type: 'highway', lane_count: 3, lane_width_m: 3.5, scale_source: 'assumed_lane_prior' };
  if (/cam01|intersection|tbone|zenodo/.test(text)) return { type: 'intersection', lane_count: 2, lane_width_m: 3.5, has_crosswalk: true, scale_source: 'assumed_lane_prior' };
  return { type: 'generic_forensic', scale_source: stream.calibration.metric_reliable ? 'manual_ground_reference' : 'unresolved' };
};

const sceneFraming = (stream: StreamDetail) => {
  let minX = Number.POSITIVE_INFINITY;
  let maxX = Number.NEGATIVE_INFINITY;
  let minY = Number.POSITIVE_INFINITY;
  let maxY = Number.NEGATIVE_INFINITY;
  stream.frames.forEach((frame) => frame.forEach((vehicle) => {
    minX = Math.min(minX, vehicle.x);
    maxX = Math.max(maxX, vehicle.x);
    minY = Math.min(minY, vehicle.y);
    maxY = Math.max(maxY, vehicle.y);
  }));
  const hasBounds = [minX, maxX, minY, maxY].every(Number.isFinite);
  const fallbackCenter: [number, number] = hasBounds
    ? [(minX + maxX) / 2, (minY + maxY) / 2]
    : [0, 0];
  const [focusX, focusY] = stream.forensics?.impact_point_xy ?? fallbackCenter;
  const span = THREE.MathUtils.clamp(
    hasBounds ? Math.max(maxX - minX, maxY - minY) : 30,
    24,
    72,
  );
  return {
    sceneCenter: fallbackCenter,
    target: new THREE.Vector3(focusX, .5, -focusY),
    freePosition: new THREE.Vector3(
      focusX - span * .58,
      THREE.MathUtils.clamp(span * .38, 13, 30),
      -focusY + span * .58,
    ),
  };
};

type SceneFraming = ReturnType<typeof sceneFraming>;

const CameraRig: React.FC<{
  preset: CameraPreset;
  stream: StreamDetail;
  vehicles: VehicleFrameState[];
  framing: SceneFraming;
  telemetryTarget: React.RefObject<HTMLDivElement>;
}> = ({ preset, stream, vehicles, framing, telemetryTarget }) => {
  const { camera } = useThree();
  const controls = useRef<any>(null);
  const desiredPos = useRef(new THREE.Vector3());
  const desiredTarget = useRef(new THREE.Vector3());
  const initialized = useRef('');
  const missingTrackSec = useRef(0);
  useEffect(() => {
    if (preset === 'free' && initialized.current !== `${stream.stream_id}:free`) {
      desiredPos.current.copy(framing.freePosition); desiredTarget.current.copy(framing.target); camera.position.copy(desiredPos.current); controls.current?.target.copy(desiredTarget.current); controls.current?.update(); initialized.current = `${stream.stream_id}:free`;
    } else if (preset === 'cctv') {
      const [x, y, z] = stream.calibration.cam_pos_enu_m; const [lx, ly, lz] = stream.calibration.look_at_enu_m;
      desiredPos.current.set(x, z, -y); desiredTarget.current.set(lx, lz, -ly); initialized.current = '';
    } else if (preset === 'bev') {
      const [x, y] = stream.forensics?.impact_point_xy ?? [0, 0]; desiredPos.current.set(x, 42, -y + .01); desiredTarget.current.set(x, 0, -y); initialized.current = '';
    } else if (preset === 'impact_overview') {
      const [x, y] = stream.forensics?.impact_point_xy ?? [0, 0]; desiredPos.current.set(x - 15, 13, -y + 17); desiredTarget.current.set(x, .5, -y); initialized.current = '';
    }
  }, [preset, stream.stream_id, stream.calibration, stream.forensics, framing, camera]);
  useFrame((_, delta) => {
    if ((preset === 'driver_a' || preset === 'driver_b') && stream.crashed_pair) {
      const id = stream.crashed_pair[preset === 'driver_a' ? 0 : 1]; const ego = vehicles.find((v) => v.id === id);
      if (ego) {
        missingTrackSec.current = 0;
        desiredPos.current.set(ego.x - Math.cos(ego.heading) * 2.2, Math.max(2.1, ego.height + .45), -ego.y + Math.sin(ego.heading) * 2.2);
        desiredTarget.current.set(ego.x + Math.cos(ego.heading) * 14, 1.1, -ego.y - Math.sin(ego.heading) * 14);
      } else {
        missingTrackSec.current += delta;
        if (missingTrackSec.current > .8) {
          const [x, y] = stream.forensics?.impact_point_xy ?? [0, 0];
          desiredPos.current.set(x - 15, 13, -y + 17);
          desiredTarget.current.set(x, .5, -y);
        }
      }
    }
    if (preset !== 'free') { const t = 1 - Math.exp(-delta * 5); camera.position.lerp(desiredPos.current, t); controls.current?.target.lerp(desiredTarget.current, t); controls.current?.update(); }
    const telemetry = telemetryTarget.current;
    if (telemetry) {
      telemetry.dataset.cameraPosition = camera.position.toArray().map((value) => value.toFixed(4)).join(',');
      telemetry.dataset.cameraTarget = controls.current?.target.toArray().map((value: number) => value.toFixed(4)).join(',') ?? '';
    }
  });
  return <OrbitControls ref={controls} makeDefault enableDamping dampingFactor={.09} maxPolarAngle={Math.PI / 2 - .03} minDistance={3} maxDistance={110} />;
};

type Trail = { key: string; geometry: THREE.BufferGeometry; material: THREE.LineBasicMaterial; object: THREE.Line; frameEnds: Uint32Array };
const TrailLines: React.FC<{ trails: Trail[]; frameIdx: number }> = ({ trails, frameIdx }) => <>{trails.map((trail) => {
  trail.geometry.setDrawRange(0, trail.frameEnds[Math.min(frameIdx, trail.frameEnds.length - 1)] ?? 0);
  return <primitive key={trail.key} object={trail.object} />;
})}</>;

export const ForensicScene3D: React.FC<ForensicSceneProps> = ({ stream, frameIdx, playbackTimeSec, showSightline, showCameraFrustum, showWhatIfGhost }) => {
  const [preset, setPreset] = useState<CameraPreset>('free');
  const hasCameraPose = stream.calibration.camera_pose_reliable !== false;
  const activePreset = preset === 'cctv' && !hasCameraPose ? 'free' : preset;
  const rootRef = useRef<HTMLDivElement>(null);
  const idx = Math.min(Math.max(0, frameIdx), Math.max(0, stream.frames.length - 1));
  const time = playbackTimeSec ?? stream.timestamps[idx] ?? 0;
  const vehicleTracks = useMemo(() => buildStreamVehicleTracks(stream), [stream.timestamps, stream.frames]);
  const vehicles = useMemo(
    () => sampleVehicleTracksAtTime(vehicleTracks, time, { maxGapSec: .35, fadeDurationSec: .15 }),
    [vehicleTracks, time],
  );
  const crashed = useMemo(() => new Set(stream.crashed_pair || []), [stream.crashed_pair]);
  const profile = useMemo(() => inferProfile(stream), [stream]);
  const framing = useMemo(() => sceneFraming(stream), [stream.stream_id, stream.frames, stream.forensics]);
  const trails = useMemo<Trail[]>(() => {
    const observations = new Map<number, { frame: number; point: [number, number, number] }[]>();
    stream.frames.forEach((frame, frameIndex) => frame.forEach((vehicle) => {
      const track = observations.get(vehicle.id) ?? [];
      track.push({ frame: frameIndex, point: [vehicle.x, .045, -vehicle.y] });
      observations.set(vehicle.id, track);
    }));
    const result: Trail[] = [];
    observations.forEach((track, id) => {
      const segments: typeof track[] = [];
      track.forEach((sample) => {
        const current = segments[segments.length - 1];
        if (!current || sample.frame - current[current.length - 1].frame > 1) segments.push([sample]);
        else current.push(sample);
      });
      segments.filter((segment) => segment.length >= 2).forEach((segment, segmentIndex) => {
        const geometry = new THREE.BufferGeometry().setFromPoints(segment.map(({ point }) => new THREE.Vector3(...point)));
        const isCrash = crashed.has(id);
        const material = new THREE.LineBasicMaterial({ color: isCrash ? '#f87171' : '#34d399', transparent: true, opacity: isCrash ? .95 : .62 });
        const frameEnds = new Uint32Array(stream.frames.length);
        let visiblePoints = 0;
        for (let frame = 0; frame < frameEnds.length; frame++) {
          while (visiblePoints < segment.length && segment[visiblePoints].frame <= frame) visiblePoints++;
          frameEnds[frame] = visiblePoints;
        }
        result.push({ key: `${id}:${segmentIndex}`, geometry, material, object: new THREE.Line(geometry, material), frameEnds });
      });
    });
    return result;
  }, [stream.frames, crashed]);
  useEffect(() => () => trails.forEach((t) => { t.geometry.dispose(); t.material.dispose(); }), [trails]);
  const forensicLines = useMemo(() => {
    const lines: THREE.Line[] = [];
    const makeLine = (points: [number, number][], color: string, opacity: number) => {
      if (points.length < 2) return;
      const geometry = new THREE.BufferGeometry().setFromPoints(points.map(([x, y]) => new THREE.Vector3(x, .055, -y)));
      const material = new THREE.LineBasicMaterial({ color, transparent: opacity < 1, opacity });
      lines.push(new THREE.Line(geometry, material));
    };
    stream.forensics?.skid_marks_a.forEach((points) => makeLine(points, '#111827', .95));
    stream.forensics?.skid_marks_b.forEach((points) => makeLine(points, '#111827', .95));
    if (showWhatIfGhost && stream.what_if) {
      makeLine(stream.what_if.ghost_frames_a.map((point) => [point.x, point.y]), '#22d3ee', .72);
    }
    return lines;
  }, [stream.forensics, stream.what_if, showWhatIfGhost]);
  useEffect(() => () => forensicLines.forEach((line) => {
    line.geometry.dispose();
    (line.material as THREE.Material).dispose();
  }), [forensicLines]);
  const sight = useMemo(() => { if (!showSightline || !stream.crashed_pair) return null; const a = vehicles.find(v => v.id === stream.crashed_pair![0]); const b = vehicles.find(v => v.id === stream.crashed_pair![1]); return a && b ? [[a.x, 1.25, -a.y], [b.x, 1.15, -b.y]] as [number, number, number][] : null; }, [showSightline, stream.crashed_pair, vehicles]);
  const ghostTrack = useMemo(() => (stream.what_if?.ghost_frames_a ?? []).map((point) => ({
    t: point.t,
    x: point.x,
    y: point.y,
    heading: point.heading,
    speedMps: point.speed_kmh / 3.6,
  })), [stream.what_if]);
  const ghostSample = showWhatIfGhost
    ? sampleTrackAtTime(ghostTrack, time, { maxGapSec: .5, fadeDurationSec: 0 })
    : null;
  const ghost = ghostSample?.visible ? {
    x: ghostSample.x,
    y: ghostSample.y,
    heading: ghostSample.heading,
    speed_kmh: (ghostSample.speedMps ?? 0) * 3.6,
  } : undefined;
  const [camX, camY, camZ] = stream.calibration.cam_pos_enu_m; const [lookX, lookY, lookZ] = stream.calibration.look_at_enu_m;
  const honestScale = profile.scale_source === 'assumed_lane_prior'
    ? 'Ty le met dua tren prior lan 3,5 m gia dinh, chua phai GCP khao sat.'
    : profile.scale_source === 'unresolved' || stream.calibration.metric_reliable === false
      ? 'Chua co ty le met dang tin cay; chi hien thi quy dao cuc bo, khong dung de do van toc hay khoang cach.'
      : 'Ty le met theo hieu chuan duoc cung cap.';
  const showImpactLabel = Boolean(stream.forensics && Math.abs(time - stream.forensics.impact_time_s) < .45);
  const renderVehicles = useMemo(
    () => filterImpactRenderDuplicates(vehicles, stream.crashed_pair, showImpactLabel),
    [vehicles, stream.crashed_pair, showImpactLabel],
  );
  return <div ref={rootRef} className="vf-viewer-root" style={{ position: 'relative', width: '100%', height: '100%', background: '#090d16' }}>
    <div className="vf-camera-preset" style={{ position: 'absolute', top: 14, left: 14, zIndex: 10, background: 'rgba(255,255,255,.9)', padding: '8px 10px', borderRadius: 12 }}><select value={activePreset} onChange={e => setPreset(e.target.value as CameraPreset)} aria-label="Goc quan sat"><option value="free">Tu do 360</option>{hasCameraPose && <option value="cctv">Camera CCTV</option>}<option value="driver_a">Tai xe A</option><option value="driver_b">Tai xe B</option><option value="bev">Chieu bang</option><option value="impact_overview">Tong quan va cham</option></select></div>
    {showImpactLabel && stream.forensics && <div className="vf-impact-label" style={{ position: 'absolute', top: 16, left: '50%', transform: 'translateX(-50%)', zIndex: 10, color: 'white', background: 'rgba(153,27,27,.94)', border: '1px solid rgba(254,202,202,.55)', padding: '6px 10px', borderRadius: 7, fontSize: 11, fontWeight: 700, whiteSpace: 'nowrap' }}>TAM VA CHAM · Delta-v A {stream.forensics.delta_v_a_kmh} km/h</div>}
    <div className="vf-viewer-honesty" style={{ position: 'absolute', left: 14, top: 58, zIndex: 10, maxWidth: 520, color: '#dbeafe', background: 'rgba(9,13,22,.84)', padding: '7px 10px', borderRadius: 8, fontSize: 11 }}>Scene: {profile.type}. Mo phong 2.5D tu quy dao camera don; khong phai quet 3D hien truong va khong tai dung hinh dang 3D cua xe that. {honestScale}</div>
    <Canvas shadows dpr={[1, 1.5]} camera={{ position: [-18, 16, 22], fov: 46 }} gl={{ powerPreference: 'high-performance', antialias: true }}>
      <color attach="background" args={['#090d16']} /><fog attach="fog" args={['#090d16', 60, 145]} /><CameraRig preset={activePreset} stream={stream} vehicles={vehicles} framing={framing} telemetryTarget={rootRef} />
      <ambientLight intensity={.72} /><hemisphereLight args={['#93c5fd', '#0f172a', .3]} /><directionalLight position={[18, 32, 16]} intensity={1.25} castShadow shadow-mapSize-width={512} shadow-mapSize-height={512} />
      {profile.type === 'intersection'
        ? <IntersectionScene profile={profile} origin={stream.forensics?.impact_point_xy ?? framing.sceneCenter} />
        : profile.type === 'highway'
          ? <HighwayScene profile={profile} origin={framing.sceneCenter} />
          : <GenericForensicScene />}
      {hasCameraPose && <group><Line points={[[camX, 0, -camY], [camX, camZ, -camY]]} color="#64748b" />{showCameraFrustum && <Line points={[[camX, camZ, -camY], [lookX - 8, lookZ, -(lookY - 8)], [camX, camZ, -camY], [lookX + 8, lookZ, -(lookY + 8)]]} color="#38bdf8" dashed />}</group>}
      <TrailLines trails={trails} frameIdx={idx} />
      {forensicLines.map((line, lineIdx) => <primitive key={`forensic-line-${lineIdx}`} object={line} />)}
      {stream.forensics && stream.impact_frame_idx !== null && idx >= stream.impact_frame_idx && <group position={[stream.forensics.impact_point_xy[0], .04, -stream.forensics.impact_point_xy[1]]}><mesh rotation={[-Math.PI / 2, 0, 0]}><ringGeometry args={[.9, 1.35, 32]} /><meshBasicMaterial color="#ef4444" transparent opacity={.85} side={THREE.DoubleSide} /></mesh></group>}
      {sight && <Line points={sight} color="#fde047" dashed />}
      {renderVehicles.map((v, i) => <ArticulatedVehicle3D key={v.id} veh={v} isHighlighted={crashed.has(v.id)} showCompactBadge={crashed.has(v.id) && !showImpactLabel} badgeElevationOffset={(i % 2) * .8} />)}
      {ghost && stream.what_if && <GhostWhatIfVehicle3D x={ghost.x} y={ghost.y} heading={ghost.heading} speedKmh={ghost.speed_kmh} avoided={stream.what_if.collision_avoided} />}
    </Canvas>
  </div>;
};
