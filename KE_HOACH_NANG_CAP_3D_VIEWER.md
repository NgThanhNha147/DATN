# Ke Hoach Nang Cap Trinh Dien Phap Y 2.5D/3D

* **Du an:** `DATN2026_ThanhNha`
* **Ngay lap:** 12/12/2026
* **Trang thai:** Da trien khai P0/P1, da do P2 depth feasibility; cac muc `[~]` la chu dong defer/khong ap dung.
* **Muc tieu:** Loai bo phan ENU/GIS khong can thiet, lam muot chuyen dong, thay model hinh hoc tho bang tai san GLB va trinh bay dung ban chat cua du lieu camera don.

Ky hieu: `[x]` da hoan thanh va co evidence; `[~]` defer/khong ap dung co ly do; `[ ]` dang cho gate cuoi.

---

## 1. Ket Luan Hien Trang

He thong hien tai chua tai tao hinh hoc 3D day du tu video. Luong du lieu dang chay la:

```text
Video
  -> YOLO11n 2D
  -> BoostTrack
  -> Hieu chuan pixel sang mat duong met
  -> Piecewise RTS
  -> Toa do x/y, huong va kich thuoc lop xe
  -> React Three Fiber/Three.js dat cac model thu cong len mat phang
```

Do do, ten goi trung thuc cua ban hien tai la **trinh dien phap y 2.5D tu quy dao camera don**, khong phai quet hoac khoi phuc mesh 3D hien truong.

### Van de da xac nhan

- [x] Da go ENU Map, `UrbanMapTwin`, MapLibre va deck.gl khoi runtime giao dien.
- [x] Da thay `setInterval` bang dong ho `requestAnimationFrame`/`performance.now()`.
- [x] Da noi suy vi tri, speed hien thi va goc ngan nhat giua hai mau.
- [x] Da bo `frameIdx` khoi camera rig va giu camera tu do khi timeline chay.
- [x] Da precompute vet quy dao bang `BufferGeometry` + `drawRange`.
- [x] Da tach scene `intersection`, `highway`, `generic_forensic` theo metadata.
- [x] Da thay model hop bang GLB co hinh dang tung lop phuong tien.
- [x] Da them on dinh heading theo dai toc do va yaw-rate gate theo lop xe.
- [x] Da co visual smoke, FPS/P95 gate va soak test rieng cho viewer.

---

## 2. Muc Tieu Sau Nang Cap

- [x] Giao dien Giam sat khong con tai MapLibre/deck.gl hay ENU overlay.
- [x] Viewer phap y chay on dinh toi thieu 30 FPS tren GTX 1650.
- [x] Xe chuyen dong lien tuc, khong nhay tung frame.
- [x] Camera tu do khong bi snap ve vi tri cu.
- [x] Camera bam xe chuyen dong co damping.
- [x] Model xe co hinh dang phu hop voi tung lop phuong tien.
- [x] Hien truong phu hop voi loai video: nut giao, cao toc hoac san khau phap y chung.
- [x] Khoang trong tracking khong bi noi suy thanh duong di gia.
- [x] Khong tai tao geometry va material moi o moi frame.
- [x] UI ghi ro gioi han camera don va nguon cua ty le met.

---

## 3. Kien Truc Muc Tieu

```text
Backend
  Video -> Detection -> Tracking -> Calibration -> RTS -> Render Tracks
                                                       |
Frontend                                               v
  Playback Clock -> Track Sampler -> Vehicle Actors -> 2.5D Forensic Scene
                                          |              |
                                          |              +-- Road Scene Profile
                                          +-- GLB Asset Registry
```

Moi render track can toi thieu:

```text
track_id
vehicle_class
timestamps[]
x_m[]
y_m[]
heading_rad[]
speed_mps[]
length_m, width_m, height_m
track_quality
position_std_m[]
```

---

## 4. Giai Doan 1 - Loai Bo ENU/GIS Khoi Giao Dien

