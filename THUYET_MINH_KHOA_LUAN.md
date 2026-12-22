# Thuyết minh khóa luận — cập nhật catalog ngày 22/12/2026

* **Đề tài:** Nghiên cứu và xây dựng hệ thống phân tích quỹ đạo phương tiện, tái dựng va chạm và phát hiện tình huống nguy hiểm từ video giám sát giao thông
* **Mã:** `DATN2026_ThanhNha`
* **Tác giả:** Thanh Nhã
* **Nguồn số liệu** Kết quả đo GTX 1650 và các phép đánh giá nằm trong `data/runs/`. Catalog giao diện hiện có năm clip thật.

Hai báo cáo cũ của CADP l_eiP và NQ I-35 đã bị rút sau khi đối chiếu video gốc. Catalog live hiện không có case `accepted`; PTZ423 và VIVU báo thiếu bằng chứng. Phép đo nhận diện tổng hợp trên TUMTraf Accid3nD train1–5 có **67.209** khung hình và F1 ≈ 0,71. Mẫu đánh giá tracking trên Accid3nD ghi nhận một lần đổi ID trên 40 khung hình. Chưa có điểm đo khảo sát cho VIVU và chưa đủ nhãn box CADP và Việt Nam để hoàn thiện đánh giá. [Phạm vi dữ liệu CADP](data/labels/cadp/MANIFEST.md)

---

## Chương 1 — Bài toán và phạm vi

Camera giao thông đơn góc cho một ảnh phẳng. Vận tốc mét và kết luận va chạm chỉ có nghĩa sau khi biết camera nhìn mặt đường như thế nào. Nếu hiệu chuẩn sai, mọi mét phía sau đều sai.

Đồ án xây dựng một đường xử lý cho tệp MP4: phát hiện xe, bám vết, chấm hiệu chuẩn, rồi mới tính rủi ro hoặc giải va chạm. Khi cổng hiệu chuẩn hoặc cổng nghiệm không đạt, hệ thống từ chối kết luận thay vì vẫn xuất biên bản.

Phạm vi đã làm trong mã:

* Nhận MP4 trong giới hạn dung lượng, độ phân giải, FPS và thời lượng. Job nằm ở `data/jobs`. Upload decode theo metadata (trần 1200 khung); UI có prior làn 3,5 m giả định.
* YOLO11n khung bao thường và BoostTrack.
* Hiệu chuẩn bằng điểm đối chiếu thủ công / prior làn, hoặc điểm tụ và chiều dài sedan 4,55 m.
* Làm mượt Piecewise RTS, DRPF/FSM, bộ giải Kudlich–Slibar và What-If khi nghiệm được nhận.
* Giao diện showroom ba không gian và tệp `.rrd`.

Ngoài phạm vi của bản đang chạy: RTSP, SAMURAI, khử rung, CADP HD box, GCP khảo sát. YOLO-OBB đã thử trên GTX 1650 rồi **hoãn** (`defer_keep_yolo11n_aabb`). CADP temporal + cold-path practice + TUMTraf train1–5 OpenLABEL eval đã có (research/non-commercial; chưa bảng Chương 4 quốc tế hoàn chỉnh).

---

## Chương 2 — Cơ sở đã cài trong mã

### 2.1. Hình học camera

Điểm tụ trực giao ước lượng hướng mặt đường. Tỉ lệ mét được khóa bằng chiều dài xe con 4,55 m. Cổng chỉ nhận hệ mét khi tiêu cự, chiều cao camera, số đoạn xe và độ phân tán tỉ lệ cùng đạt điều kiện trong `src/calibration/quality_gate.py`. Không đạt thì `metric_reliable` là false và vận tốc mét bị xóa.

Tâm khung bao nằm cao hơn mặt đường nên chiếu thẳng xuống đất bị lệch. Mã lấy cạnh đáy gần camera rồi dịch vào tâm theo bề rộng lớp xe. Phép này là khử thị sai trong `src/calibration/`, không phải YOLO khung bao xoay.

