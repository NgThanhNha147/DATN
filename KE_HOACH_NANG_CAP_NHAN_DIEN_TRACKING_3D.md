# KE HOACH NANG CAP NHAN DIEN, TRACKING VA MO PHONG 3D

**Ngay lap:** 12/12/2026  
**Cap nhat thuc thi:** 22/12/2026  
**Pham vi:** Pipeline camera giao thong -> nhan dien -> tracking -> chieu toa do -> phat hien va cham -> mo phong 3D.  
**Muc tieu:** Loai bo ket qua sai dang duoc hien thi nhu ket qua hop le, sau do nang cap he thong thanh mot pipeline co du lieu danh gia va co the bao ve trong do an tot nghiep.

---

## 1. Ket luan hien trang

Video VIVU hien tai chua dat do tin cay de su dung cho phan tich tai nan:

- Va cham that xay ra khoang `8,0-8,5 giay`, nhung he thong uoc luong `53,63 giay`.
- Cap track dang duoc chon la `67/68`; track `68` la mot vung gan nhu co dinh o mep phai anh.
- `28/56` track bi dut doan, tuong duong khoang `50%`.
- Khoang `40,4%` luot track xuat ra cham mep anh.
- `6,1%` frame co cac bounding box khac ID nhung chong lan voi IoU tu `0.8` tro len.
- Khoang trong track dai nhat la `106 frame`, xap xi `3,5 giay` o 30 FPS.
- Tai thoi diem va cham that, he thong mat dau phuong tien va co luc nhan vung nhoe sau va cham thanh `motorcycle`.
- Du lieu CADP Stage-1 khong co ground-truth bounding box, vi vay chua the cong bo Precision, Recall hoac mAP cho video VIVU.
- Phan 3D hien tai la mo phong 2.5D tu quy dao tren mat duong, khong phai tai dung hinh hoc 3D cua xe tu video.

### Trang thai thuc thi hien tai

- Full run VIVU cuoi: `1.744 frame`, ByteTrack, `30,22 FPS` tren GTX 1650.
- Track: `56 -> 10`; fragmented track: `28 -> 1`; longest gap: `106 -> 6 frame`.
- Observation cham bien sau quality filter: `0,66%`; hai static-edge track bi loai.
- VIVU giu trang thai `insufficient_evidence`; forensics, What-If, crashed pair va impact frame deu la `null`.
- Event benchmark da co schema va code, nhung chua tinh diem do chua co nhan exact duoc nguoi duyet.
- Fine-tune YOLO cần 475 ảnh train và validation đã duyệt. Benchmark test cần 135 ảnh test VIVU đã duyệt riêng. Kế hoạch vẫn bao gồm cả 610 ảnh.
- Cong cu annotation da san sang tai `src/annotation_tool.py` va `scripts/annotate_night_cctv.py`.
- Đã tạo 3.794 box gợi ý cho 610 ảnh bằng YOLO11n. Có 75 ảnh VIVU với box nháp và ghi chú để người duyệt đối chiếu.
- Contact sheet nháp đã tạo tại `data/runs/vivu_assisted_review_draft_contact_sheet.jpg` để kiểm tra nhanh trước khi Save trong GUI.
- Kết quả kiểm tra tọa độ bản nháp nằm tại `data/runs/vivu_assisted_review_draft_audit.md`.
- Lệnh tái lập audit: `python scripts/audit_vivu_assisted_draft.py`.
- Da tao hang doi review tai `data/labels/night_cctv_v1/annotations/review_queue.json`, uu tien cua so VIVU `6-10 giay`, frame nhieu xe va confidence thap.
- Da quet threshold `0,10–0,40` tren 240 frame TUMTraf co ground truth. Khuyen nghi trong mau nay la `0,10`, nhung threshold night-CCTV van cho ket qua sau khi co nhan `night_cctv_v1`.
- Training script da dung local checkpoint va tu choi train khi label thieu hoac sai format YOLO.
- Pre-label audit da ghi class count va phan bo confidence de review vien tap trung vao box yeu va class hiem.
- Detection validator da co class mapping COCO -> night-CCTV, tranh tinh nham `bus/truck` khi danh gia checkpoint pretrained.
- Audit nhan thu cong da tao tai `data/runs/night_cctv_annotation_audit.md` va se so sanh IoU/class sau moi frame duoc Save.
- Đối chiếu 18 frame gốc quanh va chạm VIVU cho thấy hai xe có thể bắt đầu tiếp xúc ở frame 239–240 (7,967–8,000 giây, chỉ số bắt đầu từ 0). Ở frame 240, YOLO11n trả 5 box tại ngưỡng 0,10, gồm 1 box gộp cả hai xe và 4 box nhiễu mép ảnh. Ảnh đối chiếu và nhãn nháp chờ duyệt nằm trong `data/labels/night_cctv_v1/annotations/` (`vivu_impact_review.jpg`, `vivu_assisted_review_draft.json`).
- Thử YOLO11n pretrained trên cùng 61 frame VIVU, từ 7,5 đến 9,5 giây và với ngưỡng 0,10. Số frame có ít nhất hai box lần lượt là `59/52/38` trước lọc, `51/46/32` sau lọc ROI và box trùng, và `23/8/2` khi chỉ đếm các box sau lọc nằm ngoài biên 12 px. Các số theo thứ tự kích thước inference `640/960/1280`. Tại frame 240, 960 px giữ được box xe phải cùng box gộp, còn 1280 px giữ được box xe trái. Cấu hình VIVU vẫn dùng 640 px trong khi chờ nhãn để đánh giá. Lệnh tái lập là `python scripts/audit_vivu_raw_detections.py --imgsz 640 --device 0`. Đổi `--imgsz` và đường dẫn báo cáo để chạy cấu hình khác.
- Gói review VIVU đã sinh tại `data/runs/vivu_manual_review_packet.md`; cửa sổ `7,5–9,5 giây` hiện chỉ có `1` track ứng viên trong output đã lọc, xác nhận cần nhãn detector/tracking trước khi chọn crash pair.
- Đã tạo track-ID gợi ý bằng ByteTrack cho `600/600` frame trong `data/labels/night_cctv_v1/annotations/pretracks.json`; đây là dữ liệu hỗ trợ annotation, chưa phải ground truth.
- Full BoostTrack trial giữ nhiều track cục bộ hơn nhưng tạo `29` fragmented tracks và gap dài nhất `139 frame`; không thay ByteTrack trong production.
- Raw threshold sweep cho thấy ngưỡng `0,24` làm mất coverage VIVU (`23/61` frame có >=2 detection), trong khi `0,10` giữ `59/61`; threshold thấp vẫn cần ground truth để đo false positive.
- ByteTrack `track_thresh=0,10` đã được thử trực tiếp nhưng chỉ giữ >=2 track ở `16/61` frame, thấp hơn cấu hình mặc định `19/61`; không đổi production.
- Event labeler da san sang tai `src/evaluation/event_labeler.py`.
- GCP evaluator da san sang tai `scripts/evaluate_gcp.py`, template VIVU hien chua co diem do.
- Cong cu chon pixel GCP da san sang tai `scripts/collect_gcp.py`, yeu cau nguoi dung nhap toa do mat duong da do.
- Bang chung: `data/runs/vivu_upgrade_before_after.json`, `data/runs/tumtraf_tracker_benchmark.json`, `data/runs/event_benchmark.json`.

