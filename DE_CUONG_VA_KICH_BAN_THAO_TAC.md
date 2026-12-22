# Đề Cương Tóm Tắt Đề Tài & Đặc Tả Kịch Bản Thao Tác Người Dùng

* **Tên đề tài:** Nghiên cứu và xây dựng hệ thống phân tích quỹ đạo phương tiện, tái dựng va chạm và phát hiện tình huống nguy hiểm từ video giám sát giao thông
* **Mã dự án:** `DATN2026_ThanhNha`
* **Tác giả thực hiện:** Thanh Nhã
* **Trạng thái đề tài** Đã được phê duyệt. Hai báo cáo CADP l_eiP và NQ I-35 ghi nhận lần chạy qua cổng kỹ thuật với prior làn 3,5 m giả định. PTZ423 và VIVU hiện báo thiếu bằng chứng. TUMTraf train1–5 có khoảng **67.209** khung và F1 xe ≈0,71. Lần đo YOLO11n + BoostTrack trên GTX 1650 đạt khoảng 49,3 FPS / 56 MB. Chương 4 còn thiếu box CADP, nhãn Việt Nam và điểm đo khảo sát. SAMURAI chưa bật.
* **Kế hoạch triển khai:** [`KE_HOACH_PHAT_TRIEN_2026_2027.md`](KE_HOACH_PHAT_TRIEN_2026_2027.md)
* **Thuyết minh và slide khớp mã:** [`THUYET_MINH_KHOA_LUAN.md`](THUYET_MINH_KHOA_LUAN.md), [`SLIDE_BAO_VE.md`](SLIDE_BAO_VE.md)

---

## Phần I: Đề Cương Tóm Tắt Đồ Án Tốt Nghiệp

### 1. Mục tiêu nghiên cứu
Xây dựng hệ thống phân tích an toàn và hỗ trợ giám định tai nạn từ camera giám sát đơn góc (Monocular CCTV). Hệ thống trích xuất quỹ đạo phương tiện trên mặt phẳng đường BEV; chỉ quy đổi sang mét khi hiệu chuẩn đạt cổng, phát hiện *near-miss*, giải cơ học va chạm và phân tích *Counterfactual What-If*. Giao diện 2.5D/3D chỉ mô phỏng lại quỹ đạo trên mặt phẳng, không phải quét 3D hiện trường.

### 2. Phạm vi & Nội dung thực hiện chính
1. **Hiệu chuẩn hình học & Trích xuất quỹ đạo BEV:** Dùng điểm đối chiếu mặt đường thủ công hoặc cổng điểm tụ/tỷ lệ xe trong `quality_gate.py`, chiếu điểm tiếp đất có hiệu chỉnh thị sai và làm mượt động học bằng Piecewise RTS. Khi hiệu chuẩn không đạt, hệ thống giữ lại quỹ đạo ảnh nhưng không công bố vận tốc mét.
2. **Phát hiện tình huống nguy hiểm đa tầng:** Kết hợp các chỉ số an toàn thay thế trên đa giác xoay (`2D-TTC`, `MTTC`, `TAdv/PET`, `Emergency Index`) với **Trường Thế năng Rủi ro Dị hướng Bất đối xứng (`DRPF`)** và Máy trạng thái kiểm soát động năng (có khóa trạng thái hậu tai nạn), bắt nhạy các pha tạt đầu/phanh gấp mà không báo động giả khi kẹt xe chờ đèn đỏ.
3. **Tái dựng va chạm vật lý khả vi & Phân tích nhân quả:** Xây dựng bộ giải tối ưu hóa ngược bằng `PyTorch Autograd` dựa trên mô hình cơ học va chạm phẳng 3 bậc tự do (`Kudlich–Slibar` / `Carpenter–Welcher`) và động lực học trượt lốp `200 Hz` để khôi phục vận tốc trước khi đâm ($v^-$), độ biến thiên vận tốc ($\Delta v$), hướng lực đâm (`PDOF`), năng lượng biến dạng ($E_{\text{crush}}$), và mô phỏng kịch bản giả định *Counterfactual What-If*.
4. **Giao diện và hồ sơ:** Xây dựng ba không gian bằng **`Ant Design v5` + `React-Three-Fiber` + `Apache ECharts`**: giám sát video, mô phỏng pháp y 2.5D/3D và hồ sơ. Lớp ENU/GIS đã bỏ khỏi giao diện; tọa độ ENU vẫn được giữ ở backend cho tính toán. Bản demo dùng báo cáo tất định và có tệp `.rrd` để soi kỹ thuật riêng.