### 2.2. Làm mượt

`piecewise_rts.py` dùng Kalman tuyến tính rồi RTS. Nếu có điểm gãy va chạm, chuỗi bị cắt làm hai đoạn để bước nhảy vận tốc không bị lọc phẳng. Độ lệch chuẩn vị trí mặt phẳng lấy từ hiệp phương sai đã làm mượt. Đây không phải bộ lọc Unscented.

### 2.3. Xung đột

Máy trạng thái phân hàng chờ khi khe hở dưới 1,25 m và tốc độ tương đối dưới 1,35 m/s. Va chạm và suýt va dùng khoảng hở cùng tốc độ tương đối. Khóa hậu va chạm giữ trạng thái sau mốc đâm.

### 2.4. Va chạm

Bộ giải chạy 160 bước AdamW. Va chạm tức thời theo Kudlich–Slibar. Sau va chạm, trượt lốp lấy bước 0,005 giây, tức 200 Hz. What-If chỉ đổi tốc độ và thời điểm phanh của cùng mô hình. SAMURAI không nằm trên đường này.

---

## Chương 3 — Hệ thống đang chạy

Một video đi theo thứ tự trong `src/perception/video_tracker.py` và `src/crash_forensics/cold_path.py`:

1. Kiểm tra tệp và tạo job.
2. YOLO11n rồi BoostTrack. Quỹ đạo đứt hơn 5 khung thì tách. Đoạn ngắn hơn 10 khung không lấy đạo hàm.
3. Hiệu chuẩn. Thất bại thì không chạy DRPF.
4. Nếu có va chạm, cắt cửa sổ 2 giây trước và sau mốc từ toàn bộ khung đã giữ. Bộ giải chỉ chạy khi hiệu chuẩn đạt, hai quỹ đạo liên tục và mỗi phía đủ 8 mẫu.
5. Nghiệm bị loại nếu RMSE quỹ đạo trên 1,25 m, vận tốc ngoài 0–130 km/h, năng lượng biến dạng âm, hoặc hệ số đàn hồi ngoài 0–1.
6. What-If, ảnh mốc, biên bản và `.rrd` chỉ đi cùng nghiệm được nhận. Khi bị giữ, hồ sơ nói chưa đủ bằng chứng.

Giao diện có ba không gian: giám sát video, mô phỏng pháp y 2.5D/3D và hồ sơ. Lớp ENU/GIS đã bỏ khỏi giao diện; tọa độ ENU chỉ còn ở backend để tính toán vật lý. Viewer chọn scene highway/intersection/generic và luôn ghi rõ đây là mô phỏng từ quỹ đạo camera đơn, không phải quét 3D hiện trường. Khởi động bằng `start_system.bat`, mở http://127.0.0.1:8080. Rerun trên cổng 9090 là cửa sổ soi riêng.

Sơ đồ khớp mã nằm ở mục 1 của `ARCHITECTURE_DEEP_DIVE.md`. Các mục sau của file đó còn phần phương án chưa cài; không đọc các mục đó như hệ thống đang chạy.

---

## Chương 4 — Số đã tính lại được

Lệnh sinh bảng mô phỏng: `python -m src.evaluation.benchmark_suite`. Đầu ra: `data/benchmark_results.json`.

### 4.1. Ba nhóm dữ liệu

| Nhóm | Trạng thái |
| :--- | :--- |
| Mô phỏng có đáp án thiết kế | Có trong repo |
| Tập quốc tế có nhãn (TUMTraf, CADP) | `partial`: CADP temporal + practice; TUMTraf train1–5 agg **67209** frame F1≈0.71 (`tumtraf_trains_present_detection.json`); chưa CADP HD box / chưa bảng Chương 4 đầy đủ |
| Video thực hành | Zenodo/MOTOR/CCTV mẫu + CADP góc cố định; không có nhãn độc lập Việt Nam |