### Cong viec

- [x] Xoa lazy import `UrbanMapTwin` trong `web_ui/src/App.tsx`.
- [x] Xoa o render `UrbanMapTwin` trong khong gian Giam sat.
- [x] Xoa class tam `vf-media-grid--video-only`.
- [x] Xoa `web_ui/src/components/UrbanMapTwin.tsx` neu khong con noi nao su dung.
- [x] Go `maplibre-gl` va cac package `@deck.gl/*` khong con duoc import.
- [x] Chay `npm install` de cap nhat `package-lock.json`.
- [x] Build frontend production.
- [x] Xac nhan giao dien Giam sat chi con video, su kien va timeline.
- [x] Cap nhat README, slide va tai lieu dang noi ENU/GIS con hoat dong.
- [x] Van giu toa do ENU trong backend de tinh toan vat ly.

### File du kien tac dong

- `web_ui/src/App.tsx`
- `web_ui/src/styles.css`
- `web_ui/src/components/UrbanMapTwin.tsx`
- `web_ui/package.json`
- `web_ui/package-lock.json`
- `README.md`
- `ARCHITECTURE_DEEP_DIVE.md`
- `KE_HOACH_PHAT_TRIEN_2026_2027.md`

### Dieu kien ket thuc

- [x] Khong con import `UrbanMapTwin`, MapLibre hoac deck.gl trong `web_ui/src`.
- [x] Network tab khong tai style/tiles ban do ngoai.
- [x] Khong con WebGL context ban do trong man Giam sat.
- [x] `npm run build` thanh cong.
- [x] API va du lieu ENU backend khong bi thay doi.

---

## 5. Giai Doan 2 - Playback Clock Va Noi Suy Chuyen Dong

### 5.1. Thay `setInterval`

- [x] Tach `playbackTimeSec` khoi `frameIdx`.
- [x] Dung `requestAnimationFrame` hoac `useFrame` lam dong ho phat.
- [x] Dung `performance.now()` hoac `delta` de tranh troi thoi gian.
- [x] Chi cap nhat React state cho slider va text o tan so thap hon, vi du 10 Hz.
- [x] Khong render lai toan bo Three.js scene 25-30 lan/giay chi de doi frame.
- [x] Ho tro play, pause, seek va tua ve dau.
- [x] Dung timestamp thuc thay vi gia dinh moi video co FPS tuyet doi on dinh.

### 5.2. Noi suy track

- [x] Tim hai mau truoc/sau `playbackTimeSec`.
- [x] Noi suy `x` va `y` bang linear interpolation.
- [x] Noi suy goc theo duong ngan nhat bang `atan2(sin(delta), cos(delta))`.
- [x] Noi suy speed chi de hien thi, khong ghi de ket qua backend.
- [x] Khong noi suy neu khoang mat track vuot nguong cho phep.
- [x] Fade hoac an xe khi track khong ton tai o thoi diem hien tai.
- [x] Khong teleport xe qua khoang mat dau dai.

### 5.3. Track sampler de xuat

```ts
type RenderSample = {
  visible: boolean;
  x: number;
  y: number;
  heading: number;
  speedMps: number | null;
  alpha: number;
};
```

- [x] Viet `sampleTrackAtTime(track, timeSec)`.
- [x] Viet `lerpAngle(a, b, alpha)`.
- [x] Viet unit test cho goc qua bien `-pi/pi`.
- [x] Viet unit test cho track gap.
- [x] Viet unit test cho thoi diem truoc frame dau va sau frame cuoi.

### File du kien tac dong

- `web_ui/src/App.tsx`
- `web_ui/src/components/ForensicScene3D.tsx`
- `web_ui/src/types.ts`
- `web_ui/src/lib/trackSampler.ts` (moi)
- `web_ui/src/lib/trackSampler.test.ts` (moi, neu bo sung test runner)

### Dieu kien ket thuc

