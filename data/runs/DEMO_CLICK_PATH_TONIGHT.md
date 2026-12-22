# Demo click-path — tối 11/12/2026 (≤8 phút phần UI)

URL: `http://127.0.0.1:8080/`

**Clip thật:** chọn `demo_cadp_ptz423`. Showroom dùng 279 khung đầu (~9,3 s), trước đoạn tua chậm. Chưa xác nhận mốc tiếp xúc nên tab Pháp y giữ kết luận và What-If. Catalog live hiện không có case `accepted`.

Tab **Giám sát** dùng video 2D để xem diễn biến. Tab **Pháp y** hiển thị trạng thái kiểm tra bằng chứng.

| Bước | Click / mở | Nói 1 câu |
| ---: | --- | --- |
| 1 | Tab **Giám sát** | “Ba không gian showroom, không dashboard dày.” |
| 2 | Chọn **DEMO • CADP PTZ423** (`demo_cadp_ptz423`) | “Đây là lượt quay đầu từ CCTV CADP. Mốc tiếp xúc đang chờ duyệt.” |
| 3 | Bấm **Xem đoạn tham chiếu** | “Đoạn 5,1–7,8 giây dùng để xem và kiểm tra thời điểm hai xe tiếp xúc.” |
| 4 | Tab **Pháp y** | “Hệ thống báo thiếu bằng chứng để dựng lại va chạm.” |
| 5 | Tab **Hồ sơ** | “Hồ sơ ghi trạng thái thiếu bằng chứng.” |
| 6 | (Tuỳ chọn) CAM-01 mô phỏng | Chỉ nếu thầy hỏi so sánh UI — “Case giao diện mô phỏng nội bộ, không phải camera VN.” |
| 7 | `KE_HOACH_PHAT_TRIEN_2026_2027.md` | “Mốc tiếp xúc CADP còn chờ xác nhận. Chương 4 và GCP còn phần chưa hoàn tất.” |
| 8 | Chốt scope: `http://127.0.0.1:8080/advisor/scope` (hoặc phiếu in `/advisor/sign-sheets`) | Xin chốt GCP + Ch.4 Option A/B (không bịa chữ ký). |
| 9 | Sau buổi: `/advisor/rehearsal` | Diễn tập có đồng hồ ≥60s rồi Confirm. |

Nếu UI lỗi, mở `data/streams/demo_cadp_ptz423.mp4` để xem lượt quay đầu. [Đối chiếu video gốc](MANUAL_COLLISION_STEPTHROUGH.md)