### 4.2. Thị sai, mô phỏng

405 mẫu. Sai số tuyệt đối trung bình khi lấy tâm khung: 4,811 m (khoảng tin cậy 95% từ 4,579 đến 5,044). Sau khử thị sai: 1,922 m (1,812 đến 2,032). Mức giảm 60,1%. Nguồn: phép chiếu camera tổng hợp, không phải đo đường.

### 4.3. Làm mượt và vận tốc, mô phỏng

12 thử nghiệm, seed 42. Sai số bước nhảy vận tốc của Kalman liền mạch 89,8%. Piecewise RTS 19,9% (khoảng 16,2 đến 23,7). ADE quỹ đạo 0,028 m, FDE 0,047 m trên 24 quỹ đạo. Sai số hướng 0,568 độ khi quan sát có nhiễu 2 độ. Sai số vận tốc trước va chạm 0,065 m/s.

### 4.4. Xung đột, mô phỏng

10 tình huống hình học. TTC theo khe hở một chiều: F1 0,8, báo giả hàng chờ 66,7%. DRPF/FSM: F1 1,0, báo giả hàng chờ 0, mTTA 1,78 giây, precision và recall đều 1,0. Hàng chờ được đặt đúng trong luật của bộ phát hiện. F1 1,0 không phải kết quả trên dữ liệu Việt Nam hay tập quốc tế.

### 4.5. Bộ giải, độ tự khớp

12 thử nghiệm, seed 42. RMSE vận tốc trước va chạm 2,04 km/h. MAPE 2,77%. Phần dư khớp quỹ đạo sau va chạm 0,102 m, định nghĩa là độ lệch giữa nghiệm và quỹ đạo đã làm mượt của cùng mô hình. Không phải kiểm định độc lập.

### 4.6. Video thực hành ngoài và đo GTX 1650

Báo cáo gộp lịch sử CPU: `data/runs/real_video_inventory.json` (nhiều entry vẫn ghi `torch 2.15.0+cpu`). Probe hiện tại: `device_probe.json` (`2.14.1+cu126`, GTX 1650). E2E YOLO11n+BoostTrack sau warmup @960×540: **~49,3 FPS**, VRAM peak **56,2 MB** (`gtx1650_e2e_boosttrack.json`). Detector-only: ~23,7 FPS / 56,2 MB (`gtx1650_perception_measure.json`).

| Clip | Cảnh (quan sát) | Track (lần 1) | FPS CPU (lần 1) | Hiệu chuẩn |
| :--- | :--- | ---: | ---: | :--- |
| `real_traffic_cctv.mp4` | Bãi đỗ nhìn trên | 1 | 14,68 | Không đạt |
| `person_bicycle_car_detection.mp4` | Bãi đỗ hỗn hợp | 2 | 11,47 | Không đạt |
| `motorway_a40_bridge.mp4` | Cao tốc nhiều xe | 39 | 11,02 | Không đạt |
| `zenodo_traffic_video3.mp4` | Nút giao đèn đỏ ban ngày | 26 | 10,04 | Không đạt |
| `zenodo_traffic_video6.mp4` | Nút giao đèn đỏ mật độ cao | 40 | 10,27 | Không đạt |
| `zenodo_rlr_occasions.mp4` | Nút giao đêm, hàng trước đèn đỏ | 37 | 9,96 | Không đạt |
| `motor_near_collision_01_034.mp4` | Dashcam gần va / cắt mặt | 16 | 7,95 | Không đạt |
| `motor_weaving_01_027.mp4` | Dashcam len lỏi cắt làn | 34 | 10,97 | Không đạt |
| `zenodo_traffic_video3.mp4` + prior làn 3,5 m | Nút giao đèn đỏ, hệ mét mở | 30 | 11,31 | Đạt (giả định) |
| `cbp_rainbow_bridge_crash.webm` | Camera CBP, va chạm thật | 2 | ~11 | Không đạt |
| `a1_royal_mail_tanker_crash.ogv` | Dashcam va chạm A1 | 3 | ~13 | Không đạt |
| `hughes_park_rear_end.webm` | Tiến tới hiện trường (hậu quả) | 12 | ~12 | Không đạt |
| `rear_end_hood_blown.webm` + prior làn 3,5 m | Ego đâm đuôi, capo bật | 6 | ~13 | Đạt (giả định) |

