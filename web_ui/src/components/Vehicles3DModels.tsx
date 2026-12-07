import React from 'react';
import { Html } from '@react-three/drei';
import { VehicleFrameState } from '../types';

const STATE_PALETTE: Record<string, string> = {
  SAFE: '#10b981',
  DENSE_QUEUE: '#38bdf8',
  NEAR_MISS: '#f59e0b',
  COLLISION: '#ef4444',
  POST_CRASH: '#dc2626',
};

interface VehicleMeshProps {
  veh: VehicleFrameState;
  isHighlighted?: boolean;
  showCompactBadge?: boolean;
  badgeElevationOffset?: number;
}

/**
 * Mô hình Phương tiện 3D Đa chi tiết (PBR Shading: Thân vỏ, Cabin kính, 4 Bánh xe hợp kim,
 * Đèn pha LED, Đèn phanh đỏ tự sáng khi phanh gấp & Đèn cảnh báo nháy sau va chạm).
 * Hệ tọa độ Three.js: mặt đất là mặt phẳng XZ (X = Đông, Z = -Bắc, Y = Độ cao hướng lên).
 */
export const ArticulatedVehicle3D: React.FC<VehicleMeshProps> = ({
  veh,
  isHighlighted = false,
  showCompactBadge = false,
  badgeElevationOffset = 0,
}) => {
  const bodyColor = STATE_PALETTE[veh.fsm_state] || '#10b981';
  const isBraking = (veh.accel_mps2 ?? 0) < -2.2;
  const isCrashed = veh.fsm_state === 'COLLISION' || veh.fsm_state === 'POST_CRASH';
  const speedLabel = veh.speed_mps == null ? '—' : `${Math.round(veh.speed_mps * 3.6)} km/h`;

  // Chuyển đổi từ hệ ENU (x_east, y_north, heading từ trục +X ngược chiều kim đồng hồ) sang Three.js (x, y_up, z = -y_north)
  const posX = veh.x;
  const posZ = -veh.y;
  const rotY = veh.heading;

  if (veh.cls === 'motorcycle') {
    return (
      <group position={[posX, 0, posZ]} rotation={[0, rotY, 0]}>
        {/* Bánh trước & Bánh sau xe máy */}
        {[-0.62, 0.62].map((wx, idx) => (
          <mesh key={idx} position={[wx, 0.28, 0]} rotation={[Math.PI / 2, 0, 0]} castShadow>
            <cylinderGeometry args={[0.28, 0.28, 0.12, 18]} />
            <meshStandardMaterial color="#18181b" roughness={0.85} />
          </mesh>
        ))}
        {/* Khung thân xe tay ga / xe số */}
        <mesh position={[0, 0.52, 0]} castShadow>
          <boxGeometry args={[1.55, 0.42, 0.48]} />
          <meshStandardMaterial color={bodyColor} metalness={0.45} roughness={0.35} />
        </mesh>
        {/* Yếm trước & Đèn pha xe máy */}
        <mesh position={[0.58, 0.78, 0]} rotation={[0, 0, -0.22]} castShadow>
          <boxGeometry args={[0.28, 0.52, 0.44]} />
          <meshStandardMaterial color={bodyColor} metalness={0.4} roughness={0.35} />
        </mesh>
        <mesh position={[0.74, 0.88, 0]}>
          <boxGeometry args={[0.06, 0.14, 0.22]} />
          <meshStandardMaterial color="#fef08a" emissive="#fef08a" emissiveIntensity={1.5} />
        </mesh>
        {/* Người điều khiển xe máy & Mũ bảo hiểm */}
        <mesh position={[-0.08, 0.98, 0]} castShadow>
          <capsuleGeometry args={[0.18, 0.36, 8, 12]} />
          <meshStandardMaterial color="#334155" roughness={0.7} />
        </mesh>
        <mesh position={[0.02, 1.36, 0]} castShadow>
          <sphereGeometry args={[0.17, 16, 16]} />
          <meshStandardMaterial color={isCrashed ? '#ef4444' : '#e2e8f0'} metalness={0.3} roughness={0.25} />
        </mesh>
        {/* Đèn hậu phanh */}
        <mesh position={[-0.78, 0.62, 0]}>
          <boxGeometry args={[0.05, 0.1, 0.2]} />
          <meshStandardMaterial
            color="#ef4444"
            emissive="#ef4444"
            emissiveIntensity={isBraking || isCrashed ? 3.2 : 0.6}
          />
        </mesh>
        {showCompactBadge && (
          <Html position={[0, 1.85, 0]} center distanceFactor={28}>
            <div
              style={{
                background: 'rgba(9, 13, 22, 0.88)',
                border: `1px solid ${bodyColor}`,
                color: '#f8fafc',
                padding: '2px 7px',
                borderRadius: 5,
                fontSize: 11,
                fontWeight: 600,
                whiteSpace: 'nowrap',
                pointerEvents: 'none',
              }}
            >
              #{veh.id} {veh.cls_label} • {speedLabel}
            </div>
          </Html>
        )}
      </group>
    );
  }

  // Ô tô con / SUV / Xe tải / Xe buýt
  const L = veh.length;
  const W = veh.width;
  const H = veh.height;
  const isHeavy = veh.cls === 'truck' || veh.cls === 'bus';
  const wheelR = isHeavy ? 0.46 : 0.34;
  const chassisH = isHeavy ? H * 0.68 : H * 0.48;
  const cabinL = isHeavy ? L * 0.26 : L * 0.54;
  const cabinOffset = isHeavy ? L * 0.34 : -L * 0.04;

  const wheelPositions: [number, number, number][] = [
    [L * 0.31, wheelR, W * 0.48],
    [L * 0.31, wheelR, -W * 0.48],
    [-L * 0.31, wheelR, W * 0.48],
    [-L * 0.31, wheelR, -W * 0.48],
  ];

  return (
    <group position={[posX, 0, posZ]} rotation={[0, rotY, 0]}>
      {/* 4 Bánh xe cao su + Mâm hợp kim */}
      {wheelPositions.map(([wx, wy, wz], idx) => (
        <group key={idx} position={[wx, wy, wz]} rotation={[Math.PI / 2, 0, 0]}>
          <mesh castShadow>
            <cylinderGeometry args={[wheelR, wheelR, 0.24, 20]} />
            <meshStandardMaterial color="#111827" roughness={0.9} />
          </mesh>
          <mesh>
            <cylinderGeometry args={[wheelR * 0.58, wheelR * 0.58, 0.25, 14]} />
            <meshStandardMaterial color="#94a3b8" metalness={0.75} roughness={0.25} />
          </mesh>
        </group>
      ))}

      {/* Thân dưới (Chassis) */}
      <mesh position={[0, wheelR * 0.75 + chassisH * 0.5, 0]} castShadow receiveShadow>
        <boxGeometry args={[L, chassisH, W]} />
        <meshStandardMaterial
          color={bodyColor}
          metalness={0.55}
          roughness={0.28}
          emissive={isHighlighted ? bodyColor : '#000000'}
          emissiveIntensity={isHighlighted ? 0.22 : 0}
        />
      </mesh>

      {/* Khoang Cabin Kính ( hoặc Thùng xe tải ) */}
      {isHeavy ? (
        <mesh position={[-L * 0.12, wheelR * 0.75 + H * 0.56, 0]} castShadow>
          <boxGeometry args={[L * 0.72, H * 0.52, W * 0.96]} />
          <meshStandardMaterial color={veh.cls === 'bus' ? '#0284c7' : '#475569'} metalness={0.3} roughness={0.45} />
        </mesh>
      ) : (
        <mesh position={[cabinOffset, wheelR * 0.75 + chassisH + H * 0.22, 0]} castShadow>
          <boxGeometry args={[cabinL, H * 0.44, W * 0.86]} />
          <meshStandardMaterial color="#1e293b" metalness={0.85} roughness={0.12} />
        </mesh>
      )}

      {/* Cặp Đèn pha LED phía trước */}
      {[-W * 0.34, W * 0.34].map((lz, i) => (
        <mesh key={i} position={[L * 0.505, wheelR + chassisH * 0.45, lz]}>
          <boxGeometry args={[0.06, 0.14, 0.26]} />
          <meshStandardMaterial color="#fef9c3" emissive="#fef08a" emissiveIntensity={1.8} />
        </mesh>
      ))}

      {/* Cặp Đèn hậu & Đèn phanh đỏ tự sáng mạnh khi giảm tốc hoặc tai nạn */}
      {[-W * 0.34, W * 0.34].map((lz, i) => (
        <mesh key={i} position={[-L * 0.505, wheelR + chassisH * 0.48, lz]}>
          <boxGeometry args={[0.06, 0.15, 0.3]} />
          <meshStandardMaterial
            color="#ef4444"
            emissive="#ef4444"
            emissiveIntensity={isBraking || isCrashed ? 3.8 : 0.65}
          />
        </mesh>
      ))}

      {/* Đèn cảnh báo nguy hiểm trên nóc nếu xe ở trạng thái Hậu Tai Nạn */}
      {isCrashed && (
        <mesh position={[0, H + 0.18, 0]}>
          <sphereGeometry args={[0.16, 14, 14]} />
          <meshStandardMaterial color="#f97316" emissive="#ef4444" emissiveIntensity={3.5} />
        </mesh>
      )}

      {showCompactBadge && (
        <Html position={[0, H + 0.65 + badgeElevationOffset, 0]} center distanceFactor={30}>
          <div
            style={{
              background: isCrashed ? 'rgba(127, 29, 29, 0.92)' : 'rgba(9, 13, 22, 0.88)',
              border: `1px solid ${bodyColor}`,
              color: '#f8fafc',
              padding: '2px 7px',
              borderRadius: 5,
              fontSize: 10.5,
              fontWeight: 600,
              whiteSpace: 'nowrap',
              pointerEvents: 'none',
              boxShadow: '0 2px 8px rgba(0,0,0,0.45)',
            }}
          >
            #{veh.id} {veh.cls_label} • {speedLabel}
          </div>
        </Html>
      )}
    </group>
  );
};

