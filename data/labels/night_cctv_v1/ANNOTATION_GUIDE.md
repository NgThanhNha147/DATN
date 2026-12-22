# Night CCTV v1 - Huong dan gan nhan

Dataset nay dung de fine-tune detector camera giao thong ban dem. Cac split duoc tach theo video; khong chuyen frame giua `train`, `val` va `test`.

Chi tiết nguồn video, số lượng ảnh, cách kiểm tra và giới hạn nhãn nằm tại [`DATA_PROVENANCE.md`](DATA_PROVENANCE.md).

## Lop nhan

- `0 person`
- `1 bicycle`
- `2 car`
- `3 motorcycle`
- `4 bus`
- `5 truck`

## Quy tac

- Ve box sat phuong tien nhin thay, khong gom khoi/bong den vao box.
- Xe bi che mot phan van gan nhan neu con nhan dien duoc loai xe.
- Khong gan nhan den pha, via he, bien quang cao, khoi hoac manh vo la phuong tien.
- Frame khong co doi tuong phai co tep label rong de xac nhan da kiem tra.
- Gan them track ID trong CVAT cho tap con VIVU va validation de danh gia IDF1/HOTA; YOLO txt chi luu box/class.
- Danh dau rieng cac frame `vivu_collision_window` trong manifest de do recall truoc va cham.

## Cong nghiem thu nhan

- Tat ca anh co tep `.txt` tuong ung, ke ca frame am.
- Kiem tra cheo toi thieu 10% anh boi nguoi thu hai.
- Khong sua split theo frame; neu can doi split phai doi ca video nguon.
- Train cần toàn bộ nhãn ở train và validation đã duyệt. Duyệt tập test VIVU riêng để chấm kết quả cuối.

Tập train gồm 225 ảnh từ video đêm Zenodo và 125 ảnh từ CADP PTZ423. Tập validation gồm 125 ảnh từ CADP MnDOT. Video Zenodo trong dự án khớp tệp phát hành. CADP Stage 1 có mốc đầu và cuối đoạn cho hai clip nhưng chưa tìm thấy box theo khung có thể nhập vào tập này. [Bản phát hành Zenodo](https://zenodo.org/records/14041920) · [Nhãn Stage 1](../cadp/annotations_stage1.json)

## Mo cong cu gan nhan

Chay tu thu muc goc du an:

```powershell
D:\DATN2026_ThanhNha\.venv\Scripts\python.exe -m src.annotation_tool --check
D:\DATN2026_ThanhNha\.venv\Scripts\python.exe -m src.annotation_tool
```

Cong cu mo tung anh trong `manifest.json`, ve box bang chuot, chon class, nhap `track_id` neu can, roi bam `Save`. Phim mui ten chuyen frame, `Delete` xoa box cuoi. Tep YOLO nam trong cac thu muc `labels`, con track ID va MOT nam trong `annotations/records.json`, `annotations/mot.csv`.

Sau khi gan nhan xong, kiem tra toan bo tep bang:

```powershell
D:\DATN2026_ThanhNha\.venv\Scripts\python.exe scripts\evaluate_night_cctv_detection.py
```

Lệnh trên kiểm tra toàn bộ tập. Khi chạy benchmark với `--run --split val` hoặc `--run --split test`, evaluator kiểm tra nhãn ở đúng split được chọn và xác minh video không dùng chung giữa các split.

## Nap box goi y

Co the tao box goi y bang model baseline:

```powershell
D:\DATN2026_ThanhNha\.venv\Scripts\python.exe scripts\prelabel_night_cctv.py --confidence 0.15
```

Box goi y duoc luu trong `annotations/prelabels` va tu dong hien trong GUI khi frame chua co nhan da xac nhan. Nguoi gan nhan phai sua lai box, class va track ID roi bam `Save`. Cac tep trong `annotations/prelabels` khong duoc tinh la nhan hoan tat.
