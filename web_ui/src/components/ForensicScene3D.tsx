import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Canvas, useThree } from '@react-three/fiber';
import { Grid, Html, Line, OrbitControls, PerspectiveCamera } from '@react-three/drei';
import * as THREE from 'three';
import { StreamDetail } from '../types';
import { ArticulatedVehicle3D, GhostWhatIfVehicle3D } from './Vehicles3DModels';

type CameraPreset = 'free' | 'cctv' | 'driver_a' | 'driver_b' | 'bev';

interface ForensicSceneProps {
  stream: StreamDetail;
  frameIdx: number;
  showSightline: boolean;
  showCameraFrustum: boolean;
  showWhatIfGhost: boolean;
}

const CameraRigController: React.FC<{
  preset: CameraPreset;
  stream: StreamDetail;
  frameIdx: number;
}> = ({ preset, stream, frameIdx }) => {
  const { camera } = useThree();
  const controlsRef = useRef<any>(null);

  useEffect(() => {
    const cal = stream.calibration;
    const vehs = stream.frames[frameIdx] || [];
    const crashPair = stream.crashed_pair;
    const setCameraView = (
      position: [number, number, number],
      target: [number, number, number],
    ) => {
      camera.position.set(...position);
      camera.lookAt(...target);
      camera.updateProjectionMatrix();
      if (controlsRef.current) {
        controlsRef.current.target.set(...target);
        controlsRef.current.update();
      }
    };

    if (preset === 'cctv') {
      const [cx, cy, cz] = cal.cam_pos_enu_m;
      const [lx, ly, lz] = cal.look_at_enu_m;
      setCameraView([cx, cz, -cy], [lx, lz, -ly]);
    } else if (preset === 'bev') {
      const ix = stream.forensics ? stream.forensics.impact_point_xy[0] : 0;
      const iy = stream.forensics ? stream.forensics.impact_point_xy[1] : 0;
      setCameraView([ix, 38, -iy + 0.01], [ix, 0, -iy]);
    } else if ((preset === 'driver_a' || preset === 'driver_b') && crashPair) {
      const targetId = preset === 'driver_a' ? crashPair[0] : crashPair[1];
      const ego = vehs.find((v) => v.id === targetId);
      if (ego) {
        const eyeX = ego.x + 0.35 * Math.cos(ego.heading);
        const eyeY = ego.y + 0.35 * Math.sin(ego.heading);
        const lookX = ego.x + 16.0 * Math.cos(ego.heading);
        const lookY = ego.y + 16.0 * Math.sin(ego.heading);
        setCameraView([eyeX, 1.38, -eyeY], [lookX, 1.05, -lookY]);
      }
    } else if (preset === 'free') {
      setCameraView([-20, 17, 23], [-4.5, 0.5, 1.5]);
    }
  }, [preset, frameIdx, stream, camera]);

  return (
    <OrbitControls
      ref={controlsRef}
      makeDefault
      maxPolarAngle={Math.PI / 2 - 0.03}
      minDistance={3}
      maxDistance={95}
      enableDamping
    />
  );
};