/**
 * Mô hình Bản sao Phản thực tế "What-If" (Bóng mờ Hologram Xanh Ngọc + Vạch dừng an toàn).
 */
export const GhostWhatIfVehicle3D: React.FC<{
  x: number;
  y: number;
  heading: number;
  speedKmh: number;
  avoided: boolean;
}> = ({ x, y, heading, speedKmh, avoided }) => {
  return (
    <group position={[x, 0, -y]} rotation={[0, heading, 0]}>
      <mesh position={[0, 0.68, 0]}>
        <boxGeometry args={[4.55, 1.32, 1.8]} />
        <meshStandardMaterial
          color="#06b6d4"
          emissive="#22d3ee"
          emissiveIntensity={0.45}
          transparent
          opacity={0.32}
        />
      </mesh>
      <lineSegments position={[0, 0.68, 0]}>
        <edgesGeometry args={[new THREE.BoxGeometry(4.56, 1.34, 1.82)]} />
        <lineBasicMaterial color="#22d3ee" />
      </lineSegments>
      <Html position={[0, 1.95, 0]} center distanceFactor={30}>
        <div
          style={{
            background: 'rgba(8, 51, 68, 0.92)',
            border: '1px solid #22d3ee',
            color: '#a5f3fc',
            padding: '2px 7px',
            borderRadius: 5,
            fontSize: 10.5,
            fontWeight: 600,
            whiteSpace: 'nowrap',
            pointerEvents: 'none',
          }}
        >
          What-If: {Math.round(speedKmh)} km/h ({avoided ? 'An toàn' : 'Giảm nhẹ'})
        </div>
      </Html>
    </group>
  );
};

import * as THREE from 'three';
