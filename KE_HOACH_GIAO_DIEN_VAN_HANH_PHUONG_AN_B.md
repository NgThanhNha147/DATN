# Kế hoạch giao diện vận hành thực tế — Phương án B

**Mục tiêu:** chuyển giao diện từ showroom trình diễn sang công cụ theo dõi camera, duyệt cảnh báo và xuất hồ sơ.

**Nguyên tắc:** màn hình chính chỉ hiển thị thông tin giúp người vận hành xem, kiểm tra và xử lý sự kiện. Số liệu mô phỏng và benchmark nghiên cứu nằm trong khu vực kỹ thuật.

## Trạng thái hiện tại

- [x] Có bốn mục chính **Nguồn video**, **Giám sát**, **Sự kiện** và **Kỹ thuật**.
- [x] Có nguồn MP4 để demo và kiểm thử.
- [x] Có box, track ID, timeline và Debug ROI.
- [x] Có cổng `insufficient_evidence` để ẩn kết luận chưa đủ căn cứ.
- [x] Có benchmark tracking và event benchmark hiển thị riêng.
- [x] Có hàng đợi cho cảnh báo từ dữ liệu phân tích MP4 và sự kiện được đánh dấu thủ công.
- [x] Có hồ sơ lưu kết quả duyệt, người duyệt, mốc video, ghi chú và lịch sử trong SQLite.
- [x] Có gói ZIP gồm clip, ba ảnh mốc và thông tin sự kiện.
- [ ] Kết nối RTSP/ONVIF và theo dõi tình trạng camera.

## Cấu trúc màn hình mới

### 1. Tổng quan camera

- [x] Hiển thị danh sách nguồn MP4 và tình trạng tệp.
- [ ] Hiển thị trạng thái `Online`, `Offline`, `Đang xử lý`.
- [ ] Hiển thị thời điểm nhận frame gần nhất.
- [x] Hiển thị số sự kiện cần xem theo nguồn.
- [x] Mở giám sát từ thẻ nguồn video.
- [ ] Có nút **Cấu hình camera**.
- [ ] Có bộ lọc camera theo trạng thái.
- [x] Có tìm kiếm nguồn theo tên.

### 2. Giám sát

- [x] Hiển thị MP4 ở khu vực trung tâm.
- [x] Hiển thị box và track ID khi bật lớp tương ứng trên video gốc.
- [x] Có nút phát, tạm dừng và tua video.
- [x] Có timeline đánh dấu các sự kiện.
- [x] Có nút **Đánh dấu sự kiện** tại vị trí đang xem.
- [x] Có nút chụp ảnh bằng chứng.
- [x] Có bảng sự kiện của nguồn đang mở ở bên phải.
- [ ] Giữ Debug ROI trong nhóm công cụ kỹ thuật.

### 3. Hàng đợi sự kiện

- [x] Hiển thị mã sự kiện.
- [x] Hiển thị nguồn và thời gian trong video.
- [x] Hiển thị loại cảnh báo.
- [ ] Hiển thị mức ưu tiên.
- [x] Hiển thị trạng thái xử lý.
- [x] Tìm theo nguồn hoặc mã sự kiện. Lọc theo ngày tạo, loại, cách tạo và trạng thái.
- [x] Có các trạng thái `Mới`, `Đang xem`, `Đã xác nhận`, `Không phải sự kiện`, `Chưa đủ bằng chứng`.
- [x] Mở hồ sơ bằng cách chọn sự kiện.

### 4. Hồ sơ sự kiện

