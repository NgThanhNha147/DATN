# Phân Tích Chuyên Sâu Kiến Trúc Học Thuật & Cơ Chế Kỹ Thuật Toàn Diện

* **Dự án:** `DATN2026_ThanhNha`
* **Tên đề tài:** *Nghiên cứu và xây dựng hệ thống phân tích quỹ đạo phương tiện, tái dựng va chạm và phát hiện tình huống nguy hiểm từ video giám sát giao thông*

> [!IMPORTANT]
> Tài liệu này giải phẫu chi tiết **từng cơ chế toán học, vật lý và kỹ thuật phần mềm** bên trong Kiến trúc 4 Phân hệ của đề tài. Mọi luồng biến đổi dữ liệu từ tọa độ điểm ảnh thô trên camera giám sát đến phương trình cơ học va chạm, mô phỏng nhân quả *What-If* và trực quan hóa không gian 3D trên `Rerun Studio` đều được trình bày tường minh kèm biểu đồ hệ thống.

> [!NOTE]
> Đây là **kiến trúc mục tiêu**, không phải xác nhận rằng mọi thành phần đã tích hợp hoàn chỉnh. Tại ngày 04/12/2026, hệ thống đang là functional prototype giữa Giai đoạn 2–3; YOLO-OBB, cold-path SAMURAI, tự hiệu chuẩn trong luồng upload và kiểm định dữ liệu độc lập vẫn nằm trong kế hoạch tại [`KE_HOACH_PHAT_TRIEN_2026_2027.md`](KE_HOACH_PHAT_TRIEN_2026_2027.md).

---

## 1. Tư Duy Tổng Thể: Kiến Trúc Hai Luồng Bất Đồng Bộ (Hot-Path & Cold-Path)

Nếu bắt mọi khung hình của camera giám sát phải chạy đồng thời mô hình phân vùng mặt nạ hạng nặng, hiệu chuẩn 3D và giải phương trình vi phân va chạm, hệ thống sẽ bị nghẽn cổ chai ở mức `1–2 FPS` và đòi hỏi máy chủ GPU đắt tiền.

Kiến trúc cốt lõi của hệ thống giải quyết bài toán này bằng cơ chế **Tách Đôi Luồng Xử Lý Bất Đồng Bộ qua Bộ Đệm Vòng (Ring-Buffer Event-Driven Architecture)**:

1. **Luồng Nóng — Giám sát Liên tục Thời gian thực (Hot-Path, chạy 24/7 ở 45–80 FPS):**
   - Thực hiện các phép toán tối ưu hóa cao: Phát hiện khung bao xoay (`YOLO26s-OBB` FP16) $\rightarrow$ Bám vết nhanh (`BoostTrack++`) $\rightarrow$ Quy chiếu mặt đất bằng ma trận đã hiệu chuẩn $\rightarrow$ Lọc động học nhanh $\rightarrow$ Tính điểm rủi ro giải tích đóng (`2D-SSM` & `DRPF`).
   - Song song đó, duy trì một **Bộ đệm vòng (Ring-Buffer)** trong RAM giữ trượt `6 giây` khung hình gốc gần nhất (~180 frames ở 30 FPS, chỉ chiếm khoảng `350 MB RAM`).
2. **Luồng Lạnh — Giám định Pháp y Chuyên sâu (Cold-Path, chỉ kích hoạt khi có Sự kiện Va chạm / Xung đột Nghiêm trọng):**
   - Ngay khi Luồng Nóng phát hiện dấu hiệu va chạm cơ học tại thời điểm $t_0$, hệ thống trích xuất đoạn clip `5 giây` $[t_0 - 2.5\text{s}, t_0 + 2.5\text{s}]$ từ Ring-Buffer chuyển sang tiến trình xử lý chuyên sâu.
   - Tại đây, các mô-đun học thuật chính xác cao nhất mới được kích hoạt trên đúng vùng ảnh cắt nhỏ (ROI) bao quanh cặp xe liên quan: Bám vết mặt nạ chống dính xe (`SAMURAI`) $\rightarrow$ Làm mượt tách nhánh quanh điểm đâm $\rightarrow$ Tối ưu hóa ngược phương trình cơ học va chạm `200 Hz` $\rightarrow$ Mô phỏng giả định *What-If* $\rightarrow$ Xuất hồ sơ 3D Digital Twin lên `Rerun Studio` & sinh Biên bản Giám định qua VLM API.

### Biểu đồ 1: Kiến trúc Tổng thể Hai Luồng (Hot-Path vs. Cold-Path)

