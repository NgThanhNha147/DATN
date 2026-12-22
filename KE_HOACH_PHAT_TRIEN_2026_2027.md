# Kế Hoạch Phát Triển V-ForensicTwin — Bản Chờ Phê Duyệt

* **Ngày lập kế hoạch:** 04/12/2026
* **Chu kỳ đề xuất:** 05/12/2026 – 21/02/2027
* **Trạng thái:** Chờ tác giả đồ án phê duyệt
* **Nguyên tắc thực thi:** Chỉ đánh dấu hoàn thành khi có mã và bằng chứng kiểm thử tái lập được
* **Phạm vi:** Giao diện, pipeline video thực, hiệu chuẩn, phát hiện xung đột, tái dựng va chạm, kiểm định học thuật, tài liệu và kịch bản bảo vệ

---

## 1. Kết Luận Về Trạng Thái Hiện Tại

Dự án hiện là một **functional prototype / vertical slice demo**. Hệ thống đã chứng minh được luồng nghiệp vụ từ giám sát, phát hiện sự kiện, mô phỏng pháp y 2.5D/3D từ quỹ đạo, What-If đến xuất biên bản; đây không phải pipeline quét hoặc tái tạo hình học 3D hiện trường.

Mức hoàn thiện ước lượng tại ngày 04/12/2026:

* Kiến trúc, tài liệu định hướng và mô hình toán học: khoảng `85–90%`.
* Demo phần mềm toàn trình: khoảng `65–70%`.
* Pipeline tự động trên video thực: khoảng `35–45%`.
* Kiểm định học thuật trên dữ liệu độc lập: khoảng `20–30%`.
* Mức sẵn sàng sản phẩm: khoảng `20–25%`.

Vị trí trong lộ trình cũ: **đang nằm giữa Giai đoạn 2 và Giai đoạn 3**, không còn ở Giai đoạn 0 như tài liệu cũ.

### Những gì đã hoạt động

* FastAPI phục vụ API và giao diện React tại cổng `8080`.
* Giao diện ba không gian: Giám sát, Pháp y 3D và Biên bản/Thực nghiệm.
* YOLO11n + BoostTrack xử lý được tệp MP4 thật.
* Chiếu điểm tiếp đất, làm mượt Piecewise RTS, DRPF và máy trạng thái hậu tai nạn.
* Bộ giải va chạm PyTorch, What-If, báo cáo ba lớp và xuất `.rrd`.
* Ba kịch bản mô phỏng hoàn chỉnh và một video thật mẫu.
* Bốn kiểm thử lõi toán học/pháp y đang vượt qua.

### Khoảng trống cần xử lý

*(Cập nhật 11/12/2026 — nhiều mục dưới đây đã đóng bằng evidence trong `data/runs/`; giữ danh sách gốc để đối chiếu lịch sử.)*

* ~~Pipeline video thực chưa đi hết upload→hồ sơ~~ → đã nối (`/api/upload-mp4` + cal gate + cold-path).
* ~~Tự hiệu chuẩn chưa gọi trong upload~~ → `quality_gate` trong `video_tracker`.
* YOLO-OBB: đã thử → **`defer_keep_yolo11n_aabb`** (không phải thiếu đo).
* Cold-path ±2 s offline: đã có; ring-buffer live không thuộc đường MP4.
* SAMURAI: **`not_enabled`** có `SAMURAI_ABLATION_DECISION.md`.
* Benchmark xung đột gán sẵn: đã thay bằng mô phỏng tái lập; Accid3nD train1–5 + CADP coverage có artifact.
* Showroom trắng–xám: đã áp dụng (Phase B).
* Baseline/deps/manifest: Phase A đã khóa.
* **Vẫn mở:** GCP khảo sát *hoặc* `GCP_SCOPE_DECISION_SIGNED.md`; `CHAPTER4_SCOPE_DECISION_SIGNED.md`; diễn tập tay → `HUMAN_REHEARSAL_LOG.md`. Xem `GOAL_REMAINING_BLOCKERS.md` / `TONIGHT_OPEN_THESE.md`.

---

## 2. Mục Tiêu Cuối Chu Kỳ

Đến cuối chu kỳ, dự án phải đạt các điều kiện sau:

1. Người dùng mở một video thật và nhận được quỹ đạo, cảnh báo, sự kiện và hồ sơ đầu ra có truy vết.
2. Các con số trong Chương 4 được sinh lại từ script, không gán cứng và phân biệt rõ dữ liệu mô phỏng với dữ liệu độc lập.
3. Giao diện thống nhất theo phong cách showroom trắng–xám nhẹ, dùng được ở `1366×768` và `1920×1080`.
4. Các thông tin kỹ thuật chuyên sâu được ẩn theo cơ chế mở dần, không nhồi vào màn hình chính.
5. Toàn bộ hệ thống khởi chạy bằng một lệnh/tệp, hoạt động được khi không có Internet.
6. Có bộ case demo ổn định, quyển thuyết minh, slide và kịch bản bảo vệ khớp với đúng năng lực của mã nguồn.

---

## 3. Nguyên Tắc Ưu Tiên

### P0 — Bắt buộc trước khi bảo vệ

* Tái thiết kế giao diện showroom và luồng thao tác chính.
* Nối pipeline video thật đến kết quả có thể kiểm chứng.
* Loại bỏ số benchmark gán sẵn khỏi kết luận học thuật.
* Chuẩn hóa cài đặt, phụ thuộc, kiểm thử và nguồn gốc dữ liệu.
* Hoàn thiện quyển thuyết minh, case demo và kịch bản dự phòng.

### P1 — Nên có nếu P0 đã ổn định

* YOLO-OBB và hướng thân xe tốt hơn.
* RTSP, chống rung camera và cấu hình camera lưu lâu dài.
* Rerun Deep Inspector hoàn chỉnh hơn.
* Đánh giá trên tập dữ liệu quốc tế có ground-truth.