- [x] Playback khong phu thuoc `setInterval` theo tung frame.
- [x] Xe chuyen dong lien tuc khi video 25-30 FPS.
- [x] Pause dung dung thoi diem.
- [x] Seek khong lam camera hoac xe rung.
- [~] Chua co phep do dong ho UI/3D chuyen dung de chung minh sai lech duoi 50 ms; state hien thi cap nhat 10 Hz, actor duoc damping trong `useFrame`.

---

## 6. Giai Doan 3 - Sua Camera Rig

### Camera co dinh

- [x] `free`, `cctv` va `bev` chi cap nhat khi preset hoac stream thay doi.
- [x] Xoa `frameIdx` khoi dependency cua camera co dinh.
- [x] Che do `free` khong tu dat lai camera khi timeline dang chay.
- [x] Luu vi tri camera tu do khi pause/play.

### Camera bam xe

- [x] `driver_a` va `driver_b` cap nhat trong `useFrame`.
- [x] Dung `lerp`/damping cho position va target.
- [x] Khong dat camera truc tiep theo diem tracking tho.
- [x] Khi mat track, giu camera trong thoi gian ngan roi chuyen ve overview.
- [x] Them preset `impact_overview` tap trung vao cap va cham.

### Dieu kien ket thuc

- [x] Xoay camera tu do khi dang play khong bi snap.
- [x] Camera bam xe khong rung theo tung frame.
- [x] Chuyen preset dung damping va khong gay chop khung hinh trong visual smoke.
- [x] Camera bam xe dat tren noc/phia sau theo chieu cao xe, khong nam ben trong model.

---

## 7. Giai Doan 4 - Thu Vien Model Xe GLB

### Cau truc tai san

```text
web_ui/public/models/vehicles/
  sedan.glb
  suv.glb
  truck.glb
  bus.glb
  motorcycle.glb
  MODEL_MANIFEST.md
```

### Yeu cau model

- [x] Moi model co giay phep ro rang, uu tien CC0.
- [x] Ghi tac gia, URL nguon va thay doi da thuc hien trong `MODEL_MANIFEST.md`.
- [x] Truc doc xe duoc chuan hoa sang `+X` tai asset registry.
- [x] Mat banh xe duoc chuan hoa cham gan `Y=0` tai runtime.
- [x] Tam model gan tam hinh hoc va duoc scale theo track.
- [~] Khong ep 10.000-40.000 triangles: asset 464-3.676 triangles cho ket qua du hinh dang va giu ~60 FPS tren GTX 1650.
- [x] Asset khong dung texture vuot 1K trong ban demo.
- [~] Khong can KTX2 vi asset hien tai rat nho va khong co texture lon.
- [~] Khong can Draco/Meshopt vi tong 5 GLB chi khoang 450 KB.
- [x] Kiem tra model tren trinh duyet truoc khi dua vao viewer.

### Asset registry

- [x] Tao `VehicleAssetRegistry.ts` map class sang GLB.
- [x] Dung `useGLTF.preload` de nap truoc model chinh.
- [x] Clone scene va chi clone/dispose paint material can doi mau.
- [x] Scale model theo `length`, `width`, `height` cua track.
- [x] Cho phep doi mau material theo trang thai an toan/rui ro.
- [x] Hai xe va cham dung GLB va duoc nhan bang ring/badge.
- [x] Xe nen dung model low-poly nhe; khong can instancing tai mat do demo hien tai.
- [x] What-If dung cung model sedan voi hologram material.

### Toi uu draw call

- [x] Dung chung geometry/material khi co the.
- [x] Khong tao `new THREE.BoxGeometry()` trong render.
- [x] Chi crash pair duoc `castShadow`.
- [x] Xe nen khong `castShadow`.
- [x] Xe nen khong tao nhan HTML.
- [x] Chi hien badge cua crash pair.

### File du kien tac dong