```mermaid
flowchart TD
    CAM["Luồng Video CCTV (MP4 / RTSP)"] --> INIT{"Đã hiệu chuẩn camera?"}
    INIT -- "Chưa (Chạy 1 lần duy nhất ~1s)" --> CALIB["Khối Hiệu Chuẩn Lai 2C (GeoCalib tự động HOẶC Khớp bản đồ vệ tinh TrafficLab-3D)"]
    CALIB --> MAT["Lưu Ma trận Chiếu Mặt đất H & Nội tham số K"]
    INIT -- "Rồi (Dùng lại ma trận)" --> HOT

    MAT --> HOT["LUỒNG NÓNG (HOT-PATH: 45-80 FPS, < 2GB VRAM)"]
    CAM --> RING["Bộ Đệm Vòng RAM (Ring-Buffer giữ trượt 6 giây gốc)"]

    subgraph HOT_SUB["Luồng Giám Sát Thời Gian Thực (Chạy Mọi Frame)"]
        HOT --> DET["Phát hiện Khung bao Xoay (Ultralytics YOLO26s-OBB)"]
        DET --> TRK["Bám vết Tốc độ cao (BoxMOT - BoostTrack++)"]
        TRK --> FOOT["Chiếu Đế Tiếp Đất Khử Thị Sai (Parallax-Free Footpoint)"]
        FOOT --> KF["Lọc Động học Trực tuyến (Kinematic Kalman Filter)"]
        KF --> RISK["Đánh giá Nguy hiểm (LibSSM / EI + Trường Rủi ro DRPF)"]
    end

    RISK --> CHECK{"Máy Trạng Thái Phân Loại Vật Lý"}
    CHECK -- "An toàn / Kẹt xe đứng yên" --> UI_LIVE["Đẩy Quỹ đạo 3D & Đồ thị Thời gian thực lên Rerun Studio"]
    CHECK -- "Suýt va chạm (Near-Miss)" --> LOG_NM["Ghi nhận Cảnh báo Sớm & Cập nhật Bản đồ Nhiệt Rủi ro"]
    CHECK -- "Va chạm Cơ học!" --> TRIG["Kích hoạt Truy ngược Ring-Buffer [t0 - 2.5s, t0 + 2.5s]"]

    RING --> TRIG

    subgraph COLD_SUB["Luồng Pháp Y Chuyên Sâu (COLD-PATH: Xử lý ~3-5 giây / vụ)"]
        TRIG --> SAM["Tách Mặt nạ Chống Dính Xe (SAMURAI trên vùng cắt ROI)"]
        SAM --> PRTS["Làm mượt Tách Nhánh Quanh Điểm Đâm (Piecewise RTS Smoother)"]
        PRTS --> SOLVER["Bộ Giải Va Chạm Khả Vi PyTorch (Kudlich-Slibar + Trượt Lốp 200Hz)"]
        SOLVER --> CF["Mô phỏng Phản thực tế Nhân quả (Counterfactual What-If)"]
        CF --> VLM["Sinh Biên bản Giám định (VLM API khóa cứng số liệu vật lý)"]
    end

    LOG_NM --> UI_LIVE
    VLM --> UI_FORENSIC["Hiển thị Tái dựng 3D Rerun Tua chậm, Vector Xung lực & Đối sánh What-If"]
```

### Bảng Định lượng Tài nguyên Phần cứng Thực tế

| Mô-đun xử lý | Nơi thực thi | Tần suất chạy | Tiêu thụ bộ nhớ | Thời gian xử lý |
| :--- | :--- | :--- | :--- | :--- |
| **Hiệu chuẩn Lai (`GeoCalib` + VP / Vệ tinh)** | GPU / CPU | **1 lần duy nhất** khi mở góc cam mới | ~1.2 GB VRAM (giải phóng ngay sau khi chạy) | ~0.8 – 1.2 giây |
| **Detector (`YOLO26s-OBB` FP16)** | GPU | Mọi frame (Hot-Path) | **~1.4 GB VRAM** | ~8 – 14 ms / frame |
| **Tracking (`BoostTrack++` OBB)** | CPU | Mọi frame (Hot-Path) | ~120 MB RAM | ~1.5 ms / frame |
| **Lọc Động học & Trường Rủi ro (`DRPF`)** | CPU (Vector hóa NumPy) | Mọi frame (Hot-Path) | ~50 MB RAM | ~1.2 ms / frame |
| **Ring-Buffer 6 giây (1080p)** | RAM hệ thống | Ghi đè vòng tròn | ~350 MB RAM | < 0.2 ms / frame |
| **`SAMURAI` (`SAM 2.1 Tiny` cắt ROI)** | GPU | **Chỉ khi có va chạm** (~150 frames ROI) | ~1.5 GB VRAM | ~2.5 – 3.5 giây / vụ |
| **Bộ giải Vật lý Khả vi (`PyTorch`)** | CPU hoặc GPU | **Chỉ khi có va chạm** (300 vòng lặp) | < 80 MB RAM | **~1.0 – 1.8 giây / vụ** |
| **Báo cáo Pháp y (`VLM Cloud API`)** | Đám mây | **Chỉ khi có va chạm** | **0 GB VRAM nội bộ** | ~2.0 giây / vụ |
| **Giao diện 3D (`Rerun Studio`)** | Rust / WebGPU / WebGL | Liên tục 60 FPS | ~250 MB RAM | Render độc lập mượt 60 Hz |

---

## 2. Phân Hệ 1: Hình Học Camera, Khử Thị Sai & Khôi Phục Động Học

Đây là nền móng đầu vào của toàn hệ thống. Nếu tọa độ $(X, Y)$ sai lệch vài mét hoặc vận tốc bị nhiễu dao động mạnh, mọi phép đo an toàn và tái dựng va chạm phía sau đều mất giá trị thực tiễn.

### 2.1. Cơ chế Hiệu chuẩn Lai (Tự động `GeoCalib` + Khớp nối Bản đồ Vệ tinh `TrafficLab-3D`)

