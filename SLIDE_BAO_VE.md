# Slide bảo vệ — lời thoại cập nhật ngày 22/12/2026

Mỗi slide nói ngắn gọn theo cột lời thoại. Khi nêu số GTX 1650, nói rõ phạm vi phép đo. [Kết quả đo YOLO11n + BoostTrack](data/runs/gtx1650_e2e_boosttrack.json)

Thời lượng mục tiêu của phần mềm: khoảng 8 phút. Nếu mạng hoặc Rerun không mở, dùng catalog đã cache tại http://127.0.0.1:8080. Không chạy lại YOLO trong lúc bảo vệ.

| # | Trên slide | Lời thoại |
| :--- | :--- | :--- |
| 1 | Tên đề tài, tác giả Thanh Nhã | “Đồ án xử lý một video giao thông, rồi chỉ kết luận khi hiệu chuẩn và nghiệm va chạm qua cổng.” |
| 2 | Phạm vi đã làm | “Hệ thống đọc video, nhận diện và theo dõi xe. Em sẽ mở PTZ423 để xem các xe được nhận diện và đoạn cần đối chiếu bằng mắt.” |
| 3 | Sơ đồ một lượt MP4 | “YOLO11n và BoostTrack chạy trước. Hiệu chuẩn thất bại thì xóa vận tốc mét. Bộ giải chỉ chạy khi đủ quỹ đạo và bị loại nếu RMSE, vận tốc, năng lượng hoặc hệ số đàn hồi vượt cửa.” |
| 4 | Giám sát, VIVU | “Clip này lấy từ bộ CADP. Do hình ban đêm và hai xe bị nhòe lúc va chạm, hệ thống báo thiếu bằng chứng và ẩn phần phân tích va chạm.” |
| 5 | Mô phỏng pháp y 2.5D/3D | “Viewer dựng scene và model GLB từ quỹ đạo trên mặt phẳng. Đây không phải quét 3D hiện trường; nếu dùng prior làn 3,5 m thì em ghi rõ đó là giả định. Bộ giải và What-If chỉ chạy khi cổng bằng chứng chấp nhận.” |
| 6 | CAM-04 | “Video mẫu ngoài repo đã chạy hai lần trên CPU, khoảng 15 khung mỗi giây, VRAM bằng 0. Hệ thống không tìm được điểm tụ nên không công bố vận tốc mét/giây và không kết luận có va chạm.” |
| 7 | Bảng ablation | “F1 xung đột đo trên 10 tình huống hình học nội bộ. Phần nhận diện xe có một phép đo riêng trên dữ liệu TUMTraf có nhãn.” |
| 8 | Số được phép đọc | “Thị sai mô phỏng: 4,811 m xuống 1,922 m trên 405 mẫu. DRPF trên 10 tình huống: F1 1,0 và 0% báo giả hàng chờ thiết kế; TTC một chiều F1 0,8 và 66,7% báo giả. Bộ giải: RMSE 2,04 km/h, MAPE 2,77%, phần dư 0,102 m, cùng mô hình.” |
| 9 | Việc đang làm | “Em đang gán nhãn clip ban đêm để đo xem hệ thống bỏ sót bao nhiêu xe và có giữ đúng ID qua từng khung không. Để dựng vị trí xe theo mét ở clip VIVU, em cần thêm điểm đo mặt đường của đúng camera.” |
| 10 | Khởi động dự phòng | “Một file `start_system.bat` mở hệ thống. Catalog và biên bản đã nằm sẵn. Nếu Rerun không chạy, hồ sơ trên cổng 8080 vẫn đủ cho phần demo.” |

Số ở slide 8 lấy từ `data/benchmark_results.json`. Số FPS ở slide 6 lấy từ `data/runs/real_traffic_cctv_report.json`: 14,68 và 15,35 khung mỗi giây.