- `web_ui/src/components/Vehicles3DModels.tsx`
- `web_ui/src/components/VehicleActor.tsx` (moi)
- `web_ui/src/components/VehicleAssetRegistry.ts` (moi)
- `web_ui/public/models/vehicles/*` (moi)

### Dieu kien ket thuc

- [x] Khong con model xe chinh duoc ghep hoan toan tu cac khoi hop.
- [x] Car, SUV, truck, bus va motorcycle nhin khac nhau ro rang.
- [x] Scale model phu hop voi kich thuoc vat ly.
- [x] `useGLTF.preload` va visual smoke xac nhan tai lai trang khong gay loi asset.
- [x] Viewer van dat toi thieu 30 FPS tren case demo da do.

---

## 8. Giai Doan 5 - Scene Profile Theo Nguon Video

### Schema de xuat

```json
{
  "scene_profile": {
    "type": "highway",
    "lane_count": 3,
    "lane_width_m": 3.5,
    "has_intersection": false,
    "has_crosswalk": false,
    "scale_source": "assumed_lane_prior"
  }
}
```

### Profile `intersection`

- [x] Dung profile intersection cho CADP CAM01 va Zenodo khi metadata phu hop.
- [x] Hien thi hai nhanh duong theo profile toi gian.
- [x] Chi hien crosswalk neu `has_crosswalk=true`.
- [x] Khong tu hien den tin hieu khi metadata khong xac nhan.
- [x] Khong dung toa do dia danh Viet Nam gia trong scene.

### Profile `highway`

- [x] Dung profile highway cho PTZ423, I-35 va clip cao toc.
- [x] Mat duong theo so lan va be rong lan.
- [x] Dai phan cach chi mo rong khi `has_median=true`; khong tu them gore khong co metadata.
- [x] Khong hien thi via he, crosswalk hoac den giao thong.

### Profile `generic_forensic`

- [x] Mat phang toi gian.
- [x] Luoi met.
- [x] Moc toa do cuc bo `+X/+Y`.
- [x] Quy dao, xe, diem va cham, vet truot va What-If path duoc precompute/hien thi khi co du lieu.
- [x] Dung khi khong co du thong tin hinh hoc hien truong.

### Nhan trung thuc bat buoc

- [x] Hien thi: `Mo phong khong gian tu quy dao camera don; khong phai quet 3D hien truong.`
- [x] Neu dung prior 3,5 m: `Ty le met dua tren prior lan 3,5 m gia dinh, chua phai GCP khao sat.`
- [x] Neu calibration fail/cold-path khong accepted: khong mo viewer met/3D phap y.

### File du kien tac dong

- `data/streams_catalog.json`
- `src/perception/video_tracker.py`
- `web_ui/src/types.ts`
- `web_ui/src/components/ForensicScene3D.tsx`
- `web_ui/src/components/scenes/IntersectionScene.tsx` (moi)
- `web_ui/src/components/scenes/HighwayScene.tsx` (moi)
- `web_ui/src/components/scenes/GenericForensicScene.tsx` (moi)

### Dieu kien ket thuc

- [x] PTZ423 khong con hien thanh nut giao do thi.
- [x] CAM01 khong con dung scene cao toc.
- [x] Scene khong tu them cong trinh khong co trong du lieu.
- [x] UI ghi ro nguon scale va loai scene.

---

## 9. Giai Doan 6 - On Dinh Huong Xe

### Quy tac huong lai

- [x] Toc do tren 2 m/s: uu tien huong vector van toc da lam muot.
- [x] Toc do 0,5-2 m/s: tron huong van toc voi huong truoc do.
- [x] Toc do duoi 0,5 m/s: giu huong on dinh gan nhat.
- [x] Dung angle unwrap truoc khi lam muot.
- [x] Gioi han yaw rate theo lop xe trong trang thai binh thuong.
- [x] Mo rong yaw rate gate trong cua so va cham.
- [x] Khong lam phang goc quay hau va cham: gate duoc mo rong quanh impact split.
- [x] Khong dung YOLO-OBB vi artifact trial cho sai so huong lon.

