# Đề Cương Tóm Tắt Đề Tài & Đặc Tả Kịch Bản Thao Tác Người Dùng

* **Tên đề tài:** Nghiên cứu và xây dựng hệ thống phân tích quỹ đạo phương tiện, tái dựng va chạm và phát hiện tình huống nguy hiểm từ video giám sát giao thông
* **Mã dự án:** `DATN2026_ThanhNha`
* **Tác giả thực hiện:** Thanh Nhã
* **Trạng thái đề tài:** Đã được phê duyệt. Đến 07/12/2026, giao diện showroom và cổng từ chối kết luận khi thiếu hiệu chuẩn đã chạy. Kiểm định Chương 4 trên dữ liệu độc lập và số đo GTX 1650 chưa có.
* **Kế hoạch triển khai:** [`KE_HOACH_PHAT_TRIEN_2026_2027.md`](KE_HOACH_PHAT_TRIEN_2026_2027.md)

---

## Phần I: Đề Cương Tóm Tắt Đồ Án Tốt Nghiệp

### 1. Mục tiêu nghiên cứu
Xây dựng một hệ thống phần mềm giám sát an toàn và giám định tai nạn giao thông hoàn chỉnh từ camera giám sát đơn góc (Monocular CCTV). Hệ thống tự động trích xuất quỹ đạo động học phương tiện trên mặt phẳng thực 3D/BEV có khử sai số thị sai, phát hiện sớm các xung đột giao thông nguy hiểm (*near-miss*) đặc thù của dòng xe hỗn hợp Ô tô – Xe máy tại Việt Nam, đồng thời tái dựng cơ học khả vi các vụ va chạm nhằm khôi phục vận tốc trước tai nạn, phân tích giả định phản thực tế (*Counterfactual What-If*) và tự động lập biên bản giám định hiện trường trên giao diện Bản sao số 3D chuẩn công nghiệp.

### 2. Phạm vi & Nội dung thực hiện chính
1. **Hiệu chuẩn hình học & Trích xuất quỹ đạo thực (3D/BEV):** Kết hợp tự hiệu chuẩn nội/ngoại tham số camera từ điểm tụ làn xe (`GeoCalib` / Vanishing Points) và chế độ neo bản đồ vệ tinh nút giao (`TrafficLab-3D`), đi kèm thuật toán chiếu điểm tiếp đất khử sai số thị sai chiều cao xe và bộ lọc làm mượt động học tách nhánh (`Piecewise Unscented RTS Smoother`).
2. **Phát hiện tình huống nguy hiểm đa tầng:** Kết hợp các chỉ số an toàn thay thế trên đa giác xoay (`2D-TTC`, `MTTC`, `TAdv/PET`, `Emergency Index`) với **Trường Thế năng Rủi ro Dị hướng Bất đối xứng (`DRPF`)** và Máy trạng thái kiểm soát động năng (có khóa trạng thái hậu tai nạn), bắt nhạy các pha tạt đầu/phanh gấp mà không báo động giả khi kẹt xe chờ đèn đỏ.
3. **Tái dựng va chạm vật lý khả vi & Phân tích nhân quả:** Xây dựng bộ giải tối ưu hóa ngược bằng `PyTorch Autograd` dựa trên mô hình cơ học va chạm phẳng 3 bậc tự do (`Kudlich–Slibar` / `Carpenter–Welcher`) và động lực học trượt lốp `200 Hz` để khôi phục vận tốc trước khi đâm ($v^-$), độ biến thiên vận tốc ($\Delta v$), hướng lực đâm (`PDOF`), năng lượng biến dạng ($E_{\text{crush}}$), và mô phỏng kịch bản giả định *Counterfactual What-If*.
4. **Kiến trúc Giao diện Hợp nhất Kép & Xuất biên bản 0% rủi ro:** Xây dựng trung tâm điều hành đồng nhất bằng **`Ant Design v5` + `MapLibre/deck.gl` + `React-Three-Fiber` + `Apache ECharts`** chia theo 3 không gian ngữ cảnh nghiệp vụ, kết hợp tầng soi kỹ thuật sâu **`Rerun 3D Studio` (`.rrd`)** và bộ sinh Biên bản Giám định 3 lớp bất tử (Offline Pháp y Tất định + Tăng cường VLM).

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
    SRC["Chọn Luồng Camera Nút giao VN / Tải lên Video .MP4 mới"] --> W1["KHÔNG GIAN 1: Trung Tâm Giám Sát & Bản Đồ Số 3D (MapLibre + deck.gl)"]

    W1 -- "Tự động phát hiện mốc bất thường trên Timeline" --> EVT{"Loại Sự kiện Phát hiện"}
    EVT -- "Suýt va chạm (Near-Miss)" --> INSPECT_NM["Xem lại khoảnh khắc cảnh báo sớm DRPF & Đồ thị MTTC ngay trên dòng thời gian"]
    EVT -- "Va chạm Cơ học (Collision) -> Bấm 'Điều tra Pháp y 3D'" --> W2["KHÔNG GIAN 2: Phòng Tái Dựng Pháp Y 3D & Mô Phỏng What-If (React-Three-Fiber + ECharts)"]

    W2 -- "Bấm 'Xuất Hồ sơ & Biên bản'" --> W3["KHÔNG GIAN 3: Biên Bản Giám Định Chuẩn A4 & Bảng Kiểm Định Thực Nghiệm"]
    W2 -. "Tùy chọn soi dữ liệu thô kỹ thuật" .-> RERUN["Cửa sổ Rerun 3D Deep Inspector (.rrd độc lập)"]