Hệ thống hỗ trợ 2 chế độ bổ trợ lẫn nhau để xử lý được cả video tai nạn bất kỳ lẫn camera lắp cố định tại nút giao:

1. **Chế độ Tự động Không giám sát (Khi không biết vị trí GPS của camera):**
   - **Bước 1:** Đưa 1 khung hình nền tĩnh qua mạng **`GeoCalib`** kết hợp giao điểm các quỹ đạo chuyển động thẳng (Vanishing Points $\mathbf{v}_1, \mathbf{v}_2$) để thu được ma trận nội tham số $\mathbf{K} = \text{diag}(f, f, 1)$ và ma trận góc nghiêng camera $\mathbf{R}(\theta_{\text{pitch}}, \phi_{\text{roll}})$ so với mặt phẳng đường.
   - **Bước 2:** Sau khi biết $\mathbf{K}$ và $\mathbf{R}$, phép chiếu ngược từ mặt ảnh xuống mặt phẳng đường ($Z = 0$) bảo toàn tỷ lệ hình học đẳng cự, chỉ còn sai khác một hằng số tỷ lệ độ cao $\lambda$ duy nhất.
   - **Bước 3:** Đo chiều dài chưa quy đổi $\tilde{l}_k$ của tập hợp xe ô tô con đi qua khung hình, đối chiếu với chiều dài chuẩn dòng sedan phổ thông ($\mu_L = 4.55\text{ m}$) thông qua **Ước lượng Trung vị Bền vững (Huber / Median Estimator)** để chốt hằng số tỷ lệ mét thực $\lambda^*$:
     $$\lambda^* = \text{median}_{k \in \{1..N\}} \left( \frac{\mu_L}{\tilde{l}_k} \right)$$
2. **Chế độ Neo Bản đồ Vệ tinh (Khi triển khai tại nút giao cố định thực tế):**
   - Kế thừa quy trình của **`TrafficLab-3D`**, đối chiếu tối thiểu 4 điểm mốc phẳng trên mặt đường (góc vạch đi bộ qua đường, vạch dừng sơn kẻ đường theo quy chuẩn) với tọa độ mét trên ảnh vệ tinh để khóa cứng ma trận chiếu mặt đất với sai số khoảng cách $< 2\%$.

---

### 2.2. Bài toán Sai số Thị sai Chiều cao (Parallax Error) và Phép Chiếu Đế Tiếp Đất

Các công trình cơ bản thường lấy **tâm khung bao 2D** $(u_c, v_c)$ nhân thẳng với ma trận Homography mặt đất. Vì tâm xe nằm ở độ cao $h/2$ (khoảng `0.75m` với xe con và `1.5m` với xe tải/buýt), tia chiếu xuyên qua tâm xe cắm xuống mặt đường tại một điểm bị đẩy văng ra xa hơn vị trí thật từ `2 mét` đến `8 mét`.

### Biểu đồ 2: Cơ chế Gây Sai số Thị sai (Parallax) & Phép Chiếu Đế Tiếp Đất

```mermaid
flowchart LR
    subgraph WRONG["TIẾP CẬN CŨ (Gây lệch vị trí nghiêm trọng)"]
        B1["Khung bao 2D (AABB)"] --> C1["Lấy tâm khung bao (uc, vc) lơ lửng ở độ cao h/2"]
        C1 --> H1["Nhân trực tiếp Homography mặt đất Z = 0"]
        H1 --> E1["SAI SỐ THỊ SAI LỚN: Tọa độ xe bị bắn văng xa thêm 2m - 8m; hai xe đi song song 2 làn bị báo chồng lên nhau!"]
    end

    subgraph RIGHT["TIẾP CẬN CỦA ĐỀ TÀI (Khử thị sai bằng Khung bao xoay OBB)"]
        B2["Khung bao Xoay (YOLO-OBB) + Vector hướng chạy"] --> C2["Xác định Cạnh Đáy Bánh Xe Tiếp Đất (nằm đúng trên mặt phẳng Z = 0)"]
        C2 --> O1["Chiếu cạnh đáy xuống mặt phẳng BEV rồi dịch vào tâm một đoạn W/2 vuông góc hướng chạy"]
        O1 --> E2["TỌA ĐỘ GẦM XE CHÍNH XÁC (< 0.25m sai số): Phản ánh đúng hình chiếu thẳng đứng của thân xe lên mặt đường!"]
    end
```

Công thức xác định tâm hình chiếu gầm xe trên mặt phẳng BEV:
$$\mathbf{p}_{\text{ground}} = \Pi_{Z=0}^{-1}(u_{\text{wheel}}, v_{\text{wheel}}) + \frac{W_{\text{class}}}{2} \cdot \mathbf{n}_{\perp}$$
trong đó $(u_{\text{wheel}}, v_{\text{wheel}})$ là trung điểm cạnh tiếp đất phía gần camera của khung bao xoay OBB, $W_{\text{class}}$ là bề rộng phương tiện và $\mathbf{n}_{\perp}$ là vector đơn vị pháp tuyến hướng vào thân xe trên mặt phẳng đường.

---

### 2.3. Cơ chế Bắt tay `BoostTrack++` $\leftrightarrow$ `SAMURAI` qua Bộ đệm Lùi thời gian

