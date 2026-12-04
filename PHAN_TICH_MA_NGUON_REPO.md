# Phân Tích Giải Phẫu Mã Nguồn Các Repository GitHub & Sơ Đồ Đấu Nối Dữ Liệu

* **Dự án:** `DATN2026_ThanhNha`
* **Mục đích tài liệu:** Khảo sát trực tiếp cây thư mục mã nguồn thực tế của các repository GitHub đã lựa chọn; xác định chính xác từng tệp tin (`.py`), lớp (`class`), hàm (`function`) cần trích xuất, những thành phần dư thừa cần loại bỏ, và quy chuẩn đấu nối dữ liệu (kiểu mảng, chiều tensor, đơn vị đo) giữa các mô-đun trên cấu hình mục tiêu (`GTX 1650 4GB VRAM`).

> [!NOTE]
> Tài liệu này mô tả **phương án khảo sát và tích hợp đề xuất**. Việc một repository xuất hiện trong tài liệu không đồng nghĩa lõi của repository đó đã được đưa vào pipeline hiện tại. Trạng thái triển khai thực tế và thứ tự tích hợp được theo dõi tại [`KE_HOACH_PHAT_TRIEN_2026_2027.md`](KE_HOACH_PHAT_TRIEN_2026_2027.md).

---

## 1. Chiến Lược Tích Hợp Mã Nguồn Mở: 3 Hình Thức Tiếp Nhận

Nếu sao chép nguyên bản (`git clone`) toàn bộ 7–8 kho mã nguồn nghiên cứu vào chung một thư mục, dự án sẽ lập tức gặp hiện tượng xung đột phiên bản thư viện, dư thừa hàng trăm tệp đánh giá benchmark (LaSOT, GOT-10k, MegaDepth) và giao diện cũ (PyQt, Plotly Dash, Docker React).

Do đó, hệ thống phân chia các kho mã nguồn thành **3 nhóm phương thức tích hợp**:

```mermaid
flowchart TD
    subgraph G1["NHÓM 1: Gọi Trực Tiếp Qua Thư Viện Chuẩn PyPI (Clean SDK)"]
        P1["ultralytics (YOLO26s-OBB / YOLO11s-OBB)"]
        P2["boxmot (BoostTrack OBB)"]
        P3["rerun-sdk (Rerun 3D Multimodal Studio)"]
    end

    subgraph G2["NHÓM 2: Trích Xuất Phẫu Thuật Lõi Toán Học (Surgical Extraction)"]
        S1["cvg/GeoCalib -> Chỉ lấy gói geocalib/ (~10 file), bỏ toàn bộ siclib/"]
        S2["duy-phamduc68/TrafficLab-3D -> Chỉ lấy g_projection.py, bỏ toàn bộ PyQt GUI"]
        S3["yangchris11/samurai -> Chỉ lấy lõi sam2_video_predictor + kalman_filter, bỏ lib/test/"]
        S4["LibSSM + SSMsOnPlane + EmergencyIndex -> Chỉ lấy hàm mảng NumPy 2D, bỏ vỏ bọc Pandas"]
    end

    subgraph G3["NHÓM 3: Chuyển Đổi Sang Đồ Thị Khả Vi PyTorch (Differentiable Porting)"]
        D1["joe-cormier/pycrash -> Chuyển công thức carpenter_momentum, sideswipe & tire sang torch.Tensor để tính đạo hàm ngược autograd"]
    end

    G1 --> CORE["Lõi Tích Hợp DATN2026_ThanhNha (Python 3.12, < 1.6GB VRAM / pha)"]
    G2 --> CORE
    G3 --> CORE
```

---

## 2. Giải Phẫu Chi Tiết Từng Repository Mã Nguồn

### 2.1. Tổ hợp Hiệu chuẩn Lai: `cvg/GeoCalib` + `duy-phamduc68/TrafficLab-3D`

