# V-ForensicTwin — Hệ Thống Phân Tích Quỹ Đạo Phương Tiện, Phát Hiện Tình Huống Nguy Hiểm & Tái Dựng Va Chạm Giao Thông Từ Video Giám Sát

* **Đồ án Tốt nghiệp Đại học (2026)** — Tác giả: **Thanh Nhã** (`DATN2026_ThanhNha`)
* **Kiến trúc cốt lõi:** Hệ thống An toàn & Pháp y Giao thông Lai Vật lý – Thần kinh (*Neuro-Physical Traffic Safety & Collision Forensics*) vận hành trên kiến trúc 2 luồng bất đồng bộ (*Hot-Path / Cold-Path*), tối ưu hóa cho cấu hình GPU phổ thông (`NVIDIA GeForce GTX 1650 4GB VRAM`).

---

## Trạng Thái Dự Án — 07/12/2026

* Giai đoạn A và B đã khóa: baseline tái lập, giao diện showroom trắng–xám, và kiểm thử lõi.
* `real_traffic_cctv.mp4` đã được xử lý hai lần bằng YOLO11n + BoostTrack trên CPU. Hiệu chuẩn không đạt cổng nên vận tốc mét/giây không được công bố. Báo cáo: `data/runs/real_traffic_cctv_report.json`.
* Máy đo hiện tại dùng `torch 2.15.0+cpu`, không có CUDA. GTX 1650 vẫn là cấu hình mục tiêu, chưa phải số đã đo.
* Ba case trên giao diện là mô phỏng nội bộ. Tên Phú Nhuận, Khuất Duy Tiến và Hàng Xanh không phải camera thật tại các địa điểm đó.
* Bảng ablation sinh lại bằng `python -m src.evaluation.benchmark_suite`. Số liệu thuộc mô phỏng có nhãn, chưa có tập quốc tế.
* SAMURAI chưa được bật.

Kế hoạch, cổng chưa đạt và giới hạn bằng chứng nằm ở [`KE_HOACH_PHAT_TRIEN_2026_2027.md`](KE_HOACH_PHAT_TRIEN_2026_2027.md).

---

## 1. Điểm Nhấn Kiến Trúc & Đóng Góp Học Thuật

1. **Hiệu chuẩn Lai & Khử Sai số Thị sai Chiều cao (`src/calibration/`):** Kết hợp tự hiệu chuẩn điểm tụ trực giao và neo bản đồ địa lý WGS84 thực tế tại Việt Nam, nâng điểm tiếp đất bánh xe lên mặt phẳng BEV. Benchmark mô phỏng hiện tại ghi nhận mức giảm sai số `60.1%`; kết quả cần được kiểm định tiếp trên dữ liệu độc lập.
2. **Làm mượt Động học Hai chiều Tách nhánh (`src/kinematics/`):** Áp dụng bộ làm mượt Rauch–Tung–Striebel (`Piecewise RTS Smoother`) tách đôi chuỗi lọc tại điểm gãy cơ học $t_c$, vừa khử nhiễu đo lường camera vừa bảo toàn nguyên vẹn bước nhảy vận tốc tức thời $\Delta v$.
3. **Trường Thế năng Rủi ro Dị hướng Bất đối xứng & Khóa Trạng thái Hậu Tai nạn (`src/risk_engine/`):** Tích hợp các chỉ số đa giác xoay (`2D-TTC`, `MTTC`, `Emergency Index`) cùng trường rủi ro giải tích đóng `DRPF` tối ưu cho dòng xe hỗn hợp Ô tô – Xe máy, triệt tiêu báo động giả khi ùn tắc dừng chờ đèn đỏ và giữ khóa trạng thái phương tiện hư hỏng sau va chạm.
4. **Tái dựng Va chạm Khả vi `PyTorch Autograd` & Phản thực tế Nhân quả (`src/crash_forensics/`):** Giải ngược hệ phương trình cơ học va chạm phẳng 3 bậc tự do `Kudlich–Slibar` và tích phân trượt lốp `200 Hz` để khôi phục vận tốc trước va chạm ($v^-$), $\Delta v$, `PDOF`, năng lượng biến dạng $E_{\text{crush}}$, vệt lốp trượt và kiểm chứng kịch bản giả định *Counterfactual What-If*.
5. **Giao diện Hợp nhất 3 Không gian Theo Ngữ cảnh & Báo cáo 3 Lớp 0% Rủi ro (`web_ui/` & `src/reporting/`):**
   - **Không gian 1:** Trung tâm Giám sát Video (`YOLO11 + BoostTrack`) đồng bộ với Bản đồ Số Đô thị 3D (`MapLibre GL + Uber deck.gl`).
   - **Không gian 2:** Phòng Tái dựng Pháp y Va chạm 3D chi tiết cao (`React-Three-Fiber + Apache ECharts`) và công cụ điều tra nhân quả *What-If*.
   - **Không gian 3:** Biên bản Giám định Hiện trường chuẩn A4 (Cơ chế 3 lớp: *Grounded VLM API $\rightarrow$ Local AI $\rightarrow$ Lõi Pháp y Tất định Offline*), kết quả kiểm định thực nghiệm *Ablation Study* và tầng soi dữ liệu thô **`Rerun 3D Deep Inspector` (`.rrd`)**.