Trong điều kiện lưu thông bình thường, `BoostTrack++` bám vết rất nhanh và ổn định. Tuy nhiên tại khoảnh khắc xảy ra đâm va, hai thân xe biến dạng áp chặt vào nhau khiến detector dễ gộp hai xe thành một khung bao hoặc đánh mất dấu một xe đúng lúc quan trọng nhất.

Hệ thống khắc phục bằng cơ chế **Truy ngược Thời gian & Lan truyền Mặt nạ Chuyển động (Retroactive Mask Propagation)**:

### Biểu đồ 3: Trình tự Bắt tay Lùi Thời gian giữa `BoostTrack++` và `SAMURAI`

```mermaid
sequenceDiagram
    participant V as Video Stream & Ring-Buffer
    participant BT as BoostTrack++ OBB (Hot-Path)
    participant RE as Risk Engine (DRPF / MTTC)
    participant SM as SAMURAI (Cold-Path Mask Tracker)
    participant KIN as Piecewise RTS Smoother

    V->>BT: Frame t - 2.5s ... t - 0.1s (Lưu trượt đồng thời vào Ring-Buffer)
    BT->>RE: Quỹ đạo OBB của Track #12 (Ô tô) & Track #19 (Xe máy)
    RE->>RE: Tại t0: Phát hiện Va chạm / Xung đột Cực hạn
    RE->>V: Trích xuất chuỗi ảnh gốc từ [t0 - 2.5s đến t0 + 2.5s]
    V->>SM: Đưa 150 frames vùng cắt ROI bao quanh cặp xe (#12, #19)
    Note over BT,SM: Tại mốc lùi t0 - 2.5s, xe #12 và #19 còn ĐỨNG TÁCH RỜI RÕ RÀNG!
    BT->>SM: Lấy khung bao sạch của #12 và #19 tại (t0 - 2.5s) làm Prompt khởi tạo
    SM->>SM: Lan truyền mặt nạ pixel từng xe nhờ bộ nhớ chuyển động Motion-Aware Memory
    Note over SM: Đi xuyên qua điểm đâm t0 mà KHÔNG GỘP KHUNG BAO hay ĐỔI ID!
    SM->>KIN: Xuất chuỗi mặt nạ & đế tiếp đất chuẩn xác liên tục cho cả hai xe
```

---

### 2.4. Nghịch lý Làm mượt Quỹ đạo tại Điểm Đâm & Thuật toán "Piecewise Unscented RTS Smoother"

> [!WARNING]
> **Vấn đề kỹ thuật then chốt khi xử lý tín hiệu va chạm:** Quỹ đạo thô từ điểm ảnh luôn chứa nhiễu lượng tử hóa $\pm 1\text{–}2\text{ pixel}$ làm đạo hàm vận tốc dao động mạnh. Bắt buộc phải lọc làm mượt, nhưng mọi bộ lọc tiêu chuẩn (Kalman, RTS thông thường, Spline) đều giả thiết gia tốc liên tục trơn tru. Nếu lọc xuyên qua thời điểm va chạm $t_c$, bộ lọc sẽ **san phẳng luôn bước nhảy vận tốc $\Delta v$ của vụ đâm**, làm sai lệch nghiêm trọng vận tốc trước và sau va chạm!

Hệ thống giải quyết bằng thuật toán **Làm mượt Tách Nhánh quanh Điểm Gãy Cơ học (Piecewise Split-Smoothing)**:

### Biểu đồ 4: Cơ chế Làm mượt Tách Nhánh Bảo toàn Bước nhảy Xung lực $\Delta v$

```mermaid
flowchart TD
    RAW["Chuỗi Tọa độ Gầm xe Thô p_raw(t) trong cửa sổ sự kiện [t0 - 2.5s, t0 + 2.5s]"] --> CPD["Bộ Dò Điểm Gãy Cơ học (Change-Point Detector trên gia tốc giật)"]
    CPD --> CHECK_IMP{"Tồn tại bước nhảy gãy góc vận tốc / hướng?"}

    CHECK_IMP -- "Không (Suýt va chạm / Phanh gấp liên tục)" --> FULL_RTS["Chạy Unscented RTS Smoother liền mạch trên toàn chuỗi"]

    CHECK_IMP -- "Có Va chạm tại thời điểm t_c!" --> SPLIT["CẮT ĐÔI CHUỖI QUỸ ĐẠO TẠI ĐIỂM ĐÂM t_c"]
    SPLIT --> PRE["Nhánh Tiền Va chạm: [t_start ... t_c⁻]"]
    SPLIT --> POST["Nhánh Hậu Va chạm: [t_c⁺ ... t_end]"]

    PRE --> RTS1["Lọc RTS Động học Lái chuẩn (Kinematic Bicycle cho Ô tô / High-Agility Unicycle cho Xe máy)"]
    POST --> RTS2["Lọc RTS Chuyển động Văng Trượt Tự do (3-DOF Rigid-Body Planar Motion)"]

    RTS1 --> MERGE["Bảo toàn nguyên vẹn BƯỚC NHẢY TỨC THỜI giữa v(t_c⁻) và v(t_c⁺) cấp cho Bộ Giải Vật Lý!"]
    RTS2 --> MERGE
```

