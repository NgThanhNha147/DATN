# Data Manifest — V-ForensicTwin

* **Ngày khóa baseline:** 04/12/2026
* **Mục tiêu:** Phân biệt dữ liệu nguồn, dữ liệu mô phỏng và đầu ra sinh tự động
* **Quy tắc:** Không dùng đầu ra mô phỏng như bằng chứng kiểm định độc lập

---

## 1. Dữ Liệu Nguồn Bên Ngoài

### `raw_videos/real_traffic_cctv.mp4`

* Loại: Video nguồn bên ngoài dùng để kiểm tra YOLO11n + BoostTrack.
* Kích thước: `768×432`.
* FPS: `12.5`.
* Số khung hình: `377`.
* Thời lượng: `30.16 giây`.
* Dung lượng: `2,811,553 bytes`.
* SHA256: `D31E0EBF194CC16E50EEA784E7C3B0B1BB7976A4FB9B3FEC26CB92A6704CCA34`.
* Nguồn dự kiến theo `src/perception/vn_streams_generator.py`: URL mẫu `intel-iot-devkit/sample-videos/car-detection.mp4`; nếu tải thất bại, code thử `opencv/samples/data/vtest.avi`.
* Phân loại cảnh: bãi đỗ / lối đi nhìn từ trên, không phải nút giao Việt Nam, không phải ùn đèn đỏ, không phải cắt mặt.
* Vai trò: Smoke/demo perception; không có ground-truth trong repo và không được dùng để kết luận độ chính xác cuối cùng.

### `raw_videos/person_bicycle_car_detection.mp4`

* Loại: Video mẫu ngoài (Intel IoT DevKit), CC BY 4.0.
* Kích thước: `768×432`, khoảng `12 FPS`, `647` khung.
* Phân loại cảnh: bãi đỗ có người / xe đạp / ô tô. Không phải ùn đèn đỏ, không phải cắt mặt.
* Vai trò: Video thực hành perception thứ hai; báo cáo trong `runs/real_video_inventory.json`.

### `raw_videos/motorway_a40_bridge.mp4`

* Loại: Đoạn cao tốc nhiều xe nhìn từ cầu (CC BY 3.0), bản trích từ trafficlens `motorway-a40.mp4`; notice tại `raw_videos/TRAFFICLENS_CLIPS_NOTICE.md`.
* Kích thước: `960×540`, `30 FPS`, `600` khung, khoảng `2.0 MB`.
* Phân loại cảnh: dòng xe trên cao tốc. Đây không phải hàng chờ đèn đỏ đô thị và không được gán nhãn cắt mặt.
* Vai trò: Video thực hành nhiều track; hiệu chuẩn hệ mét vẫn có thể thất bại.

### `weights/yolo11n.pt`

* Loại: Trọng số mô hình bên thứ ba của Ultralytics.
* Dung lượng xấp xỉ: `5.35 MB`.
* SHA256: `0EBBC80D4A7680D14987A577CD21342B65ECFD94632BD9A8DA63AE6417644EE1`.
* Vai trò: Baseline phát hiện phương tiện bằng bounding box thường.
* Giới hạn: Không phải mô hình OBB; giấy phép và phiên bản phát hành phải được dẫn nguồn theo Ultralytics khi phân phối.

---

## 2. Dữ Liệu Mô Phỏng Nội Bộ

Ba luồng dưới đây được sinh bởi `src/perception/vn_streams_generator.py`. Tên địa điểm và tọa độ địa lý phục vụ kịch bản trình diễn; khung hình không phải camera giao thông thật tại các địa điểm tương ứng.

### `streams/cam_hcm_phunhuan.mp4`

* Loại: Mô phỏng va chạm giao cắt Sedan–SUV.
* Kích thước: `960×540`, `25 FPS`, `131 frames`, `5.24 giây`.
* Có ground-truth nội bộ do cùng mô hình cơ học sinh ra.
* Không được xem là kiểm định độc lập của chính bộ giải.

### `streams/cam_hn_khuatduytien.mp4`

* Loại: Mô phỏng va chạm ô tô–xe máy.
* Kích thước: `960×540`, `25 FPS`, `131 frames`, `5.24 giây`.
* Có ground-truth nội bộ do cùng mô hình cơ học sinh ra.
* Không được xem là footage thực tại Hà Nội.

### `streams/cam_hcm_hangxanh.mp4`

* Loại: Mô phỏng ùn tắc/chờ đèn và near-miss.
* Kích thước: `960×540`, `25 FPS`, `131 frames`, `5.24 giây`.
* Dùng để kiểm tra logic FSM/DRPF trong môi trường có đáp án thiết kế sẵn.
* Không được xem là footage thực tại TP.HCM.

---

## 3. Đầu Ra Sinh Tự Động

### `streams/cam_real_yolo_gpu.mp4`

* Nguồn: `raw_videos/real_traffic_cctv.mp4`.
* Loại: Video dẫn xuất có overlay YOLO11n + BoostTrack.
* Kích thước: `960×540`, `12.5 FPS`, `165 frames`, `13.2 giây`.
* Tên file giữ hậu tố `gpu` theo kịch bản cũ, nhưng baseline ngày 04/12/2026 đang chạy `torch 2.15.0+cpu` và `CUDA unavailable`.