### Tuy chon cho clip demo chinh

- [~] Chua them `heading_anchors`: demo hien tai dat yeu cau bang heading stabilization tu dong, tranh dua annotation thu cong vao runtime.
- [~] Khong ap dung vi `heading_anchors` khong duoc bat.
- [~] Khong ap dung vi `heading_anchors` khong duoc bat.
- [x] Khong dung anchor de tinh accuracy detector.

### File du kien tac dong

- `src/kinematics/piecewise_rts.py`
- `src/perception/video_tracker.py`
- `src/calibration/` hoac schema annotation moi
- `tests/test_track_quality.py`

### Dieu kien ket thuc

- [x] Xe dung yen khong xoay qua lai theo low-speed hold.
- [x] Xe chay thang duoc yaw-rate gate va actor damping.
- [x] Xe hau va cham giu gate rong quanh impact split.
- [x] Test angle wrap va low-speed heading vuot qua.

---

## 10. Giai Doan 7 - Toi Uu Vet Quy Dao Va Hieu Nang

### Vet quy dao

- [x] Precompute toan bo track geometry mot lan khi stream thay doi.
- [x] Dung `BufferGeometry` thay vi tao mang diem moi moi frame.
- [x] Dung `drawRange` de mo dan vet theo thoi gian.
- [x] Khong duyet tu frame 0 den frame hien tai moi lan render.
- [x] Precompute skid marks.
- [x] Precompute What-If path.

### Cau hinh Canvas

- [x] Gioi han DPR o `[1, 1.5]`.
- [x] Dung `powerPreference: high-performance`.
- [x] Shadow map dat 512 tren GTX 1650.
- [x] Chi giu mot directional shadow light.
- [x] Tat shadow cho scene decor va xe nen.
- [~] Chua can adaptive DPR: smoke dat ~60 FPS va P95 ~17 ms tai gate muc tieu.
- [x] Dispose geometry/material tu tao va doi stream 10 lan khong mat WebGL context.

### Performance gate

- [x] Do FPS tren `demo_cadp_ptz423`.
- [x] Do FPS rieng tren `demo_cadp_vivu_tbone`.
- [x] Do frame time trung binh va P95.
- [x] P95 frame time duoi 33 ms tai 1366x768.
- [x] Soak cuoi 5 phut dat 59,972 FPS, P95 16,8 ms; heap sau ep GC tang 1,89 MB va khong co xu huong tang lien tuc.
- [x] Doi stream 10 lan khong lam mat WebGL context.
- [x] Camera orbit van phan hoi khi timeline dang chay trong visual smoke.

---

## 11. Giai Doan 8 - Kiem Thu Va Tai Lieu

### Unit/integration test

- [x] Test noi suy vi tri.
- [x] Test noi suy goc qua bien `pi`.
- [x] Test track gap.
- [x] Test camera preset khong reset theo frame.
- [x] Test scene profile mapping qua API/catalog contract.
- [x] Test stream calibration fail khong mo viewer phap y qua cold-path/API contract.
- [x] Test asset registry co du model cho moi class.

### Visual test

- [x] Screenshot PTZ423 tai truoc va cham.
- [x] Screenshot PTZ423 tai impact.
- [x] Screenshot CAM01/VIVU ban dem tai impact.
- [x] Screenshot tai 1366x768.
- [x] Screenshot tai 1920x1080.
- [x] Xac nhan khong tran ngang; label chinh khong chong lap trong hai viewport.

### Tai lieu

- [x] Doi cach goi thanh `mo phong phap y 2.5D/3D tu quy dao` trong tai lieu demo chinh.
- [x] Cap nhat README.
- [x] Cap nhat slide bao ve.
- [x] Cap nhat thuyet minh.
- [x] Cap nhat architecture/luong thao tac chinh: bo MapLibre/deck.gl, doi viewer thanh mo phong 2.5D/3D; Rerun van la inspector rieng.
- [x] Ghi giay phep GLB trong `MODEL_MANIFEST.md`.
- [x] Cap nhat kich ban noi ro gioi han camera don.