### Ket luan su dung

- [x] Khong dung cac gia tri van toc, delta-v, diem va cham va What-If hien tai cua VIVU trong bao cao ket qua.
- [x] Chi coi VIVU la video kiem thu pipeline cho den khi dat cac cong nghiem thu o cuoi tai lieu.
- [x] Khong dung RMSE cua solver nhu bang chung ve do chinh xac nhan dien.

---

## 2. Nguyen tac nang cap

Thu tu uu tien bat buoc:

1. Khoa ket qua sai va ghi ro gioi han.
2. Loai detection ngoai mat duong va detection mep anh.
3. Nang cap detector va tracker.
4. Sua cach phat hien thoi diem va cap xe va cham.
5. Hieu chuan camera theo tung video.
6. Chi dua track da qua quality gate vao mo phong 3D.
7. Danh gia bang ground truth doc lap.

Khong uu tien doi them model GLB cho den khi vi tri va ID cua xe da on dinh.

---

## 3. Giai doan 0 - Khoa ket qua sai

**Muc tieu:** Giao dien khong tiep tuc trinh bay mot nghiem sai nhu ket qua giam dinh hop le.

### Backend va du lieu

- [x] Chuyen VIVU tu `accepted` thanh `insufficient_evidence`.
- [x] Dat `forensics = null` cho VIVU.
- [x] Dat `what_if = null` cho VIVU.
- [x] Dat `crashed_pair = null` cho den khi tim dung cap xe.
- [x] Dat `impact_frame_idx = null` cho ket qua tu dong hien tai.
- [x] Bo tham chieu UI toi cac anh `pre/impact/post` dang cat quanh moc `53,63 giay`; chi giu overview.
- [x] Ghi ly do tu choi: sai moc va cham, track mep anh, thieu box ground truth va hieu chuan chua doc lap.

### Giao dien

- [x] Khoa tab giam dinh neu `cold_path.status != accepted`.
- [x] Khong hien thi van toc, delta-v, RMSE, crush energy va What-If khi khong dat cong.
- [x] Hien thong bao `Khong du bang chung de uoc luong va cham`.
- [x] Neu can demo video, cho phep danh dau doan tham chieu thu cong `7,5-9,5 giay`.
- [x] Ghi ro moc tham chieu thu cong khong phai ket qua AI.

### Tep lien quan

- `src/crash_forensics/cold_path.py`
- `src/perception/real_video_report.py`
- `data/streams_catalog.json`
- `web_ui/src/App.tsx`
- `web_ui/src/components/ReportAndBenchmarks.tsx`

### Nghiem thu

- [x] VIVU khong con hien cac con so phap y sai.
- [x] Nguoi dung van xem duoc video va track cho muc dich debug.
- [x] Giao dien phan biet ro `demo tham chieu` va `ket qua AI`.

