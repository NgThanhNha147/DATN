import * as THREE from 'three';
import { VehicleFrameState } from '../types';

export type VehicleClass = VehicleFrameState['cls'];

export interface VehicleAssetDefinition {
  url: string;
  sourceSize: [length: number, height: number, width: number];
  sourceMinY: number;
  forwardAxis: '+x' | '+z' | '-z';
  paintMaterials: string[];
  sourceLabel: string;
}

export const VEHICLE_ASSETS: Record<VehicleClass, VehicleAssetDefinition> = {
  car: {
    url: '/models/vehicles/sedan.glb',
    sourceSize: [0.924, 0.3758, 0.48],
    sourceMinY: 0.00416,
    forwardAxis: '-z',
    paintMaterials: ['vermelho'],
    sourceLabel: 'Kit Cidade Lowpoly - carro',
  },
  suv: {
    url: '/models/vehicles/suv.glb',
    sourceSize: [5.5, 2.425, 2.64],
    sourceMinY: -0.4,
    forwardAxis: '+z',
    paintMaterials: ['Carroceria', 'Pintura', 'Secundaria'],
    sourceLabel: 'Scitizia Frota 64 - Boqueirao',
  },
  truck: {
    url: '/models/vehicles/truck.glb',
    sourceSize: [1.433, 0.6256, 0.56],
    sourceMinY: 0.0044,
    forwardAxis: '-z',
    paintMaterials: ['telhado_azul'],
    sourceLabel: 'Kit Cidade Lowpoly - caminhao',
  },
  bus: {
    url: '/models/vehicles/bus.glb',
    sourceSize: [1.825, 0.6551, 0.56],
    sourceMinY: 0.0049,
    forwardAxis: '-z',
    paintMaterials: ['parede'],
    sourceLabel: 'Kit Cidade Lowpoly - onibus',
  },
  motorcycle: {
    url: '/models/vehicles/motorcycle.glb',
    sourceSize: [2.14, 1.0, 0.55],
    sourceMinY: -0.035,
    forwardAxis: '+x',
    paintMaterials: ['bodyPaint'],
    sourceLabel: 'DATN2026 self-authored motorcycle proxy',
  },
};

export const GHOST_MATERIAL = new THREE.MeshStandardMaterial({
  color: '#06b6d4',
  emissive: '#22d3ee',
  emissiveIntensity: 0.45,
  transparent: true,
  opacity: 0.32,
  depthWrite: false,
});