Zenodo và MOTOR minh họa tình huống tại nút giao và cắt làn. Với clip capo bật, DRPF báo xung đột khi chạy với giả định làn rộng 3,5 m. Phân tích va chạm báo thiếu bằng chứng vì quỹ đạo đứt khi capo che kính. [Đối chiếu thủ công](data/runs/MANUAL_COLLISION_STEPTHROUGH.md)

l_eiP và NQ I-35 qua cổng kỹ thuật trong các báo cáo lưu với giả định làn rộng 3,5 m. Kết quả VIVU cũ đã rút lại vì sai cặp xe và thời điểm. Kết quả PTZ423 cũ đã rút vì mốc ở đoạn tua và tiếp xúc chưa xác nhận. [Đối chiếu VIVU](data/runs/vivu_upgrade_before_after.json) · [Đối chiếu PTZ423](data/runs/MANUAL_COLLISION_STEPTHROUGH.md)

### 4.7. Video trên giao diện

| Case | Cổng cold-path |
| :--- | :--- |
| PTZ423, CCTV cao tốc | 279 khung lượt đầu, chưa xác nhận tiếp xúc. Pháp y và What-If chưa có kết luận. |
| VIVU, va chạm chữ T ban đêm | Thiếu bằng chứng |
| Zenodo, nút giao có đèn tín hiệu | Thiếu bằng chứng |
| MOTOR, xe len và cắt làn | Thiếu bằng chứng |
| CAM-04, video mẫu ngoài | Thiếu bằng chứng |

---

## Chương 5 — Kết luận và việc chưa làm

Hệ thống đã có cổng từ chối. Video không hiệu chuẩn được thì không có vận tốc mét và không có kết luận va chạm. Case mô phỏng bị loại thì hồ sơ nói chưa đủ bằng chứng cùng lý do, không nói là không có va chạm.

Chưa làm, và không được nói là đã làm:

* Điểm đối chiếu khảo sát (GCP) thay prior làn 3,5 m — xem `GCP_CALIBRATION_GATE.md`.
* CADP HD box P/R; nhãn độc lập video Việt Nam — registry vẫn `partial` (`CHAPTER4_EVIDENCE_TABLE.md`). Accid3nD train1–5 **đã** eval.
* SAMURAI. Giữ `not_enabled` (`SAMURAI_ABLATION_DECISION.md`); mẫu ID-switch Accid3nD không đủ để bật.
* Diễn tập bảo vệ có đồng hồ theo `DEFENSE_REHEARSAL_CHECKLIST.md` (việc của người bảo vệ). Phiếu ký: `http://127.0.0.1:8080/advisor`.

Đã làm thêm (11/12/2026): YOLO-OBB trial → `defer_keep_yolo11n_aabb`; TUMTraf train1–5 (67209 / F1≈0.71); demo live CADP; MOT ID-switch mẫu; hub `/advisor`.

Đã có đối chiếu thủ công trên clip hood và hai báo cáo CADP chạy qua cổng kỹ thuật với prior giả định. Mục tiêu có ít nhất ba case đủ bằng chứng còn mở.

Hướng sau khi các cổng trên có dữ liệu: đo lại Chương 4 trên tập có nhãn ngoài, rồi mới quyết định có thêm YOLO-OBB hoặc SAMURAI hay không.