### P2 — Chỉ làm khi có bằng chứng cần thiết

* SAMURAI/SAM2 cho trường hợp dính xe và đổi ID khi va chạm.
* Cloud VLM làm giàu văn bản.
* Quản lý nhiều người dùng, phân quyền và kho hồ sơ dài hạn.
* Triển khai nhiều camera hoặc liên camera.

Không triển khai P2 chỉ để tăng số lượng công nghệ trong báo cáo.

---

## 4. Kế Hoạch Theo Giai Đoạn

## Giai đoạn A — Khóa Baseline & Tái Lập Môi Trường

**Thời gian đề xuất:** 05/12/2026 – 08/12/2026  
**Mục tiêu:** Có một mốc hiện trạng trung thực, chạy lại được và không làm mất demo đang hoạt động.

### Tiến độ cập nhật ngày 04/12/2026

* [x] Ghi nhận Python `3.12.16`, phiên bản phụ thuộc trực tiếp và frontend dependency tree.
* [x] Tạo `requirements.txt`, `.gitignore`, `.gitattributes` và script `verify_project.ps1`.
* [x] Tạo `BASELINE_2026-12-04.md` với bằng chứng test/build và giới hạn đã xác nhận.
* [x] Tạo `data/DATA_MANIFEST.md`, checksum và phân loại dữ liệu thật/mô phỏng/dẫn xuất.
* [x] Thêm API smoke test cho system-info, streams, detail, benchmark và OpenAPI route contract.
* [x] Chạy gate hợp nhất: 4 kiểm thử lõi qua, API smoke qua, frontend production build qua.
* [x] Khởi tạo Git cục bộ và lưu commit baseline `9f77b10`.
* [x] GTX 1650 đã đo sau khi cài CUDA wheel (`torch 2.14.1+cu126`, 2026-12-10) — xem `data/runs/GPU_MEASUREMENT_STATUS.md`.
* [x] Tạo `.venv-verify`, cài sạch từ `requirements.txt`, sau đó chạy lại thành công kiểm thử lõi và API smoke.
* [x] **Gate Giai đoạn A hoàn tất.** Hạn chế CUDA được chuyển thành điều kiện kiểm chứng bắt buộc ở Giai đoạn C, không bị che giấu bằng kết quả CPU.

### Công việc

* Ghi lại phiên bản Python, CUDA, PyTorch, Ultralytics, BoxMOT, Rerun và các package frontend.
* Tạo `requirements.txt` hoặc file lock phù hợp cho Python.
* Chuẩn hóa script build frontend và script kiểm thử.
* Tạo manifest dữ liệu, ghi rõ video mô phỏng, video thật, nguồn tải và giấy phép.
* Phân biệt đầu ra sinh tự động với dữ liệu nguồn.
* Thêm kiểm tra API smoke test cho `/api/streams`, `/api/benchmarks` và `/api/upload-mp4`.
* Đóng băng một bộ ảnh/chỉ số baseline để so sánh sau refactor.

### Đầu ra

* Môi trường có thể cài lại.
* Bộ baseline giao diện, API và kiểm thử.
* Không thay đổi thuật toán trong giai đoạn này.

### Điều kiện kết thúc

* Lệnh build frontend thành công.
* Bốn kiểm thử lõi vượt qua.
* Máy chủ khởi động và trả về đủ stream mẫu.
* Có tài liệu phân loại dữ liệu mô phỏng/thật.

---

## Giai đoạn B — Tái Thiết Kế Giao Diện Showroom

**Thời gian đề xuất:** 09/12/2026 – 20/12/2026  
**Mục tiêu:** Thay lớp trình bày hiện tại bằng trải nghiệm trắng–xám nhẹ, sạch và sang trọng, không thay đổi API hay thuật toán.

### B1. Hệ thiết kế

* Nền chính trắng ngà/xám rất nhẹ, có gradient tinh tế.
* Chữ charcoal; đỏ chỉ dùng cho tai nạn hoặc lỗi nghiêm trọng.
* Một màu nhấn chính duy nhất, ưu tiên xanh slate hoặc xanh ngọc trầm.
* Cỡ chữ nội dung tối thiểu `14px`; tiêu đề từ `18px` trở lên.
* Khoảng cách theo thang `4/8/12/16/24/32`.
* Card bo góc `16–20px`, viền mờ và bóng nhẹ.
* Chuẩn hóa icon; bỏ phối trộn emoji và icon hệ thống.
* Tạo design tokens dùng chung thay vì khai báo màu trực tiếp trong từng component.

### B2. Không gian Giám sát

* Giữ ba thành phần chính: video nguồn, sự kiện mới nhất và timeline; bỏ lớp bản đồ ENU/GIS khỏi runtime giao diện.
* Chuyển biểu đồ DRPF/RTS vào drawer “Phân tích chi tiết”.
* Gộp chú giải màu, trạng thái và cảnh báo trùng lặp.
* Thẻ sự kiện chỉ hiển thị tóm tắt; thông số kỹ thuật mở khi người dùng yêu cầu.
* Làm rõ một hành động chính: “Điều tra sự kiện”.

### B3. Không gian Pháp y

* Sân khấu 3D chiếm ưu tiên thị giác.
* Gộp năm nút góc máy thành một selector.
* Biến ba mốc thời gian thành marker trên timeline thay vì ba nút riêng.
* Chỉ hiện ba KPI chính ở trạng thái mặc định.
* Đưa frustum, sightline và ghost vào popover “Lớp hiển thị”.
* What-If dùng một card ngắn, phần giải thích dài mở theo nhu cầu.

### B4. Không gian Biên bản

* Trình bày dạng giấy A4 sáng, dễ đọc và phù hợp khi in.
* Thanh hành động ngắn: Tải xuống, In/PDF và Tùy chọn kỹ thuật.
* Chuyển engine báo cáo, chế độ hiệu chuẩn và Rerun vào mục “Thông tin kỹ thuật”.
* Tách rõ “Biên bản vụ việc” khỏi “Kết quả nghiên cứu Chương 4”.