* **Tại Nhánh Tiền Va chạm ($t < t_c$):**
  - *Nhóm xe 4 bánh trở lên:* Ràng buộc động học **Kinematic Bicycle** theo chiều dài cơ sở $L$, hạn chế trượt ngang thân xe:
    $$\dot{x} = v \cos(\psi + \beta), \quad \dot{y} = v \sin(\psi + \beta), \quad \dot{\psi} = \frac{v}{L}\cos(\beta)\tan(\delta)$$
  - *Nhóm xe máy 2 bánh:* Áp dụng mô hình **High-Agility Unicycle** với phương sai nhiễu tốc độ góc $\sigma_{\omega}^2$ cao hơn để bám nhạy các pha đánh lái lách gấp đặc trưng mà không bị trễ pha.
* **Tại Nhánh Hậu Va chạm ($t > t_c$):** Sau khi bị đâm lệch tâm, phương tiện thường vừa trượt ngang vừa xoay vòng (hướng mũi xe $\psi$ tách rời khỏi hướng vector vận tốc $\mathbf{v}$). Bộ lọc tự động chuyển sang mô hình **Vật rắn phẳng 3 bậc tự do độc lập $(\dot{x}, \dot{y}, \dot{\psi})$** để thu nhận chính xác cả quỹ đạo văng lẫn vận tốc góc quay thân xe $\omega^+$.

---

## 3. Phân Hệ 2: Phát Hiện Tình Huống Nguy Hiểm & Máy Trạng Thái Phân Loại Xung Đột

### 3.1. Kết hợp Chỉ số Đa giác Xoay (`LibSSM` / `EI`) & Trường Thế năng Rủi ro Dị hướng (`DRPF`)

Mỗi cặp phương tiện $(i, j)$ nằm trong bán kính tương tác $R = 35\text{ m}$ được đánh giá đồng thời qua 2 tầng toán học:

1. **Tầng 1 — Chỉ số An toàn Thay thế trên Đa giác Xoay (`2D-OBB SSMs`):**
   - Kế thừa `LibSSM` và `EmergencyIndex`, biểu diễn mỗi phương tiện bằng hình chữ nhật xoay đúng kích thước thực $B_i(t)$ để tính **`MTTC`** (thời gian tới lúc hai đa giác chạm nhau có xét gia tốc hiện tại), **`PET`** (thời gian xâm lấn chéo vùng giao cắt) và **`Emergency Index`** (độ sâu tương tác đa góc).
2. **Tầng 2 — Trường Thế năng Rủi ro Dị hướng Bất đối xứng (`Closed-Form Asymmetric DRPF`):**
   - Mỗi xe $i$ phát ra một trường rủi ro kéo dài về phía trước theo vận tốc $v_i$ và gia tốc dương $a_i$: bán trục dọc phía trước $\sigma_{\text{front}, i} = \frac{L_i}{2} + \kappa_v v_i + \kappa_a \max(0, a_i)$, bán trục ngang $\sigma_{\text{lat}, i} = \frac{W_i}{2} + m_{\text{lat}}$, tạo thành ma trận hiệp phương sai xoay theo hướng xe $\boldsymbol{\Sigma}_i = \mathbf{R}(\psi_i) \text{diag}(\sigma_{\text{lon}, i}^2, \sigma_{\text{lat}, i}^2) \mathbf{R}(\psi_i)^\top$.
   - Mức độ chồng lấp rủi ro giữa hai xe $(i, j)$ được tính trực tiếp bằng **nghiệm giải tích đóng của tích hai phân phối Gaussian 2D** (tốc độ tính toán dưới `0.2 ms` cho toàn khung hình):
     $$\mathcal{I}_{ij}(t) = V_{ij} \cdot \exp\!\left( -\frac{1}{2} (\mathbf{p}_i - \mathbf{p}_j)^\top (\boldsymbol{\Sigma}_i + \boldsymbol{\Sigma}_j)^{-1} (\mathbf{p}_i - \mathbf{p}_j) \right)$$
     trong đó $V_{ij}$ là trọng số bất đối xứng tổn thương sinh mạng (ví dụ tương tác nguy hiểm từ *Xe tải / Xe buýt $\rightarrow$ Xe máy* mang trọng số cảnh báo cao vượt trội so với hai xe cùng hạng).

---

### 3.2. Máy Trạng Thái Phân Biệt Rạch Ròi: Kẹt Xe Đứng Sát – Suýt Va Chạm – Va Chạm Thật

Để hệ thống vận hành chính xác trên đường phố đô thị Việt Nam giờ cao điểm (khi hàng chục xe máy dừng đèn đỏ cách cản ô tô chỉ `15–20 cm` mà không hề nguy hiểm), phân hệ sử dụng **Máy Trạng Thái Hữu Hạn Kiểm soát bằng Động năng (Kinetic-Gated Conflict FSM)**:

### Biểu đồ 5: Máy Trạng Thái Phân Biệt Kẹt Xe – Suýt Va Chạm – Va Chạm Thật

