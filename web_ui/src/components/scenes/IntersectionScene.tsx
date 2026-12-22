import React from 'react';
import { Line } from '@react-three/drei';
import { SceneProfile } from '../../types';

export const IntersectionScene: React.FC<{ profile: SceneProfile; origin?: [number, number] }> = ({ profile, origin = [0, 0] }) => {
  const width = (profile.lane_count ?? 2) * (profile.lane_width_m ?? 3.5) * 2;
  return <group position={[origin[0], 0, -origin[1]]}>
    <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.01, 0]} receiveShadow><planeGeometry args={[100, width]} /><meshStandardMaterial color="#202630" roughness={0.94} /></mesh>
    <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.005, 0]} receiveShadow><planeGeometry args={[width, 100]} /><meshStandardMaterial color="#202630" roughness={0.94} /></mesh>
    <Line points={[[-48, 0.02, 0], [-width / 2, 0.02, 0]]} color="#eab308" />
    <Line points={[[width / 2, 0.02, 0], [48, 0.02, 0]]} color="#eab308" />
    {profile.has_crosswalk && [-width / 2 - 1.2, width / 2 + 1.2].map((p) => Array.from({ length: 7 }, (_, i) => <mesh key={`${p}-${i}`} position={[p, 0.015, (i - 3) * 1.1]} rotation={[-Math.PI / 2, 0, 0]}><planeGeometry args={[1.4, 0.55]} /><meshBasicMaterial color="#dbe4ea" /></mesh>))}
  </group>;
};
