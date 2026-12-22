# Kế hoạch giao diện vận hành thực tế — Phương án B

**Mục tiêu:** chuyển giao diện từ showroom trình diễn sang công cụ theo dõi camera, duyệt cảnh báo và xuất hồ sơ.

**Nguyên tắc:** màn hình chính chỉ hiển thị thông tin giúp người vận hành xem, kiểm tra và xử lý sự kiện. Số liệu mô phỏng và benchmark nghiên cứu nằm trong khu vực kỹ thuật.

## Trạng thái hiện tại

- [x] Có màn hình Giám sát, Pháp y và Hồ sơ.
- [x] Có nguồn MP4 để demo và kiểm thử.
- [x] Có box, track ID, timeline và Debug ROI.
- [x] Có cổng `insufficient_evidence` để ẩn kết luận chưa đủ căn cứ.
- [x] Có benchmark tracking và event benchmark hiển thị riêng.
- [ ] Chưa có đầu vào RTSP/ONVIF.
- [ ] Chưa có hàng đợi sự kiện hoàn chỉnh.
- [ ] Chưa có quy trình xác nhận, từ chối và ghi chú trong một hồ sơ.
- [ ] Chưa có xuất gói bằng chứng cho một sự kiện.
- [ ] Chưa có trạng thái sức khỏe camera trên giao diện.

## Cấu trúc màn hình mới

### 1. Tổng quan camera

- [ ] Hiển thị danh sách camera.
- [ ] Hiển thị trạng thái `Online`, `Offline`, `Đang xử lý`.
- [ ] Hiển thị thời điểm nhận frame gần nhất.
- [ ] Hiển thị số sự kiện chưa duyệt của từng camera.
- [ ] Có nút **Mở giám sát**.
- [ ] Có nút **Cấu hình camera**.
- [ ] Có bộ lọc camera theo trạng thái.
- [ ] Có tìm kiếm camera theo tên.

### 2. Giám sát

- [ ] Hiển thị video camera ở khu vực trung tâm.
- [ ] Hiển thị box và track ID khi người dùng bật lớp tương ứng.
- [ ] Có nút phát, tạm dừng và tua video.
- [ ] Có nút xem đoạn trước và sau sự kiện.
- [ ] Có timeline đánh dấu các sự kiện.
- [ ] Có nút **Tạo sự kiện cần duyệt**.
- [ ] Có nút chụp ảnh bằng chứng.
- [ ] Có bảng sự kiện mới ở bên phải.
- [ ] Giữ Debug ROI trong nhóm công cụ kỹ thuật.

### 3. Hàng đợi sự kiện

- [ ] Hiển thị mã sự kiện.
- [ ] Hiển thị camera và thời gian.
- [ ] Hiển thị loại cảnh báo.
- [ ] Hiển thị mức ưu tiên.
- [ ] Hiển thị trạng thái xử lý.
- [ ] Lọc theo camera, thời gian, loại sự kiện và trạng thái.
- [ ] Có các trạng thái `Mới`, `Đang xem`, `Đã xác nhận`, `Không phải sự kiện`, `Chưa đủ bằng chứng`.
- [ ] Có nút mở hồ sơ sự kiện.

### 4. Hồ sơ sự kiện

- [ ] Hiển thị video gốc.
- [ ] Hiển thị video có box và track.
- [ ] Đồng bộ hai thanh thời gian.
- [ ] Hiển thị khung trước, khung nghi ngờ và khung sau.
- [ ] Hiển thị nguồn video.
- [ ] Hiển thị model và tracker đã dùng.
- [ ] Hiển thị trạng thái hiệu chuẩn.
- [ ] Hiển thị lý do hệ thống tạo cảnh báo.
- [ ] Cho phép sửa thời điểm sự kiện.
- [ ] Cho phép sửa box và gán cặp xe.
- [ ] Cho phép thêm ghi chú người duyệt.
- [ ] Có nút **Xác nhận**.
- [ ] Có nút **Không phải sự kiện**.
- [ ] Có nút **Chưa đủ bằng chứng**.
- [ ] Có nút **Xuất hồ sơ**.
- [ ] Chỉ mở 3D khi tracking, thời điểm và hiệu chuẩn đạt cổng.

### 5. Cấu hình camera