### B5. Responsive và khả dụng

* Kiểm tra tối thiểu ở `1366×768`, `1536×864` và `1920×1080`.
* Không có chữ nội dung nhỏ hơn `14px`.
* Không xuất hiện thanh cuộn lồng nhau ở luồng thao tác chính.
* Nút chính có vùng bấm tối thiểu khoảng `40px`.
* Có trạng thái loading, empty và error rõ ràng.

### File dự kiến tác động

* `web_ui/src/App.tsx`
* ~~`web_ui/src/components/UrbanMapTwin.tsx`~~ (đã loại bỏ cùng lớp ENU/GIS)
* `web_ui/src/components/ForensicScene3D.tsx`
* `web_ui/src/components/KinematicsCharts.tsx`
* `web_ui/src/components/ReportAndBenchmarks.tsx`
* Các file design tokens, layout và workspace component mới trong `web_ui/src/`

### Điều kiện kết thúc

* Ba màn hình thống nhất một hệ thiết kế.
* Người mới có thể tìm được luồng camera, sự kiện và biên bản mà không cần giải thích thuật ngữ.
* API và kết quả toán học không thay đổi.
* Build TypeScript vượt qua và kiểm tra trực tiếp trên ba kích thước màn hình.

### Tiến độ 07/12/2026

Giai đoạn B đã hoàn thành cổng giao diện:

* Hệ token trắng–xám, layout showroom và progressive disclosure đã áp dụng cho Giám sát, Pháp y và Hồ sơ.
* Kiểm tra trực tiếp tại `1920×1080` và `1366×768`: không tràn ngang; video, cảnh 3D, drawer phân tích và hồ sơ hoạt động.
* Kích thước `1536×864` nằm trong khoảng đã kiểm tra và dùng cùng breakpoint; chưa chụp riêng vì không có layout riêng.
* `verify_project.ps1` vượt qua: 4 kiểm thử lõi, 6 hợp đồng API và production build.
* Bundle khởi động còn `16.58 kB`; scene 3D, charts và hồ sơ được tải theo nhu cầu.
* Lớp bản đồ ENU/GIS và deck.gl/MapLibre đã được loại bỏ; các chunk ECharts và Ant Design vẫn được tải theo nhu cầu.
* Chưa hỗ trợ dưới `1180px`; scene 3D vẫn dùng nền tối có chủ đích để phân biệt sân khấu với giao diện sáng.

---

## Giai đoạn C — Pipeline Video Thực & Hiệu Chuẩn

**Thời gian đề xuất:** 21/12/2026 – 10/01/2027  
**Mục tiêu:** Video upload không chỉ tạo tracking mà phải tạo dữ liệu đủ tin cậy cho phân tích tiếp theo.

### C1. Thu nhận và quản lý job

* Xác thực loại tệp, dung lượng, FPS và thời lượng.
* Tách trạng thái job: chờ, đang xử lý, hoàn tất, thất bại.
* Không giữ toàn bộ job chỉ trong biến toàn cục nếu cần chạy lại.
* Lưu metadata và lỗi có cấu trúc.
* MP4 là P0; RTSP là P1.

### C2. Hiệu chuẩn

* Nối `auto_calibrate_from_vanishing_points` vào luồng phân tích thực.
* Có chế độ nhập thủ công điểm đối chiếu khi tự hiệu chuẩn không đủ tin cậy.
* Lưu tham số camera theo từng nguồn.
* Trả về độ tin cậy và cảnh báo khi hệ mét không đáng tin.
* Không tuyên bố sai số vận tốc theo mét/giây nếu hiệu chuẩn không đạt gate.

### C3. Phát hiện và bám vết

* Đánh giá YOLO11n hiện tại làm baseline.
* Thử YOLO-OBB trên đúng GPU mục tiêu; chỉ chuyển nếu cải thiện hướng thân xe và không phá hiệu năng.
* Chuẩn hóa schema detection/tracking để không phụ thuộc trực tiếp định dạng BoxMOT.
* Đo ID switch, track fragmentation, FPS và VRAM.
* Tách code ghi video khỏi logic perception để dễ kiểm thử.

### C4. Động học và rủi ro

* Gắn cờ chất lượng quỹ đạo trước khi tính đạo hàm.
* Không nội suy qua khoảng trống tracking quá dài.
* Lưu cả dữ liệu đo, dữ liệu lọc và độ bất định.
* Kiểm tra DRPF/FSM trên video ùn tắc và cắt mặt thật.

### Điều kiện kết thúc

* Tối thiểu ba video thật được xử lý lặp lại.
* Mỗi video có báo cáo hiệu chuẩn, tracking, tốc độ và sự kiện.
* Có số liệu FPS/VRAM thực tế trên GTX 1650.
* Trường hợp hiệu chuẩn thất bại được báo rõ, không sinh kết luận vật lý giả.

### Tiến độ 07/12/2026

Đã hoàn thành phần nền C1:

* `src/perception/video_intake.py` kiểm tra MP4, dung lượng, độ phân giải, FPS, số khung và thời lượng.
* Mỗi upload hợp lệ tạo job bền vững trong `data/jobs`, với trạng thái `queued`, `processing`, `completed`, `failed`.
* API trả `job_id` và có endpoint `/api/jobs/{job_id}`; tệp không hợp lệ trả HTTP 422 trước khi chạy YOLO.
* `tests/test_video_intake.py` xác nhận tệp hợp lệ và ba trường hợp bị từ chối.

Đã nối cổng hiệu chuẩn C2:

* `src/calibration/quality_gate.py` gọi `auto_calibrate_from_vanishing_points`, chấm tiêu cự, độ nhất quán chiều dài xe và khóa tỉ lệ mét.
* Có nhánh đối chiếu thủ công qua `calibration_json` khi tự hiệu chuẩn không đủ tin cậy.
* Hồ sơ camera được lưu theo nguồn trong `data/calibrations`.
* Nếu cổng thất bại, vận tốc mét/giây bị xóa, không chạy kết luận xung đột, và giao diện báo “chưa đủ hiệu chuẩn”.
* `tests/test_calibration_gate.py` nằm trong cổng `tests/test_core_pipeline.py`.

Đã bắt đầu C3/C4 trên mã, chưa đủ điều kiện kết thúc giai đoạn:

* Kết quả BoxMOT đi qua `normalize_boxmot_rows`; động học không đọc chỉ số cột của tracker.
* Quỹ đạo bị tách khi mất dấu hơn 5 khung. Đoạn ngắn không được tính đạo hàm.
* Mỗi điểm lưu tọa độ đo, tọa độ lọc, phần dư vị trí và độ lệch chuẩn mặt phẳng từ hiệp phương sai RTS khi hệ mét đáng tin. Ba luồng mô phỏng trong catalog đã mang đủ các trường này sau lần sinh lại có hạt giống cố định.
* Ghi chú video nằm ở `video_annotator.py`, tách khỏi vòng YOLO.
* Báo cáo tracking ghi FPS và VRAM đo được. GTX 1650 đã đo; YOLO-OBB trial kết luận **`defer_keep_yolo11n_aabb`** (`gtx1650_obb_trial.json`).
* `tests/test_track_quality.py` kiểm tra schema, khoảng trống, ID switch, fragmentation và nhãn vận tốc.

Đã đo các video thực hành ngoài trên máy hiện tại. Cổng giai đoạn chưa đạt:

* Lệnh `python -m src.perception.real_video_report` ghi `data/runs/real_video_inventory.json`. Clip ngoài: hai bãi đỗ, một cao tốc, ba nút giao đèn (Zenodo), hai dashcam dòng hỗn hợp (MOTOR, CC BY-NC), ba clip va chạm thật (CBP Rainbow Bridge PD; A1 Royal Mail/tanker CC BY 3.0; Hughes Park rear-end).
* Lịch sử CPU (trước 10/12/2026): Torch `2.15.0+cpu` từng ghi ~10 FPS / VRAM 0 MB trên một số clip thực hành (`real_video_inventory.json`). **Hiện tại** máy đo dùng `2.14.1+cu126` trên GTX 1650 — xem `GPU_MEASUREMENT_STATUS.md`.
* Zenodo gắn `is_congestion_queue=true`. MOTOR gắn `is_cut_in=true` theo nhãn nguồn và quan sát khung hình.
* `zenodo_traffic_video3.mp4` với hiệu chuẩn thủ công giả định bề rộng làn 3,5 m (`data/calibrations/zenodo_traffic_video3_lane_prior.json`) đạt `metric_reliable` true, phát hiện 3 COLLISION + 4 NEAR_MISS; cold-path vẫn `insufficient_evidence` vì cửa sổ trước/sau ngắn hơn 8 mẫu. Đây không phải điểm đối chiếu khảo sát hiện trường.
* Bộ va chạm thật: CBP/A1/Hughes chủ yếu hậu quả hoặc cửa sổ ngắn; `rear_end_hood_blown.webm` có chuỗi ego đâm đuôi liên tục. Với prior làn 3,5 m và đủ khung: metric true, DRPF 2 COLLISION + 1 NEAR_MISS; cold-path `insufficient_evidence` vì quỹ đạo đứt khi nắp capo che kính. Đối chiếu thủ công: `data/runs/MANUAL_COLLISION_STEPTHROUGH.md`. ConfVE Dreamview bị loại.
* Case mô phỏng trong catalog đi qua cùng cổng `gate_collision_tracks`. Hai case va chạm được chấp nhận; case giờ cao điểm bị loại vì RMSE quỹ đạo 3,625 m.
* Ba luồng mô phỏng dùng hạt giống cố định; đường MP4 offline bỏ ring-buffer chết, cửa sổ bằng chứng ±2 giây trong `cold_path`.

Chưa hoàn thành:

* **GTX 1650 đã đo**: Torch `2.14.1+cu126`. E2E YOLO11n+BoostTrack (warmup) trên Zenodo @960×540: **~49.3 FPS**, VRAM peak **56.2 MB** (`gtx1650_e2e_boosttrack.json`). YOLO-OBB: **`defer_keep_yolo11n_aabb`** (poly2d heading n=12, MAE≈80°).
* Cold-path `accepted` trên clip va chạm thật, đối chiếu thủ công, và điểm đối chiếu khảo sát thay prior 3,5 m — vẫn thiếu GCP khảo sát.
* **11/12 tối:** `/api/upload-mp4` không còn cắt cứng 180 khung (~6 s). Dùng `resolve_upload_max_frames` theo metadata (trần `UPLOAD_MAX_PROCESS_FRAMES=1200`) để không bỏ va chạm muộn trên clip ngắn–trung.
* **11/12 tối:** UI upload có công tắc **Prior 3,5 m** gửi `calibration_json` (giả định, không phải GCP) — khớp C2 nhánh đối chiếu thủ công.

---

## Giai đoạn D — Sự Kiện Thật & Cold-Path Pháp Y

**Thời gian đề xuất:** 11/01/2027 – 24/01/2027  
**Mục tiêu:** Nối phát hiện sự kiện trên video thật với bộ giải pháp y hiện có.

### Công việc

* Cắt cửa sổ trước/sau sự kiện (±2 giây) từ khung đã giữ trên đường offline; ring-buffer live chỉ cần khi có luồng thời gian thực.
* Xác định cặp phương tiện, thời điểm va chạm và độ tin cậy.
* Truyền quỹ đạo thực vào Piecewise RTS và bộ giải va chạm.
* Kiểm tra điều kiện vật lý trước khi chấp nhận nghiệm.
* Trả về trạng thái “không đủ bằng chứng” thay vì luôn tạo biên bản.
* Chạy What-If chỉ khi nghiệm gốc đạt kiểm tra chất lượng.
* Sinh ảnh bằng chứng trước/trong/sau từ video thật.
* Đóng gói `.rrd` từ cùng nguồn dữ liệu.

