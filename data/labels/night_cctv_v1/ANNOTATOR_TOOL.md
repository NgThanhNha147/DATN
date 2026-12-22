# Night CCTV annotation tool

Run the annotator from the repository root on Windows PowerShell.

Mở cả công cụ gán nhãn và GCP picker bằng một lệnh:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/open_review_tools.ps1
```

```powershell
python scripts/annotate_night_cctv.py --dataset data/labels/night_cctv_v1
```

The tool opens the images listed in `manifest.json`. Choose a class and drag on the image to add a box. Hold Shift while dragging to draw a new box over an existing one. Click a box to select it, and press **Delete** to remove the selected box. Save empty frames explicitly after reviewing them.

**Previous** and **Next** browse the queue. **Save** and **Save & Next** record a reviewed label. With the image focused, the arrow keys browse and Space saves and advances. Ctrl+S saves the current frame. The tool reopens the last viewed image even if the queue is rebuilt between sessions.

Use `--check` to inspect progress without opening a window.

Với ảnh có ghi chú VIVU, bấm **Load VIVU draft boxes** để nạp box đề xuất vào vùng chỉnh sửa. Đối chiếu với ảnh gốc rồi bấm **Save** hoặc **Save & Next**. Các box nháp chưa có track ID xác nhận. Hàng đợi có 610 ảnh, gồm 600 ảnh ban đầu và 10 ảnh test bổ sung từ đoạn 7,9–8,3 giây của VIVU. Bản nháp trợ lý hiện bao phủ 75 ảnh và chỉ có giá trị tham khảo.

Sau khi hàng đợi được tạo lại, bấm **Reload review queue** để nhận thứ tự và các frame mới mà không cần đóng cửa sổ.

Để duyệt 30 ảnh dùng cho benchmark tracking VIVU theo thứ tự thời gian, mở:

```powershell
.\.venv\Scripts\python.exe scripts/annotate_night_cctv.py --vivu-tracking
```

Đọc ghi chú và bấm **Load VIVU draft boxes** để đối chiếu với ảnh. Xe sáng đi từ trái được gọi là A, xe tối đi từ phải được gọi là B. Chọn box rồi nhập ID số cho xe. **Save & Next** áp ID đang nhập vào box được chọn, lưu ảnh và chuyển sang ảnh kế tiếp. Khi có nhiều box, bấm chọn box tiếp theo hoặc nhấn **Enter** để áp ID vào box hiện tại. Dùng cùng ID cho cùng một xe. **Next pending** chuyển đến ảnh tiếp theo còn thiếu nhãn hoặc ID và quay về đầu danh sách khi cần. Chế độ này lưu vị trí xem riêng và dùng chung bộ nhãn, nên chỉ mở một cửa sổ chỉnh sửa tại một thời điểm.

Dùng `--vivu-tracking --check` để đếm số ảnh đã duyệt đủ box và track ID.

Bấm **Xem khung trước và sau** để mở ảnh gốc đang duyệt cùng hai khung cách nó 3 frame. Đóng cửa sổ đối chiếu hoặc nhấn Esc để quay lại các chỉnh sửa đang làm.

Nếu thấy rõ viền của một xe nhưng chưa biết đó là xe nào, chọn box và tích **Thấy xe, chưa rõ ID**. Box vẫn dùng để chấm nhận diện. Báo cáo tracking ghi riêng số box chưa rõ ID và các dự đoán được loại khi ghép với chúng. Nếu bụi che hết hoặc hai thân xe nhập thành một vùng, để ảnh chờ duyệt khi chưa xác định được box riêng.

```powershell
python scripts/annotate_night_cctv.py --check
```

Tao hang doi uu tien cho frame VIVU, frame nhieu xe va frame confidence thap:

```powershell
python scripts/build_annotation_queue.py
python scripts/annotate_night_cctv.py --queue data/labels/night_cctv_v1/annotations/review_queue.json
```

Each save writes the standard five-field YOLO file from the manifest label path. Track IDs and frame dimensions are retained in `annotations/records.json`. The same records are exported to `annotations/mot.csv` with source key, one-based frame number, track ID, pixel box, confidence, and class ID. Existing manifest tags and optional event JSON entered in the UI are written to `annotations/events.jsonl`. Writes use temporary files and `os.replace`, so an interrupted save leaves the previous complete file intact.

ByteTrack ID suggestions are loaded from `annotations/pretracks.json` when available. Verify or change every suggested ID before saving the frame.

The dataset guide's class order is used directly. Do not edit the generated `manifest.json` while annotating. If a label file already exists, it is loaded as an initial annotation and can be corrected in the UI.
