import React from 'react';
import { Line } from '@react-three/drei';
import { SceneProfile } from '../../types';

export const HighwayScene: React.FC<{ profile: SceneProfile; origin?: [number, number] }> = ({ profile, origin = [0, 0] }) => {
  const lanes = Math.max(1, profile.lane_count ?? 3);
  const laneWidth = profile.lane_width_m ?? 3.5;
  const roadWidth = lanes * laneWidth * 2 + (profile.has_median ? 2.4 : 0.5);
  const offsets = Array.from({ length: lanes * 2 - 1 }, (_, index) => (index + 1 - lanes) * laneWidth);
  return <group position={[origin[0], 0, -origin[1]]}>
    <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.01, 0]} receiveShadow>
      <planeGeometry args={[roadWidth, 150]} /><meshStandardMaterial color="#202630" roughness={0.94} />
    </mesh>
    {offsets.map((x) => <Line key={x} points={[[x, 0.02, -72], [x, 0.02, 72]]} color={Math.abs(x) < 0.1 ? '#eab308' : '#e5e7eb'} dashed dashSize={3} gapSize={3} />)}
  </group>;
};
