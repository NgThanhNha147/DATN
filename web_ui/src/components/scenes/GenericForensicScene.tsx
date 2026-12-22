import React from 'react';
import { Grid, Line, Text } from '@react-three/drei';

export const GenericForensicScene: React.FC = () => (
  <>
    <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.03, 0]} receiveShadow>
      <planeGeometry args={[120, 120]} />
      <meshStandardMaterial color="#111827" roughness={0.98} />
    </mesh>
    <Grid args={[110, 110]} cellSize={2} cellColor="#334155" sectionSize={10} sectionColor="#64748b" fadeDistance={90} />
    <Line points={[[0, .04, 0], [8, .04, 0]]} color="#ef4444" lineWidth={2} />
    <Line points={[[0, .04, 0], [0, .04, -8]]} color="#22c55e" lineWidth={2} />
    <Text position={[8.6, .08, 0]} rotation={[-Math.PI / 2, 0, 0]} fontSize={.55} color="#fecaca">+X</Text>
    <Text position={[0, .08, -8.6]} rotation={[-Math.PI / 2, 0, 0]} fontSize={.55} color="#bbf7d0">+Y</Text>
  </>
);