---

## 4. Giai doan 1 - Road ROI va loc detection rac

**Muc tieu:** Khong dua den duong, via he, bien anh va vat nen vao tracker.

### Road ROI theo tung camera

- [ ] Tao polygon mat duong cho moi stream.
- [x] Luu ROI VIVU trong stream configuration.
- [x] Dung tam day bounding box lam diem tiep xuc mat duong.
- [x] Loai detection neu diem tiep xuc nam ngoai ROI.
- [x] Them vung `ignore` VIVU cho goc phai co vat nen co dinh.
- [x] Hiện ROI đường và vùng bỏ qua của VIVU khi bật **Debug ROI** trong video 2D. Lớp phủ mặc định tắt và đã kiểm tra căn khớp khung hình ở ba kích thước cửa sổ.

### Loc mep anh

- [x] Danh dau box cham bien trai, phai, tren hoac duoi.
- [x] Loai track cham bien lau nhung tam box gan nhu khong thay doi.
- [x] Khong loai ngay xe moi di vao anh; chi loai static-edge sau du so observation.
- [x] Ghi lai ly do rejection de phuc vu debug.

### Loc duplicate

- [x] Chay class-agnostic NMS truoc tracker.
- [x] Neu hai detection co IoU `>= 0.8`, chi giu detection co confidence cao hon.
- [x] Neu hai track trung vung qua nhieu frame, huy track yeu hon.
- [x] Khong cho cung mot vung anh dong thoi la `bus`, `truck` va `car`.
- [x] Dung majority vote theo lich su de xac dinh class cua track.

### Nghiem thu

- [x] Cac static-edge track cung loai voi track rac cua lan chay cu bi loai; full run moi loai track `0` va `46`.
- [x] Ty le observation cham bien sau loc con `0,66%`, giam ro ret so voi baseline `40,4%`.
- [x] Khong con cap track duplicate ton tai dai tai mep phai video VIVU.

---

## 5. Giai doan 2 - Dieu chinh detector va tracker

### Cau hinh baseline de thu nghiem

Khong ap dung truc tiep vao production truoc khi danh gia:

```yaml
yolo_conf: 0.20-0.30
det_thresh: 0.20-0.30
max_age: 15-30
min_hits: 3-5
iou_nms: 0.50-0.65
```

### Checklist detector

- [x] Luu confidence cua moi detection trong schema track.
- [ ] Luu class probability neu model ho tro.
- [ ] Tach threshold theo dieu kien ngay/dem neu co du validation data.
- [ ] Chon threshold tu Precision-Recall curve, khong chon bang cam giac.
- [ ] Danh gia rieng recall trong `2 giay` truoc va cham.
- [ ] Danh gia cac frame motion blur va glare thanh mot nhom rieng.

### Checklist tracker

- [x] Giam `max_age` tu `90` xuong dai `15-30 frame`; VIVU dung `24`.
- [x] Khong noi suy track bi mat qua khoang `0,35 giay` trong viewer 3D.
- [x] Them class consistency cho track.
- [x] Them duplicate-track suppression.
- [x] Them outlier gate loai teleport vi tri dot ngot truoc khi tinh dong hoc.
- [x] Benchmark BoostTrack, ByteTrack va BoT-SORT tren cung mau TUMTraf co ground truth.
- [x] Chon ByteTrack cho VIVU theo HOTA/IDF1 tren mau TUMTraf, khong tuyen bo day la accuracy VIVU.

### Tep lien quan

- `src/perception/video_tracker.py`
- `src/perception/track_schema.py`
- `src/perception/real_video_report.py`

### Nghiem thu

- [x] Khong con track duoc giu them 3 giay chi vi `max_age = 90`.
- [x] Full run VIVU khong ghi nhan duplicate pair sau quality filter.
- [ ] Track cua xe that truoc va cham ton tai lien tuc hon baseline.

Chạy `python scripts/evaluate_night_cctv_tracking.py` để chấm đầu ra đưa vào 3D bằng TrackEval. Phạm vi là 30 ảnh test VIVU mang tag `vivu_collision_window` trong khoảng 6–10 giây. Mở `python scripts/annotate_night_cctv.py --vivu-tracking` để duyệt theo thứ tự thời gian. Cả 30 ảnh có ghi chú để đối chiếu hai xe và giữ cùng track ID cho cùng một xe. Lệnh chấm trả IDF1, HOTA, MOTA, số lần đổi ID và số đoạn bị ngắt trên 30 ảnh được lấy mẫu. Báo cáo nằm tại `data/runs/night_cctv_tracking_benchmark.json`.

Để so sánh checkpoint hay tracker khác trên cùng nhãn, chạy `compare_vivu_tracker_full.py` với `--tracking-catalog <trial.json>`, rồi chạy evaluator với `--catalog <trial.json> --stream-id <id_luot_chay>` và đường dẫn báo cáo riêng. Chỉ số chờ đủ nhãn box và track ID trong cửa sổ này.