#### A. Kho mã nguồn `cvg/GeoCalib` (Chế độ Tự hiệu chuẩn từ 1 khung hình)
* **Cấu trúc thực tế trên GitHub:**
  - `geocalib/`: Chứa lõi mạng dự đoán trường phối cảnh và bộ tối ưu hình học (`geocalib.py`, `camera.py`, `gravity.py`, `lm_optimizer.py`, `perspective_fields.py`, `extractor.py`).
  - `siclib/`: Chứa hàng chục tệp huấn luyện và chấm điểm trên tập dữ liệu toàn cảnh (`lamar2k.py`, `megadepth2k.py`, `create_dataset_from_pano.py`).
  - `gradio_app.py`, `geocalib/viz2d.py`: Giao diện thử nghiệm lẻ.
* **Phần giữ lại & Hàm gọi chính xác (KEEP):**
  - Chỉ giữ thư mục `geocalib/`.
  - Sử dụng lớp `GeoCalib` trong `geocalib/geocalib.py`:
    - `model = GeoCalib().to(device)`
    - `results = model.calibrate(image_tensor_chw, camera_model="pinhole")`
    - Trích xuất tiêu cự: `fx, fy = results["camera"].f[0, 0].item(), results["camera"].f[0, 1].item()` (từ `geocalib/camera.py`).
    - Trích xuất góc nghiêng cột đèn: `roll, pitch = results["gravity"].rp.unbind(-1)` (từ `geocalib/gravity.py`).
    - Trích xuất độ bất định để kiểm tra độ tin cậy: `results["pitch_uncertainty"]`, `results["focal_uncertainty"]` (từ bộ tối ưu Levenberg–Marquardt `geocalib/lm_optimizer.py`).
* **Phần loại bỏ hoàn toàn (DROP):**
  - Xóa bỏ toàn bộ thư mục `siclib/` (nặng, phụ thuộc nhiều thư viện xử lý ảnh panorama không dùng tới) và `gradio_app.py`.
* **Tinh chỉnh cho GTX 1650 (4GB VRAM):**
  - Chạy `model.calibrate()` đúng **1 lần duy nhất** trên ảnh nền tĩnh lúc mở video, lưu kết quả `(fx, fy, roll, pitch)` ra tệp cấu hình `.json`, sau đó hủy đối tượng `del model` và gọi `torch.cuda.empty_cache()` trước khi nạp `YOLO-OBB`.

#### B. Kho mã nguồn `duy-phamduc68/TrafficLab-3D` (Chế độ Khớp nối Bản đồ Vệ tinh & Khử Thị sai)
* **Cấu trúc thực tế trên GitHub:**
  - `trafficlab/projection/g_projection.py`: Tệp giá trị nhất của toàn bộ repo — cài đặt trọn vẹn toán học khử méo ống kính, phép chiếu Homography mặt đất và phép bù sai số thị sai theo chiều cao phương tiện!
  - `trafficlab/motion/kinematics.py`: Tính toán hướng di chuyển và vận tốc cơ bản.
  - `trafficlab/gui/`: Gần 20 tệp giao diện cửa sổ PyQt (`main_window.py`, `tab_calibration.py`, `homa_stage.py`, `pars_stage.py`...).
  - `trafficlab/visualization/`: Các hàm vẽ đè 2D truyền thống (`cctv_renderer.py`, `sat_renderer.py`).
* **Phần giữ lại & Hàm gọi chính xác (KEEP):**
  - Trích xuất trực tiếp lớp **`GProjection`** từ `trafficlab/projection/g_projection.py`:
    - `cctv_to_undistorted(u, v)` & `undistorted_to_flat_sat(u_u, v_u)`: Chuyển đổi điểm ảnh sang mặt phẳng tọa độ thực đã khử méo.
    - `parallax_correct_ground_to_real(apparent_sat_pt, h)`: Bù trừ độ văng thị sai do chiều cao `h` của đối tượng.
    - `get_ground_contact_from_box(rect, h_meters, ref_method="center_bottom_side", proj_method="down_h")`: Tìm điểm tiếp đất thực tế từ khung bao phương tiện.
    - `sat_floor_to_cctv_3d(sat_poly, obj_height_m)`: Chiếu ngược đa giác đế 3D dưới mặt đất lên lại ảnh CCTV để kiểm chứng trực quan xem hộp 3D có khít hoàn toàn với thân xe thật hay không!
* **Phần loại bỏ hoàn toàn (DROP):**
  - Bỏ toàn bộ `trafficlab/gui/` và `trafficlab/visualization/` (do toàn bộ phần nhìn 3D đã chuyển sang `Rerun Studio` hiện đại hơn rất nhiều).

