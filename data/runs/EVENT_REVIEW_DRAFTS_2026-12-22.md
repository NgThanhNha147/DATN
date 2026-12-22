# Dự thảo rà soát event — 22/12/2026

Tệp này chỉ là gợi ý cho người duyệt. Không được dùng để tính benchmark cho đến khi cập nhật `data/labels/collision_events_v1.json` bằng công cụ event labeler.

## MOTOR `motor_weaving`

- Video gốc: `data/raw_videos/motor_weaving_01_027.mp4`
- Đã xem đủ 210 khung, khoảng 7 giây, theo montage cách 5 khung.
- Xe Suzuki màu xám đi sát xe tải phủ bạt ở khoảng 1,0–3,5 giây. Xe và xe tải vẫn giữ chuyển động riêng, không thấy tiếp xúc hoặc đổ.
- Ở khoảng 4,0–6,5 giây, xe tải cam đi qua khi camera nghiêng. Không thấy tiếp xúc, va chạm hoặc thay đổi hướng đột ngột do va chạm.
- Đề xuất để người duyệt xác nhận `verified_no_collision`.

## CADP PTZ423 `cadp_ptz423`

- Chỉ xem lượt đầu 0–9,3 giây.
- Dải cần xem từng khung là khoảng 5,1–7,8 giây. Xe xanh quay ngang và lướt sát hatch đỏ, sau đó xe trắng kéo rơ-moóc áp sát.
- Chưa đủ rõ để xác nhận tiếp xúc vật lý hoặc cặp xe. Giữ `pending_review`.