Chế độ duyệt tracking có lựa chọn **Thấy xe, chưa rõ ID** cho box xe nhìn thấy đủ viền. Nhãn box vẫn dùng được cho detection. Tracking báo số box này và số dự đoán được loại khi ghép một-một ở IoU từ 0,5. Dự đoán có thể ghép với box mang ID đã duyệt vẫn được chấm. Các khung chưa duyệt vẫn chờ hoàn tất.

Đã duyệt đủ 30 ảnh với 40 box xe. Lần chạy YOLO11n và ByteTrack khớp 22 box ở detector, 7 ở đầu ra tracker và 4 ở đầu vào 3D tại IoU từ 0,5. Benchmark tracking đã mở cổng nhưng kết quả còn thấp: IDF1 `0,125`, HOTA `0,142`, MOTA `0,000`, ID switch `0`, với 4 TP, 4 FP và 36 FN. Phép đối chiếu stage bỏ qua giá trị ID, còn benchmark ID dùng cùng bộ nhãn đã duyệt. Xem `data/runs/vivu_reviewed_stage_diagnostic.json` và `data/runs/night_cctv_tracking_benchmark.json`.

Đã thử thêm YOLO11s ở 960 px trên đúng 30 ảnh. YOLO11s khớp 17 box ở detector, 5 ở tracker và 0 ở đầu vào 3D, tốc độ 31,02 FPS. YOLO11n 640 khớp 22, 7 và 4 ở 39,43 FPS trong cùng phép đo. Chưa đổi checkpoint production vì đây mới là stage diagnostic nhỏ, chưa phải mAP đầy đủ. So sánh nằm tại `data/runs/vivu_detector_review_comparison.json`.

YOLO11n ở 1280 px còn thấp hơn trong mẫu này, chỉ khớp 8 box detector và 0 box ở đầu vào 3D với 29,61 FPS. Giữ YOLO11n 640 làm baseline để tiếp tục sửa dữ liệu và tracker, không nâng kích thước ảnh theo cảm tính.

Thử giảm confidence YOLO11n/ByteTrack từ `0,10` xuống `0,05` trên cùng 30 ảnh làm IDF1 tăng từ `0,125` lên `0,151` và HOTA từ `0,142` lên `0,187`, nhưng MOTA giảm xuống `-0,025` do FP tăng từ 4 lên 7. Đây là kết quả trên cửa sổ test nhỏ, chưa đủ để đổi production. Cần chấm lại trên validation độc lập trước khi chọn ngưỡng.

---

## 6. Giai doan 3 - Tao du lieu va fine-tune YOLO

**Muc tieu:** Thay model pretrained tong quat bang model phu hop camera giao thong ban dem.

### Tap du lieu ban dau

- [x] Trich `600` frame tu VIVU va cac video CCTV dem tuong tu.
- [x] Bổ sung 10 frame chỉ vào tập test VIVU, để đoạn 7,9–8,3 giây có đủ từng khung quanh lúc hai xe chạm nhau.
- [x] Danh dau mau o cua so truoc, trong va sau va cham VIVU de gan nhan.
- [ ] Lay mau co den pha, chuyen dong nhoe, khoi, vat can va xe o xa.
- [ ] Gan nhan `car`, `motorcycle`, `bus`, `truck`, `person`.
- [ ] Gan thuoc tinh `occluded`, `truncated`, `motion_blur` neu cong cu cho phep.
- [ ] Gan track ID cho mot tap con dung de danh gia tracking.

### Chia du lieu

- [x] Chia train/validation/test theo video, khong chia frame ngau nhien trong cung video.
- [x] Khong de cac frame lien tiep cua VIVU vua nam trong train vua nam trong test.
- [x] Giu VIVU lam test held-out doc lap.
- [x] Luu version dataset, manifest nguon va huong dan gan nhan tai `data/labels/night_cctv_v1`.

### Model can so sanh

- [ ] YOLO11n pretrained - baseline.
- [ ] YOLO11n fine-tuned - baseline sau huan luyen.
- [ ] YOLO11s fine-tuned o kich thuoc anh `960`.
- [ ] Chon model theo mAP, recall xe va FPS tren GTX 1650.
- [ ] Chua dung YOLO11m neu chua chung minh VRAM va FPS dap ung.

Đã đo YOLO11n và YOLO11s pretrained trên 240 ảnh TUMTraf có nhãn, với IoU 0,5 và confidence 0,10. Ở 640 px, YOLO11s đạt recall phương tiện 87,01%, F1 0,8651 và 22,03 FPS, còn YOLO11n đạt 78,73%, 0,8186 và 25,54 FPS. Ở 960 px, YOLO11s đạt recall 93,75%, F1 0,8585 và 17,94 FPS. Số FPS gồm đọc ảnh và ghép nhãn trong benchmark TUMTraf.

Trên toàn clip VIVU, YOLO11n và YOLO11s cùng chạy ByteTrack ở 640 px và xử lý đủ 1.744 frame, lần lượt ở 46,09 và 43,07 FPS trong lượt đo perception. Sau lọc, cả hai đều có 0 frame với ít nhất hai track trong cửa sổ 7,5–9,5 giây. Báo cáo nằm ở `data/runs/vehicle_detector_pretrained_comparison.json`. Độ chính xác VIVU sẽ được đo sau khi nhãn video hoàn tất.