---

### 2.2. Tổ hợp Phát hiện & Bám vết Nhanh (Hot-Path): `ultralytics` + `mikel-brostrom/boxmot`

* **Cấu trúc thực tế bên trong `mikel-brostrom/boxmot`:**
  - `boxmot/trackers/boosttrack/tracker.py` & `track.py`: Thuật toán `BoostTrack` / `BoostTrack++`.
  - `boxmot/trackers/common/box/geometry.py` & `association/boost.py`: Các hàm tính độ chồng lấp xoay (`Rotated IoU / GIoU`) và tăng cường điểm liên kết cho khung bao xoay OBB.
* **Phần giữ lại & Cơ chế Đấu nối Chính xác (KEEP):**
  - Đầu ra từ `Ultralytics YOLO-OBB`:
    - Gọi `res = yolo_model.predict(frame_bgr, conf=0.30, verbose=False)[0]`
    - Lấy tensor khung bao xoay `res.obb.xywhr` kích thước `[N, 5]` gồm `(cx, cy, w, h, angle_rad)`, ghép cột `res.obb.conf` `[N, 1]` và `res.obb.cls` `[N, 1]` tạo thành mảng NumPy `dets_obb` kích thước **`[N, 7]`** (`float64`).
  - Đưa thẳng vào `BoxMOT`:
    - Khởi tạo `tracker = BoostTrack(is_obb=True, reid_weights=None, device="cpu")` *(Lưu ý quan trọng: tắt mạng trích xuất ngoại hình ReID nặng hoặc dùng bản siêu nhẹ để chạy hoàn toàn trên CPU trong `1.5 ms`, dành trọn VRAM cho Detector!)*.
    - Gọi `tracks = tracker.update(dets_obb, frame_bgr)` $\rightarrow$ trả về ma trận kích thước **`[M, 9]`**:
      `[cx, cy, w, h, angle_rad, track_id, conf, cls_id, det_ind]`.
* **Phần loại bỏ (DROP):**
  - Không dùng các bộ bám vết phụ thuộc nặng vào mạng trích đặc trưng sâu ở mỗi frame (`StrongSORT`, `DeepOCSORT`) trên luồng nóng để giữ tốc độ `> 45 FPS` trên `GTX 1650`.

---

### 2.3. Bám vết Mặt nạ Khi Va chạm (Cold-Path): `yangchris11/samurai`

* **Cấu trúc thực tế trên GitHub:**
  - `sam2/sam2/sam2_video_predictor.py` & `sam2/sam2/modeling/sam2_base.py`: Lõi `SAM 2.1` đã được nhóm tác giả SAMURAI sửa đổi cơ chế chọn khung hình bộ nhớ (*Motion-Aware Memory Selection*).
  - `sam2/sam2/utils/kalman_filter.py`: Bộ lọc `KalmanFilter` nội bộ (`predict`, `gating_distance`, `compute_iou`) dùng để chấm điểm chuyển động cho các mặt nạ ứng viên, ngăn chặn mặt nạ nhảy sang xe bên cạnh khi hai xe che khuất nhau!
  - `scripts/demo.py`, `scripts/main_inference.py`: Kịch bản chạy thử đọc từ thư mục ảnh `.jpg` trên ổ cứng.
  - `lib/test/` (~28 tệp) và `sam2/demo/` (Frontend/Backend Docker): Bộ công cụ chấm điểm học thuật trên tập LaSOT, GOT-10k, VOT và web demo.
* **Phần giữ lại & Hàm gọi chính xác (KEEP):**
  - Giữ gói `sam2/sam2/` (đặc biệt là `build_sam2_video_predictor`, `sam2_video_predictor.py` và `utils/kalman_filter.py`) cùng trọng số nhẹ nhất **`sam2.1_hiera_tiny.pt`** (~150 MB).
* **Phần loại bỏ hoàn toàn (DROP):**
  - Xóa sạch toàn bộ `lib/test/` và `sam2/demo/`.