### 3. Bố cục của Quyển Thuyết minh Khóa luận (5 Chương)
* **Chương 1 — Tổng quan đề tài:** Đặt vấn đề, thực trạng giao thông hỗn hợp Việt Nam, khảo sát các công trình liên quan và đóng góp mới của đồ án.
* **Chương 2 — Cơ sở lý thuyết:** Hình học xạ ảnh camera đơn góc, lọc tối ưu phi tuyến Rauch–Tung–Striebel, lý thuyết chỉ số an toàn thay thế (SSMs) & trường rủi ro, cơ học va chạm vật rắn phẳng và tối ưu hóa khả vi.
* **Chương 3 — Phân tích và thiết kế hệ thống:** Kiến trúc 2 luồng *Hot-Path / Cold-Path* tối ưu cho GPU phổ thông 4GB VRAM, thuật toán làm mượt tách nhánh quanh điểm đâm, thiết kế bộ giải va chạm ngược `PyTorch`, mô hình phản thực tế *What-If* và kiến trúc giao diện hợp nhất 3 không gian.
* **Chương 4 — Thực nghiệm và đánh giá:** Môi trường cài đặt, kết quả kiểm định định lượng sai số vận tốc & quỹ đạo, nghiên cứu cắt lớp (*Ablation Study*) và đánh giá thực tế trên các nút giao thông tại Việt Nam.
* **Chương 5 — Kết luận và hướng phát triển:** Tổng kết kết quả đạt được, hạn chế trong điều kiện thời tiết cực đoan và hướng mở rộng liên camera toàn tuyến.

---

## Phần II: Kiến Trúc Tương Tác Theo Ngữ Cảnh & Thao Tác Người Dùng

Hệ thống tuân thủ nguyên tắc **Thiết kế Dẫn dắt bởi Ngữ cảnh Nghiệp vụ (Context-Driven UX)** và **Mở dần Thông tin (Progressive Disclosure)**: mỗi không gian chỉ hiển thị dữ liệu cần cho quyết định hiện tại; thông số kỹ thuật chuyên sâu được đặt trong ngăn mở rộng. Ngôn ngữ thị giác mục tiêu là phong cách showroom trắng–xám nhẹ, gradient tinh tế, khoảng trắng rộng, chữ nội dung tối thiểu `14px` và một hành động chính rõ ràng trên mỗi màn hình.

### Sơ đồ Luồng Chuyển đổi 3 Không gian Nghiệp vụ

```mermaid
flowchart LR
    SRC["Chọn video nguồn / Tải lên Video .MP4 mới"] --> W1["KHÔNG GIAN 1: Giám sát video, sự kiện và timeline"]

    W1 -- "Tự động phát hiện mốc bất thường trên Timeline" --> EVT{"Loại Sự kiện Phát hiện"}
    EVT -- "Suýt va chạm (Near-Miss)" --> INSPECT_NM["Xem lại khoảnh khắc cảnh báo sớm DRPF & Đồ thị MTTC ngay trên dòng thời gian"]
    EVT -- "Va chạm Cơ học (Collision) -> Bấm 'Điều tra Pháp y'" --> W2["KHÔNG GIAN 2: Mô phỏng pháp y 2.5D/3D & What-If (React-Three-Fiber + ECharts)"]

    W2 -- "Bấm 'Xuất Hồ sơ & Biên bản'" --> W3["KHÔNG GIAN 3: Biên Bản Giám Định Chuẩn A4 & Bảng Kiểm Định Thực Nghiệm"]
    W2 -. "Tùy chọn soi dữ liệu thô kỹ thuật" .-> RERUN["Cửa sổ Rerun 3D Deep Inspector (.rrd độc lập)"]
```

