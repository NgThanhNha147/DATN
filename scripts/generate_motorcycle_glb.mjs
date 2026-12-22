import { writeFile } from 'node:fs/promises';
import path from 'node:path';
import * as THREE from '../web_ui/node_modules/three/build/three.module.js';
import { GLTFExporter } from '../web_ui/node_modules/three/examples/jsm/exporters/GLTFExporter.js';

if (typeof globalThis.FileReader === 'undefined') {
  globalThis.FileReader = class FileReader {
    readAsArrayBuffer(blob) {
      blob.arrayBuffer().then((value) => {
        this.result = value;
        this.onloadend?.();
      });
    }

    readAsDataURL(blob) {
      blob.arrayBuffer().then((value) => {
        this.result = `data:${blob.type};base64,${Buffer.from(value).toString('base64')}`;
        this.onloadend?.();
      });
    }
  };
}

const root = new THREE.Group();
root.name = 'motorcycle';

const materials = {
  paint: new THREE.MeshStandardMaterial({ name: 'bodyPaint', color: '#e24a3b', metalness: 0.35, roughness: 0.38 }),
  dark: new THREE.MeshStandardMaterial({ name: 'darkMetal', color: '#172033', metalness: 0.7, roughness: 0.3 }),
  tire: new THREE.MeshStandardMaterial({ name: 'tire', color: '#111318', roughness: 0.95 }),
  chrome: new THREE.MeshStandardMaterial({ name: 'chrome', color: '#cbd5e1', metalness: 0.95, roughness: 0.14 }),
  seat: new THREE.MeshStandardMaterial({ name: 'seat', color: '#15191f', roughness: 0.78 }),
  light: new THREE.MeshStandardMaterial({ name: 'headlight', color: '#fff7cc', emissive: '#ffd86b', emissiveIntensity: 0.9 }),
};

function addMesh(name, geometry, material, position, rotation = [0, 0, 0], scale = [1, 1, 1]) {
  const mesh = new THREE.Mesh(geometry, material);
  mesh.name = name;
  mesh.position.set(...position);
  mesh.rotation.set(...rotation);
  mesh.scale.set(...scale);
  root.add(mesh);
  return mesh;
}

function addTube(name, from, to, radius, material) {
  const start = new THREE.Vector3(...from);
  const end = new THREE.Vector3(...to);
  const direction = end.clone().sub(start);
  const mesh = addMesh(
    name,
    new THREE.CylinderGeometry(radius, radius, direction.length(), 12),
    material,
    start.clone().add(end).multiplyScalar(0.5).toArray(),
  );
  mesh.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), direction.normalize());
}

for (const [name, x] of [['front', 0.72], ['rear', -0.67]]) {
  addMesh(`${name}Tire`, new THREE.TorusGeometry(0.31, 0.065, 12, 28), materials.tire, [x, 0.34, 0]);
  addMesh(`${name}Hub`, new THREE.CylinderGeometry(0.105, 0.105, 0.17, 20), materials.chrome, [x, 0.34, 0], [Math.PI / 2, 0, 0]);
}

addTube('lowerFrame', [-0.5, 0.43, 0], [0.32, 0.43, 0], 0.045, materials.paint);
addTube('upperFrame', [-0.35, 0.78, 0], [0.34, 0.48, 0], 0.04, materials.paint);
addTube('rearFrame', [-0.52, 0.43, 0], [-0.27, 0.82, 0], 0.04, materials.paint);
addTube('frontForkA', [0.7, 0.35, -0.08], [0.48, 0.92, -0.08], 0.032, materials.chrome);
addTube('frontForkB', [0.7, 0.35, 0.08], [0.48, 0.92, 0.08], 0.032, materials.chrome);
addTube('handlebar', [0.46, 0.94, -0.25], [0.46, 0.94, 0.25], 0.025, materials.dark);
addTube('swingArmA', [-0.62, 0.35, -0.08], [-0.25, 0.48, -0.08], 0.035, materials.dark);
addTube('swingArmB', [-0.62, 0.35, 0.08], [-0.25, 0.48, 0.08], 0.035, materials.dark);

addMesh('engine', new THREE.CylinderGeometry(0.2, 0.22, 0.32, 16), materials.dark, [-0.03, 0.47, 0], [Math.PI / 2, 0, 0]);
addMesh('fuelTank', new THREE.SphereGeometry(0.3, 24, 14), materials.paint, [0.18, 0.72, 0], [0, 0, 0], [1.25, 0.72, 0.72]);
addMesh('seat', new THREE.BoxGeometry(0.48, 0.1, 0.3), materials.seat, [-0.33, 0.78, 0], [0, 0, 0.06]);
addMesh('tail', new THREE.BoxGeometry(0.25, 0.12, 0.26), materials.paint, [-0.61, 0.7, 0], [0, 0, -0.12]);
addMesh('headlight', new THREE.SphereGeometry(0.11, 18, 12), materials.light, [0.58, 0.85, 0], [0, 0, 0], [0.6, 1, 1]);
addTube('exhaust', [-0.42, 0.39, -0.19], [0.28, 0.36, -0.19], 0.035, materials.chrome);

root.updateMatrixWorld(true);
const exporter = new GLTFExporter();
const arrayBuffer = await exporter.parseAsync(root, {
  binary: true,
  onlyVisible: true,
  trs: false,
});

const output = path.resolve('web_ui/public/models/vehicles/motorcycle.glb');
await writeFile(output, Buffer.from(arrayBuffer));
process.stdout.write(`${output}\n`);