* **Điểm bắt buộc viết lại (Critical Engineering Patch):**
  - Trong `scripts/demo.py` gốc của tác giả, hàm `prepare_frames_or_path(video_path)` bắt buộc đọc video hoặc danh sách tệp `.jpg` lưu trên đĩa cứng và chỉ nhận **1 khung bao mục tiêu duy nhất** từ tệp `.txt`.
  - Trong hệ thống của đề tài, ta viết một hàm nạp trực tiếp **mảng `150 frames` vùng cắt ROI đang nằm sẵn trong RAM Ring-Buffer** vào `predictor.init_state()`, đồng thời gọi `predictor.add_new_points_or_box()` cho **cả 2 phương tiện xung đột (`obj_id = track_id_A`, `obj_id = track_id_B`)** tại frame đầu cửa sổ lùi $t_0 - 2.5\text{s}$. Nhờ đó tốc độ chạy nhanh gấp 3 lần (không đọc/ghi ổ cứng) và tách bạch hoàn hảo 2 mặt nạ nhị phân `mask_A`, `mask_B` ngay giữa điểm va chạm!

---

### 2.4. Tổ hợp Phân tích Nguy hiểm (SSMs): `LibSSM` + `SSMsOnPlane` + `EmergencyIndex`

> [!NOTE]
> **Phát hiện quan trọng khi kiểm tra trực tiếp mã nguồn GitHub:** Kho `ObliviateRickLin/LibSSM` thực tế trên nhánh chính chỉ phát hành duy nhất tệp `src/TTC.py` (chứa hàm va chạm hình chữ nhật xoay và tốc độ phóng đại góc nhìn *looming rate*), chưa có sẵn `PET` hay `ACT` dạng mảng Python. Do đó, việc kết hợp thêm kho **`Yiru-Jiao/SSMsOnPlane`** (có đầy đủ các hàm 2D vector hóa cực nhanh) giúp phân hệ này hoàn chỉnh 100% mà không phải tự viết lại hình học giao cắt.

* **Chi tiết các tệp & hàm trích xuất từ 3 repo (KEEP):**
  1. Từ **`ObliviateRickLin/LibSSM`** (`src/TTC.py`):
     - `calculate_rectangle_points(center, length, width, angle)`: Sinh tọa độ 4 đỉnh đa giác xoay của xe.
     - `calculate_T1(...)` & `calculate_loom_rates(...)`: Tính thời gian chạm hình chữ nhật xoay trực tiếp và tốc độ giãn nở góc nhìn.
  2. Từ **`Yiru-Jiao/SSMsOnPlane`** (`src/two_dimensional_ssms.py`, `src/longitudinal_ssms.py`, `src/geometry_utils.py`):
     - `TTC2D(samples, toreturn='values')`: Tính `2D-TTC` vector hóa cho toàn bộ cặp phương tiện trong khung hình cùng lúc.
     - `TAdv(samples, toreturn='values')` & `ACT(samples, toreturn='values')`: Tính *Time Advantage* (tiền thân thời gian thực của `PET` khi hai luồng xe cắt nhau tại ngã tư) và *Anticipated Collision Time* (có xét gia tốc và tốc độ xoay).
  3. Từ **`AutoChengh/EmergencyIndex`** (`Emergency_Index.py`):
     - Bộ hàm `compute_Pc` (điểm xung đột tiềm năng), `compute_TDM` (*Time to Depth Maximum*), `compute_MFD` (*Minimum Future Distance*) để suy ra chỉ số khẩn cấp đa góc **`EI`**.
* **Phần loại bỏ & Tối ưu (DROP & ADAPT):**
  - Bỏ lớp vỏ khởi tạo bảng `pandas.DataFrame` ở mỗi khung hình trong `SSMsOnPlane` (vì tạo DataFrame 30 lần/giây gây chậm CPU); truyền thẳng mảng `NumPy ndarray` của các cặp xe nằm trong bán kính `< 35m`, sau đó nối tiếp vào hàm **Trường Thế năng Rủi ro Dị hướng Giải tích Đóng (`DRPF`)** do đề tài tự phát triển.

---

### 2.5. Lõi Cơ học Tái dựng Va chạm: `joe-cormier/pycrash` $\rightarrow$ Chuyển sang `PyTorch` Khả vi

