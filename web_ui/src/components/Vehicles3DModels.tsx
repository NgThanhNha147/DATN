import React, { useEffect, useMemo, useRef } from 'react';
import { Html, useGLTF } from '@react-three/drei';
import { useFrame } from '@react-three/fiber';
import * as THREE from 'three';
import { VehicleFrameState } from '../types';
import { GHOST_MATERIAL, VEHICLE_ASSETS, VehicleAssetDefinition } from './VehicleAssetRegistry';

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

function assetTransform(asset: VehicleAssetDefinition, length: number, height: number, width: number) {
  const [sourceLength, sourceHeight, sourceWidth] = asset.sourceSize;
  const scaleY = height / sourceHeight;
  if (asset.forwardAxis === '+x') {
    return {
      rotationY: 0,
      scale: [length / sourceLength, scaleY, width / sourceWidth] as [number, number, number],
      offsetY: -asset.sourceMinY * scaleY,
    };
  }
  return {
    rotationY: asset.forwardAxis === '+z' ? Math.PI / 2 : -Math.PI / 2,
    scale: [width / sourceWidth, scaleY, length / sourceLength] as [number, number, number],
    offsetY: -asset.sourceMinY * scaleY,
  };
}

function cloneVehicleScene(
  source: THREE.Group,
  asset: VehicleAssetDefinition,
  state: VehicleFrameState['fsm_state'],
  highlighted: boolean,
  confidenceAlpha: number,
) {
  const object = source.clone(true);
  const ownedMaterials: THREE.Material[] = [];
  const riskColor = state === 'SAFE' ? null : new THREE.Color(STATE_PALETTE[state] || STATE_PALETTE.SAFE);

  object.traverse((node) => {
    if (!(node instanceof THREE.Mesh)) return;
    node.castShadow = highlighted;
    node.receiveShadow = true;
    const sourceMaterials = Array.isArray(node.material) ? node.material : [node.material];
    const materials = sourceMaterials.map((sourceMaterial) => {
      const isPaint = asset.paintMaterials.includes(sourceMaterial.name);
      if (!isPaint && !riskColor && confidenceAlpha >= .999) return sourceMaterial;
      const material = sourceMaterial.clone();
      ownedMaterials.push(material);
      if (material instanceof THREE.MeshStandardMaterial) {
        if (riskColor && isPaint) material.color.lerp(riskColor, 0.72);
        if (highlighted) {
          material.emissive.set('#ef4444');
          material.emissiveIntensity = state === 'COLLISION' || state === 'POST_CRASH' ? 0.42 : 0.12;
        }
      }
      material.transparent = confidenceAlpha < .999;
      material.opacity = Math.min(material.opacity, confidenceAlpha);
      material.depthWrite = confidenceAlpha >= .75;
      return material;
    });
    node.material = Array.isArray(node.material) ? materials : materials[0];
  });
  return { object, ownedMaterials };
}