---

## 2. Cấu Trúc Thư Mục Dự Án

```text
D:\DATN2026_ThanhNha\
├── HUONG_PHAT_TRIEN_VA_YEU_CAU.md       # Tài liệu gốc đặc tả yêu cầu & nhật ký quyết định thiết kế
├── ARCHITECTURE_DEEP_DIVE.md            # Phân tích chuyên sâu toán học, cơ học & 8 sơ đồ hệ thống
├── PHAN_TICH_MA_NGUON_REPO.md           # Giải phẫu mã nguồn các repo GitHub kế thừa & đấu nối tensor
├── DE_CUONG_VA_KICH_BAN_THAO_TAC.md     # Đề cương 5 chương & quy trình thao tác theo 3 không gian
├── KE_HOACH_PHAT_TRIEN_2026_2027.md     # Kế hoạch chi tiết theo thời gian, gate kiểm chứng & ưu tiên
├── BASELINE_2026-12-04.md                # Mốc môi trường, kiểm thử và giới hạn trước refactor
├── requirements.txt                      # Phụ thuộc Python trực tiếp đã khóa phiên bản
├── verify_project.ps1                    # Kiểm thử lõi, API và build frontend
├── src/                                 # Lõi xử lý Backend Python 3.12 (FastAPI, PyTorch, YOLO11, BoxMOT)
│   ├── core/                            # Quản trị bộ nhớ VRAM 4GB & Bộ vẽ chữ tiếng Việt TrueType
│   ├── calibration/                     # Hiệu chuẩn Lai & Khử thị sai chiều cao phương tiện
│   ├── perception/                      # Xử lý luồng Video YOLO11 + BoostTrack & Sinh luồng nút giao VN
│   ├── kinematics/                      # Bộ làm mượt tách nhánh Piecewise RTS Smoother
│   ├── risk_engine/                     # 2D-OBB SSMs, Trường rủi ro DRPF & Máy trạng thái FSM
│   ├── crash_forensics/                 # Bộ giải va chạm khả vi PyTorch 200Hz & Mô phỏng What-If
│   ├── reporting/                       # Bộ xuất Biên bản Giám định 3 lớp (0% rủi ro mất mạng)
│   ├── evaluation/                      # Bộ chạy thực nghiệm định lượng & Ablation Study (Chương 4)
│   ├── visualization/                   # Bộ xuất hồ sơ nhị phân .rrd cho Rerun Deep Inspector
│   └── api/                             # Máy chủ FastAPI hợp nhất (Cổng 8080)
├── web_ui/                              # Giao diện React prototype (Ant Design v5 + deck.gl + R3F + ECharts)
├── data/DATA_MANIFEST.md                 # Nguồn gốc và phân loại dữ liệu thật/mô phỏng/dẫn xuất
├── tests/                               # Bộ kiểm thử tự động toàn trình toán học & cơ học
└── start_system.bat                     # Tệp khởi chạy toàn bộ hệ thống bằng 1 cú nhấp chuột
```

---

## 3. Hướng Dẫn Khởi Chạy Nhanh

* **Cài đặt Python trong môi trường ảo đã tạo:**
  ```powershell
  D:\DATN2026_ThanhNha\.venv\Scripts\python.exe -m pip install -r requirements.txt
  ```
* **Cài đặt và build frontend:**
  ```powershell
  cd D:\DATN2026_ThanhNha\web_ui
  npm ci
  npm run build
  ```
* **Khởi chạy toàn bộ hệ thống (Giao diện Web Hợp nhất + API + Rerun Inspector):**
  Nhấp đúp trực tiếp vào tệp **`start_system.bat`** (hoặc mở trình duyệt tại địa chỉ `http://127.0.0.1:8080`).
* **Chạy toàn bộ gate baseline:**
  ```powershell
  powershell -ExecutionPolicy Bypass -File D:\DATN2026_ThanhNha\verify_project.ps1
  ```
* **Chỉ chạy kiểm thử tự động các định luật toán học & vật lý:**
  ```powershell
  D:\DATN2026_ThanhNha\.venv\Scripts\python.exe tests\test_core_pipeline.py
  ```
* **Sinh lại bảng ablation và đo video thật đang có:**
  ```powershell
  D:\DATN2026_ThanhNha\.venv\Scripts\python.exe -m src.evaluation.benchmark_suite
  D:\DATN2026_ThanhNha\.venv\Scripts\python.exe -m src.perception.real_video_report
  ```