```mermaid
stateDiagram-v2
    [*] --> NormalFlow: Khoảng cách an toàn / Vector vận tốc phân kỳ

    NormalFlow --> DenseQueue: Khoảng hở d < 0.8m NHƯNG vận tốc tương đối |Δv_rel| < 1.2 m/s
    DenseQueue --> NormalFlow: Dòng xe di chuyển tách giãn trở lại
    Note right of DenseQueue: ÙN TẮC / CHỜ ĐÈN ĐỎ: Đứng sát nhau nhưng động năng tương đối E_rel ≈ 0 -> Triệt tiêu 100% báo động giả!

    NormalFlow --> ActiveConflict: MTTC < 2.2s HOẶC Điểm rủi ro DRPF > 0.65 (với |Δv_rel| >= 2.5 m/s)
    DenseQueue --> ActiveConflict: Phương tiện tăng tốc đột ngột lao vào khoảng hở hẹp

    ActiveConflict --> NearMissResolved: Khoảng hở d_min > 0 VÀ xuất hiện hành vi Phanh khẩn cấp (a < -3.5 m/s²) hoặc Đánh lái né gắt -> Tách rời an toàn
    NearMissResolved --> NormalFlow: Ghi nhận sự kiện SUÝT VA CHẠM (Near-Miss) lên Bản đồ Nhiệt Điểm đen

    ActiveConflict --> MechanicalCollision: Đa giác 3D giao cắt (d <= 0) KÈM THEO dấu hiệu xung lực cơ học: (1) Gia tốc giật đột biến |Δa| > 8 m/s², (2) Góc xoay thân xe nhảy vọt |Δω| > ω_steer_max, hoặc (3) Động lượng hai xe đổi hướng đồng thời
    MechanicalCollision --> ForensicColdPath: Kích hoạt Luồng Pháp y Tái dựng Va chạm (Cold-Path)
```

---

## 4. Phân Hệ 3: Bộ Giải Va Chạm Vật Lý Khả Vi (Differentiable Forensic Crash Solver)

### 4.1. Giải quyết "Khoảng mù Khung hình" của Camera Giám sát 15–30 FPS
Camera giao thông thông thường ghi hình cách nhau `33–66 ms` mỗi frame, trong khi xung lực va chạm đàn-dẻo giữa hai thân xe chỉ diễn ra trong khoảng `60–100 ms` (vắt ngang qua 1–2 khung hình bị nhòe chuyển động và che khuất). Phép lấy đạo hàm sai phân trực tiếp tại frame va chạm không thể đo đúng vận tốc tức thời.

Ngược lại, **quỹ đạo tiến vào trước khi đâm** cùng **toàn bộ quá trình văng xoay, trượt lốp hãm dừng kéo dài hàng chục khung hình sau va chạm** tuân theo các định luật cơ học bất biến. Hệ thống thiết lập bài toán **Tối ưu hóa Ngược Khả vi (Differentiable Inverse Mechanics)** kế thừa nền tảng vật lý của `pycrash` trên `PyTorch Autograd` để tìm bộ tham số va chạm khớp hoàn hảo nhất với toàn bộ chuỗi hiện tượng quan sát được.

---

### 4.2. Sơ đồ Đồ thị Tính toán Khả vi Tìm Ngược Tham số Va chạm

```mermaid
flowchart TD
    INIT_P["Khởi tạo Vector Tham số Ẩn θ ban đầu (Lấy xấp xỉ từ hai đầu nhánh lọc Piecewise RTS)"] --> THETA["θ = {v_A⁻, v_B⁻, ω_A⁻, ω_B⁻, hệ số phục hồi e, ma sát mặt đâm μ_c, ma sát lốp-đường μ_tire, điểm đặt xung lực r_c, pháp tuyến mặt đâm n_c}"]

    THETA --> STEP1["BƯỚC 1 - GIẢI VA CHẠM TỨC THỜI (Mô hình Kudlich-Slibar 3-DOF): Giải đại số Xung lượng - Động lượng tìm Vector xung lực J và vận tốc tức thời sau đâm (v_A⁺, v_B⁺, ω_A⁺, ω_B⁺)"]

    STEP1 --> STEP2["BƯỚC 2 - TÍCH PHÂN ĐỘNG LỰC HỌC VĂNG TRƯỢT 200Hz (Δt = 5ms): Giải vi phân RK4 lực hãm ma sát lốp dọc-ngang từ t_c⁺ tới vị trí dừng cuối cùng -> Quỹ đạo mô phỏng p_sim(t), ψ_sim(t)"]

    THETA --> STEP0["Tích phân ngược nhánh trước va chạm [t_c - 1.5s ... t_c⁻] -> Quỹ đạo tiến vào p_pre_sim(t)"]

    STEP0 --> LOSS["HÀM MỤC TIÊU VẬT LÝ TỔNG HỢP L(θ)"]
    STEP2 --> LOSS
    OBS["Quỹ đạo & Góc xoay Quan sát từ SAMURAI + Piecewise RTS: p_obs(t), ψ_obs(t)"] --> LOSS

    LOSS --> COMP["L(θ) = L_pre_traj + L_post_traj + λ_ψ * L_yaw + λ_sil * L_IoU_mask + λ_phys * Phạt_vi_phạm_tiêu_tán_năng_lượng"]

    COMP --> CONV{"Hội tụ? (~250 vòng lặp / ~1.5 giây)"}
    CONV -- "Chưa" --> GRAD["Lan truyền ngược Đạo hàm Tự động (torch.autograd) cập nhật θ bằng AdamW + L-BFGS"]
    GRAD --> THETA

    CONV -- "Đã hội tụ!" --> OUT_F["XUẤT HỒ SƠ THÔNG SỐ PHÁP Y: Vận tốc trước đâm v⁻, Độ biến thiên vận tốc Δv, Hướng xung lực PDOF, Năng lượng biến dạng E_crush (kJ)"]
```