export const ArticulatedVehicle3D: React.FC<VehicleMeshProps> = ({
  veh,
  isHighlighted = false,
  showCompactBadge = false,
  badgeElevationOffset = 0,
}) => {
  const asset = VEHICLE_ASSETS[veh.cls];
  const color = STATE_PALETTE[veh.fsm_state] || STATE_PALETTE.SAFE;
  const gltf = useGLTF(asset.url);
  const groupRef = useRef<THREE.Group>(null);
  const confidenceAlpha = THREE.MathUtils.clamp(
    (veh.render_alpha ?? 1) * (.35 + .65 * (veh.detection_confidence ?? 1)),
    .25,
    1,
  );
  const { object: model, ownedMaterials } = useMemo(
    () => cloneVehicleScene(gltf.scene, asset, veh.fsm_state, isHighlighted, confidenceAlpha),
    [gltf.scene, asset, veh.fsm_state, isHighlighted, confidenceAlpha],
  );
  const transform = assetTransform(asset, veh.length, veh.height, veh.width);

  useEffect(() => () => ownedMaterials.forEach((material) => material.dispose()), [ownedMaterials]);
  useFrame((_, delta) => {
    const group = groupRef.current;
    if (!group) return;
    const blend = 1 - Math.exp(-delta * 18);
    group.position.x = THREE.MathUtils.lerp(group.position.x, veh.x, blend);
    group.position.z = THREE.MathUtils.lerp(group.position.z, -veh.y, blend);
    group.rotation.y += Math.atan2(
      Math.sin(veh.heading - group.rotation.y),
      Math.cos(veh.heading - group.rotation.y),
    ) * blend;
  });

  const speedLabel = veh.speed_mps == null ? '--' : `${Math.round(veh.speed_mps * 3.6)} km/h`;
  return (
    <group ref={groupRef} position={[veh.x, 0, -veh.y]} rotation={[0, veh.heading, 0]}>
      <primitive
        object={model}
        position={[0, transform.offsetY, 0]}
        rotation={[0, transform.rotationY, 0]}
        scale={transform.scale}
      />
      {isHighlighted && (
        <mesh position={[0, 0.025, 0]} rotation={[-Math.PI / 2, 0, 0]}>
          <ringGeometry args={[Math.max(0.75, veh.width * 0.52), Math.max(0.88, veh.width * 0.64), 32]} />
          <meshBasicMaterial color={color} transparent opacity={0.65} side={THREE.DoubleSide} />
        </mesh>
      )}
      {showCompactBadge && (
        <Html position={[0, veh.height + 0.65 + badgeElevationOffset, 0]} center distanceFactor={30}>
          <div style={{ background: 'rgba(9,13,22,.9)', border: `1px solid ${color}`, color: '#f8fafc', padding: '2px 7px', borderRadius: 5, fontSize: 10.5, fontWeight: 600, whiteSpace: 'nowrap', pointerEvents: 'none' }}>
            #{veh.id} {veh.cls_label} - {speedLabel}
          </div>
        </Html>
      )}
    </group>
  );
};

export const GhostWhatIfVehicle3D: React.FC<{
  x: number;
  y: number;
  heading: number;
  speedKmh: number;
  avoided: boolean;
}> = ({ x, y, heading, speedKmh, avoided }) => {
  const asset = VEHICLE_ASSETS.car;
  const gltf = useGLTF(asset.url);
  const groupRef = useRef<THREE.Group>(null);
  const model = useMemo(() => {
    const clone = gltf.scene.clone(true);
    clone.traverse((node) => {
      if (node instanceof THREE.Mesh) node.material = GHOST_MATERIAL;
    });
    return clone;
  }, [gltf.scene]);
  const transform = assetTransform(asset, 4.55, 1.5, 1.8);
  useFrame((_, delta) => {
    const group = groupRef.current;
    if (!group) return;
    const blend = 1 - Math.exp(-delta * 18);
    group.position.x = THREE.MathUtils.lerp(group.position.x, x, blend);
    group.position.z = THREE.MathUtils.lerp(group.position.z, -y, blend);
    group.rotation.y += Math.atan2(
      Math.sin(heading - group.rotation.y),
      Math.cos(heading - group.rotation.y),
    ) * blend;
  });
  return (
    <group ref={groupRef} position={[x, 0, -y]} rotation={[0, heading, 0]}>
      <primitive object={model} position={[0, transform.offsetY, 0]} rotation={[0, transform.rotationY, 0]} scale={transform.scale} />
      <Html position={[0, 1.95, 0]} center distanceFactor={30}>
        <div style={{ background: 'rgba(8,51,68,.92)', border: '1px solid #22d3ee', color: '#a5f3fc', padding: '2px 7px', borderRadius: 5, fontSize: 10.5, fontWeight: 600, whiteSpace: 'nowrap', pointerEvents: 'none' }}>
          What-If: {Math.round(speedKmh)} km/h ({avoided ? 'an toan' : 'giam nhe'})
        </div>
      </Html>
    </group>
  );
};

Object.values(VEHICLE_ASSETS).forEach((asset) => useGLTF.preload(asset.url));