- [x] Xem video gốc khi có tệp nguồn. Tạo bản MP4 tương thích trình duyệt cho codec cũ.
- [x] Xem video đã xử lý có box và track.
- [x] Giữ vị trí phát khi đổi giữa video gốc và video xử lý.
- [x] Tua tới mốc, trước mốc hoặc sau mốc 5 giây.
- [ ] Hiển thị trực tiếp ba ảnh bằng chứng trong hồ sơ. Ảnh hiện có trong ZIP.
- [x] Hiển thị tên và mã nguồn video.
- [x] Hiển thị model và tracker khi dữ liệu nguồn có thông tin.
- [ ] Hiển thị trạng thái hiệu chuẩn.
- [ ] Hiển thị lý do hệ thống tạo cảnh báo.
- [x] Cho phép sửa thời điểm sự kiện.
- [ ] Cho phép sửa box và gán cặp xe.
- [x] Cho phép thêm ghi chú người duyệt.
- [x] Chọn **Đã xác nhận**, **Không phải sự kiện** hoặc **Chưa đủ bằng chứng** rồi lưu.
- [x] Có nút **Xuất hồ sơ ZIP**.
- [ ] Chỉ mở 3D khi tracking, thời điểm và hiệu chuẩn đạt cổng.

### 5. Cấu hình camera

- [x] Thêm nguồn bằng **Tải video MP4**.
- [ ] Thêm camera bằng RTSP.
- [ ] Lưu tên và vị trí camera.
- [ ] Kiểm tra kết nối.
- [ ] Cấu hình độ phân giải và FPS.
- [ ] Cấu hình ROI vùng đường.
- [ ] Cấu hình vùng bỏ qua.
- [ ] Chọn model và tracker.
- [ ] Cấu hình thời gian giữ video.
- [ ] Cấu hình quyền tải video.
- [ ] Lưu hồ sơ hiệu chuẩn riêng cho từng camera.

### 6. Tình trạng hệ thống

- [ ] Hiển thị FPS thực tế.
- [ ] Hiển thị độ trễ.
- [ ] Hiển thị số frame bị bỏ.
- [ ] Hiển thị GPU và VRAM.
- [ ] Hiển thị dung lượng lưu trữ.
- [ ] Hiển thị hàng đợi xử lý.
- [ ] Hiển thị phiên bản model.
- [ ] Hiển thị lỗi camera và lỗi worker.

## Chức năng backend cần bổ sung

- [ ] `GET /api/cameras`.
- [ ] `POST /api/cameras`.
- [ ] `GET /api/cameras/{id}/health`.
- [ ] `PATCH /api/cameras/{id}/config`.
- [x] `GET /api/events`.
- [x] `GET /api/events/{id}`.
- [x] `POST /api/events`.
- [x] `POST /api/events/{id}/review`.
- [x] `POST /api/events/{id}/export`.
- [ ] Lưu nguồn `file` và `rtsp` trong cùng một schema.
- [ ] Lưu clip trước và sau sự kiện.
- [ ] Lưu ảnh bằng chứng.
- [x] Lưu lịch sử duyệt trong SQLite.
- [ ] Ghi model, tracker, confidence và phiên bản pipeline vào từng sự kiện.
- [ ] Thêm luồng cập nhật trạng thái camera bằng polling hoặc WebSocket.

## Quy trình vận hành

- [ ] Camera gửi video vào hệ thống.
- [ ] Hệ thống nhận frame và kiểm tra sức khỏe nguồn.
- [ ] Detector và tracker xử lý frame.
- [x] Hệ thống tạo cảnh báo cần xem từ dữ liệu MP4 đã phân tích.
- [x] Người vận hành mở hàng đợi.
- [x] Người vận hành xem video quanh mốc sự kiện.
- [x] Người vận hành xác nhận, từ chối hoặc đánh dấu thiếu bằng chứng.
- [x] Hệ thống lưu người duyệt, thời gian và ghi chú.
- [x] Người dùng xuất hồ sơ khi cần.

## Nội dung đưa khỏi màn hình vận hành

- [x] Ẩn các thẻ F1 mô phỏng.
- [x] Ẩn RMSE nội bộ khỏi màn hình giám sát.
- [x] Ẩn Delta-v và vận tốc khi hiệu chuẩn chưa đạt.
- [ ] Ẩn What-If khi chưa xác nhận cặp xe.
- [ ] Ẩn tên địa điểm giả.
- [ ] Đưa biểu đồ ablation vào khu vực Nghiên cứu.
- [x] Đưa benchmark tracking và event vào khu vực Kỹ thuật.
- [x] Hiển thị trạng thái duyệt riêng với kết quả thuật toán.