### Quyết định về SAMURAI

SAMURAI/SAM2 chỉ được tích hợp nếu baseline cho thấy đổi ID hoặc dính bbox quanh va chạm làm sai đáng kể kết quả. **Quyết định Phase D (10/12/2026, bằng chứng inventory):** **giữ `not_enabled`** — không bật feature flag. Chi tiết: `data/runs/SAMURAI_ABLATION_DECISION.md`.

* Các lần chạy CADP cũ có `fragmented_tracks` cao ở mức toàn cảnh. `id_switches = null` do thiếu nhãn ID theo từng khung. VIVU đã rút do sai cặp xe và thời điểm. PTZ423 đã rút do mốc ở đoạn tua và tiếp xúc chưa xác nhận.
* **11/12 tối:** đo MOT ID-switch mẫu trên Accid3nD OpenLABEL (có GT): `tumtraf_id_switch_sample.json` — 40 frame camera `s040…16mm`, **id_switches=1** (YOLO11n+BoostTrack, GTX 1650). Không phải MOTChallenge leaderboard.
* Reject gap/cửa sổ ngắn (`rear_end_hood_blown`, Sector5, 9kj6, 400sb, n3Wfin, …) là `insufficient_evidence` trung thực, không phải nghiệm sai do đổi ID đã chứng minh.
* Chưa có ablation with/without SAMURAI → chưa đủ điều kiện tích hợp.
* Nếu sau này tích hợp: chạy sau khi giải phóng YOLO khỏi GPU; chỉ ROI cặp xe + cửa sổ sự kiện; có feature flag; có ablation lợi ích vs thời gian/VRAM.

### Điều kiện kết thúc

* Tối thiểu ba clip va chạm thật đi qua được cold-path.
* Ít nhất một clip được đối chiếu thủ công từng bước.
* Mọi hồ sơ có confidence, cảnh báo hạn chế và nguồn bằng chứng.
* Không khẳng định pháp lý vượt quá dữ liệu camera cung cấp.

### Tiến độ 07/12/2026

Đã nối cổng cold-path trong mã. Điều kiện ≥3 clip còn mở sau khi rà soát lại vật chứng. SAMURAI vẫn `not_enabled`.

* `src/crash_forensics/cold_path.py` cắt cửa sổ 2 giây trước/sau sự kiện và chỉ gọi bộ giải khi cả hai quỹ đạo liên tục, đủ 8 mẫu mỗi phía và hiệu chuẩn đạt cổng.
* Nghiệm có RMSE trên 1,25 m, vận tốc ngoài 0–130 km/h, năng lượng âm hoặc hệ số đàn hồi ngoài 0–1 bị loại. What-If không chạy khi nghiệm bị loại.
* Ảnh `pre`, `impact`, `post` được cắt từ khung video nguồn. SAMURAI giữ `not_enabled` (ablation 10/12/2026: chưa chứng minh cần — xem `SAMURAI_ABLATION_DECISION.md`).
* `tests/test_cold_path.py` kiểm tra từ chối hiệu chuẩn, khoảng trống, nghiệm xấu và trường hợp được chấp nhận bằng nghiệm giả lập.
* Xuất `.rrd` bỏ qua vận tốc `None` khi cổng giữ mét, nên hồ sơ vẫn được đóng gói thay vì lỗi 500. `tests/test_rrd_export.py` kiểm tra cả hai trường hợp.

Đã có đối chiếu thủ công, tín hiệu DRPF COLLISION và các lần chạy cold-path trên CADP:

* Cold-path xếp hạng COLLISION theo `peak_drpf` và thử lần lượt (`tests/test_cold_path.py`).
* Hai lần chạy lịch sử qua cổng kỹ thuật lúc chạy với prior làn 3,5 m giả định. Mốc tiếp xúc vẫn chờ xác nhận.
  * `l_eiP8sk_KQ` — cặp 253/281, RMSE 0.954 m
  * `NQnqQ4Txe0s` (I-35 tuyết) — cặp 298/337, RMSE 0.212 m, confidence 0.83
* Hai kết quả cũ đã rút là PTZ423 và VIVU (`Ac4k5qc-fr0`). [Đối chiếu thủ công](data/runs/MANUAL_COLLISION_STEPTHROUGH.md)
* Đối chứng thất bại trung thực vẫn giữ: Sector5, MnDOT, Pacheco, 9kj6, hood, 400sb, n3Wfin (cửa sổ ngắn).
* SAMURAI vẫn `not_enabled` — quyết định dựa inventory: fragmentation toàn cảnh ≠ ID-switch đo được quanh impact; không enable feature flag.
* Nhãn temporal: `data/labels/cadp/`. Không phải hiện trường Việt Nam; prior 3,5 m không phải điểm khảo sát.
* Bằng chứng: What-If + snapshots + `data/runs/*_cold_path_report.md` + `MANUAL_COLLISION_STEPTHROUGH.md`.

---

## Giai đoạn E — Kiểm Định Học Thuật & Ablation

**Thời gian đề xuất:** 25/01/2027 – 07/02/2027  
**Mục tiêu:** Biến Chương 4 thành kết quả có thể tái lập và bảo vệ được.

### Công việc

* Tách ba nhóm dữ liệu: mô phỏng có ground-truth, dữ liệu quốc tế có nhãn và video Việt Nam đánh giá thực tiễn.
* Lập dataset manifest, split và quy tắc gán nhãn.
* Tính các chỉ số từ dữ liệu thay vì gán sẵn:
  * ADE/FDE quỹ đạo.
  * Sai số tốc độ và góc hướng.
  * Precision/Recall/F1 cho Near-Miss/Collision.
  * False alarm trong cảnh ùn tắc.
  * mTTA cảnh báo.
  * Sai số vận tốc trước va chạm và quỹ đạo hậu va chạm.
  * FPS, độ trễ, RAM và VRAM.