- [ ] Thêm camera bằng MP4.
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
- [ ] `GET /api/events`.
- [ ] `GET /api/events/{id}`.
- [ ] `POST /api/events/{id}/review`.
- [ ] `POST /api/events/{id}/export`.
- [ ] Lưu nguồn `file` và `rtsp` trong cùng một schema.
- [ ] Lưu clip trước và sau sự kiện.
- [ ] Lưu ảnh bằng chứng.
- [ ] Lưu lịch sử chỉnh sửa.
- [ ] Ghi model, tracker, confidence và phiên bản pipeline vào từng sự kiện.
- [ ] Thêm luồng cập nhật trạng thái camera bằng polling hoặc WebSocket.

## Quy trình vận hành

- [ ] Camera gửi video vào hệ thống.
- [ ] Hệ thống nhận frame và kiểm tra sức khỏe nguồn.
- [ ] Detector và tracker xử lý frame.
- [ ] Hệ thống tạo sự kiện cần xem lại.
- [ ] Người vận hành mở hàng đợi.
- [ ] Người vận hành xem video và bằng chứng.
- [ ] Người vận hành xác nhận, từ chối hoặc đánh dấu thiếu bằng chứng.
- [ ] Hệ thống lưu người duyệt, thời gian và ghi chú.
- [ ] Người dùng xuất hồ sơ khi cần.

## Nội dung đưa khỏi màn hình vận hành

- [ ] Ẩn các thẻ F1 mô phỏng.
- [ ] Ẩn RMSE nội bộ khỏi màn hình camera.
- [ ] Ẩn Delta-v và vận tốc khi hiệu chuẩn chưa đạt.
- [ ] Ẩn What-If khi chưa xác nhận cặp xe.
- [ ] Ẩn tên địa điểm giả.
- [ ] Đưa biểu đồ ablation vào khu vực Nghiên cứu.
- [ ] Đưa benchmark tracking và event vào khu vực Kỹ thuật.
- [ ] Không dùng chữ `accepted` nếu event chưa qua quy trình duyệt.

## Phân kỳ thực hiện

### P0 — Dùng được với MP4 trong buổi demo

- [ ] Dọn màn hình chính theo luồng Camera → Sự kiện → Hồ sơ.
- [ ] Làm hàng đợi sự kiện.
- [ ] Làm trạng thái xác nhận, từ chối và thiếu bằng chứng.
- [ ] Làm ghi chú người duyệt.
- [ ] Làm xuất hồ sơ sự kiện.
- [ ] Giữ MP4 làm nguồn thử nghiệm.

Các phần có thể làm song song trong P0:

- [ ] Backend chuẩn hóa sự kiện theo nguồn và lưu quyết định duyệt cùng ghi chú.
- [ ] Frontend dọn màn hình giám sát và dựng luồng **Nguồn video → Sự kiện → Hồ sơ** theo cấu trúc dữ liệu đã thống nhất.
- [ ] Kiểm thử nối hai phần bằng MP4 hiện có. Kiểm tra lưu quyết định sau khi tải lại trang và xem hồ sơ đúng mốc thời gian.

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

- [ ] Người vận hành mở được camera và xem video.
- [ ] Camera mất kết nối được phát hiện rõ.
- [ ] Sự kiện mới xuất hiện trong hàng đợi.
- [ ] Người vận hành xem được đoạn trước và sau sự kiện.
- [ ] Người vận hành xác nhận hoặc từ chối được sự kiện.
- [ ] Hệ thống lưu người duyệt và ghi chú.
- [ ] Hệ thống xuất được gói bằng chứng.
- [ ] Màn hình chính không hiển thị số liệu mô phỏng như kết quả camera thật.
- [ ] MP4 demo và RTSP thật dùng chung một quy trình giao diện.

## Commit và cập nhật GitHub

- Commit riêng từng phần công việc đã kiểm tra, kèm cập nhật các ô checklist tương ứng.
- Push các commit lên nhánh làm việc trên [NgThanhNha147/DATN](https://github.com/NgThanhNha147/DATN).
- Giữ video bên thứ ba chưa rõ quyền phân phối lại, video người dùng tải lên và bộ dữ liệu lớn ở máy cục bộ. Các môi trường demo khác cần chuẩn bị đúng tệp media theo catalog và nguồn được phép sử dụng. [Nguồn dữ liệu](data/DATA_MANIFEST.md)