### Dieu kien ket thuc

- [x] `npm run build` thanh cong.
- [x] Pytest lien quan frontend contract/API vuot qua.
- [x] Visual smoke vuot qua tren hai kich thuoc man hinh.
- [x] Performance smoke dat muc tieu FPS/P95; soak 5 phut duoc ghi rieng ben duoi sau khi hoan tat.
- [x] Tai lieu demo chinh khop voi ma dang chay.

---

## 12. Huong AI 3D Sau Nay - Khong Thuoc P0

### Depth estimation

- [x] Danh gia MiDaS Small (cung nhom depth tuong doi nhe) tren **mot** frame CCTV co dinh; artifact va gioi han tai `data/runs/monocular_depth_midas_small/result.json` va `data/runs/MONOCULAR_3D_FEASIBILITY.md`.
- [x] Chi dung depth de minh hoa/thu nghiem, khong chen vao tinh toan phap y.
- [x] Khong dung depth tuong doi de tuyen bo van toc met.
- [x] Da do latency va VRAM inference co lap tren GTX 1650; chua do decode, temporal consistency hoac chay dong thoi detector/tracker.
- [x] Da de xuat feature flag mac dinh tat: `ENABLE_EXPERIMENTAL_AI_3D=0`; **chua implement flag/model trong runtime**.

### Monocular 3D detection

- [x] Xac dinh KITTI/nuScenes/TUMTraf la cac nguon co calibration/nhan 3D khac muc do.
- [x] Danh gia domain gap giua KITTI/nuScenes/TUMTraf va CCTV cua de tai.
- [~] Chua chon monocular 3D detector de tich hop; moi chi gate depth nhe tren GPU 4 GB.
- [~] Chua fine-tune do chua co tap 3D camera-matched; khong huan luyen nang tren GTX 1650.
- [~] Chua co ground-truth 3D camera-matched de do depth/yaw/kich thuoc/toa do 3D.
- [x] Pipeline hien tai khong bi thay the khi chua co evidence tot hon baseline homography.

### Khong uu tien

- [~] NeRF tu camera CCTV co dinh mot goc.
- [~] 3D Gaussian Splatting cho canh co nhieu xe dong.
- [~] Sinh mesh xe bang generative AI trong pipeline realtime.
- [~] Them mo hinh 3D chi de tang so luong cong nghe trong bao cao.

---

## 13. Thu Tu Uu Tien De Xuat

### P0 - Bat buoc

- [x] Loai bo ENU/GIS.
- [x] Thay playback clock.
- [x] Noi suy vi tri va huong.
- [x] Sua camera reset.
- [x] Precompute quy dao.
- [x] Them nhan trung thuc ve 2.5D va prior 3,5 m.

### P1 - Tang chat luong demo

- [x] GLB vehicle assets.
- [x] Scene profile highway/intersection/generic.
- [x] Toi uu shadow, DPR va draw calls.
- [x] Visual smoke va performance measurement.

### P2 - Nghien cuu sau

- [x] Depth estimation feasibility/latency co lap tren GTX 1650; feature flag moi la de xuat mac dinh tat, chua tich hop runtime.
- [~] Monocular 3D detection de lai cho nghien cuu co ground-truth camera-matched.
- [~] Fine-tune tren dataset 3D co calibration de lai cho GPU va du lieu phu hop.

---

## 14. Uoc Luong Thuc Hien

| Goi cong viec | Uoc luong |
| --- | ---: |
| Loai bo ENU/GIS va cap nhat package | 0,5 ngay |
| Playback clock, interpolation va camera | 1-2 ngay |
| GLB asset registry va vehicle actors | 1-2 ngay |
| Scene profile | 1-2 ngay |
| Heading stabilization | 0,5-1 ngay |
| Performance, visual test va tai lieu | 1 ngay |
| **Tong du kien** | **5-8 ngay lam viec** |