### 4.3. Hệ phương trình Cơ học Cốt lõi trong Bộ Giải

1. **Mô hình Va chạm Vật rắn Phẳng Kudlich–Slibar (3 Bậc tự do $x, y, \psi$):**
   - Với hai phương tiện có khối lượng $m_A, m_B$ và mô-men quán tính quay quanh trục đứng $I_A, I_B$, gọi $\mathbf{r}_A, \mathbf{r}_B$ là vector từ trọng tâm mỗi xe tới điểm tiếp xúc chung $C$. Vận tốc tương đối tại điểm đâm ngay trước va chạm là:
     $$\mathbf{g}^- = (\mathbf{v}_A^- + \boldsymbol{\omega}_A^- \times \mathbf{r}_A) - (\mathbf{v}_B^- + \boldsymbol{\omega}_B^- \times \mathbf{r}_B)$$
   - Ma trận khối lượng nghịch đảo hiệu dụng $2 \times 2$ tại tâm va chạm:
     $$\mathbf{K}_{\text{eff}} = \left(\frac{1}{m_A} + \frac{1}{m_B}\right)\mathbf{I}_2 + \frac{1}{I_A} [\mathbf{r}_A]_\times^\top [\mathbf{r}_A]_\times + \frac{1}{I_B} [\mathbf{r}_B]_\times^\top [\mathbf{r}_B]_\times$$
   - Giải vector xung lực $\mathbf{J} = J_n \mathbf{n}_c + J_t \mathbf{t}_c$ theo hệ số phục hồi pháp tuyến $e \in [0.05, 0.45]$ và giới hạn trượt Coulomb $|J_t| \le \mu_c |J_n|$, suy ra trực tiếp trạng thái ngay sau va chạm:
     $$\mathbf{v}_A^+ = \mathbf{v}_A^- + \frac{\mathbf{J}}{m_A}, \quad \mathbf{v}_B^+ = \mathbf{v}_B^- - \frac{\mathbf{J}}{m_B}$$
     $$\omega_A^+ = \omega_A^- + \frac{(\mathbf{r}_A \times \mathbf{J})_z}{I_A}, \quad \omega_B^+ = \omega_B^- - \frac{(\mathbf{r}_B \times \mathbf{J})_z}{I_B}$$
   - Trích xuất đại lượng giám định chuẩn quốc tế **Delta-V ($\Delta v$)**, **Hướng Lực Chính (`PDOF`)** và **Năng lượng biến dạng hấp thụ ($E_{\text{crush}}$)**:
     $$\Delta v_A = \frac{\|\mathbf{J}\|_2}{m_A}, \quad \text{PDOF}_A = \text{atan2}(J_{y,\text{body}}, J_{x,\text{body}}), \quad E_{\text{crush}} = E_k^- - E_k^+ \ge 0$$

2. **Tích phân Chuyển động Trượt Lốp Hậu Va chạm Khả vi (`200 Hz`):**
   - Lực hãm ma sát mặt đường tác dụng lên từng điểm tiếp đất $k$ được làm trơn khả vi với hằng số $\epsilon = 10^{-3}\text{ m/s}$ để đảm bảo gradient liên tục khi phương tiện giảm tốc về trạng thái dừng nghỉ:
     $$\mathbf{F}_{f, k} = -\mu_{\text{tire}} N_k \frac{\mathbf{v}_{\text{wheel}, k}}{\sqrt{\|\mathbf{v}_{\text{wheel}, k}\|_2^2 + \epsilon^2}}$$

---

## 5. Phân Hệ 4: Mô Phỏng Phản Thực Tế ("What-If"), Báo Cáo VLM & Trực Quan Hóa 3D Rerun Studio

### 5.1. Mô hình Nhân quả Cấu trúc (SCM) cho Phân tích Phản thực tế "What-If"
Từ nghiệm vật lý thực tế $\boldsymbol{\theta}^*$ đã khôi phục ở Phân hệ 3, hệ thống giữ nguyên các điều kiện khách quan của hiện trường (hệ số bám đường thực tế $\mu_{\text{tire}}^*$, khối lượng phương tiện, thời điểm phát hiện nguy hiểm) và thực thi các phép can thiệp nhân quả định lượng:

### Biểu đồ 7: Luồng Đánh giá Phản thực tế Nhân quả (Counterfactual Engine)