Khi có đủ nhãn, đánh giá và chọn confidence trên `--split val` trước khi báo cáo kết quả `--split test`. Có thể chạy thử checkpoint đã fine-tune qua toàn bộ YOLO → ByteTrack → phép chiếu → cold-path bằng `python scripts/compare_vivu_tracker_full.py --tracker bytetrack --weights <best.pt> --imgsz 960 --output <report.json>`. Script đối chiếu class theo tên ghi trong checkpoint và lưu kết quả thử riêng.

Chạy `evaluate_night_cctv_detection.py --run --split val --output <val.json>` rồi truyền `--split test --confidence-val-report <val.json>` cho lượt test cùng checkpoint và kích thước ảnh. Báo cáo test có chỉ số recall riêng cho phương tiện trong 2 giây trước mốc va chạm đã duyệt. Chỉ số này chờ nhãn box và mốc sự kiện chính thức.

### Augmentation

- [x] Tăng/giảm sáng và tương phản.
- [x] Motion blur.
- [x] Bloom quanh nguồn sáng có sẵn trong ảnh.
- [x] Nhiễu cảm biến và nén JPEG.
- [x] Mưa và sương nhẹ.
- [x] Kiểm tra mỗi phép đổi ảnh giữ nguyên kích thước và tọa độ box. Chạy thử một epoch trên tập riêng, bao gồm lần tạo lại augmentation khi tắt mosaic.

Trong môi trường huấn luyện, cài `albumentations==2.0.8` để chạy `python scripts/train_night_cctv_yolo.py --model yolo11n.pt --augmentation night`. Đã chạy một epoch trên dataset cô lập bằng đúng `.venv` của dự án, checkpoint `best.pt` được tạo và augmentation được nạp lại sau khi đóng mosaic. Dùng `--augmentation baseline` để đối chiếu với cấu hình trước trên cùng dữ liệu và cùng môi trường. Hiệu quả của từng cấu hình sẽ được chấm trên nhãn độc lập sau khi duyệt xong.

Artifact smoke runtime: `data/runs/night_augmentation_runtime_smoke.json`.

### Nghiem thu

- [ ] Co bang Precision, Recall, mAP50 va mAP50-95 tren test set.
- [ ] Co ket qua rieng cho camera dem.
- [ ] Co ket qua rieng trong cua so truoc va cham.
- [ ] Model moi tot hon YOLO11n pretrained, khong chi tot hon tren tap train.

---

## 7. Giai doan 4 - Sua cold-path va cach chon cap va cham

**Muc tieu:** Solver chi duoc chay khi cap track va thoi diem va cham da co du bang chung.

### Cong bang chung truoc solver

- [x] Hai xe phai ton tai du so frame truoc va sau moc nghi va cham.
- [x] Kiem tra khoang cach giua hai xe co xu huong giam truoc su kien khi co metadata detection thuc.
- [x] Kiem tra bounding box tiep xuc hoac den gan trong khoang thoi gian ngan.
- [x] Kiem tra thay doi van toc hoac heading gan moc su kien; optical flow la huong mo rong sau.
- [x] Khong chap nhan track nam sat bien trong phan lon thoi gian ton tai.
- [x] Khong chap nhan track co class thay doi lien tuc.
- [x] Khong chap nhan track duplicate voi mot ID khac.
- [x] Khong chap nhan track co gap vuot nguong trong cua so va cham.
- [x] Neu khong dat, tra ve `insufficient_evidence`.

### Sua confidence

- [x] Bo muc san confidence `0.4` trong cold-path.
- [x] Confidence ket hop cac thanh phan doc lap va khong co muc san:
  - detection confidence;
  - tracking quality;
  - calibration quality;
  - collision-event evidence;
  - solver residual.
- [x] Khong dung trajectory RMSE don le de chap nhan nghiem.
- [x] Khong xuat What-If neu bat ky cong quan trong nao khong dat.

### Danh gia su kien

Da co `src/evaluation/event_benchmark.py` va schema `data/labels/collision_events_v1.json`. Bao cao hien tai la `blocked_missing_reviewed_labels`; cac muc duoi chi duoc danh dau khi co nhan exact duoc nguoi duyet.

Có thể lưu thời điểm tiếp xúc đã duyệt khi chưa xác định được cả hai track ID. Khi chấm cặp xe, dùng `tracker_run_id` trong gói review của đúng lần chạy. Benchmark ghi riêng trường hợp hệ thống từ chối vì thiếu bằng chứng. Nếu clip thật có va chạm, từ chối vẫn được tính là bỏ sót trong recall.