* Chạy ablation cho hiệu chỉnh thị sai, Piecewise RTS, DRPF/FSM và cold-path mask nếu có.
* Ghi rõ khoảng tin cậy, số mẫu và giới hạn.
* Không dùng chính mô hình sinh dữ liệu để chứng minh độ chính xác cuối cùng mà không ghi chú.

### File dự kiến tác động

* `src/evaluation/benchmark_suite.py`
* Các module metric/dataset mới trong `src/evaluation/`
* `tests/`
* `data/benchmark_results.json` chỉ là đầu ra sinh lại, không là nguồn số liệu gốc.

### Điều kiện kết thúc

* Xóa toàn bộ chỉ số kết luận gán cứng.
* Có một lệnh sinh lại bảng và biểu đồ Chương 4.
* Mỗi số liệu trong luận văn truy được về dataset, script và cấu hình.

### Tiến độ 07/12/2026

Đã bỏ số gán sẵn của nhóm phát hiện xung đột. Giai đoạn chưa kết thúc:

* `src/evaluation/conflict_metrics.py` dựng 10 tình huống mô phỏng có nhãn hình học: hàng chờ, xe đi song song, suýt va cắt ngang và va chạm.
* F1, tỷ lệ báo giả trong hàng chờ và mTTA được tính từ `evaluate_pair_conflict` và baseline TTC theo khe hở bumper. `benchmark_suite.py` gọi hàm này thay cho các hằng số cũ.
* `data/benchmark_results.json` chỉ lưu đầu ra của nhóm này. Nhãn là `internal_simulation_conflict_v1`, không phải dữ liệu hiện trường hay bộ dữ liệu quốc tế.
* Giao diện ghi “mô phỏng nội bộ” và không in `null` khi không có mTTA.

Đã gắn nguồn và khoảng tin cậy cho các nhóm mô phỏng. Giai đoạn chưa kết thúc:

* `dataset_registry.py` tách ba nhóm: mô phỏng có ground-truth, dữ liệu quốc tế có nhãn, và video thực tiễn. Nhóm quốc tế ở trạng thái `partial` (CADP temporal + practice clips; TUMTraf-Accid3nD **train1_2_3_4_5_cameras_evaluated** — agg **67209** frame F1≈0.71; chưa CADP HD box / nhãn VN). Video thực tiễn là `present_unlabeled`.
* Thị sai, Piecewise RTS và bộ giải trả số mẫu, độ lệch chuẩn và khoảng tin cậy 95%. ADE, FDE và sai số tốc độ trước va chạm được tính từ quỹ đạo ground-truth. Sai số hướng dùng nhiễu quan sát 2 độ, tách khỏi thí nghiệm vị trí.
* MAPE dùng vận tốc ground-truth của từng thử nghiệm. Phần dư quỹ đạo của bộ giải được ghi là phần dư khớp trên cùng mô hình, không phải kiểm định độc lập.
* Lệnh sinh lại bảng: `python -m src.evaluation.benchmark_suite`.

### Tiến độ bổ sung 10/12/2026

* Accid3nD `train1.zip` đủ size + CRC; `--extract-sample` ghi OpenLABEL dưới `data/labels/tumtraf/` (status hiện tại: **train1_2_3_4_5_cameras_evaluated**).
* `present_sources` = CADP + TUMTraf-Accid3nD; `international_labeled` vẫn **`partial`**.
* Inventory tái lập: `python -m src.evaluation.tumtraf_sample_coverage` → `data/runs/tumtraf_sample_coverage.json`.
* Detection sample tái lập (CUDA): `tumtraf_sample_detection.json` (**240 frame** / 3 camera; vehicle F1≈0.74).
* Sequence stream eval: `tumtraf_sequence_detection.json` — **2975 frame** `r09_s02` north_50mm, vehicle F1≈0.75 (một camera).
* Train1 all cameras: `tumtraf_train1_detection.json` — **12475 frame** / 5 sequences, vehicle F1≈0.71 / class-aware F1≈0.67 (`--all-train1`).
* `train2.zip`…`train5.zip` **complete** + eval: 4221 / 16049 / 22540 / **11924** frame; micro-avg train1–5: `tumtraf_trains_present_detection.json` (**67209** frame, F1≈0.7149).
* Bảng bằng chứng Chương 4: `CHAPTER4_EVIDENCE_TABLE.md` (`international_accuracy_complete=false`; Accid3nD trains present, CADP box/VN still non-claims).
* GCP gate: `data/runs/GCP_CALIBRATION_GATE.md` + template `GCP_SCOPE_DECISION_TEMPLATE.md` (chưa ký).
* DoD audit: `data/runs/DOD_AUDIT_A_F_2026-12-11.md` — goal **chưa** complete.
* Gate snapshot: `data/runs/GOAL_GATE_STATUS_2026-12-11.md`.
* Advisor pack tối 11/12: `ADVISOR_PITCH_TONIGHT_2026-12-11.md`, `ADVISOR_SPEAKING_SCRIPT_10MIN.md`, `ADVISOR_QA_CHEATSHEET.md`.

Chưa hoàn thành:

* CADP không có box GT P/R; Accid3nD train1–5 đã eval nhưng chưa bảng accuracy Chương 4 quốc tế **hoàn chỉnh**; nhãn độc lập Việt Nam vẫn thiếu.
* Thiếu GCP khảo sát thay prior 3,5 m (hoặc quyết định scope đã ký).
* Diễn tập tay có đồng hồ (`HUMAN_REHEARSAL_LOG.md` còn pending).

---

## Giai đoạn F — Hoàn Thiện Đồ Án & Diễn Tập Bảo Vệ