### `runs/real_traffic_cctv_report.json`

* Loại: Báo cáo đo lặp lại trên `raw_videos/real_traffic_cctv.mp4` (giữ tương thích lệnh cũ).
* Thiết bị: `torch 2.15.0+cpu`, CUDA không có, VRAM phân bổ 0 MB. FPS xử lý 14,68 và 15,35 trên 377 khung.
* Hiệu chuẩn không đạt cổng. Không có ground-truth, không phải số GTX 1650, và không đủ để kết luận va chạm hay độ chính xác.

### `runs/real_video_inventory.json`

* Loại: Báo cáo gộp các video thực hành ngoài hiện có trong repo.
* Lệnh: `python -m src.perception.real_video_report`.
* Đến 10/12/2026: Zenodo/MOTOR + CADP practice; `gtx_1650_measured` false (Torch CPU-only).
* Báo cáo riêng: `runs/zenodo3_manual_lane_prior_report.json` — metric đạt, có sự kiện DRPF, cold-path từ chối vì cửa sổ ngắn.
* Kết quả va chạm cũ của PTZ423, l_eiP và NQ I-35 đã rút sau khi đối chiếu video gốc. [Nguồn và giới hạn từng clip CADP](raw_videos/CADP_NOTICE.md)

### `calibrations/zenodo_traffic_video3_lane_prior.json`

* Ba đoạn ngang giả định bề rộng làn 3,5 m trên khung 960×540.
* Không phải điểm đối chiếu khảo sát hiện trường.

### `raw_videos/cbp_rainbow_bridge_crash.webm`, `a1_royal_mail_tanker_crash.ogv`, `hughes_park_rear_end.webm`

* Ba clip va chạm thật công khai (PD / CC BY 3.0 / Commons PD claim).
* Không thay tập CADP/TUMTraf có nhãn.

### `raw_videos/motor_near_collision_01_034.mp4`, `motor_weaving_01_027.mp4`

* Nguồn: Hugging Face `varunpaturkar/MOTOR`, CC BY-NC 4.0; notice tại `raw_videos/MOTOR_NOTICE.md`.
* Vai trò: thực hành cắt mặt / len lỏi trong dòng hỗn hợp (dashcam). Không phải CCTV Việt Nam.

### `raw_videos/zenodo_traffic_video3.mp4`, `zenodo_traffic_video6.mp4`, `zenodo_rlr_occasions.mp4`

* Nguồn: Zenodo Dataset for Traffic Evaluation, CC BY 4.0; notice tại `raw_videos/ZENODO_TRAFFIC_NOTICE.md`.
* Vai trò: thực hành nút giao có đèn / hàng chờ. Không phải CCTV Việt Nam. Hiệu chuẩn tự động hiện chưa đạt cổng.

### `streams_catalog.json`

* Loại: Cache dữ liệu phục vụ API/giao diện.
* Nguồn: Các case mô phỏng và kết quả perception.
* Có thể tái sinh khi xóa file và chạy startup, nhưng việc tái sinh có thể tải dữ liệu bên ngoài và tốn thời gian.

### `benchmark_results.json`

* Loại: Đầu ra benchmark mô phỏng hiện tại.
* File này là đầu ra của `python -m src.evaluation.benchmark_suite`, không phải nguồn số liệu gốc.
* Ba nhóm trong `src/evaluation/dataset_registry.py`: mô phỏng có ground-truth (`present`), dữ liệu quốc tế có nhãn (`absent`), video thực hành ngoài không nhãn (`present_unlabeled`, xem `real_video_inventory.json`).
* Nhóm xung đột thuộc `internal_simulation_conflict_v1`. Nhóm va chạm thuộc `internal_simulation_collision_v1` và đo độ tự khớp của cùng mô hình. Chưa đủ làm bằng chứng Chương 4.
* SHA256 baseline trước khi thay nhóm xung đột: `3D96DBBDBCC8E0C954083C10D668789B8326418B0163B7CA603CE153B511C65C`.

### `rrd/*.rrd`

* Loại: Bản ghi Rerun dẫn xuất từ stream bundle.
* Vai trò: Trình diễn và soi dữ liệu; không phải dữ liệu nguồn.

### `streams/*_pre.jpg`, `*_impact.jpg`, `*_rest.jpg`, `*_overview.jpg`, `*_thumb.jpg`

* Loại: Ảnh bằng chứng/thumbnail dẫn xuất.
* Vai trò: Hiển thị trong giao diện và biên bản.

---

## 4. Dữ Liệu Chưa Có Trong Repo

* TUMTraf-Accid3nD hoặc tập quốc tế tương đương có ground-truth.
* CADP hoặc tập dự báo tai nạn có nhãn thời gian.
* VN-CCTV-Safety có nguồn, quyền sử dụng và nhãn được xác nhận.
* Nhãn calibration/control points cho camera thực.
* Nhãn ID switch, near-miss và collision do người đánh giá độc lập.

Các tập dữ liệu này phải có manifest riêng, điều khoản sử dụng, split và checksum trước khi đưa vào benchmark.
