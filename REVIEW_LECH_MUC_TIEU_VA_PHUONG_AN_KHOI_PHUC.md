# Rà soát lệch mục tiêu và phương án khôi phục nhanh

**Ngày rà soát:** 22/12/2026  
**Phạm vi:** lịch sử Git, tài liệu định hướng, pipeline nhận diện–tracking–pháp y, dữ liệu trong `data/`, giao diện React và runtime cổng 8080.

## Kết luận ngắn

Mục tiêu gốc của đồ án vẫn còn trong mã nguồn. Phần bị lệch là cách đóng gói demo.

- Bản đầu có hai case mô phỏng hoàn chỉnh. Chúng có quỹ đạo, cặp xe, mốc va chạm, vận tốc, bộ giải va chạm, What-If và viewer 3D.
- Bản sau chuyển trọng tâm sang video thật. Vì VIVU và PTZ423 chưa đủ nhãn, hiệu chuẩn hoặc track liên tục, pipeline đã khóa các kết quả pháp y.
- Giao diện vận hành mới ẩn mục Pháp y khỏi thanh chính. Viewer 3D vẫn còn trong `ForensicScene3D.tsx`, nhưng điều kiện mở yêu cầu `forensics`, hiệu chuẩn mét đạt và `cold_path=accepted`.
- Trang VIVU vừa thêm là minh họa từ box đã duyệt trên ảnh. Nó không phải kết quả của bộ giải va chạm vật lý cũ.

Đường nhanh nhất là khôi phục **thư viện case 3D mô phỏng** cho buổi bảo vệ, đồng thời giữ **video thật** ở vai trò nhận diện và kiểm định. Không dùng lại kết quả VIVU cũ ở `53,63 giây` vì kết quả đó đã được xác định là sai mốc và sai cặp xe.

## Bằng chứng từ lịch sử dự án

### Mục tiêu ban đầu

`HUONG_PHAT_TRIEN_VA_YEU_CAU.md` và `KE_HOACH_PHAT_TRIEN_2026_2027.md` mô tả một functional prototype gồm các bước camera đơn → nhận diện → tracking → chiếu mặt đường → phát hiện xung đột → tái dựng pháp y 2.5D/3D → What-If → báo cáo. Tài liệu cũng ghi rõ đây là mô phỏng 2.5D từ quỹ đạo, không phải quét mesh 3D hiện trường.

### Case đã từng chạy được

Commit `9f77b10` và `4856b79` có các stream mô phỏng:

| Stream cũ | Dữ liệu | Mốc va chạm | Cặp xe | Có What-If |
| --- | --- | ---: | --- | --- |
| `cam_hcm_phunhuan` | quỹ đạo mô phỏng sinh trong `vn_streams_generator.py` | 2,08 s | 101 / 202 | Có |
| `cam_hn_khuatduytien` | quỹ đạo mô phỏng sinh trong `vn_streams_generator.py` | 2,20 s | 11 / 22 | Có |

Hai stream này được sinh bởi `torch_kudlich_slibar_step` và `torch_rollout_skid_trajectory`. Vì vậy chúng luôn có dữ liệu sạch để viewer 3D và bộ giải chạy. Đây là lý do phần bạn từng thấy có tốc độ, điểm va chạm và mô hình 3D.

### Thay đổi làm mất kết quả pháp y trên video thật

- `48cecbb` thêm cổng từ chối kết luận pháp y khi calibration hoặc tracking chưa đủ.
- `bb517e6` chuyển catalog sang video thực và chỉ công bố kết quả có thể tái sinh từ dữ liệu được kiểm tra.
- `gate_vivu_bundle()` trong `src/perception/vivu_publication.py` đặt `forensics`, `what_if`, `crashed_pair`, `impact_frame_idx` thành `null`, xóa `incidents` và khóa vận tốc.
- `video_tracker.py` chỉ chạy động học khi `assessment.metric_reliable` đạt. Nếu không đạt, nó gọi `suppress_untrusted_metric_speeds()` và không phát hiện sự kiện cơ học.
- `App.tsx` chỉ mở viewer khi có `detail.forensics`, `metric_reliable !== false` và `cold_path.status === 'accepted'`.

Đây là thay đổi có chủ ý để tránh công bố số đo sai. Nó phù hợp với kiểm định học thuật, nhưng đã làm mất đường trình bày case 3D mà mục tiêu ban đầu cần có.

## Hiện trạng được xác nhận

### Model và tracker

| Nguồn | Detector | Tracker | Kết quả hiện tại |
| --- | --- | --- | --- |
| PTZ423 | YOLO11n pretrained | BoostTrack | Nhận diện xe, chưa có case va chạm đủ điều kiện |
| VIVU | YOLO11n pretrained | ByteTrack | Có box và track, nhưng mất bằng chứng quanh va chạm |
| Zenodo | YOLO11n pretrained | BoostTrack | Có 3 cảnh báo nghi va chạm và 4 cảnh báo suýt va chạm, chưa mở được pháp y 3D |
| MOTOR | YOLO11n pretrained | BoostTrack | Nhận diện/tracking, chưa có nhãn va chạm chuẩn |

Chưa có checkpoint fine-tune được chứng minh tốt hơn YOLO11n pretrained trên tập nhãn độc lập.

### Nhãn và độ tin cậy

