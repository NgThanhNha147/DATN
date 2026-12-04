# Định Hướng Phát Triển & Đặc Tả Yêu Cầu Hệ Thống — ĐATN 2026 (Thanh Nhã)

* **Tên đề tài:** Nghiên cứu và xây dựng hệ thống phân tích quỹ đạo phương tiện, tái dựng va chạm và phát hiện tình huống nguy hiểm từ video giám sát giao thông
* **Mã dự án:** `DATN2026_ThanhNha`
* **Thư mục gốc dự án (Workspace Root):** `D:\DATN2026_ThanhNha`
* **Tác giả thực hiện:** Thanh Nhã
* **Vai trò tài liệu:** Tài liệu gốc (Single Source of Truth) xác lập mục tiêu, tổ hợp công nghệ mã nguồn mở, kiến trúc tích hợp và danh mục yêu cầu hệ thống xuyên suốt quá trình thực hiện Đồ án Tốt nghiệp.

---

## 1. Đặt Vấn Đề & Tầm Nhìn Đề Tài

Các hệ thống phân tích video giao thông hiện có thường bị chia cắt thành các bài toán nhỏ rời rạc: hoặc chỉ dừng ở mức đếm xe và vẽ quỹ đạo 2D trên mặt ảnh (bị sai lệch vị trí nặng do hiệu ứng thị sai chiều cao phương tiện), hoặc dùng mạng học sâu phân loại "Có tai nạn / Không tai nạn" theo kiểu hộp đen mà không lý giải được vận tốc va chạm, xung lực cơ học hay cảnh báo sớm các tình huống suýt xảy ra tai nạn (*near-miss*).

Đề tài này hướng tới nghiên cứu và xây dựng một **Hệ thống An toàn & Pháp y Giao thông Lai Vật lý – Thần kinh (Neuro-Physical Traffic Safety & Collision Forensics System)** giải quyết trọn vẹn chuỗi nghiệp vụ từ **Giám sát phòng ngừa chủ động** đến **Tái dựng hiện trường va chạm hậu kiểm**:

1. **Chính xác về mặt hình học & động học:** Chuyển đổi quỹ đạo phương tiện từ camera giám sát đơn góc (Monocular CCTV) sang không gian thực 3D/BEV có khử sai số thị sai, trích xuất vận tốc và gia tốc thực mượt mà nhưng bảo toàn nguyên vẹn xung lực tại thời điểm va chạm.
2. **Nhạy bén với đặc thù giao thông hỗn hợp:** Phát hiện sớm xung đột giao thông và các pha suýt va chạm (*tạt đầu, cắt mặt, phanh gấp, lấn làn ép xe hai bánh*) phù hợp với môi trường giao thông hỗn hợp Ô tô – Xe máy mật độ cao tại Việt Nam, đồng thời không báo động giả khi ùn tắc dừng chờ đèn đỏ.
3. **Sâu sắc về mặt pháp y cơ học & nhân quả:** Tái dựng quá trình va chạm bằng tối ưu hóa vật lý khả vi để khôi phục vận tốc trước va chạm, độ biến thiên vận tốc ($\Delta v$), hướng lực đâm chính (`PDOF`), kết hợp chạy mô phỏng giả định phản thực tế (*Counterfactual What-If*) và xuất Biên bản Giám định Hiện trường tự động khóa chặt số liệu vật lý.
4. **Thực chiến, hiệu năng cao & trực quan 3D chuyên nghiệp:** Tối ưu kiến trúc tách 2 luồng để vận hành mượt trên phần cứng phổ thông (GPU 4–8GB VRAM), kết hợp hiển thị không gian Bản sao số 3D (3D Digital Twin) trên nền tảng trực quan hóa đa phương thức chuẩn công nghiệp.

---

## 2. Định Hướng Phát Triển Kỹ Thuật & Tổ Hợp Mã Nguồn Mở Đã Lựa Chọn

Hệ thống được thiết kế theo mô hình mô-đun hóa, kế thừa có chọn lọc các kho mã nguồn mở hàng đầu (SOTA) và bổ sung các thuật toán đóng góp mới ở phần khử thị sai, làm mượt tách nhánh, trường rủi ro dị hướng và bộ giải cơ học khả vi.

### Sơ đồ Ánh xạ Tổ hợp Công nghệ Toàn Hệ thống

