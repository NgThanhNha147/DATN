# V-ForensicTwin — Hệ Thống Phân Tích Quỹ Đạo Phương Tiện, Phát Hiện Tình Huống Nguy Hiểm & Tái Dựng Va Chạm Giao Thông Từ Video Giám Sát

* **Đồ án Tốt nghiệp Đại học (2026)** — Tác giả: **Thanh Nhã** (`DATN2026_ThanhNha`)
* **Kiến trúc đang chạy:** Một lượt xử lý MP4 rồi mới giám định (cold-path ±2 s / `MIN_SAMPLES` 8). GTX 1650 đã đo E2E trên máy này — xem `data/runs/GPU_MEASUREMENT_STATUS.md`.

---

## Trạng Thái Dự Án — 21/12/2026

* Giai đoạn A và B đã khóa: baseline tái lập, giao diện showroom trắng–xám, và kiểm thử lõi.
* Catalog live hiện có 0 clip đủ bằng chứng để dựng va chạm. PTZ423 giữ lượt quay đầu. Hai báo cáo l_eiP và NQ I-35 đã rút sau khi đối chiếu video gốc. [Manifest CADP](data/labels/cadp/MANIFEST.md)
* VIVU chạy đủ 1.744 frame với ByteTrack. Bước nhận diện và tracking đạt 41,88 FPS trên GTX 1650, còn 10 track sau lọc và 0,66% quan sát chạm biên. Báo cáo trước/sau nằm tại `data/runs/vivu_upgrade_before_after.json`.
* Bộ đánh giá event đã có tại `src/evaluation/event_benchmark.py`, nhưng hiện khóa ở `blocked_missing_reviewed_labels` vì chưa có nhãn exact do người duyệt xác nhận.
* Công cụ công việc tiếp theo đã có sẵn. Gán box bằng `python scripts/annotate_night_cctv.py`, ghi nhãn sự kiện bằng `python -m src.evaluation.event_labeler`, kiểm tra GCP bằng `python scripts/evaluate_gcp.py`.
* YOLO11n đã sinh box gợi ý cho 610 ảnh tại `data/labels/night_cctv_v1/annotations/prelabels`. Tập gồm 600 ảnh ban đầu và 10 ảnh test bổ sung quanh thời điểm hai xe chạm nhau trong VIVU.
* Hàng đợi annotation ưu tiên VIVU có thể mở bằng `python scripts/annotate_night_cctv.py --queue data/labels/night_cctv_v1/annotations/review_queue.json`.
* Có thể mở nhanh GUI gán nhãn và GCP picker bằng `powershell -ExecutionPolicy Bypass -File scripts/open_review_tools.ps1`.
* Training gate kiểm tra ảnh, nhãn YOLO và trạng thái duyệt. Bộ đánh giá và bộ huấn luyện đối chiếu dữ liệu Ultralytics nạp với manifest.
* Detection benchmark đã có bước ánh xạ class COCO của checkpoint YOLO11n sang 6 class của night-CCTV trước khi tính P/R/mAP.
* Có 3.794 box gợi ý của detector. Trong GUI, nút **Load VIVU draft boxes** nạp các box và ghi chú nháp cho 75 ảnh VIVU.
* Contact sheet của bản nháp nằm tại `data/runs/vivu_assisted_review_draft_contact_sheet.jpg`, còn bảng ghi chú nằm tại `data/runs/vivu_assisted_review_draft_contact_sheet.md`.
* Audit cấu trúc bản nháp nằm tại `data/runs/vivu_assisted_review_draft_audit.md`. Audit hiện có 0 lỗi tọa độ, 13 frame rỗng và vẫn yêu cầu người duyệt xác nhận.
* Có thể chạy lại audit bằng `python scripts/audit_vivu_assisted_draft.py`.
* Smoke runtime của augmentation ban đêm được lưu tại `data/runs/night_augmentation_runtime_smoke.json`.
* Tiến độ lưu nhãn nằm tại `data/runs/night_cctv_annotation_audit.md`.
* ByteTrack có gợi ý track ID cho 600 ảnh ban đầu tại `data/labels/night_cctv_v1/annotations/pretracks.json`. Các ID này cần người duyệt xác nhận.
* Gói review VIVU tại `data/runs/vivu_manual_review_packet.md` cho thấy trong cửa sổ `7,5–9,5 giây` pipeline hiện chỉ giữ được `1` track ứng viên, nên chưa đủ dữ liệu để chọn cặp va chạm.
* Báo cáo trạng thái kế hoạch được sinh bằng `python scripts/plan_status.py` tại `data/runs/PLAN_EXECUTION_STATUS.md`.
* GCP có thể thu thập trực tiếp trên ảnh bằng `python scripts/collect_gcp.py <template.json> <image.jpg>`.
* Đã quét confidence `0,10–0,40` trên 240 frame TUMTraf có nhãn. F1 cao nhất trong mẫu là `0,8186` tại `0,10`. Báo cáo: `data/runs/tumtraf_confidence_sweep.json`.
* Full BoostTrack trial trên VIVU đạt `37,32 FPS` nhưng có `29` fragmented tracks và gap dài nhất `139 frame`, nên ByteTrack vẫn được giữ cho production. Chi tiết: `data/runs/vivu_boosttrack_full_trial.json`.
* Raw detection threshold sweep trên VIVU cho thấy `0,10` giữ >=2 detections ở `59/61` frame, còn `0,24` chỉ `23/61`. Báo cáo: `data/runs/vivu_raw_detection_threshold_sweep.json`.
* Đã thử ByteTrack với `track_thresh=0,10` thật sự. Trong cửa sổ VIVU, cấu hình này chỉ đạt `16/61` frame có >=2 track, thấp hơn cấu hình mặc định `19/61`, nên chưa áp dụng.
* `real_traffic_cctv.mp4` đã được xử lý hai lần bằng YOLO11n + BoostTrack trên CPU. Hiệu chuẩn không đạt cổng nên vận tốc mét/giây không được công bố. Báo cáo: `data/runs/real_traffic_cctv_report.json`.
* Torch `2.14.1+cu126` trên **GTX 1650** (`gtx_1650_measured=true`): E2E YOLO+BoostTrack ~**49,3 FPS** / **56,2 MB** (`gtx1650_e2e_boosttrack.json`); detector-only ~23,7 FPS. OBB trial → `defer_keep_yolo11n_aabb`.
* TUMTraf-Accid3nD **train1–5** all-cameras: agg **67209** frame, vehicle F1≈0.71 (`tumtraf_trains_present_detection.json`). `international_labeled` vẫn `partial` (thiếu CADP box P/R + nhãn VN).
* Ba case trên giao diện là mô phỏng nội bộ. Tên Phú Nhuận, Khuất Duy Tiến và Hàng Xanh không phải camera thật tại các địa điểm đó.
* Bảng ablation: `python -m src.evaluation.benchmark_suite`. Ch.4 evidence: `CHAPTER4_EVIDENCE_TABLE.md` (`international_accuracy_complete=false`).
* SAMURAI giữ `not_enabled`. Các blocker còn lại là gán box/track ID thủ công cho dataset đêm, nhãn exact thời điểm/cặp xe và GCP đo độc lập — xem `KE_HOACH_NANG_CAP_NHAN_DIEN_TRACKING_3D.md`.