- `data/labels/night_cctv_v1` có 610 ảnh.
- 30 ảnh đã được người duyệt, 580 ảnh còn chờ.
- 40 box xe đã duyệt trong các frame kiểm tra tracking.
- `event_benchmark.json` đang `blocked_missing_reviewed_labels`, có 0 mẫu đủ điều kiện tính precision/recall sự kiện.
- VIVU có khung xe đã duyệt quanh frame 239–240, tương đương khoảng 7,97–8,00 giây. Đây là mốc có thể dùng để xem lại bằng mắt, chưa đủ để tuyên bố tốc độ theo mét hoặc mở bộ giải pháp lý.
- GCP VIVU hiện chưa có điểm khảo sát độc lập. `metric_reliable=false` là đúng với dữ liệu hiện tại.

### Giao diện

- `ForensicScene3D.tsx` vẫn tồn tại và asset GLB vẫn còn.
- Thanh điều hướng chính hiện có `Nguồn video`, `Giám sát`, `Sự kiện`, `Kỹ thuật`. `Pháp y` bị đưa vào nút phụ trong `Kỹ thuật`.
- Khi mở một video thật hiện tại, phần Pháp y thường báo `Chưa đủ bằng chứng` và không tạo Canvas 3D.
- Các thay đổi camera/RTSP và event workspace đang nằm trong working tree chưa commit. Chúng không nên tiếp tục chen vào đường demo pháp y trước khi khôi phục case 3D.

## Phương án sửa nhanh nhất

### P0A — Khôi phục đường demo 3D trong một buổi

- [ ] Giữ catalog video thật cho `Giám sát` và `Sự kiện`.
- [ ] Đưa hai case mô phỏng cũ vào một namespace riêng, ví dụ `demo_forensic_phunhuan` và `demo_forensic_khuatduytien`.
- [ ] Gắn nhãn bắt buộc trên card và trong viewer là **Mô phỏng nội bộ – dùng để minh họa pipeline**.
- [ ] Đưa `Pháp y 3D` hoặc `Thư viện case` trở lại thanh điều hướng chính.
- [ ] Cho phép mở viewer với case mô phỏng đã có `forensics`, `crashed_pair`, `impact_frame_idx` và `what_if`.
- [ ] Giữ các số liệu tốc độ, delta-v và điểm va chạm của case mô phỏng. Không trộn chúng vào video thật.
- [ ] Thêm nút chuyển từ case mô phỏng sang `Giám sát video thật` để thầy thấy hai phạm vi dữ liệu khác nhau.

Đây là đường ngắn nhất vì dữ liệu quỹ đạo và kết quả bộ giải đã tồn tại trong commit cũ và hàm sinh stream hiện vẫn còn trong `src/perception/vn_streams_generator.py`.

### P0B — Trình bày video thật mà không nói quá

- [ ] Dùng Zenodo để trình diễn cảnh báo tự động và hàng đợi duyệt.
- [ ] Dùng VIVU để trình diễn video gốc, box xe và khung tham chiếu 7,97–8,00 giây.
- [ ] Chỉ hiển thị vận tốc mét/giây và điểm va chạm khi case đã có calibration và track được duyệt.
- [ ] Không khôi phục lại mốc VIVU 53,63 giây hoặc cặp track 67/68.

### P1 — Khôi phục một case thật có tốc độ và pháp y

- [ ] Hoàn thiện nhãn box và track cho cửa sổ VIVU 6–10 giây.
- [ ] Xác nhận chính thức mốc tiếp xúc và cặp xe.
- [ ] Thu thập GCP mặt đường cho đúng camera VIVU.
- [ ] Chạy lại YOLO → tracker → calibration → risk → cold-path trên cùng `tracker_run_id`.
- [ ] Chỉ mở 3D khi event label, cặp xe, track liên tục và GCP cùng đạt cổng.
- [ ] Chấm lại event benchmark trước khi ghi precision/recall vào báo cáo.

P1 cần dữ liệu và kiểm định. Đổi tracker hoặc train thêm model không giải quyết được việc thiếu GCP và nhãn event.

## Đường demo đề xuất

1. Mở **Pháp y 3D → Case mô phỏng CAM-01**. Trình bày quỹ đạo, mốc va chạm, vận tốc trước va chạm, delta-v và What-If.
2. Nói rõ đây là case mô phỏng nội bộ để chứng minh pipeline bộ giải và viewer.
3. Chuyển sang **Giám sát → Zenodo**. Bấm một cảnh báo `Nghi va chạm`, tua tới mốc và mở hồ sơ.
4. Chuyển sang **VIVU**. Cho xem video gốc và box đã duyệt quanh 8 giây. Nói rõ tốc độ mét chưa công bố vì camera chưa có GCP đạt chuẩn.

## Những việc tạm dừng

- [ ] Không mở rộng RTSP, phân quyền hoặc nhiều camera trước khi đường demo 3D trở lại.
- [ ] Không train YOLO khi chưa hoàn thành split nhãn train/validation.
- [ ] Không dùng lại output lịch sử 53,63 giây như kết quả hiện tại.
- [ ] Không gọi trang minh họa box + GLB là kết quả bộ giải va chạm vật lý.
- [ ] Không xóa `ForensicScene3D.tsx`, `Vehicles3DModels.tsx`, các stream mô phỏng cũ hoặc báo cáo solver.

## Tiêu chí khôi phục

- [ ] Thanh chính có đường vào Pháp y 3D.
- [ ] Một case mô phỏng mở được viewer, timeline, điểm va chạm, tốc độ và What-If.
- [ ] Video thật vẫn mở được Giám sát và hàng đợi sự kiện.
- [ ] Mỗi màn hình ghi rõ `mô phỏng nội bộ` hoặc `video thật/chưa đủ bằng chứng`.
- [ ] `npm run build`, API smoke và smoke viewer đều qua.
- [ ] Kịch bản bảo vệ trỏ đúng vào hai loại case này.