**Thời gian đề xuất:** 08/02/2027 – 21/02/2027  
**Mục tiêu:** Đồng bộ phần mềm, luận văn và nội dung thuyết trình.

### Công việc

* Hoàn thiện năm chương của quyển thuyết minh.
* Cập nhật sơ đồ kiến trúc đúng với mã nguồn cuối cùng.
* Chuẩn bị ba case chính:
  * Ùn tắc/chờ đèn không báo giả.
  * Near-Miss trên giao thông hỗn hợp.
  * Va chạm có tái dựng và What-If.
* Chuẩn bị một video upload mới để chứng minh pipeline thật.
* Đóng gói `.rrd`, ảnh bằng chứng và biên bản offline.
* Viết slide và lời thoại; mỗi tuyên bố đều có bằng chứng.
* Diễn tập trong chế độ không Internet.
* Chuẩn bị phương án dự phòng khi GPU, Rerun hoặc VLM không hoạt động.
* Chốt release demo, không thêm tính năng mới trong tuần cuối.

### Điều kiện kết thúc

* Khởi động bằng một thao tác.
* Demo chính hoàn thành ổn định trong thời lượng dự kiến.
* Có bản ghi sẵn thay thế cho mọi bước tính toán dài.
* Luận văn, slide, UI và số liệu không mâu thuẫn.

### Tiến độ 07/12/2026 (bổ sung 10/12/2026)

Đã bắt đầu đồng bộ lời thoại với những gì repo chứng minh được. Giai đoạn chưa kết thúc:

* `README.md` và đề cương ghi trạng thái cập nhật: showroom đã có, video thật bị giữ vận tốc vì hiệu chuẩn thất bại, ba case giao diện là mô phỏng, GTX 1650 E2E đã đo (`gtx1650_e2e_boosttrack.json` / `GPU_MEASUREMENT_STATUS.md`).
* Danh sách camera trên giao diện ghi “Mô phỏng” thay cho tên đường thật. Catalog và bộ sinh luồng dùng cùng nhãn.
* Lời thoại bảo vệ được phép nằm ở cuối `DE_CUONG_VA_KICH_BAN_THAO_TAC.md` (kèm khối dự phòng offline).
* Checklist diễn tập ngoại tuyến khớp bằng chứng hiện tại: `DEFENSE_REHEARSAL_CHECKLIST.md` (không invent FPS GTX 1650); ghi chú agent vs human: `data/runs/OFFLINE_REHEARSAL_NOTES.md`.
* Hai báo cáo kỹ thuật lưu l_eiP và NQ I-35 dùng prior làn 3,5 m giả định. Mốc tiếp xúc chờ xác nhận. PTZ423 và VIVU báo thiếu bằng chứng. SAMURAI giữ `not_enabled` (`SAMURAI_ABLATION_DECISION.md`).
* `ARCHITECTURE_DEEP_DIVE.md` mục 1 đã khớp mã; GTX 1650 + OBB defer đã cập nhật 11/12/2026. SAMURAI/GeoCalib vẫn ngoài phạm vi chạy.
* Biên bản không còn câu “đạt chuẩn giám định” hay các mốc 0,45 m và 1,3 giây gán sẵn. Upload không gọi VLM. Thiếu khối lượng không làm hỏng hồ sơ.
* Nhãn hiệu chuẩn trên hồ sơ không còn `hybrid_satellite_geocalib`. Case mô phỏng ghi là camera thiết kế.
* `THUYET_MINH_KHOA_LUAN.md` có năm chương và `SLIDE_BAO_VE.md` có mười slide. Cả hai chỉ dùng số trong `benchmark_results.json` và `real_traffic_cctv_report.json`.
* Biểu đồ ablation không còn đổi sai số mét thành phần trăm bằng hai hệ số khác nhau. Cột là sai số Δv, F1 và báo giả hàng chờ.
* Màn giám sát ghi “Video mô phỏng” hoặc “Video nguồn”, không còn “Camera hiện trường”.
* `tests/test_offline_demo_package.py` kiểm tra bốn video, ảnh, tệp `.rrd`, trạng thái cổng đã cache, và các trường đo/độ lệch chuẩn của case mô phỏng. Demo không cần tải mạng khi catalog còn đủ. Checklist đã viết; buổi đọc thành lời trước hội đồng vẫn còn là việc của người bảo vệ.

### Tiến độ bổ sung 10–11/12/2026 (Phase F sync)

* Checklist + offline notes + thuyết minh/slide/README khớp TUMTraf **train1_2_3_4_5_cameras_evaluated** (67209 / F1≈0.71), GTX E2E ~49,3 FPS / 56 MB, OBB deferred.
* Template diễn tập tay: `HUMAN_REHEARSAL_LOG.md`; API smoke máy: `API_SMOKE_LIVE_2026-12-11.md` (**không** thay diễn tập người).
* Advisor pack: pitch + script 10′ + QA + phiếu GCP `GCP_SCOPE_DECISION_FOR_ADVISOR_SIGN.md`.
* Demo package test và pytest liên quan xanh (subset 11/12/2026).
* **Tối 11/12:** thêm `demo_cadp_ptz423` vào catalog, API/media smoke 200. Kết quả cold-path của bản gốc đã rút. Demo hiện dùng 279 khung lượt đầu và báo thiếu bằng chứng. [Kịch bản demo](data/runs/DEMO_CLICK_PATH_TONIGHT.md)
* **Tối 11/12:** `DE_CUONG` / QA cheatsheet đồng bộ demo live + Prior 3,5 m; upload UI chỉ nhận `.mp4` (khớp `video_intake`); Ch.4 table regenerate OK (`complete=false`).
* **Tối 11/12:** FastAPI `lifespan` thay `on_event`; `atomic_write_json` cho `streams_catalog.json`; `ARCHITECTURE_DEEP_DIVE` mục 1 khớp upload prior/max_frames + train1–5.
* **Tối 11/12:** route `GET /advisor` hub + `/advisor/sign-sheets` + `/api/goal-blockers`; showroom hỗ trợ `?stream=demo_cadp_ptz423`.
* **Tối 11/12 (~20:10):** `GET /advisor/rehearsal` + `POST /api/advisor/rehearsal` (confirm=true, ≥60s); hub link; `/api/goal-blockers` live-apply; pytest rehearsal smoke xanh. **Không** tự điền thời gian diễn tập.
* **Tối 11/12 (~20:16):** `/api/streams` thêm `cold_path_status` và `metric_reliable`. Lần kiểm tra `verify_project.ps1` đạt `checked_routes=10`.
* **Tối 11/12 (map honesty):** lớp `UrbanMapTwin` ENU/GIS minh họa đã được loại bỏ; tái dựng không gian chỉ còn trong tab Pháp y 3D, không gắn với bản đồ hiện trường.
* **Tối 11/12 (~20:45):** máy sẵn `/advisor/scope` (`advisor_scope.html` + `scope_decision.py` + route/API); close-audit thêm gate scope/rehearsal HTML+route; **chưa** có SIGNED/diễn tập người — `ready_to_mark_goal_complete=false`.