Kế hoạch, cổng chưa đạt và giới hạn bằng chứng nằm ở [`KE_HOACH_PHAT_TRIEN_2026_2027.md`](KE_HOACH_PHAT_TRIEN_2026_2027.md). Thuyết minh và slide cùng ngày nằm ở [`THUYET_MINH_KHOA_LUAN.md`](THUYET_MINH_KHOA_LUAN.md) và [`SLIDE_BAO_VE.md`](SLIDE_BAO_VE.md). Checklist diễn tập ngoại tuyến (Phase F, chưa kết thúc): [`DEFENSE_REHEARSAL_CHECKLIST.md`](DEFENSE_REHEARSAL_CHECKLIST.md); ghi chú agent vs human: [`data/runs/OFFLINE_REHEARSAL_NOTES.md`](data/runs/OFFLINE_REHEARSAL_NOTES.md).

---

## 1. Điểm Nhấn Kiến Trúc & Đóng Góp Học Thuật

1. **Hiệu chuẩn và khử thị sai (`src/calibration/`):** Điểm đối chiếu thủ công, hoặc điểm tụ trực giao và chiều dài sedan 4,55 m. Nếu cổng thất bại, vận tốc mét bị giữ. Trên lưới mô phỏng 405 mẫu, sai số tâm khung giảm từ 4,811 m xuống 1,922 m (60,1%). Đây không phải đo hiện trường.
2. **Làm mượt Động học Hai chiều Tách nhánh (`src/kinematics/`):** Áp dụng bộ làm mượt Rauch–Tung–Striebel (`Piecewise RTS Smoother`) tách đôi chuỗi lọc tại điểm gãy cơ học $t_c$, vừa khử nhiễu đo lường camera vừa bảo toàn nguyên vẹn bước nhảy vận tốc tức thời $\Delta v$.
3. **DRPF và máy trạng thái (`src/risk_engine/`):** Trên 10 tình huống hình học nội bộ, DRPF/FSM có F1 1,0 và 0% báo giả trong hàng chờ thiết kế; TTC một chiều có F1 0,8 và 66,7% báo giả trên cùng hàng chờ. Tập này không phải dữ liệu hiện trường.
4. **Tái dựng Va chạm Khả vi `PyTorch Autograd` & Phản thực tế Nhân quả (`src/crash_forensics/`):** Giải ngược hệ phương trình cơ học va chạm phẳng 3 bậc tự do `Kudlich–Slibar` và tích phân trượt lốp `200 Hz` để khôi phục vận tốc trước va chạm ($v^-$), $\Delta v$, `PDOF`, năng lượng biến dạng $E_{\text{crush}}$, vệt lốp trượt và kiểm chứng kịch bản giả định *Counterfactual What-If*.
5. **Giao diện 3 không gian (`web_ui/`) và biên bản offline (`src/reporting/`):** Giám sát video, mô phỏng pháp y 2.5D/3D từ quỹ đạo và hồ sơ. Lớp ENU/GIS đã bỏ khỏi giao diện; viewer không phải quét 3D hiện trường. Bản demo dùng biên bản tất định, không gọi VLM. Tệp `.rrd` là cửa sổ soi riêng.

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
├── web_ui/                              # Giao diện React prototype (Ant Design v5 + R3F + ECharts)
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
* **Chạy chế độ phát triển hiện tại:**
  ```powershell
  # Terminal 1 - API
  D:\DATN2026_ThanhNha\.venv\Scripts\python.exe -m uvicorn src.api.server:app --host 127.0.0.1 --port 8080
  # Terminal 2 - Vite hot reload
  cd D:\DATN2026_ThanhNha\web_ui
  npm run dev -- --host 127.0.0.1
  ```
  Mở `http://127.0.0.1:5173` khi phát triển giao diện; bản build production được API phục vụ tại `http://127.0.0.1:8080`.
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