Chạy `python -m src.evaluation.event_labeler --list` để xem ba mẫu cần duyệt. Với `cadp_ptz423`, mở lượt quay đầu bằng `--sample-id cadp_ptz423 --reviewer TEN --has-collision --interactive --start-frame-idx 152`. Công cụ dừng trước 9,3 giây. Bấm `i` khi xác định được mốc tiếp xúc hoặc Esc để thoát. Với `motor_weaving`, xem đủ 7 giây trước khi xác nhận. Hai mẫu đang ở trạng thái `pending_review`. [Khung cần rà lại](data/runs/MANUAL_COLLISION_STEPTHROUGH.md)

Đã rút ba nghiệm CADP sau khi đối chiếu video gốc. PTZ423 chọn đoạn phát lại chậm, l_eiP chọn cảnh sau khi xe đã lật, NQ I-35 dùng clip phát nhanh khoảng 5 lần. Catalog hiện có 0 clip đủ điều kiện công bố phân tích va chạm. [Kết quả đối chiếu](data/labels/cadp/MANIFEST.md)

Đã rà hai nguồn để tìm một ca kiểm tra mới. Sector 5 thấy hai xe máy ngã tại khoảng 16,6–16,8 giây phát, nhưng khung hình lặp quanh tiếp xúc và hai xe đi ra sát mép ảnh. TUMTraf `r09_s01` có ảnh theo timestamp, ID xe và cuboid từ `train5.zip`. Chưa xác nhận được khung tiếp xúc trong các đoạn đã xem. [Nguồn Sector 5](data/raw_videos/CADP_NOTICE.md) · [Nguồn TUMTraf](https://accident-dataset.github.io/)

- [ ] Gan nhan thoi diem va cham that cho cac video test. Event labeler da san sang.
- [ ] Gan nhan cap xe va cham that. Event labeler kiem tra cap ID va ghi atomic JSON.
- [ ] Do sai so thoi diem va cham theo giay.
- [ ] Do ty le chon dung cap xe.
- [ ] Do event Precision/Recall tren ca video co va cham va khong va cham.

### Tep lien quan

- `src/risk_engine/conflict_analyzer.py`
- `src/crash_forensics/cold_path.py`
- `src/crash_forensics/differentiable_solver.py`

### Nghiem thu

- [x] VIVU khong con chon cap `67/68`; he thong tra ve `crashed_pair = null`.
- [ ] Moc va cham phat hien nam gan khoang `8,0-8,5 giay` neu du bang chung.
- [x] Neu detector khong giu du hai xe, he thong tu choi thay vi tu tao ket luan.

---

## 8. Giai doan 5 - Hieu chuan camera dung nghia

**Muc tieu:** Chieu pixel sang mat duong theo tung camera, khong dung mot huong camera chung cho moi video.

### Hieu chuan

- [ ] Thu thap toi thieu `4-8` Ground Control Points tren mat duong.
- [ ] Xac dinh toa do hoac khoang cach thuc cua cac diem.
- [x] Da ho tro tinh homography pixel -> mat duong tu GCP fit.
- [ ] Neu co thong so camera, sua lens distortion truoc khi chieu toa do.
- [x] Dung bottom-center bounding box de chieu xuong duong.
- [x] Luu calibration profile rieng cho tung stream/camera.

### Danh gia doc lap

- [x] Ho tro tach diem fitting va diem validation theo role GCP.
- [x] Tinh reprojection RMSE theo pixel khi co validation GCP.
- [x] Tinh sai so toa do mat duong theo met khi co validation GCP.
- [x] Neu khong co GCP khao sat, danh dau calibration la assumed ground reference va `metric_reliable = false`.
- [x] Khong hien thi km/h neu calibration khong dat cong.

Mau GCP VIVU da tao tai `data/calibrations/demo_cadp_vivu_tbone_gcp_template.json`; toa do de trong, khong tu bia so do.

- [x] Trình chọn điểm lưu nguồn đo cho từng GCP và cho phép xác nhận sau khi đối chiếu.
- [x] Trình kiểm tra và pipeline chặn điểm trùng tọa độ, điểm ngoài ảnh và cờ `surveyed` sai kiểu.
- [x] Lệnh dựng lại demo đọc template của đúng VIVU trên ảnh 960×540. Khi đủ ít nhất 4 điểm fit và 2 điểm kiểm tra độc lập đạt ngưỡng, pipeline lưu cả hai RMSE và chiếu tâm đáy box bằng homography.
- [x] Kiểm thử đường hiệu chuẩn bằng dữ liệu kiểm thử đã biết sai số. Cổng công bố vận tốc, va chạm và What-If tiếp tục yêu cầu bằng chứng riêng.
- [ ] Bổ sung số đo cho đúng camera VIVU. Template hiện có 0 điểm fit và 0 điểm kiểm tra.

Video VIVU trong CADP là bản đăng lại của Vi Vu Channel. Trang nguồn chưa ghi địa điểm camera. Cần xác minh giao lộ trước khi lấy tọa độ cho các điểm trên mặt đường. [Nguồn clip và dấu thời gian trên ảnh](data/raw_videos/CADP_NOTICE.md#nguồn-clip-vivu-và-tình-trạng-điểm-đo)

Lần dựng lại ngày 21/12 xử lý đủ 1.744 khung VIVU với ByteTrack. Tốc độ bước nhận diện và tracking là 41,88 FPS. Demo báo `insufficient_evidence`; cặp xe và thời điểm va chạm để trống. Chi tiết trong `data/runs/vivu_upgrade_before_after.json`.

Trên 240 file nhãn TUMTraf, 7.329 đối tượng có đủ box 2D, cuboid và polygon. Các file nhãn mẫu để trống `coordinate_systems` và phép chiếu với ma trận công khai theo tên camera chưa khớp nhất quán. Mục 4.3 của bài báo mô tả nhãn 3D được tạo từ MonoDet3D và được người gán nhãn kiểm tra, chỉnh sửa. Có thể dùng nhãn đó để so sánh mô hình trên TUMTraf. Việc đo sai số vật lý độc lập cần thêm tọa độ tham chiếu và quy ước hiệu chuẩn của đúng camera. [Bài báo TUMTraf-Accid3nD](https://arxiv.org/abs/2503.12095) · [Thông số camera của dev kit](https://github.com/tum-traffic-dataset/tum-traffic-dataset-dev-kit/tree/efa1963dd64277ac9de9251e449bdc1f47e765b1/calib)

### Tep lien quan

- `src/calibration/quality_gate.py`
- `src/calibration/hybrid_calibrator.py`
- `data/calibrations/`

### Nghiem thu

- [ ] Khong con dung cung mot camera orientation cho tat ca video.
- [ ] Sai so validation mat duong dat muc muc tieu.
- [ ] Track tren 3D di theo mat duong va khong loanh quanh do phep chieu sai.

---

## 9. Giai doan 6 - Nang cap mo phong 3D

**Muc tieu:** Viewer chi phan anh track da duoc xac nhan, khong che giau loi perception bang noi suy.

### Loc track truoc khi render

- [x] Chi render 3D track da qua ROI gate.
- [x] Chi render 3D track du dai de tinh dong hoc; track ngan chi hien tren monitoring 2D.
- [x] Khong render track duplicate.
- [x] Khong render 3D track co detection confidence thap hon `0,10`.
- [x] Lam mo track trong thoi gian ngan khi tam mat detection.
- [x] Xoa track khoi viewer khi mat qua khoang `0,35 giay`.

### Vi tri va huong

- [x] Lam muot toa do tren mat duong bang Piecewise RTS co gioi han theo segment.
- [x] Tach nhanh Piecewise RTS tai diem gay, tranh lam muot xuyen qua va cham/gap lon.
- [x] Tinh heading tu chuoi van toc da lam muot.
- [x] Giu heading cu khi van toc gan 0.
- [x] Loai observation teleport/outlier lon truoc khi dua vao bo loc.

### Cach trinh bay

- [x] Goi dung ten la `mo phong 2.5D tu camera don`.
- [x] Dung opacity/mau sac de the hien do tin cay.
- [x] Khong ve diem va cham neu cold-path bi tu choi.
- [x] Khong ve ghost What-If neu forensics khong hop le.
- [x] Model GLB chi the hien loai phuong tien, khong duoc mo ta la 3D reconstruction cua xe that.

### Tep lien quan

- `web_ui/src/components/ForensicScene3D.tsx`
- `web_ui/src/components/Vehicles3DModels.tsx`
- `web_ui/src/components/VehicleAssetRegistry.ts`

### Nghiem thu

- [x] Stale track bi gioi han theo max gap, khong tiep tuc chay quanh trong nhieu giay.
- [x] Xe dung yen giu heading cu, khong xoay lien tuc.
- [x] Track mat detection chi fade ngan va bien mat.
- [x] Viewer va video goc doi chieu theo cung playback timestamp.

---

## 10. Bo chi so danh gia bat buoc

| Thanh phan | Chi so can bao cao |
| --- | --- |
| Detection | Precision, Recall, mAP50, mAP50-95, per-class AP |
| Tracking | IDF1, HOTA, MOTA, ID Switch, fragmentation |
| Event | Event Precision/Recall, sai so thoi diem, do chinh xac cap xe |
| Calibration | Reprojection RMSE pixel, ground-plane RMSE met |
| Van toc | MAE/RMSE km/h neu co ground truth |
| He thong | FPS, latency, VRAM, processed frames |

### Muc tieu de xuat

Day la muc tieu nghiem thu, khong phai ket qua da dat:

- [ ] Recall phuong tien trong `2 giay` truoc va cham `>= 90%`.
- [ ] IDF1 `>= 0.75` tren tap tracking test.
- [ ] Sai so thoi diem va cham `<= 1 giay`.
- [ ] Chon dung cap xe tren tat ca video va cham trong tap test nho.
- [ ] Event false positive duoc bao cao tren video khong va cham.
- [ ] Ground-plane RMSE `<= 1 m` de duoc hien thi vi tri theo met.
- [ ] Van toc chi duoc cong bo neu co ground truth va sai so chap nhan duoc.
- [ ] Pipeline phai dat FPS toi thieu da thong nhat tren GTX 1650.

---

## 11. Ke hoach thuc hien de xuat

### Tuan 1 - Lam sach ket qua va pipeline

- [x] Khoa forensics sai cua VIVU.
- [x] Them Road ROI va ignore zones cho VIVU.
- [x] Them border rejection va duplicate suppression.
- [x] Giam `max_age` va kiem soat noi suy.
- [x] Tao bao cao so sanh baseline truoc/sau.

### Tuan 2 - Du lieu va detector

- [ ] Duyệt box và gán track ID. Tiến độ đọc từ nhãn đã lưu nằm tại `data/runs/PLAN_EXECUTION_STATUS.md`.
- [x] Chia train/validation/test theo video.
- [ ] Fine-tune YOLO11n.
- [ ] Fine-tune YOLO11s.
- [ ] Chon threshold theo validation set.

### Tuan 3 - Tracking va collision gate

- [ ] Gan track ID cho tap test.
- [x] Benchmark BoostTrack, ByteTrack va BoT-SORT tren mau TUMTraf.
- [x] Them class consistency va duplicate-track suppression.
- [x] Them evidence gate cho cap xe va cham.
- [x] Bo confidence floor `0.4`.

### Tuan 4 - Calibration va 3D

- [ ] Thu thap GCP that de tao homography VIVU theo camera. GCP evaluator da san sang, template hien co `0` diem.
- [ ] Do ground-plane RMSE VIVU bang validation GCP doc lap.
- [x] Chi render 3D confirmed track; short track chi dung monitoring 2D.
- [x] Sua heading, stale track va interpolation.
- [x] Chay lai full demo VIVU 1.744 frame va doi chieu timestamp.

### Tuan 5 - Danh gia va viet bao cao

- [ ] Chay detection benchmark.
- [x] Chay tracking benchmark co ground truth tren mau TUMTraf.
- [x] Chay event benchmark; ket qua bi khoa dung quy trinh vi chua co reviewed exact labels.
- [x] Chay FPS/VRAM VIVU tren GTX 1650.
- [x] Tao bang so sanh baseline va phien ban nang cap.
- [ ] Cap nhat chuong ket qua cua do an.

---

## 12. Thu tu code nen sua

1. `src/perception/real_video_report.py`
   - Khoa cau hinh VIVU sai.
   - Them ROI va threshold theo stream.

2. `src/perception/video_tracker.py`
   - Luu confidence.
   - Loc ROI, border va duplicate.
   - Giam stale track.

3. `src/perception/track_schema.py`
   - Them detection confidence, ROI status va rejection reason.

4. `src/risk_engine/conflict_analyzer.py`
   - Them bang chung tiep can, tiep xuc va bien doi chuyen dong.

5. `src/crash_forensics/cold_path.py`
   - Them cong bang chung.
   - Bo confidence floor.
   - Tu choi cap track rac.

6. `src/calibration/quality_gate.py`
   - Thay camera orientation chung bang calibration theo stream.

7. `web_ui/src/App.tsx`
   - Khoa cac chi so khi khong du bang chung.

8. `web_ui/src/components/ForensicScene3D.tsx`
   - Chi render confirmed track.
   - Sua stale track, heading va impact marker.

---

## 13. Nhung viec chua nen lam

- [ ] Khong doi them model xe 3D truoc khi tracking on dinh.
- [ ] Khong dung NeRF/Gaussian Splatting de sua loi track dong.
- [ ] Khong dung monocular depth de thay the calibration mat duong.
- [ ] Khong hard-code moc va cham `8 giay` nhu ket qua AI.
- [ ] Khong cong bo mAP VIVU khi chua co box ground truth.
- [ ] Khong cong bo van toc vat ly tu calibration gia dinh.
- [ ] Khong dung ket qua TUMTraf de khang dinh do chinh xac tren VIVU.

---

## 14. Dieu kien mo lai forensics cho VIVU

Chi chuyen VIVU tu `insufficient_evidence` sang `accepted` khi tat ca muc sau dat:

- [ ] Detector nhan du hai xe trong cua so truoc va cham.
- [ ] Hai xe co track ID lien tuc va khong duplicate.
- [ ] Cap xe duoc chon dung bang ground truth thu cong.
- [ ] Sai so thoi diem va cham dat nguong.
- [ ] Calibration co validation doc lap.
- [ ] Van toc co sai so duoc danh gia hoac bi an neu khong co ground truth.
- [ ] Cold-path khong chi dua vao solver RMSE.
- [ ] Evidence snapshots trung dung thoi diem va cham.
- [ ] Bao cao tu dong ghi ro model, dataset, threshold va gioi han.

---

## 15. Ket qua mong doi sau nang cap

- Track rac o mep anh bi loai truoc khi vao 3D.
- Xe khong con xoay, nhay va di loanh quanh vi stale track.
- He thong chon dung doan va cham hoac trung thuc tra ve `khong du bang chung`.
- Phan 3D dong bo voi video va chi mo phong cac track hop le.
- Bao cao do an co day du Precision/Recall, mAP, IDF1/HOTA va sai so su kien.
- Ket qua demo va ket qua danh gia duoc tach rieng, tranh trinh bay qua muc nang luc that cua he thong.
