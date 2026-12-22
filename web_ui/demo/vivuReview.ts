import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

type Box = [x: number, y: number, width: number, height: number];
type Sample = { frame: number; box: Box };
type Review = { fps: number; frame: number; region: Box; tracks: Record<string, Sample[]> };

const video = document.querySelector<HTMLVideoElement>('#video')!;
const overlay = document.querySelector<HTMLCanvasElement>('#overlay')!;
const replay = document.querySelector<HTMLButtonElement>('#replay')!;
const impact = document.querySelector<HTMLButtonElement>('#impact')!;
const time = document.querySelector<HTMLOutputElement>('#time')!;
const status = document.querySelector<HTMLParagraphElement>('#status')!;
const sceneHost = document.querySelector<HTMLDivElement>('#scene')!;
const vehicles = [
  { id: '1', name: 'Xe từ bên phải', color: '#7adbd6', heading: Math.PI - 0.2 },
  { id: '2', name: 'Xe từ bên trái', color: '#f3ba71', heading: 0.23 },
];
const coordinateScale = 38;

function sampleBox(samples: Sample[], frame: number): Box | undefined {
  const after = samples.findIndex((sample) => sample.frame >= frame);
  if (after === -1) return undefined;
  const next = samples[after];
  if (next.frame === frame) return next.box;
  const previous = samples[after - 1];
  if (!previous || next.frame - previous.frame > 8) return undefined;
  const fraction = (frame - previous.frame) / (next.frame - previous.frame);
  return previous.box.map((value, index) => value + (next.box[index] - value) * fraction) as Box;
}

async function buildScene(review: Review) {
  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.75));
  renderer.domElement.setAttribute('aria-label', 'Minh họa 3D của hai xe tại khung tham chiếu');
  sceneHost.append(renderer.domElement);

  const scene = new THREE.Scene();
  scene.background = new THREE.Color('#152225');
  const camera = new THREE.PerspectiveCamera(42, 1, 0.1, 150);
  camera.position.set(12, 19, 24);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;
  controls.minDistance = 10;
  controls.maxDistance = 64;
  controls.maxPolarAngle = Math.PI / 2 - 0.08;
  controls.update();

  const observer = new ResizeObserver(() => {
    const { clientWidth, clientHeight } = sceneHost;
    if (clientHeight < 1) return;
    renderer.setSize(clientWidth, clientHeight, false);
    camera.aspect = clientWidth / clientHeight;
    camera.updateProjectionMatrix();
  });
  observer.observe(sceneHost);

  const light = new THREE.DirectionalLight('#fff3dd', 2.2);
  light.position.set(-8, 15, 8);
  scene.add(light, new THREE.HemisphereLight('#e1f6ff', '#4a473c', 2), new THREE.GridHelper(36, 18, '#57686c', '#354345'));

  const point = new THREE.Mesh(
    new THREE.RingGeometry(0.55, 0.73, 40),
    new THREE.MeshBasicMaterial({ color: '#f7e092', side: THREE.DoubleSide }),
  );
  point.rotation.x = -Math.PI / 2;
  point.position.y = 0.09;
  scene.add(point);
  const originX = review.region[0] + review.region[2] / 2;
  const originY = review.region[1] + review.region[3] / 2;
  const position = ([x, y, width, height]: Box) => new THREE.Vector3(
    (x + width / 2 - originX) / coordinateScale, 0, (y + height / 2 - originY) / coordinateScale,
  );

  const sedan = (await new GLTFLoader().loadAsync('/models/vehicles/sedan.glb')).scene;
  const normalized = new THREE.Group();
  sedan.rotation.y = -Math.PI / 2;
  normalized.add(sedan);
  const bounds = new THREE.Box3().setFromObject(normalized);
  const center = bounds.getCenter(new THREE.Vector3());
  const size = bounds.getSize(new THREE.Vector3());
  sedan.position.set(-center.x, -bounds.min.y, -center.z);
  const actors = vehicles.map((vehicle) => {
    const mesh = new THREE.Group();
    mesh.rotation.y = vehicle.heading;
    mesh.add(normalized.clone());
    const geometry = new THREE.BufferGeometry().setFromPoints(
      review.tracks[vehicle.id].filter(({ frame }) => frame <= review.frame).map(({ box }) => position(box).setY(0.06)),
    );
    scene.add(mesh, new THREE.Line(geometry, new THREE.LineBasicMaterial({ color: vehicle.color })));
    return mesh;
  });
  return (boxes: (Box | undefined)[], showContact: boolean) => {
    point.visible = showContact;
    actors.forEach((actor, index) => {
      const box = boxes[index];
      actor.visible = Boolean(box);
      if (!box) return;
      actor.position.copy(position(box));
      actor.scale.set(box[2] / coordinateScale / size.x, 1.6 / size.y, 2.2 / size.z);
    });
    controls.update();
    renderer.render(scene, camera);
  };
}