```mermaid
flowchart LR
    subgraph P1["1. Hiệu Chuẩn & Nâng 3D/BEV (Phương án Lai)"]
        C1["Tự động: cvg/GeoCalib + Điểm tụ làn xe + Kích thước chuẩn xe"]
        C2["Cố định: Khớp nối Bản đồ Vệ tinh kiểu TrafficLab-3D"]
    end

    subgraph P2["2. Phát Hiện & Bám Vết Đa Chế Độ"]
        T1["Hot-Path: Ultralytics YOLO26-OBB / YOLO11-OBB + BoxMOT (BoostTrack++)"]
        T2["Cold-Path: Ring-Buffer 6s + yangchris11/samurai (Tách mask khi đâm)"]
    end

    subgraph P3["3. Phân Tích Tình Huống Nguy Hiểm"]
        R1["Baseline chuẩn: LibSSM + AutoChengh/EmergencyIndex (MTTC, PET, EI)"]
        R2["Đóng góp mới: Trường Thế năng Rủi ro Dị hướng (DRPF) Ô tô - Xe máy"]
    end

    subgraph P4["4. Pháp Y Va Chạm & Báo Cáo Tự Động"]
        F1["Cơ học khả vi: joe-cormier/pycrash viết lại trên PyTorch Autograd 200Hz"]
        F2["Nhân quả: Mô phỏng Phản thực tế Counterfactual What-If"]
        F3["Ngôn ngữ: VLM API (hướng TrafficInternVL) khóa cứng thông số vật lý"]
    end

    subgraph P5["5. Kiến Trúc Giao Diện Hợp Nhất Kép (Unified Hybrid UI)"]
        U1["Tầng Ứng dụng Chính: Ant Design v5 + MapLibre/deck.gl + React-Three-Fiber + ECharts (3 Không gian theo ngữ cảnh)"]
        U2["Tầng Soi Kỹ thuật Sâu: rerun-io/rerun (.rrd Deep Tensor & Frustum Debugger độc lập)"]
    end

    P1 --> P2 --> P3 --> P4 --> P5
```

### Chi tiết các quyết định công nghệ cốt lõi:

#### 2.1. Phân hệ Hiệu chuẩn Camera & Chuyển đổi Tọa độ Thực (Cơ chế Lai Tự động + Bản đồ Vệ tinh)
* **Chế độ Tự động Không giám sát (Mặc định cho video bất kỳ & tập dữ liệu quốc tế):** Tích hợp **[cvg/GeoCalib](https://github.com/cvg/GeoCalib)** kết hợp phân tích điểm tụ trực giao (Vanishing Points) của dòng phương tiện và thống kê trung vị kích thước chuẩn dòng xe con để khôi phục nội tham số $\mathbf{K}$, góc nghiêng mặt đường và tỷ lệ mét mà không cần khảo sát hiện trường.
* **Chế độ Khớp nối Bản đồ Vệ tinh (Dành cho camera nút giao cố định thực tế):** Kế thừa phương pháp đối chiếu điểm mốc mặt đường với ảnh vệ tinh từ **[duy-phamduc68/TrafficLab-3D](https://github.com/duy-phamduc68/TrafficLab-3D)** nhằm neo chính xác hệ tọa độ nút giao và hạ sai số khoảng cách xuống dưới `2%`.
* **Khử sai số thị sai chiều cao (Parallax-Free Footpoint Lifting):** Xác định vết tiếp đất thực tế của bánh xe từ khung bao xoay theo hướng chuyển động thay vì chiếu tâm khung bao 2D.

#### 2.2. Phân hệ Phát hiện, Bám vết & Khôi phục Động học Phương tiện
* **Luồng Giám sát Thời gian thực (Hot-Path):** Sử dụng **[ultralytics/ultralytics](https://github.com/ultralytics/ultralytics)** (`YOLO26-OBB` / `YOLO11-OBB`) để thu nhận trực tiếp khung bao xoay bám sát góc thân xe, kết hợp bộ bám vết **[mikel-brostrom/boxmot](https://github.com/mikel-brostrom/boxmot)** (`BoostTrack++` hỗ trợ OBB) đảm bảo tốc độ xử lý cao (`45–80 FPS`).
* **Luồng Bám vết Mặt nạ Chống Dính xe khi Va chạm (Cold-Path):** Duy trì bộ đệm vòng **Ring-Buffer 6 giây** trong RAM. Khi phát hiện nguy cơ va chạm cao, hệ thống truy ngược `2.5 giây` trước va chạm để khởi tạo **[yangchris11/samurai](https://github.com/yangchris11/samurai)** (`SAM 2.1 Tiny` tích hợp bộ nhớ chuyển động), giữ nguyên định danh và ranh giới từng xe ngay cả khi hai thân xe biến dạng, chồng lấp hoặc xoay tròn.
* **Làm mượt Động học Tách nhánh (Piecewise Unscented RTS Smoother):** Tách đôi chuỗi quỹ đạo tại điểm gãy cơ học $t_{\text{impact}}$ để khử nhiễu đạo hàm vận tốc/gia tốc mà không làm tù biên độ bước nhảy vận tốc $\Delta v$, đồng thời áp dụng mô hình động học riêng cho xe 4 bánh (*Kinematic Bicycle*) và xe 2 bánh (*High-Agility Unicycle*).

#### 2.3. Phân hệ Đánh giá Xung đột & Phát hiện Tình huống Nguy hiểm
* **Bộ chỉ số An toàn Thay thế Chuẩn hóa (Baseline & Đối sánh):** Kết hợp **[ObliviateRickLin/LibSSM](https://github.com/ObliviateRickLin/LibSSM)** (`TTC` đa giác xoay & `Looming Rate`), **[Yiru-Jiao/SSMsOnPlane](https://github.com/Yiru-Jiao/SSMsOnPlane)** (vector hóa tốc độ cao `TTC2D`, `TAdv/PET`, `ACT`, `MTTC`) và **[AutoChengh/EmergencyIndex](https://github.com/AutoChengh/EmergencyIndex)** (`TDM`, `MFD`, `Emergency Index`).
* **Trường Thế năng Rủi ro Dị hướng Bất đối xứng (Đóng góp trọng tâm):** Xây dựng mô hình trường thế năng rủi ro dạng giải tích đóng (*Closed-Form Gaussian Overlap*) biến thiên theo vận tốc, gia tốc và ma trận bất đối xứng mức độ tổn thương giữa các nhóm phương tiện (*Xe tải / Xe buýt / Ô tô con / Xe máy*), kết hợp Máy trạng thái Động năng để loại bỏ báo động giả khi ùn tắc giao thông.

#### 2.4. Phân hệ Tái dựng Va chạm Vật lý Khả vi, Phản thực tế & Báo cáo Pháp y
* **Bộ giải Cơ học Va chạm Khả vi (Differentiable Crash Solver):** Kế thừa mô hình cơ học va chạm phẳng 3 bậc tự do (Xung lượng – Động lượng Kudlich–Slibar) và ma sát lốp trượt từ **[joe-cormier/pycrash](https://github.com/joe-cormier/pycrash)**, tái cấu trúc hoàn toàn trên đồ thị tính toán khả vi `PyTorch Autograd` ở tần số tích phân `200 Hz` ($\Delta t = 5\text{ ms}$). Hệ thống tối ưu hóa ngược từ quỹ đạo trước và sau va chạm để khôi phục: vận tốc thực trước khi đâm ($v^-$), độ biến thiên vận tốc ($\Delta v$), hướng lực chính (`PDOF`), hệ số phục hồi $e$ và năng lượng biến dạng hấp thụ ($E_{\text{crush}}$).
* **Mô phỏng Phản thực tế Nhân quả (Counterfactual What-If Analysis):** Tự động chạy lại phương trình vật lý với các điều kiện can thiệp chuẩn hóa (*giả sử xe tuân thủ tốc độ tối đa cho phép*, *giả sử người lái phanh sớm hơn 0.5 giây*) để định lượng khả năng phòng tránh tai nạn và mức độ giảm nhẹ chấn thương.
* **Xuất Biên bản Giám định Hiện trường Tự động với Cơ chế Dự phòng 3 Lớp (3-Tier Resilient Reporting):**
  - *Lớp 1 (Chế độ Chính — Cloud VLM API):* Tham khảo cấu trúc phân tích an toàn giao thông từ **[q104769424/2025AICITY_Track2_TrafficInternVL](https://github.com/q104769424/2025AICITY_Track2_TrafficInternVL)**, kết hợp API VLM đám mây (Gemini Flash, tốn `0 GB VRAM` nội bộ) với bảng số liệu vật lý khóa cứng từ Bộ giải Cơ học.
  - *Lớp 2 (Dự phòng AI Nội bộ Offline):* Hỗ trợ gọi mô hình nhỏ lượng tử hóa 4-bit chạy cục bộ qua `Ollama` ngay sau khi giải phóng bộ nhớ GPU của bước bám vết.
  - *Lớp 3 (Dự phòng Tất định Không phụ thuộc Mạng/AI — Deterministic Forensic Template):* Xây dựng bộ quy tắc nghiệp vụ pháp y lắp ghép trực tiếp các thông số $(v^-, \Delta v, \text{PDOF}, E_{\text{crush}}, \text{What-If})$ thành Biên bản Giám định tiếng Việt hoàn chỉnh trong `< 10 ms`, đảm bảo hệ thống hoạt động ổn định tuyệt đối 100% trong mọi điều kiện phòng bảo vệ.

#### 2.5. Phân hệ Giao diện Bản sao số 3D Hợp nhất Kép (Unified Hybrid Digital Twin Architecture)
* **Nguyên tắc thiết kế cốt lõi:** Kết hợp bù trừ thế mạnh của hai hệ sinh thái mã nguồn mở lớn, tuyệt đối không tự vẽ giao diện thô sơ và không nhúng chồng chéo `iframe` gây xung đột ngôn ngữ thiết kế hay phơi bày các nút bấm kịch bản giả tạo ngoài ngữ cảnh nghiệp vụ:
  1. **Tầng Giao diện Ứng dụng Nghiệp vụ Chính (Unified Web Command Center):**
     - Lắp ghép đồng bộ trong một ứng dụng React/TypeScript duy nhất, sử dụng ngôn ngữ thiết kế **showroom trắng–xám nhẹ, gradient tinh tế, khoảng trắng rộng và mở dần thông tin theo ngữ cảnh**: **`Ant Design v5`** (khung bố cục, danh sách luồng video, thẻ cảnh báo, mẫu báo cáo) + **`visgl/deck.gl` & `MapLibre GL JS`** (bản sao số đô thị 3D trên nền bản đồ đường phố thực tế tại Việt Nam) + **`@react-three/fiber` & `@react-three/drei`** (buồng tái dựng pháp y va chạm 3D chi tiết cao với mô hình phương tiện có bánh xe, đèn phanh, vệt lốp trượt, vector xung lực $\mathbf{J}$ và chóp tầm nhìn người lái) + **`Apache ECharts`** (biểu đồ động học tương tác không che khuất dữ liệu).
     - Phân tách rạch ròi theo **3 Không gian Ngữ cảnh Nghiệp vụ**:
       - *Không gian 1 — Giám sát & Phân tích Quỹ đạo:* Quản lý nguồn luồng video/camera thực tế, xem song song Video CCTV và Bản đồ số 3D GIS, tự động phát hiện và gắn thẻ sự kiện (`Near-Miss`, `Collision`) trên trục thời gian (không phơi bày công cụ giả định `What-If` gây thừa thãi).
       - *Không gian 2 — Phòng Tái dựng Pháp y 3D:* Kích hoạt chuyên biệt khi điều tra một sự kiện va chạm cụ thể; cung cấp mô hình phương tiện 3D chi tiết, khóa trạng thái hư hỏng hậu va chạm, vệt lốp trượt và bảng điều khiển **Mô phỏng Giả định "What-If"** đúng ngữ cảnh.
       - *Không gian 3 — Biên bản Giám định & Kiểm định Thực nghiệm:* Hiển thị văn bản Biên bản Giám định chuẩn A4 (kèm ảnh cắt hiện trường và xuất tệp) cùng bảng kết quả đánh giá định lượng (`Ablation Study` & `Benchmark`).
  2. **Tầng Soi Kỹ thuật & Lưu trữ Nhị phân Độc lập (`rerun-io/rerun` Deep Inspector):**
     - Giữ nguyên thế mạnh cốt lõi của `Rerun Studio` ở vai trò **Công cụ Kiểm tra Chuyên sâu Chóp chiếu Camera (Pinhole Frustum) & Đóng gói Hồ sơ Nhị phân `.rrd` Độc lập**. Khi cần đối chứng dữ liệu thô từng mili-giây hoặc lưu trữ bản ghi `.rrd` dự phòng ngoại tuyến, người điều tra mở cửa sổ `Rerun Studio` chuyên biệt từ thanh công cụ kỹ thuật mà không làm rối giao diện vận hành chính.

---

## 3. Đặc Tả Yêu Cầu Hệ Thống (System Requirements Specification)

### 3.1. Yêu cầu Chức năng (Functional Requirements)
* **FR-01 (Thu nhận & Ổn định Video):** Hỗ trợ đầu vào từ tệp video MP4/AVI giám sát giao thông và luồng RTSP; có cơ chế bù rung lắc nhẹ của camera cột cao dựa trên điểm đặc trưng nền tĩnh.
* **FR-02 (Hiệu chuẩn Linh hoạt 2 Chế độ):** Cho phép tự động ước lượng tham số hình học mặt đường từ video bất kỳ, đồng thời hỗ trợ nhập cặp điểm đối chiếu bản đồ vệ tinh khi triển khai tại nút giao xác định.
* **FR-03 (Trích xuất Quỹ đạo Động học BEV):** Xuất chuỗi trạng thái động học $(x, y, v, \psi, a, \omega)$ theo đơn vị mét và giây thực cho từng phương tiện (phân biệt rõ nhóm xe 2 bánh và xe 4 bánh trở lên).
* **FR-04 (Phát hiện & Phân loại Tình huống Nguy hiểm):** Tính toán thời gian thực các chỉ số `2D-OBB SSMs` và `DRPF`; phân loại chính xác 4 trạng thái: *Lưu thông bình thường*, *Đông đúc/Chờ đèn đỏ*, *Cảnh báo xung đột / Suýt va chạm (Near-Miss)*, và *Va chạm cơ học (Collision)*; tổng hợp bản đồ nhiệt vùng rủi ro cao tại nút giao.
* **FR-05 (Tái dựng Va chạm Cơ học):** Tự động cắt cửa sổ sự kiện từ Ring-Buffer, tách mặt nạ `SAMURAI`, giải bài toán tối ưu hóa ngược tìm bộ thông số va chạm pháp y $(v_A^-, v_B^-, v_A^+, v_B^+, \Delta v, \text{PDOF}, e, \mu_{\text{tire}}, E_{\text{crush}})$.
* **FR-06 (Mô phỏng Giả định & Xuất Biên bản Pháp y):** Tự động chạy tối thiểu 2–3 kịch bản phản thực tế *What-If* cho mỗi ca va chạm và sinh Biên bản Giám định Hiện trường hoàn chỉnh tiếng Việt qua VLM.
* **FR-07 (Trực quan hóa 3D Digital Twin & Lưu trữ Hồ sơ):** Truyền luồng hiển thị trực tiếp lên `Rerun Studio` và cho phép xuất tệp bản ghi `.rrd` độc lập để trình chiếu lại toàn bộ không gian 3D của từng vụ việc bất kỳ lúc nào.

### 3.2. Yêu cầu Phi chức năng & Tối ưu Phần cứng Mục tiêu (Non-Functional Requirements)
* **Cấu hình Phần cứng Triển khai & Kiểm thử Thực tế:**
  - **CPU:** Intel Core i5-9300H (4 nhân / 8 luồng) | **RAM:** 16 GB | **Lưu trữ:** Ổ cứng `D:\` (> 160 GB khả dụng).
  - **GPU:** **NVIDIA GeForce GTX 1650 (4 GB VRAM, kiến trúc Turing, Driver 573.22)**.
  - **Môi trường Thực thi:** Đóng gói môi trường ảo `Python 3.12` độc lập tại `D:\DATN2026_ThanhNha\.venv` (tách biệt với Python 3.14 hệ thống để tương thích tuyệt đối với các gói biên dịch C++/CUDA của `PyTorch`, `BoxMOT`, `SAM 2.1` và `Rerun SDK`).
* **NFR-01 (Quản trị Bộ nhớ VRAM Nghiêm ngặt cho GPU 4 GB):** Áp dụng cơ chế **Luân chuyển VRAM Tuần tự (Sequential VRAM Offloading)** — tại mọi thời điểm chỉ giữ tối đa một mô hình học sâu trên GPU (dưới `1.6 GB VRAM`), tự động giải phóng bộ nhớ đệm CUDA khi chuyển trạng thái từ *Hot-Path* (`YOLO-OBB`) sang *Cold-Path* (`SAMURAI`), đồng thời tránh lỗi tràn số `NaN` của định dạng FP16 thuần trên kiến trúc Turing GTX 16xx. Luồng giám sát đạt $\ge 30\text{ FPS}$ và luồng tái dựng hoàn tất trong dưới `5 giây/vụ`.
* **NFR-02 (Độ chính xác Vật lý & Hình học):** Sai số ước lượng vận tốc phương tiện đạt $< 8\%$ ở chế độ tự hiệu chuẩn và $< 5\%$ ở chế độ khớp nối bản đồ vệ tinh trên các tập dữ liệu chuẩn có Ground-Truth. Nghiệm tái dựng va chạm bắt buộc thỏa mãn định luật bảo toàn động lượng và điều kiện tiêu tán động năng ($\Delta E_k \ge 0$).
* **NFR-03 (Tính Giải thích được & Chống Ảo giác):** Mọi kết luận cảnh báo và biên bản giám định đều truy xuất được về các đại lượng vật lý đo đếm rõ ràng; không sử dụng số liệu tự suy diễn từ mô hình ngôn ngữ.
* **NFR-04 (Kiến trúc Mở & Độc lập Mô-đun):** Tách biệt rõ ràng giao diện dữ liệu giữa 5 khối (Calibration, Perception/Kinematics, Risk Engine, Forensic Solver, Rerun Visualizer) để dễ dàng thực hiện thí nghiệm đánh giá từng phần (*Ablation Study*) trong báo cáo khóa luận.
* **NFR-05 (Khả dụng Giao diện & Phân tầng Thông tin):** Giao diện nghiệp vụ phải sử dụng cỡ chữ nội dung tối thiểu `14px`, hoạt động tốt ở `1366×768` và `1920×1080`, chỉ hiển thị thông tin kỹ thuật chuyên sâu khi người dùng chủ động mở, tránh thanh cuộn lồng nhau và bảo đảm mỗi không gian có một hành động chính rõ ràng.

---

## 4. Chiến Lược Dữ Liệu, Kịch Bản Trình Diễn & Phương Pháp Kiểm Định

### 4.1. Chiến lược Dữ liệu: Trọng tâm Giao thông Việt Nam — Bổ trợ Chuẩn Quốc tế
1. **Nhóm Dữ liệu Chính (Trình diễn & Đánh giá Thực tiễn tại Việt Nam):**
   - **Luồng giao thông hỗn hợp nút giao đô thị:** Khai thác tập dữ liệu **MMLab UIT Ho Chi Minh Traffic Dataset** (các đoạn quay nút giao thực tế tại TP.HCM), trích xuất luồng từ cổng camera giao thông đô thị (`giaothong.hochiminhcity.gov.vn` / camera nút giao Hà Nội, Đà Nẵng) với mật độ xe máy cao, dòng xe cắt chéo không phân làn.
   - **Tập tình huống Xung đột & Va chạm CCTV tại Việt Nam (`VN-CCTV-Safety`):** Tuyển chọn các đoạn băng ghi hình camera giám sát nút giao / camera an ninh góc cao ghi lại các pha suýt va chạm (*near-miss* tạt đầu, vượt đèn đỏ, phanh gấp) và các vụ va chạm thực tế giữa ô tô – xe máy tại Việt Nam (đối chiếu kích thước mặt đường theo quy chuẩn vạch sơn QCVN 41:2024/BGTVT).
2. **Nhóm Dữ liệu Bổ trợ (Kiểm định Định lượng Học thuật có Ground-Truth):**
   - **[TUMTraf-Accid3nD](https://github.com/tum-traffic-dataset/tumtraf-a):** Dùng nhãn 3D LiDAR trạm cố định để chấm điểm sai số tuyệt đối của thuật toán ước lượng vận tốc trước va chạm (`RMSE`), quỹ đạo (`ADE/FDE`) và góc đâm.
   - **[CADP](https://github.com/ankitshah009/CarCrash_forecasting_and_detection):** Bổ trợ đánh giá chỉ số cảnh báo sớm tai nạn (`mTTA`) trên đa dạng góc quay camera giám sát.

### 4.2. Kịch bản Vận hành & Trình diễn Tối ưu (Xen kẽ Thuyết trình Slide & Demo Sống)
* **Chế độ 1 — Trình chiếu Tức thì Xen kẽ Slide (Zero-Latency `.rrd` Case Library):** Đóng gói sẵn kết quả phân tích của 3 kịch bản điển hình (*Lưu thông đông đúc chờ đèn đỏ không báo giả*, *Tình huống suýt va chạm xe máy – ô tô*, và *Hồ sơ tái dựng pháp y 3D vụ va chạm + đối sánh What-If*) dưới định dạng tệp bản ghi `.rrd` của `Rerun`. Khi thuyết trình đến từng chương trên Slide, mở trực tiếp tệp `.rrd` tương ứng trong `< 0.5 giây` để xoay không gian 3D 60 FPS, tua từng mili-giây xung lực mà không gây trễ nhịp bài nói.
* **Chế độ 2 — Chạy Phân tích Trực tiếp tại Phòng Bảo vệ (Live Analysis Launcher):** Cung cấp bảng điều khiển gọn nhẹ cho phép chọn trực tiếp một tệp video MP4 bất kỳ, chạy toàn bộ pipeline xử lý trên GPU `GTX 1650` và truyền luồng kết quả trực tiếp sang `Rerun Studio` kèm xuất Biên bản Giám định ngay tại chỗ khi Hội đồng yêu cầu kiểm tra thực tế.

---

## 5. Lộ Trình Nghiên Cứu & Triển Khai

### Mốc đánh giá thực tế ngày 04/12/2026

* **Giai đoạn 0 — Nghiên cứu và thiết kế:** Đã hoàn thành phần lớn tài liệu kiến trúc và phân tích repo.
* **Giai đoạn 1 — Hiệu chuẩn, perception và động học:** Đã có prototype chạy YOLO11n + BoostTrack, chiếu đế tiếp đất và Piecewise RTS. Chưa hoàn tất YOLO-OBB, tự hiệu chuẩn trong luồng upload và kiểm định trên dữ liệu độc lập.
* **Giai đoạn 2 — Phân tích rủi ro:** Đã có DRPF, MTTC/Emergency Index rút gọn và FSM trên dữ liệu mô phỏng; cần đánh giá lại trên video thật có nhãn.
* **Giai đoạn 3 — Pháp y và báo cáo:** Đã có bộ giải PyTorch, What-If, báo cáo và Rerun cho case mô phỏng. Ring-buffer, SAMURAI và cold-path tự động cho video upload chưa hoàn tất.
* **Giai đoạn 4 — Thực nghiệm và hoàn thiện:** Mới có benchmark mô phỏng bước đầu; chưa đủ cho kết luận Chương 4.

Trạng thái tổng thể hiện nay là **functional prototype nằm giữa Giai đoạn 2 và Giai đoạn 3**. Kế hoạch chi tiết theo thời gian, gate kiểm chứng và thứ tự ưu tiên được quản lý tại [`KE_HOACH_PHAT_TRIEN_2026_2027.md`](KE_HOACH_PHAT_TRIEN_2026_2027.md).

---

## 6. Nhật Ký Yêu Cầu & Quyết Định Thiết Kế (Living Requirements Log)

*(Mục này dùng để ghi nhận liên tục mọi yêu cầu bổ sung, tinh chỉnh phạm vi và quyết định kỹ thuật mới của tác giả trong suốt quá trình phát triển dự án)*

| Ngày cập nhật | Mã quyết định | Nội dung chốt định hướng / Yêu cầu bổ sung | Trạng thái |
| :--- | :--- | :--- | :--- |
| `2026-11-18` | `DEC-01` | Khởi tạo dự án chính thức `DATN2026_ThanhNha`; xác lập kiến trúc 4 phân hệ chia tách 2 luồng *Hot-Path* (nhẹ, chạy thời gian thực) và *Cold-Path* (giám định chuyên sâu khi có sự kiện) để tối ưu cho phần cứng phổ thông. | Đã chốt |
| `2026-11-18` | `DEC-02` | Chọn **`rerun-io/rerun`** (Phương án 1A) làm nền tảng Giao diện Digital Twin 3D chính thức nhằm đảm bảo chất lượng đồ họa công nghiệp 60 FPS, đồng bộ đa khung nhìn mà không tự sinh giao diện WebGL thủ công. | Đã chốt |
| `2026-11-18` | `DEC-03` | Chọn cơ chế **Hiệu chuẩn Lai** (Phương án 2C): kết hợp tự hiệu chuẩn `cvg/GeoCalib` cho video bất kỳ và khớp nối bản đồ vệ tinh kiểu `TrafficLab-3D` cho nút giao cố định. | Đã chốt |
| `2026-11-18` | `DEC-04` | Chọn tổ hợp **`Ultralytics YOLO-OBB` + `BoxMOT (BoostTrack++)` + `SAMURAI`** (Phương án 3A) để vừa bám sát góc xoay phương tiện vừa chống dính khung bao khi đâm va. | Đã chốt |
| `2026-11-18` | `DEC-05` | Chọn tổ hợp **`LibSSM` + `EmergencyIndex` kết hợp Trường Thế năng Rủi ro Dị hướng `DRPF`** (Phương án 4A) để giải quyết bài toán giao thông hỗn hợp Ô tô – Xe máy. | Đã chốt |
| `2026-11-18` | `DEC-06` | Chọn kết hợp đầy đủ **Bộ giải Vật lý Khả vi từ nền tảng `pycrash` + Mô phỏng Phản thực tế *What-If* + Xuất Biên bản Pháp y qua VLM API khóa cứng số liệu** (Phương án 5A + 5B). | Đã chốt |
| `2026-11-18` | `DEC-07` | Xác nhận cấu hình phần cứng mục tiêu (`i5-9300H`, `16GB RAM`, `GTX 1650 4GB VRAM`); áp dụng cơ chế luân chuyển VRAM tuần tự chống tràn bộ nhớ 4GB và môi trường ảo `Python 3.12` độc lập trong `D:\DATN2026_ThanhNha`. | Đã chốt |
| `2026-11-18` | `DEC-08` | Xác lập chiến lược dữ liệu lấy **Giao thông hỗn hợp thực tế tại Việt Nam** làm trọng tâm trình diễn chính; các tập quốc tế (`TUMTraf-Accid3nD`, `CADP`) đóng vai trò bổ trợ kiểm định định lượng sai số vật lý. | Đã chốt |
| `2026-11-18` | `DEC-09` | Thiết kế kịch bản vận hành kép tối ưu cho buổi bảo vệ: **Thư viện bản ghi `.rrd` mở tức thì xen kẽ Slide thuyết trình** kết hợp **Live Launcher chạy trực tiếp video mới** theo yêu cầu của Hội đồng; bổ sung `Yiru-Jiao/SSMsOnPlane` để hoàn thiện bộ SSM 2D vector hóa. | Đã chốt |
| `2026-11-18` | `DEC-10` | Bổ sung **Cơ chế Dự phòng 3 Lớp** cho mô-đun xuất Biên bản Giám định (Cloud VLM API $\rightarrow$ Local Quantized Model $\rightarrow$ Khung mẫu Pháp y Tất định Offline) đảm bảo hoạt động 100% không phụ thuộc mạng Internet. | Đã chốt |
| `2026-11-18` | `DEC-11` | Xác nhận đề tài đã được duyệt chính thức; áp dụng cơ chế **Tích hợp Kép 0% Rủi ro (Zero-Failure Defense Mode)** ở Phân hệ Hiển thị & Báo cáo: kết hợp song song trình mở tức thì hồ sơ `.rrd` (`< 0.3s`) với trình phân tích trực tiếp *Live Launcher*, đồng thời luôn sinh trước Biên bản Pháp y Tất định Offline làm nền tảng bất tử trước khi gọi lớp làm giàu ngữ cảnh VLM. Khởi dựng phiên bản mẫu thu gọn (`prototype/`) để kiểm chứng toàn trình. | Đã chốt |
| `2026-11-18` | `DEC-12` | Nâng cấp lên **Kiến trúc Giao diện Hợp nhất Kép (Unified Hybrid UI)**: loại bỏ cách bọc `iframe` rời rạc và các nút bấm bài mẫu ngoài ngữ cảnh; xây dựng giao diện chính đồng nhất bằng bộ thư viện lớn **`Ant Design v5` + `MapLibre/deck.gl` + `React-Three-Fiber/drei` + `Apache ECharts`** chia theo 3 không gian nghiệp vụ thực chiến (*Giám sát*, *Phòng Pháp y 3D & What-If*, *Biên bản & Thực nghiệm*), đồng thời kết hợp **`Rerun Studio` (`.rrd`)** làm tầng soi kỹ thuật sâu và lưu trữ dự phòng độc lập. | Đã chốt |
| `2026-12-04` | `DEC-13` | Thay định hướng giao diện tối và dày đặc bằng **ngôn ngữ showroom trắng–xám nhẹ, gradient tinh tế, khoảng trắng rộng và Progressive Disclosure**; giữ nguyên ba không gian nghiệp vụ nhưng giảm thông tin luôn hiển thị. | Đã chốt định hướng, chờ duyệt kế hoạch triển khai |
| `2026-12-04` | `DEC-14` | Đánh giá lại trạng thái: dự án là functional prototype giữa Giai đoạn 2–3; ưu tiên tiếp theo là khóa baseline, tái thiết kế UI, nối pipeline video thật và kiểm định học thuật trước khi thêm công nghệ P2. | Chờ phê duyệt kế hoạch |