---

### Chi tiết thao tác người dùng qua 3 Không gian:

#### 1. Không gian 1 — Trung tâm Giám sát & Phân tích Quỹ đạo
* **Mục đích** Xem các video giao thông công khai đã xử lý sẵn hoặc tải tệp `.mp4` lên để nhận diện và theo dõi phương tiện.
* **Bố cục hiển thị & Thao tác:**
  - **Khung chính:** Trình phát video nguồn đã ghi; không tải bản đồ, tile hoặc WebGL GIS.
  - **Cột sự kiện:** Thẻ `VA CHẠM CƠ HỌC` hoặc `SUÝT VA CHẠM`. Nhấp thẻ để tua. Nút **Mở hồ sơ điều tra** chuyển sang không gian pháp y. Nếu cổng từ chối nghiệm, không gian đó nói chưa đủ bằng chứng.

#### 2. Không gian 2 — Mô phỏng Pháp y Va chạm 2.5D/3D (Forensic Viewer & Counterfactual What-If)
* **Mục đích:** Điều tra chuyên sâu cơ học va chạm và kiểm chứng nhân quả *What-If* cho riêng vụ tai nạn đang chọn.
* **Bố cục hiển thị & Thao tác:**
  - **Sân khấu mô phỏng pháp y (68% diện tích bên trái):**
    - Dùng GLB nhẹ cho ô tô con, SUV, xe tải, xe buýt và xe máy; model được co giãn theo kích thước track và đổi nhấn màu theo trạng thái rủi ro. Đây là model đại diện, không phải đúng hãng xe hoặc hình dạng hư hỏng thật.
    - Scene được chọn theo metadata `highway`, `intersection` hoặc `generic_forensic`; hiển thị quỹ đạo, điểm va chạm, sightline và phương tiện bóng mờ của kịch bản *What-If* khi dữ liệu tương ứng có sẵn.
    - Nhãn bắt buộc: “Mô phỏng không gian từ quỹ đạo camera đơn; không phải quét 3D hiện trường.” Nếu dùng prior làn 3,5 m, giao diện ghi rõ đây là giả định, không phải GCP khảo sát.
    - Một ô chọn góc máy trong khung 3D: `Tự do 360°`, `Góc Camera CCTV`, `Góc nhìn Tài xế Xe A`, `Góc nhìn Tài xế Xe B`, `Chiếu bằng Pháp y BEV`, cùng 3 mốc thời gian: `Trước va chạm`, `Khoảnh khắc Đâm (t_c)`, `Vị trí Dừng cuối`.
  - **Ngăn Điều tra Pháp y & Giả định "What-If" (32% bên phải):**
    - Hiển thị thẻ thông số khôi phục từ Bộ giải `PyTorch` ($v_A^-, v_B^-, \Delta v, \text{PDOF}, \mu_{\text{tire}}^*, E_{\text{crush}}, \text{RMSE}$).
    - Thanh trượt What-If đổi tốc độ giới hạn và thời điểm phanh trong cùng mô hình. Không hẹn một thời gian tính cố định.
    - Tab biểu đồ **`Apache ECharts`** rộng thoáng đối sánh đường cong vận tốc tách nhánh `Piecewise RTS` (giữ nguyên bước nhảy $\Delta v$) với lọc thông thường và kịch bản *What-If*.

#### 3. Không gian 3 — Biên bản Giám định Hiện trường & Đánh giá Thực nghiệm
* **Tab biên bản:** Văn bản tiếng Việt, ảnh mốc khi có, nút tải `.md`, in từ trình duyệt, và mở tệp `.rrd`. Khi nghiệm bị giữ, tiêu đề là chưa đủ bằng chứng, không phải biên bản đạt chuẩn giám định.
* **Tab Kiểm định Thực nghiệm & Ablation Study:** Hiển thị bảng số liệu và biểu đồ đối sánh. Mỗi thẻ ghi “mô phỏng nội bộ” khi số liệu đến từ tập sinh trong repo. Tab này chưa phải kết quả Chương 4 trên dữ liệu độc lập.

---

## Phần III: Lời thoại khi bảo vệ