## Phân kỳ thực hiện

### P0 — Dùng được với MP4 trong buổi demo

- [x] Dọn màn hình chính theo luồng Nguồn video → Giám sát → Sự kiện.
- [x] Làm hàng đợi sự kiện.
- [x] Làm trạng thái xác nhận, từ chối và thiếu bằng chứng.
- [x] Làm ghi chú người duyệt.
- [x] Làm xuất hồ sơ sự kiện.
- [x] Giữ MP4 làm nguồn thử nghiệm.

Các phần có thể làm song song trong P0:

- [x] Backend chuẩn hóa sự kiện theo nguồn và lưu quyết định duyệt cùng ghi chú.
- [x] Frontend dọn màn hình giám sát và dựng luồng **Nguồn video → Sự kiện → Hồ sơ** theo cấu trúc dữ liệu đã thống nhất.
- [x] Kiểm thử trên Edge với MP4 CADP PTZ423. Đổi giữa video gốc và video có nhận diện tại mốc 5,1 giây, đánh dấu thủ công, duyệt, tải lại trang và kiểm tra ZIP tải xuống.

Demo nhanh tại [Giám sát CADP PTZ423](http://127.0.0.1:8080/?tab=monitoring&stream=demo_cadp_ptz423). Bấm **Tới đoạn tham chiếu** → **Đánh dấu sự kiện** → nhập tên và ghi chú → chọn **Chưa đủ bằng chứng** → **Lưu kết quả duyệt** → **Xuất hồ sơ ZIP**.

### P1 — Chạy với camera nội bộ

- [ ] Thêm RTSP.
- [ ] Thêm kiểm tra kết nối camera.
- [ ] Thêm lưu clip theo đoạn.
- [ ] Thêm cảnh báo camera offline.
- [ ] Thêm cấu hình ROI theo camera.
- [ ] Thêm lưu trữ và tự xóa theo thời gian.

### P2 — Dùng cho nhiều camera

- [ ] Thêm phân quyền người dùng.
- [ ] Thêm nhật ký thao tác.
- [ ] Thêm nhiều worker xử lý.
- [ ] Thêm thông báo.
- [ ] Thêm quản lý dung lượng.
- [ ] Chỉ mở 3D cho hồ sơ đủ điều kiện.

## Tiêu chí nghiệm thu

- [x] Người vận hành mở và xem được nguồn MP4.
- [ ] Camera mất kết nối được phát hiện rõ.
- [x] Sự kiện mới xuất hiện trong hàng đợi.
- [x] Người vận hành xem được đoạn trước và sau sự kiện.
- [x] Người vận hành lưu được quyết định duyệt.
- [x] Hệ thống lưu người duyệt và ghi chú sau khi tải lại trang.
- [x] ZIP có đoạn MP4, ba ảnh, tóm tắt và JSON.
- [x] Màn hình giám sát chỉ hiện dữ liệu thuộc nguồn MP4 đang mở.
- [ ] MP4 demo và RTSP thật dùng chung một quy trình giao diện.

## Commit và cập nhật GitHub

- Commit riêng từng phần công việc đã kiểm tra, kèm cập nhật các ô checklist tương ứng.
- Push các commit lên nhánh làm việc trên [NgThanhNha147/DATN](https://github.com/NgThanhNha147/DATN).
- Giữ video bên thứ ba chưa rõ quyền phân phối lại, video người dùng tải lên và bộ dữ liệu lớn ở máy cục bộ. Các môi trường demo khác cần chuẩn bị đúng tệp media theo catalog và nguồn được phép sử dụng. [Nguồn dữ liệu](data/DATA_MANIFEST.md)