Uoc luong tren khong bao gom nghien cuu hoac fine-tune mo hinh monocular 3D.

---

## 15. Definition Of Done

Viewer chi duoc coi la hoan thanh khi:

- [x] Khong con tai nguyen ENU/GIS thua trong runtime.
- [x] Chuyen dong xe lien tuc va khong teleport qua track gap.
- [x] Camera khong rung hoac reset ngoai y muon.
- [x] Scene phu hop voi loai video.
- [x] Model xe khong con la cac khoi hop tho o che do demo chinh.
- [x] FPS va frame time dat gate tren GTX 1650.
- [x] Soak 5 phut khong mat WebGL context; 10 lan doi stream deu co canvas san sang va khong thay xu huong ro ri heap lien tuc.
- [x] Moi asset co nguon va giay phep.
- [x] UI va tai lieu goi dung ban chat 2.5D/camera don.
- [x] Khong dung output minh hoa de dua ra tuyen bo phap ly hoac accuracy khong co ground-truth.

---

## 16. Quyet Dinh Can Chot Truoc Khi Trien Khai

- [x] Chap nhan bo hoan toan ENU/GIS khoi giao dien (theo yeu cau nguoi dung).
- [x] Doi cach goi thanh `Mo phong phap y 2.5D tu quy dao camera don`.
- [x] Uu tien do muot va tinh trung thuc truoc AI 3D moi.
- [x] Su dung GLB co giay phep thay model khoi hinh hoc.
- [x] Su dung ba scene profile ban dau: intersection, highway, generic forensic.
- [x] Depth/Monocular 3D la P2; depth chi danh gia feasibility, khong chen vao pipeline chinh.

---

## 17. Bang Chung Nghiem Thu Hoan Thanh

- [x] PTZ423 smoke sau build cuoi: 59,912 FPS, frame trung binh 16,667 ms, P95 16,8 ms.
- [x] VIVU/CAM01 smoke sau build cuoi: 59,825 FPS, frame trung binh 16,760 ms, P95 16,8 ms.
- [x] Soak PTZ423 5 phut sau toan bo sua doi: 59,972 FPS, P95 16,8 ms, frame lon nhat 33,5 ms.
- [x] Heap sau ep GC cua pha animation tang 1,89 MB; cac mau heap sau dinh GC dao dong quanh 64-69 MB, khong tang lien tuc.
- [x] 10/10 lan doi giua PTZ423 va VIVU giu canvas san sang, khong mat WebGL context.
- [x] Bao cao soak: `data/runs/viewer_3d_smoke/demo_cadp_ptz423_viewer_3d_soak_5min.json`.
- [x] Giam sat runtime: 1 video, 0 canvas ban do, 0 request MapLibre/deck.gl/tiles; khong tran ngang.
- [x] Visual layout: nhan trung thuc, nut moc thoi gian, camera selector va impact label khong chong lap o 1366x768/1920x1080.
- [x] Orbit camera khi playback chay: timeline 0,43 -> 0,86 s va camera thay doi 56,58 don vi trong smoke cuoi.
- [x] Camera `driver_a`: 96 mau trong khi timeline 18,99 -> 20,57 s; P95 buoc camera 1,30, buoc lon nhat 3,37, khong teleport.
- [x] Frontend build production thanh cong; 9/9 test Node, 14/14 test Python lien quan va toan bo 72/72 pytest vuot qua.
- [x] MiDaS Small tren GTX 1650, 30 mau sau 5 warmup tren mot frame 960x540: trung binh 20,335 ms, P95 23,946 ms, nghich dao latency 49,177 FPS, CUDA peak allocated/reserved 118,67/160 MiB. Day la inference co lap, **khong phai FPS video/E2E**, khong co accuracy ground-truth va chi duoc danh gia feasibility. Evidence: `data/runs/monocular_depth_midas_small/result.json`.