1. **Mở Zenodo và chọn một cảnh báo.** “Em lấy clip từ bộ dữ liệu giao thông công khai. Hệ thống nhận diện và bám xe rồi đề xuất những mốc người vận hành cần xem lại.” [Mở Giám sát Zenodo](http://127.0.0.1:8080/?tab=monitoring&stream=demo_zenodo_intersection)
2. **Mở VIVU và bấm Phát chậm đoạn va chạm.** “Bên trái là video gốc CADP với khung xe đã đối chiếu. Bên phải em minh họa lại vị trí hai xe bằng 3D từ tọa độ trên ảnh. Mốc 8 giây cho thấy vùng hai khung xe giao nhau. Muốn tính tốc độ km/h và vị trí theo mét, em cần hiệu chuẩn mặt đường của camera.” [Mở demo VIVU](http://127.0.0.1:8080/media/runs/vivu_review_demo/index.html) · [Nguồn clip](data/raw_videos/CADP_NOTICE.md)
3. **Mở PTZ423.** “Đây là 279 khung của lượt quay đầu. Hệ thống giữ kết luận va chạm và What-If vì chưa xác nhận tiếp xúc.” [Đối chiếu PTZ423](data/runs/MANUAL_COLLISION_STEPTHROUGH.md)
4. **Video tải lên / hiệu chuẩn.** “Công tắc Prior 3,5 m gửi đối chiếu thủ công giả định; tắt thì chỉ auto-calibrate. Không đủ tin cậy thì không công bố mét/giây. Upload xử lý theo số khung metadata (trần 1200), không cắt cứng 6 giây. GTX 1650 E2E ~49,3 FPS / ~56 MB.”
5. **Ablation.** “Bảng này sinh lại bằng một lệnh, seed 42. F1 xung đột đo trên 10 tình huống hình học nội bộ. TUMTraf train1–5 ~67209 frame F1≈0,71; `international_labeled` vẫn `partial` (thiếu CADP box / nhãn VN).”
6. **Việc đang làm.** “Em đang gán nhãn và chấm lại khả năng nhận diện xe ở clip ban đêm. VIVU vẫn thiếu điểm đo mặt đường để kiểm tra vị trí xe theo mét.”

---

## Phần IV: Dự phòng offline (mất mạng / không CUDA / không Rerun)

Dùng khi không tải được tài nguyên ngoài, máy không có CUDA, hoặc Rerun không mở. Chi tiết đồng hồ: [`DEFENSE_REHEARSAL_CHECKLIST.md`](DEFENSE_REHEARSAL_CHECKLIST.md).

1. **Khởi động.** Chạy `start_system.bat` → http://127.0.0.1:8080. Rerun cổng 9090 là tùy chọn; thiếu CLI thì bỏ qua, demo chính vẫn trên 8080.
2. **Catalog đã cache.** Năm clip thật gồm PTZ423, VIVU, Zenodo, MOTOR và CAM-04. Mở trực tiếp từ giao diện để xem kết quả đã xử lý sẵn. Để tạo lại trang minh họa VIVU từ nhãn và clip có sẵn trên máy, chạy `.\.venv\Scripts\python.exe scripts/build_vivu_review_demo.py`. [Catalog](data/streams_catalog.json)
3. **Kiểm tra bằng chứng.** Mở PTZ423 và xem đoạn 5,1–7,8 giây. Tab Pháp y ghi lý do hệ thống dừng ở bước kiểm tra. [Đối chiếu video gốc](data/runs/MANUAL_COLLISION_STEPTHROUGH.md)
4. **CUDA / GTX.** Đọc `device_probe.json` + `gtx1650_e2e_boosttrack.json`: Torch `2.14.1+cu126`, `gtx_1650_measured=true`, E2E ~49,3 FPS / ~56 MB; detector-only trong `gtx1650_perception_measure.json`. Phân biệt rõ detector-only vs E2E.
5. **Nguồn dữ liệu.** Khi được hỏi về camera, nêu tên bộ dữ liệu của clip đang mở. Khi được hỏi tốc độ xử lý, nêu thiết bị và phạm vi của phép đo ở mục 4.