```

---

### Chi tiết thao tác người dùng qua 3 Không gian:

#### 1. Không gian 1 — Trung tâm Giám sát & Phân tích Quỹ đạo (Traffic Monitoring & GIS Twin)
* **Mục đích:** Vận hành ba case mô phỏng đã gán nhãn, hoặc tải lên một tệp `.mp4` để hệ thống bóc tách quỹ đạo bằng `YOLO + BoostTrack`. Danh sách camera ghi “Mô phỏng”; không trình bày như camera đang đặt tại Phú Nhuận, Khuất Duy Tiến hay Hàng Xanh.
* **Bố cục hiển thị & Thao tác:**
  - **Khung Trái:** Trình phát Video Giám sát thực tế với bộ công tắc bật/tắt gọn gàng các lớp phủ thị giác (`Khung bao xoay OBB`, `Vệt quỹ đạo`, `Nhãn vận tốc km/h`).
  - **Khung Phải:** **Bản đồ Số Đô thị 3D (`MapLibre GL` + `deck.gl`)** đặt đúng tọa độ địa lý thực tại Việt Nam, hiển thị mô hình phương tiện di chuyển đồng bộ, dải quỹ đạo phát sáng theo tốc độ và bề mặt nhiệt của Trường rủi ro `DRPF`.
  - **Ngăn Sự kiện Tự động & Thanh Timeline:** Hiển thị danh sách các thẻ sự kiện do Máy trạng thái tự động ghi nhận (`Lưu thông đông đúc an toàn`, `Cảnh báo Near-Miss`, `Va chạm cơ học`). Người dùng nhấp vào thẻ sự kiện để tua tức thì tới thời điểm diễn ra. Khi nhấp vào một thẻ `Va chạm cơ học`, nút hành động chính **`Chuyển sang Phòng Pháp y 3D`** sẽ dẫn thẳng vào Không gian 2.

#### 2. Không gian 2 — Phòng Tái dựng Pháp y Va chạm 3D (Forensic 3D Lab & Counterfactual What-If)
* **Mục đích:** Điều tra chuyên sâu cơ học va chạm và kiểm chứng nhân quả *What-If* cho riêng vụ tai nạn đang chọn.
* **Bố cục hiển thị & Thao tác:**
  - **Sân khấu Pháp y 3D Chi tiết Cao (68% diện tích bên trái):**
    - Mô hình 3D chi tiết của Ô tô con, SUV, Xe tải và Xe máy có người lái (có bánh xe quay, kính xe, đèn phanh đỏ tự sáng khi giảm tốc, đèn cảnh báo nháy sau tai nạn; phương tiện đã va chạm giữ nguyên trạng thái hư hỏng hậu va chạm thay vì quay về trạng thái an toàn).
    - Hiển thị trực tiếp trên mặt đường nhựa: **vệt lốp trượt đen (`tire skid marks`)**, **tâm chấn điểm đâm**, **mũi tên vector xung lực `+J / -J`**, **nón tầm nhìn từ mắt tài xế (Driver Sightline)** và **phương tiện bóng mờ màu xanh ngọc của kịch bản giả định *What-If*** kèm vạch dừng an toàn.
    - Một ô chọn góc máy trong khung 3D: `Tự do 360°`, `Góc Camera CCTV`, `Góc nhìn Tài xế Xe A`, `Góc nhìn Tài xế Xe B`, `Chiếu bằng Pháp y BEV`, cùng 3 mốc thời gian: `Trước va chạm`, `Khoảnh khắc Đâm (t_c)`, `Vị trí Dừng cuối`.
  - **Ngăn Điều tra Pháp y & Giả định "What-If" (32% bên phải):**
    - Hiển thị thẻ thông số khôi phục từ Bộ giải `PyTorch` ($v_A^-, v_B^-, \Delta v, \text{PDOF}, \mu_{\text{tire}}^*, E_{\text{crush}}, \text{RMSE}$).
    - Cung cấp thanh trượt **Kiểm chứng Phản thực tế Nhân quả ("What-If")** (*Tốc độ giới hạn tuân thủ*, *Thời gian phản xạ phanh sớm*) để tính toán lại trong `< 0.2 giây` và quan sát sự thay đổi tức thì trên sân khấu 3D.
    - Tab biểu đồ **`Apache ECharts`** rộng thoáng đối sánh đường cong vận tốc tách nhánh `Piecewise RTS` (giữ nguyên bước nhảy $\Delta v$) với lọc thông thường và kịch bản *What-If*.

#### 3. Không gian 3 — Biên bản Giám định Hiện trường & Đánh giá Thực nghiệm
* **Tab Biên bản Giám định Kỹ thuật:** Trình bày trang văn bản chuẩn khổ báo cáo nghiệp vụ tiếng Việt (kèm dải 3 ảnh cắt thời điểm trước – trong – sau va chạm, bảng thông số vật lý, kết luận nhân quả *What-If*, nút Tải xuống `.md` / In PDF, và nút phụ mở **`Rerun 3D Deep Inspector (.rrd)`** khi cần kiểm tra kỹ thuật sâu).
* **Tab Kiểm định Thực nghiệm & Ablation Study:** Hiển thị bảng số liệu và biểu đồ đối sánh. Mỗi thẻ ghi “mô phỏng nội bộ” khi số liệu đến từ tập sinh trong repo. Tab này chưa phải kết quả Chương 4 trên dữ liệu độc lập.

---

## Phần III: Lời Thoại Được Phép Khi Bảo Vệ

Chỉ nói những câu dưới đây khi chỉ vào phần mềm. Không thêm số FPS của GTX 1650 và không gọi ba case mô phỏng là camera Việt Nam.

1. **Giám sát mô phỏng.** “Ba luồng đầu là kịch bản sinh trong máy. Hai case va chạm qua cổng kiểm tra. Case giờ cao điểm bị đánh dấu va chạm nhưng nghiệm bị loại vì sai số quỹ đạo 3,59 m, nên không có vận tốc pháp y.”
2. **Va chạm mô phỏng.** “Bộ giải và What-If chạy trên quỹ đạo có đáp án thiết kế. Sai số trên màn hình là độ tự khớp của cùng mô hình, chưa phải giám định một vụ thật.”
3. **Video tải lên.** “Video mẫu ngoài repo đã chạy hai lần trên CPU, khoảng 15 khung mỗi giây, VRAM bằng 0. Hệ thống không tìm được điểm tụ nên không công bố vận tốc mét/giây và không kết luận có va chạm.”
4. **Ablation.** “Bảng này sinh lại bằng một lệnh, seed 42. F1 xung đột đo trên 10 tình huống hình học nội bộ. Chưa có tập quốc tế có nhãn.”
5. **Việc chưa làm.** “Còn thiếu hai video giao thông thật có cảnh ùn và cắt mặt, ba clip va chạm thật, một lần đối chiếu thủ công, và một lần đo trên GTX 1650. SAMURAI chưa bật vì chưa có thử nghiệm chứng minh cần dùng.”