* **Cấu trúc thực tế trên GitHub:**
  - `pycrash/impc.py` & `pycrash/model_calcs/carpenter_momentum_calcs.py`: Cài đặt hàm `impc(...)` — giải bài toán va chạm phẳng Xung lượng – Động lượng theo mô hình **Carpenter–Welcher / Brach** (xử lý được cả va chạm dính tâm lẫn va chạm trượt tiếp tuyến!).
  - `pycrash/model_calcs/sideswipe.py`: Mô hình va chạm quệt dọc hông xe (*sideswipe*) — dạng va chạm cực kỳ phổ biến giữa xe máy và ô tô tại Việt Nam.
  - `pycrash/vehicle.py` (`Vehicle.calc_tire_forces`) & `pycrash/planar_motion.py`: Mô hình phân bổ tải trọng 4 bánh khi phanh/quay vòng và tích phân quỹ đạo trượt lốp mặt đường.
  - `pycrash/model_calcs/momentum_optimizer.py`: Tối ưu hóa tìm tham số bằng phương pháp số rời rạc truyền thống.
  - `pycrash/dash/app.py`, `pycrash/functions/process_nhtsa_loadcelldata_ascii_ver1..6.py`, `projects/`: Giao diện Dash cũ, bộ đọc dữ liệu đâm thử nghiệm NHTSA của Mỹ và các Jupyter Notebook lẻ.
* **Chiến lược Chuyển đổi sang Đồ thị Khả vi (KEEP LOGIC, PORT TO PYTORCH):**
  - **Loại bỏ hoàn toàn:** `dash/`, `process_nhtsa_*`, `visualization/` (vẽ tĩnh Matplotlib) và cấu trúc lưu trữ `pandas.DataFrame` biến đổi tại chỗ (`df.loc[i, ...] = ...`).
  - **Chuyển hóa tinh hoa vật lý:** Lấy chính xác hệ phương trình đại số tuyến tính trong `carpenter_momentum_calcs.py` (`impc`), `sideswipe.py` và phương trình lực lốp `calc_tire_forces` trong `vehicle.py`, viết thành một lớp duy nhất `DifferentiableCrashSolver(torch.nn.Module)` hoàn toàn bằng phép toán tensor `PyTorch` không ghi đè vùng nhớ (*out-of-place tensor ops*).
  - **Lợi ích vượt trội:** Nhờ `torch.autograd`, thay vì phải dò thử hàng vạn tổ hợp ngẫu nhiên (Monte Carlo) mất nhiều phút như `pycrash` gốc, bộ tối ưu `AdamW + L-BFGS` tính chính xác đạo hàm bậc nhất và bậc hai của sai số quỹ đạo theo vận tốc trước va chạm $(\mathbf{v}_A^-, \mathbf{v}_B^-)$, hội tụ nghiệm chuẩn xác chỉ sau **~1.2 – 1.8 giây** ngay trên CPU hoặc `GTX 1650`!

---

### 2.6. Giao diện Digital Twin 3D & Báo cáo Pháp y: `rerun-io/rerun` + VLM Dự phòng 3 Lớp

#### A. Nền tảng `rerun-io/rerun` (`rerun-sdk`)
* **Các thực thể (Archetypes) sử dụng trực tiếp từ thư viện `rerun`:**
  1. **Bố cục Giao diện Tự động (`rerun.blueprint`):** Định nghĩa cố định bố cục 4 ô chuyên nghiệp ngay khi mở ứng dụng (`Spatial3DView` bên trái lớn chiếm 55% màn hình; `Spatial2DView` góc trên phải chiếu CCTV đè mask; `TimeSeriesView` góc dưới phải vẽ đồ thị động học; `TextDocumentView` tab bên cạnh hiển thị Biên bản Giám định).
  2. **Không gian 3D (`world/...`):**
     - `rr.Pinhole` + `rr.Transform3D`: Vẽ hình chóp góc nhìn camera giám sát đặt trên cột cao nhìn xuống mặt đường.
     - `rr.Boxes3D` / `rr.Asset3D`: Vẽ phương tiện 3D chuyển động mượt theo `(x_m, y_m, heading_rad)` phân màu theo trạng thái an toàn (Xanh lá: Bình thường $\rightarrow$ Vàng: Cảnh báo $\rightarrow$ Cam: Suýt đâm $\rightarrow$ Đỏ: Va chạm).
     - `rr.LineStrips3D`: Vẽ dải quỹ đạo thực tế và quỹ đạo bóng mờ nét đứt của kịch bản giả định *What-If*.
     - `rr.Arrows3D`: Vẽ mũi tên vận tốc $\mathbf{v}(t)$ và mũi tên đại diện xung lực đâm $\mathbf{J}$ ngay tại tâm điểm va chạm!
  3. **Lưu trữ Hồ sơ Tức thì:** Gọi `rr.save("cases/va_cham_nga_tu_hang_xanh.rrd")` để đóng gói toàn bộ vụ việc thành 1 tệp duy nhất mở lên trong `0.3 giây` khi thuyết trình bảo vệ.