async function run() {
  const response = await fetch('./review.json');
  if (!response.ok) throw new Error('Không đọc được nhãn VIVU.');
  const review = await response.json() as Review;
  const reference = review.frame / review.fps;
  const start = 233 / review.fps;
  const end = 268 / review.fps;
  const context = overlay.getContext('2d')!;
  let replaying = false;
  let drawScene: Awaited<ReturnType<typeof buildScene>> | undefined;
  buildScene(review).then((draw) => { drawScene = draw; }).catch(() => {
    sceneHost.textContent = 'Không mở được cảnh 3D trên trình duyệt này. Video và khung tham chiếu vẫn ở bên cạnh.';
  });

  const seekReference = () => {
    replaying = false;
    video.pause();
    video.currentTime = reference;
  };
  const setReady = () => {
    impact.disabled = replay.disabled = false;
    seekReference();
  };
  if (video.readyState >= 1) setReady();
  else video.addEventListener('loadedmetadata', setReady, { once: true });
  video.addEventListener('error', () => {
    status.textContent = 'Không tải được clip VIVU. Hãy mở video trong tab Giám sát.';
  });
  impact.addEventListener('click', seekReference);
  replay.addEventListener('click', () => {
    replaying = true;
    video.playbackRate = 0.5;
    video.currentTime = start;
    void video.play().catch(() => { replaying = false; });
  });

  function render() {
    if (replaying && video.currentTime >= end) {
      replaying = false;
      video.pause();
    }
    const currentFrame = Math.round(video.currentTime * review.fps);
    const boxes = vehicles.map(({ id }) => sampleBox(review.tracks[id], currentFrame));
    const showContact = Math.abs(currentFrame - review.frame) <= 2;
    context.clearRect(0, 0, overlay.width, overlay.height);
    boxes.forEach((box, index) => {
      if (!box) return;
      context.strokeStyle = vehicles[index].color;
      context.lineWidth = 2.5;
      context.strokeRect(...box);
      context.font = 'bold 15px Segoe UI, sans-serif';
      const labelWidth = context.measureText(vehicles[index].name).width + 12;
      const labelTop = Math.max(0, box[1] - 23);
      context.fillStyle = '#0f191be8';
      context.fillRect(box[0], labelTop, labelWidth, 21);
      context.fillStyle = vehicles[index].color;
      context.fillText(vehicles[index].name, box[0] + 6, labelTop + 15);
    });
    if (showContact) {
      context.strokeStyle = '#f7e092';
      context.lineWidth = 3;
      context.beginPath();
      context.ellipse(review.region[0] + review.region[2] / 2, review.region[1] + review.region[3] / 2, 17, 22, 0, 0, Math.PI * 2);
      context.stroke();
    }
    time.value = `${video.currentTime.toFixed(2).replace('.', ',')} giây`;
    drawScene?.(boxes, showContact);
    requestAnimationFrame(render);
  }
  requestAnimationFrame(render);
}

void run().catch((error: unknown) => {
  status.textContent = error instanceof Error ? error.message : 'Không mở được dữ liệu demo.';
});