Chưa hoàn thành:

* Chưa diễn tập ngoại tuyến có đồng hồ trước hội đồng. Dùng `/advisor/rehearsal` hoặc `DEFENSE_REHEARSAL_CHECKLIST.md` + điền `HUMAN_REHEARSAL_LOG.md`. **Việc của người bảo vệ.**
* Catalog live không có case `accepted`. Hai báo cáo CADP lịch sử qua cổng kỹ thuật lúc chạy, mốc tiếp xúc chờ xác nhận. Vẫn thiếu GCP khảo sát (hoặc scope ký). SAMURAI `not_enabled`, Accid3nD train1–5 đã eval và Ch.4 `international_accuracy_complete=false`.
* Sơ đồ mục 1 của `ARCHITECTURE_DEEP_DIVE.md` đã khớp mã. Các mục sau vẫn còn phương án chưa cài và phải được đọc cùng cảnh báo.

---

## 5. Kiến Trúc Công Việc Khi Thực Thi

Mỗi gói công việc phải đi theo thứ tự:

1. Xác định baseline và tiêu chí chấp nhận.
2. Thực hiện thay đổi nhỏ, có thể kiểm tra độc lập.
3. Build/lint/test đúng phạm vi.
4. Kiểm tra trực tiếp trên giao diện hoặc dữ liệu thật.
5. Cập nhật tiến độ trong tài liệu này.
6. Không chuyển sang giai đoạn tiếp theo nếu gate P0 chưa đạt.

Mỗi mục tiến độ sẽ dùng một trong các trạng thái:

* `[ ] Chưa bắt đầu`
* `[-] Đang thực hiện`
* `[x] Hoàn tất và đã kiểm chứng`
* `[!] Bị chặn`
* `[~] Hoãn hoặc loại khỏi phạm vi`

---

## 6. Definition of Done Toàn Dự Án

Một hạng mục chỉ được coi là hoàn tất khi:

* Mã nguồn không chỉ chạy trên dữ liệu sinh sẵn.
* Có kiểm thử hoặc quy trình kiểm chứng phù hợp.
* Có xử lý lỗi và trạng thái không đủ dữ liệu.
* Không làm sai các con số vật lý đã khóa.
* Không làm tăng VRAM vượt cấu hình mục tiêu.
* Tài liệu phản ánh đúng trạng thái thực tế.
* Giao diện không phơi bày chi tiết kỹ thuật ngoài ngữ cảnh.
* Có thể trình diễn lại mà không phụ thuộc vào trạng thái phiên trước.

---

## 7. Rủi Ro Và Cách Giới Hạn

### Rủi ro dữ liệu

Thiếu ground-truth cho video tai nạn Việt Nam. Giải pháp là dùng dữ liệu quốc tế cho định lượng và video Việt Nam cho đánh giá định tính/thực tiễn, không trộn hai loại kết luận.

### Rủi ro hiệu chuẩn đơn camera

Sai hiệu chuẩn làm sai toàn bộ vận tốc. Mọi kết quả phải kèm confidence và có chế độ từ chối kết luận.

### Rủi ro GPU 4 GB

Không giữ YOLO và SAM đồng thời trên GPU. Cold-path phải có feature flag và benchmark VRAM.

### Rủi ro mở rộng phạm vi

Không thêm nhiều camera, tài khoản, cloud deployment hoặc VLM mới trước khi P0 hoàn tất.

### Rủi ro giao diện đẹp nhưng sai nghiệp vụ

Thiết kế showroom chỉ thay cách trình bày. API contract và dữ liệu vật lý phải được khóa bằng test trước khi refactor.

---

## 8. Các Điểm Cần Tác Giả Phê Duyệt

Trước khi thực thi, cần xác nhận:

* [ ] Chấp nhận lịch cơ sở 05/12/2026 – 21/02/2027 hoặc cung cấp hạn cuối khác.
* [ ] Chấp nhận phong cách showroom trắng–xám nhẹ, gradient tinh tế và một màu nhấn.
* [ ] Chấp nhận ưu tiên UI trước, sau đó pipeline video thật và kiểm định.
* [ ] Chấp nhận SAMURAI là hạng mục có điều kiện, không bắt buộc nếu baseline không chứng minh lợi ích.
* [ ] Chấp nhận tách rõ kết quả mô phỏng và kết quả dữ liệu độc lập.
* [ ] Chấp nhận loại bỏ các chỉ số benchmark gán sẵn khỏi kết luận học thuật.
* [ ] Chấp nhận không thêm chức năng P2 trước khi các gate P0 hoàn tất.

Sau khi các điểm trên được duyệt, việc triển khai bắt đầu từ **Giai đoạn A**, sau đó mới chuyển sang tái thiết kế giao diện và pipeline video thật.