#### B. Cơ chế Sinh Biên bản Giám định 3 Lớp (Đảm bảo 0% Rủi ro khi Bảo vệ)
* Tham khảo cách chia pha mô tả sự cố (*Pre-incident $\rightarrow$ Critical Point $\rightarrow$ Post-incident & Cause*) từ repo giải Nhất AI City Challenge `q104769424/2025AICITY_Track2_TrafficInternVL`, thiết kế thành bộ chuyển mạch tự động `ForensicReportGenerator`:
  1. **Ưu tiên 1 (Có Internet & API Key):** Gửi 3 ảnh cắt thời điểm quan trọng + JSON thông số vật lý khóa cứng lên `Gemini Flash API` để nhận văn bản phân tích đầy đủ cả ngữ cảnh đèn/vạch kẻ đường.
  2. **Ưu tiên 2 (Mất mạng, muốn dùng AI nội bộ):** Chuyển tiếp sang cổng `localhost:11434` (`Ollama` chạy mô hình nhỏ lượng tử hóa sau khi đã giải phóng VRAM của `SAMURAI`).
  3. **Ưu tiên 3 (Chốt chặn An toàn Tuyệt đối — Offline 100%, 0 MB VRAM):** Điền trực tiếp bộ số liệu vật lý và kết quả *What-If* vào khung mẫu quy tắc pháp y tiếng Việt (`Jinja2` phân nhánh tự động theo loại hình đâm va: *Đâm vuông góc T-bone / Đâm truy đuôi / Quệt hông song song*). Dù rút phích cắm mạng ngay tại bàn Hội đồng, hệ thống vẫn xuất biên bản đầy đủ, chuẩn thuật ngữ kỹ thuật trong `0.01 giây`!

---

## 3. Sơ Đồ Đấu Nối Tensor & Hợp Đồng Dữ Liệu Xuyên Suốt Toàn Hệ Thống

Biểu đồ dưới đây quy định chính xác **đầu ra của hàm trước nối vào đầu vào của hàm sau với kích thước mảng và đơn vị vật lý nào**:

```mermaid
flowchart TD
    F0["Video Frame BGR: uint8 [H, W, 3] @ FPS"] --> C_MOD["1. GeoCalib.calibrate() / GProjection"]
    C_MOD -- "K [3,3], R [3,3], H_cam (m)" --> P_LIFT

    F0 --> DET_M["2. YOLO26s-OBB.predict(frame)"]
    DET_M -- "dets_obb: float64 [N, 7] (cx, cy, w, h, rad, conf, cls)" --> TRK_M["3. BoostTrack(is_obb=True).update()"]
    TRK_M -- "tracks_2d: float64 [M, 9] (+ track_id)" --> P_LIFT["4. GProjection.get_ground_contact + Parallax Offset"]

    P_LIFT -- "raw_bev: [M, 5] (id, X_m, Y_m, psi_rad, cls)" --> KIN_M["5. Piecewise Unscented RTS Smoother"]
    KIN_M -- "state_3d: [M, 8] (id, X_m, Y_m, v_mps, psi_rad, a_mps2, omega_radps, cls)" --> SSM_M["6. TTC2D / TAdv (SSMsOnPlane) + EI + Asymmetric DRPF"]

    SSM_M -- "Trạng thái An toàn / Near-Miss" --> RR_LIVE["9. Rerun SDK (rr.Boxes3D, rr.Arrows3D, rr.Scalars)"]

    SSM_M -- "Kích hoạt Va chạm (t0): Cặp xe (id_A, id_B)" --> SAM_M["7. SAMURAI (init_state từ Ring-Buffer ROI [150, H_roi, W_roi, 3])"]
    SAM_M -- "masks_pair [150, 2, H_roi, W_roi] -> Đế tiếp đất sạch xuyên điểm đâm" --> KIN_SPLIT["5B. Piecewise Split-RTS quanh điểm gãy t_c"]

    KIN_SPLIT -- "Quỹ đạo sạch nhánh Trước [t < t_c] & Sau [t > t_c]" --> DIFF_M["8. PyTorch Differentiable Crash Solver (Kế thừa pycrash impc + tire)"]
    DIFF_M -- "θ* = {v_A⁻, v_B⁻, Δv, PDOF, e, μ_tire, E_crush} + Quỹ đạo What-If 200Hz" --> REP_M["10. Báo cáo Giám định 3 Lớp (VLM API / Local / Rule Template)"]
    DIFF_M --> RR_LIVE
    REP_M -- "Markdown Report -> rr.TextDocument" --> RR_LIVE
```