```mermaid
flowchart LR
    SOLVED["Thông số Hiện trường Đã Khôi phục (μ_tire*, m_A, m_B, thời điểm phản xạ phanh thực tế)"] --> ENGINE["Bộ Tích phân Tiến Cơ học 200Hz"]

    INT1["Kịch bản Giả định 1: do(v_0 = v_limit) - Tuân thủ tốc độ giới hạn của tuyến đường"] --> ENGINE
    INT2["Kịch bản Giả định 2: do(t_brake = t_brake - 0.5s) - Phản ứng phanh sớm hơn 0.5 giây"] --> ENGINE
    INT3["Kịch bản Giả định 3: Kết hợp giảm tốc độ + phanh đúng thời điểm an toàn"] --> ENGINE

    ENGINE --> RES1["Định lượng Tránh va chạm: Khoảng cách dừng an toàn còn dư (mét)"]
    ENGINE --> RES2["Định lượng Giảm chấn thương: Tỷ lệ % sụt giảm chỉ số Δv và năng lượng va đập E_crush"]
```

---

### 5.2. Cơ chế Khóa Cứng Số liệu Vật lý cho VLM Sinh Biên bản Giám định
Để loại bỏ triệt để hiện tượng mô hình ngôn ngữ tự suy đoán sai vận tốc, mô-đun báo cáo hoạt động theo nguyên tắc **Grounded Telemetry Injection**:
- Cung cấp đồng thời bộ 3 ảnh cắt thời điểm then chốt (`Trước va chạm`, `Điểm tiếp xúc`, `Vị trí dừng cuối`) kèm **Cấu trúc Dữ liệu Vật lý Bất biến (JSON)** xuất từ Bộ giải Phân hệ 3 & 4.
- Mô hình VLM (gọi qua API đám mây) nhận biết bổ sung ngữ cảnh thị giác định tính (tín hiệu đèn giao thông, vạch phân làn, tình trạng mặt đường ướt/khô) và kết hợp với các con số vật lý đã khóa cứng để biên tập thành **Biên bản Giám định Hiện trường** mạch lạc, khách quan.

---

### 5.3. Kiến trúc Trực quan hóa Bản sao số 3D trên Nền tảng `Rerun Multimodal Studio`

Toàn bộ kết quả từ cả Luồng Nóng và Luồng Lạnh được truyền trực tiếp sang **`rerun-io/rerun`** thông qua `rerun-sdk`, kiến tạo giao diện trung tâm điều hành 3D đồng bộ thời gian thực mà không cần viết mã dựng hình WebGL thủ công:

### Biểu đồ 8: Bố cục Không gian Hiển thị Đa phương thức trên `Rerun Studio`

```mermaid
flowchart TD
    PY["Lõi xử lý Python (DATN2026_ThanhNha)"] --> SDK["rerun-sdk (Streaming trực tiếp & Xuất file hồ sơ .rrd)"]

    SDK --> VIEW_3D["KHUNG NHÌN 1 - KHÔNG GIAN 3D DIGITAL TWIN: Mặt phẳng đường 3D, Mô hình phương tiện .glb/.obj, Chóp góc nhìn Camera Frustum, Vệt quỹ đạo màu theo vận tốc, Đám mây Trường rủi ro DRPF & Vector xung lực J tại điểm đâm"]
    SDK --> VIEW_CAM["KHUNG NHÌN 2 - VIDEO GIÁM SÁT ĐỒNG BỘ: Khung hình CCTV gốc phủ mặt nạ SAMURAI, Khung bao xoay OBB, Nhãn ID & Cảnh báo trạng thái FSM"]
    SDK --> VIEW_PLOT["KHUNG NHÌN 3 - ĐỒ THỊ ĐỘNG HỌC & AN TOÀN: Biểu đồ chuỗi thời gian v(t) có bước nhảy Δv, Gia tốc a(t), Chỉ số MTTC(t) & Năng lượng rủi ro DRPF(t)"]
    SDK --> VIEW_DOC["KHUNG NHÌN 4 - HỒ SƠ PHÁP Y & WHAT-IF: Quỹ đạo bóng mờ đối sánh Thực tế vs. Giả định + Văn bản Biên bản Giám định VLM"]
```

---

## 6. Cơ Chế Xử Lý Ngoại Lệ Thực Tế Của Camera Giao Thông (Robustness Design)

1. **Khử rung lắc cột camera (Camera Shake Compensation):** So khớp điểm đặc trưng ORB trên các vùng nền tĩnh nằm ngoài mặt nạ phương tiện với ảnh gốc ban đầu để bù dịch chuyển khung hình $\Delta \mathbf{H}_{\text{shake}}(t)$ trước khi chiếu xuống mặt đất, ngăn chặn nhiễu gia tốc giả do gió rung cột đèn.
2. **Trọng số Tin cậy Quan sát khi Bị Che khuất ($w_t \in [0, 1]$):** Khi xe nhỏ bị khuất một phần sau xe buýt hoặc xe tải lớn làm độ tự tin giảm thấp, hàm mục tiêu trong Bộ lọc RTS và Bộ giải Vật lý tự động hạ trọng số bám điểm ảnh $w_t$ và dựa vào quán tính động lượng vật lý để giữ quỹ đạo liên tục hợp lý.
3. **Cắt nhiễu Vệt đèn pha Ban đêm trên Đường ướt:** Kết hợp góc hướng khung bao xoay OBB với giới hạn kích thước chuẩn theo phân lớp phương tiện (`Semantic Length Prior`) để loại bỏ phần vệt sáng phản chiếu kéo dài phía trước mũi xe vào ban đêm, giữ nguyên vị trí tiếp đất chính xác của trục bánh trước.