export const ForensicScene3D: React.FC<ForensicSceneProps> = ({
  stream,
  frameIdx,
  showSightline,
  showCameraFrustum,
  showWhatIfGhost,
}) => {
  const [camPreset, setCamPreset] = useState<CameraPreset>('free');
  const clampedIdx = Math.min(Math.max(0, frameIdx), stream.frames.length - 1);
  const currentVehicles = stream.frames[clampedIdx] || [];
  const currentTime = stream.timestamps[clampedIdx] || 0;
  const forensics = stream.forensics;
  const whatIf = stream.what_if;
  const crashedSet = useMemo(() => new Set(stream.crashed_pair || []), [stream.crashed_pair]);

  // Vệt quỹ đạo lịch sử của các phương tiện đến thời điểm hiện tại
  const vehicleTrails = useMemo(() => {
    const map: Record<number, { pts: [number, number, number][]; crashed: boolean }> = {};
    for (let k = 0; k <= clampedIdx; k++) {
      for (const v of stream.frames[k] || []) {
        if (!map[v.id]) {
          map[v.id] = { pts: [], crashed: crashedSet.has(v.id) };
        }
        map[v.id].pts.push([v.x, 0.05, -v.y]);
      }
    }
    return Object.entries(map).filter(([, val]) => val.pts.length >= 2);
  }, [stream, clampedIdx, crashedSet]);

  // Vệt lốp trượt đen hằn trên mặt nhựa đường sau khoảnh khắc va chạm
  const activeSkidMarks = useMemo(() => {
    if (!forensics || stream.impact_frame_idx === null || clampedIdx <= stream.impact_frame_idx) {
      return [];
    }
    const count = clampedIdx - stream.impact_frame_idx + 1;
    const allLines = [...forensics.skid_marks_a, ...forensics.skid_marks_b];
    return allLines
      .map((line) => line.slice(0, count).map(([x, y]) => [x, 0.03, -y] as [number, number, number]))
      .filter((pts) => pts.length >= 2);
  }, [forensics, stream.impact_frame_idx, clampedIdx]);

  // Nón tầm nhìn từ mắt tài xế Xe A sang Xe B trước va chạm
  const sightlinePoints = useMemo(() => {
    if (!showSightline || !stream.crashed_pair) return null;
    const va = currentVehicles.find((v) => v.id === stream.crashed_pair![0]);
    const vb = currentVehicles.find((v) => v.id === stream.crashed_pair![1]);
    if (!va || !vb) return null;
    return [
      [va.x, 1.25, -va.y] as [number, number, number],
      [vb.x, 1.15, -vb.y] as [number, number, number],
    ];
  }, [showSightline, stream.crashed_pair, currentVehicles]);

  const ghostNow =
    showWhatIfGhost && whatIf && whatIf.ghost_frames_a[clampedIdx]
      ? whatIf.ghost_frames_a[clampedIdx]
      : null;

  const isNearImpactMoment =
    forensics && Math.abs(currentTime - forensics.impact_time_s) <= 0.45;

  const [camX, camY, camZ] = stream.calibration.cam_pos_enu_m;
  const [lookX, lookY, lookZ] = stream.calibration.look_at_enu_m;

  return (
    <div style={{ position: 'relative', width: '100%', height: '100%', background: '#090d16' }}>
      {/* Thanh chọn Góc Máy Nhanh nổi gọn gàng bên trong Sân khấu 3D */}
      <div
        style={{
          position: 'absolute',
          top: 16,
          left: 16,
          zIndex: 10,
          display: 'flex',
          alignItems: 'center',
          gap: 10,
          background: 'rgba(255, 255, 255, 0.88)',
          padding: '8px 10px',
          borderRadius: 14,
          border: '1px solid rgba(255, 255, 255, 0.62)',
          boxShadow: '0 12px 30px rgba(20, 32, 36, 0.16)',
          backdropFilter: 'blur(12px)',
        }}
      >
        <span style={{ color: '#657277', fontSize: 13, fontWeight: 650 }}>Góc quan sát</span>
        <select
          aria-label="Góc quan sát hiện trường"
          value={camPreset}
          onChange={(event) => setCamPreset(event.target.value as CameraPreset)}
          style={{
            height: 36,
            minWidth: 168,
            padding: '0 34px 0 12px',
            border: '1px solid #DCE2E3',
            borderRadius: 10,
            outline: 'none',
            color: '#1F292D',
            background: '#FFFFFF',
            fontSize: 14,
            fontWeight: 650,
            cursor: 'pointer',
          }}
        >
          <option value="free">Tự do 360°</option>
          <option value="cctv">Góc camera CCTV</option>
          <option value="driver_a">Góc nhìn tài xế A</option>
          <option value="driver_b">Góc nhìn tài xế B</option>
          <option value="bev">Chiếu bằng hiện trường</option>
        </select>
      </div>

      <Canvas shadows dpr={[1, 2]}>
        <color attach="background" args={['#090d16']} />
        <fog attach="fog" args={['#090d16', 55, 130]} />
        <PerspectiveCamera makeDefault position={[-18, 16, 22]} fov={46} />
        <CameraRigController preset={camPreset} stream={stream} frameIdx={clampedIdx} />

        <ambientLight intensity={0.65} />
        <directionalLight
          position={[18, 32, 16]}
          intensity={1.35}
          castShadow
          shadow-mapSize-width={1024}
          shadow-mapSize-height={1024}
        />
        <hemisphereLight args={['#93c5fd', '#0f172a', 0.35]} />

        {/* Lưới tọa độ mét chuẩn kỹ thuật pháp y */}
        <Grid
          position={[0, -0.02, 0]}
          args={[110, 110]}
          cellSize={2}
          cellThickness={0.5}
          cellColor="#1e293b"
          sectionSize={10}
          sectionThickness={1}
          sectionColor="#334155"
          fadeDistance={95}
        />

        {/* Hạ tầng mặt đường nhựa nút giao 4 hướng & Vỉa hè nổi 3D */}
        <mesh position={[0, -0.01, 0]} rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
          <planeGeometry args={[96, 15.6]} />
          <meshStandardMaterial color="#1f242d" roughness={0.92} />
        </mesh>
        <mesh position={[0, -0.008, 0]} rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
          <planeGeometry args={[15.6, 96]} />
          <meshStandardMaterial color="#1f242d" roughness={0.92} />
        </mesh>

        {/* 4 Bậc vỉa hè đô thị 3D */}
        {[-1, 1].map((sx) =>
          [-1, 1].map((sz) => (
            <mesh key={`${sx}_${sz}`} position={[sx * 26, 0.08, sz * 26]} receiveShadow>
              <boxGeometry args={[36, 0.18, 36]} />
              <meshStandardMaterial color="#151b26" roughness={0.95} />
            </mesh>
          ))
        )}

        {/* Vạch tim đường đôi màu vàng QCVN 41:2024 */}
        {[-0.16, 0.16].map((off, idx) => (
          <React.Fragment key={idx}>
            <Line points={[[-45, 0.02, -off], [-8.6, 0.02, -off]]} color="#eab308" lineWidth={2} />
            <Line points={[[8.6, 0.02, -off], [45, 0.02, -off]]} color="#eab308" lineWidth={2} />
            <Line points={[[off, 0.02, -45], [off, 0.02, -8.6]]} color="#eab308" lineWidth={2} />
            <Line points={[[off, 0.02, 8.6], [off, 0.02, 45]]} color="#eab308" lineWidth={2} />
          </React.Fragment>
        ))}

        {/* Vạch đi bộ qua đường */}
        {[-8.4, 8.4].map((cpos) =>
          [-5.4, -3.6, -1.8, 0, 1.8, 3.6, 5.4].map((st, sIdx) => (
            <React.Fragment key={`${cpos}_${sIdx}`}>
              <mesh position={[cpos, 0.015, st]} rotation={[-Math.PI / 2, 0, 0]}>
                <planeGeometry args={[2.3, 0.65]} />
                <meshStandardMaterial color="#cbd5e1" roughness={0.8} />
              </mesh>
              <mesh position={[st, 0.015, cpos]} rotation={[-Math.PI / 2, 0, 0]}>
                <planeGeometry args={[0.65, 2.3]} />
                <meshStandardMaterial color="#cbd5e1" roughness={0.8} />
              </mesh>
            </React.Fragment>
          ))
        )}

        {/* Trụ Đèn tín hiệu giao thông 3D ở góc nút giao */}
        {[
          [8.6, -8.6],
          [-8.6, 8.6],
        ].map(([px, pz], idx) => (
          <group key={idx} position={[px, 0, pz]}>
            <mesh position={[0, 2.6, 0]} castShadow>
              <cylinderGeometry args={[0.09, 0.11, 5.2, 12]} />
              <meshStandardMaterial color="#475569" metalness={0.6} />
            </mesh>
            <mesh position={[0, 4.9, 0]}>
              <boxGeometry args={[0.32, 0.85, 0.32]} />
              <meshStandardMaterial color="#0f172a" />
            </mesh>
            <mesh position={[0, 5.12, 0.17]}>
              <sphereGeometry args={[0.09, 12, 12]} />
              <meshStandardMaterial color="#ef4444" emissive="#ef4444" emissiveIntensity={1.6} />
            </mesh>
            <mesh position={[0, 4.68, 0.17]}>
              <sphereGeometry args={[0.09, 12, 12]} />
              <meshStandardMaterial color="#22c55e" emissive="#22c55e" emissiveIntensity={2.2} />
            </mesh>
          </group>
        ))}

        {/* Cột Camera Giám sát & Hình chóp góc nhìn Pinhole Frustum (bật/tắt tùy chọn) */}
        <group>
          <Line
            points={[
              [camX, 0, -camY],
              [camX, camZ, -camY],
            ]}
            color="#64748b"
            lineWidth={2.5}
          />
          <mesh position={[camX, camZ, -camY]}>
            <boxGeometry args={[0.45, 0.32, 0.65]} />
            <meshStandardMaterial color="#94a3b8" metalness={0.7} />
          </mesh>
          {showCameraFrustum && (
            <Line
              points={[
                [camX, camZ, -camY],
                [lookX - 8, lookZ + 0.05, -(lookY - 8)],
                [camX, camZ, -camY],
                [lookX + 8, lookZ + 0.05, -(lookY + 8)],
              ]}
              color="#38bdf8"
              lineWidth={1}
              dashed
              dashSize={0.6}
              gapSize={0.4}
            />
          )}
        </group>

        {/* Vệt quỹ đạo di chuyển của từng phương tiện */}
        {vehicleTrails.map(([vid, data]) => (
          <Line
            key={vid}
            points={data.pts}
            color={data.crashed ? '#f87171' : '#34d399'}
            lineWidth={data.crashed ? 2.8 : 1.6}
          />
        ))}

        {/* Vệt lốp trượt đen cháy đường sau va chạm */}
        {activeSkidMarks.map((pts, idx) => (
          <Line key={`skid_${idx}`} points={pts} color="#09090b" lineWidth={3.2} />
        ))}

        {/* Tâm chấn điểm va chạm & Mũi tên Xung lực +J / -J */}
        {forensics && stream.impact_frame_idx !== null && clampedIdx >= stream.impact_frame_idx && (
          <group position={[forensics.impact_point_xy[0], 0.04, -forensics.impact_point_xy[1]]}>
            <mesh rotation={[-Math.PI / 2, 0, 0]}>
              <ringGeometry args={[0.9, 1.35, 32]} />
              <meshBasicMaterial color="#ef4444" transparent opacity={0.85} side={THREE.DoubleSide} />
            </mesh>
            {isNearImpactMoment && (
              <>
                <arrowHelper
                  args={[
                    new THREE.Vector3(forensics.impulse_kns[0], 0, -forensics.impulse_kns[1]).normalize(),
                    new THREE.Vector3(0, 1.1, 0),
                    3.8,
                    0xef4444,
                    0.85,
                    0.5,
                  ]}
                />
                <arrowHelper
                  args={[
                    new THREE.Vector3(-forensics.impulse_kns[0], 0, forensics.impulse_kns[1]).normalize(),
                    new THREE.Vector3(0, 1.1, 0),
                    3.8,
                    0xfbbf24,
                    0.85,
                    0.5,
                  ]}
                />
                <Line points={[[0, 0.2, 0], [0, 3.85, 0]]} color="#ef4444" lineWidth={1.5} dashed dashSize={0.25} gapSize={0.15} />
                <Html position={[0, 4.05, 0]} center distanceFactor={28}>
                  <div
                    style={{
                      background: 'rgba(153, 27, 27, 0.94)',
                      border: '1px solid #f87171',
                      color: '#fff',
                      padding: '3px 9px',
                      borderRadius: 6,
                      fontSize: 11,
                      fontWeight: 700,
                      whiteSpace: 'nowrap',
                      pointerEvents: 'none',
                    }}
                  >
                    💥 TÂM ĐÂM • ΔvA = {forensics.delta_v_a_kmh} km/h
                  </div>
                </Html>
              </>
            )}
          </group>
        )}

        {/* Đường kiểm tra tầm nhìn tài xế (Driver Sightline) */}
        {sightlinePoints && (
          <Line
            points={sightlinePoints}
            color="#fde047"
            lineWidth={2}
            dashed
            dashSize={0.5}
            gapSize={0.3}
          />
        )}

        {/* Các Phương tiện 3D Chi tiết (Phân tầng độ cao nhãn chữ để 0% chồng lấp tại điểm đâm) */}
        {currentVehicles.map((veh, vIdx) => (
          <ArticulatedVehicle3D
            key={veh.id}
            veh={veh}
            isHighlighted={crashedSet.has(veh.id)}
            showCompactBadge={crashedSet.has(veh.id)}
            badgeElevationOffset={crashedSet.has(veh.id) ? (vIdx % 2) * 1.05 : 0}
          />
        ))}

        {/* Phương tiện Bóng mờ Phản thực tế What-If + Vạch dừng an toàn */}
        {ghostNow && whatIf && (
          <>
            <GhostWhatIfVehicle3D
              x={ghostNow.x}
              y={ghostNow.y}
              heading={ghostNow.heading}
              speedKmh={ghostNow.speed_kmh}
              avoided={whatIf.collision_avoided}
            />
            <Line
              points={whatIf.ghost_frames_a.map((g) => [g.x, 0.06, -g.y] as [number, number, number])}
              color="#22d3ee"
              lineWidth={2}
              dashed
              dashSize={0.55}
              gapSize={0.35}
            />
          </>
        )}
      </Canvas>
    </div>
  );
};