---

## 4. Ánh Xạ Thành Cây Thư Mục Mã Nguồn Gọn Sạch Của `DATN2026_ThanhNha`

Nhờ bước giải phẫu và lọc bỏ phần thừa ở trên, khi bước sang giai đoạn lập trình, toàn bộ dự án tại `D:\DATN2026_ThanhNha` sẽ cực kỳ tinh gọn, dễ hiểu và dễ bảo trì theo đúng sơ đồ sau:

```text
D:\DATN2026_ThanhNha\
├── docs_research/                       # Các tài liệu định hướng, kiến trúc & giải phẫu repo
│   ├── HUONG_PHAT_TRIEN_VA_YEU_CAU.md
│   ├── ARCHITECTURE_DEEP_DIVE.md
│   └── PHAN_TICH_MA_NGUON_REPO.md
├── configs/                             # Cấu hình hệ thống, hằng số kích thước xe VN & hiệu chuẩn nút giao
├── data/
│   ├── vn_intersections/                # Video thực tế nút giao Việt Nam (UIT HCMC, Camera đô thị, Clip va chạm VN)
│   ├── benchmarks/                      # Mẫu kiểm định định lượng TUMTraf-Accid3nD & CADP
│   └── saved_cases_rrd/                 # Các tệp bản ghi 3D (.rrd) mở tức thì phục vụ thuyết trình Slide
├── third_party_extracted/               # CHỈ chứa các tệp lõi đã lọc sạch từ các repo nghiên cứu
│   ├── geocalib_core/                   # Rút gọn từ cvg/GeoCalib (bỏ siclib)
│   ├── samurai_core/                    # Rút gọn từ yangchris11/samurai (bỏ lib/test & docker demo)
│   └── ssm_kernels/                     # Rút gọn hàm NumPy từ LibSSM + SSMsOnPlane + EmergencyIndex
├── src/                                 # Mã nguồn chính của Đồ án (viết mới & kết nối toàn hệ thống)
│   ├── calibration/                     # Gộp GeoCalib tự động + GProjection khử thị sai (TrafficLab-3D)
│   ├── perception/                      # YOLO-OBB + BoostTrack++ + Bộ đệm Ring-Buffer 6s + Cầu nối SAMURAI
│   ├── kinematics/                      # Bộ lọc làm mượt tách nhánh Piecewise RTS (Ô tô Bicycle / Xe máy Unicycle)
│   ├── risk_analysis/                   # Tổ hợp 2D-OBB SSMs + Trường rủi ro dị hướng DRPF + Máy trạng thái FSM
│   ├── crash_forensics/                 # Bộ giải PyTorch khả vi (từ pycrash) + Mô phỏng giả định What-If
│   ├── reporting/                       # Bộ sinh Biên bản Giám định 3 lớp (Gemini API -> Ollama -> Khung mẫu Offline)
│   └── visualization/                   # Bố cục Rerun Blueprint 4 khung nhìn & Bộ xuất hồ sơ .rrd
└── scripts/                             # Trình chạy Live Demo & Công cụ chấm điểm thực nghiệm Chương 4
```
