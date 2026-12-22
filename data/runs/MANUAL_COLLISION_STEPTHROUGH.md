# Đối chiếu thủ công — clip va chạm thật (09/12/2026)

Mục đích: ghi nhận **quan sát khung hình**, không bịa sự kiện DRPF/cold-path.

## Kết luận ngắn

| Clip | Vai trò thực tế trên khung hình | Phù hợp cold-path quỹ đạo cặp xe? |
| --- | --- | --- |
| `cbp_rainbow_bridge_crash.webm` | Camera CBP nút kiểm soát; các khung lấy mẫu chủ yếu booth/barrier, **không thấy rõ khoảnh khắc va chạm hai xe** trong cửa sổ ngắn | Không (thiếu cặp va chạm rõ) |
| `a1_royal_mail_tanker_crash.ogv` | Mở đầu bằng title card; phần còn lại là **ghép ảnh hậu quả** (bánh xe nát, cứu hộ) | Không (không phải chuỗi thời gian liên tục trước/sau va chạm) |
| `hughes_park_rear_end.webm` | Dashcam tiến tới hiện trường; phần sau có **xe cảnh sát/đèn khẩn cấp** | Yếu (hậu quả / hiện trường, không bắt được va chạm hai xe đang diễn ra) |
| `lv_blvd_4car_accident.webm` | Hiện trường có **xe cứu hỏa** và xe hư | Không (hậu quả) |
| `lv_blvd_4car_accident_no2.webm` | Hai xe đã dừng, người đứng giữa, khói/hư hỏng | Không (hậu quả) |
| `jones_copper_crest_accident.webm` | Đêm, đèn khẩn cấp, xe dừng | Không (hậu quả) |
| `rear_end_hood_blown.webm` | Dashcam ego: tiến tới xe tải phía trước → va → nắp capo bật, tốc độ 104→0 km/h | Một phần (có chuỗi liên tục; **ego là camera** nên cặp quỹ đạo hai xe bên thứ ba có thể thiếu) |

DRPF chỉ chạy khi `metric_reliable=true`. Clip hậu quả chạy với metric **false** → `incident_count=0`. Clip hood dùng prior làn 3,5 m (giả định) để mở metric và đo lại.

### `rear_end_hood_blown` — bước khung hình

1. ~17:00:13–28: cao tốc, xe tải/van phía trước trong tầm nhìn.
2. ~17:00:34: gần va / đang va với thùng xe phía trước; telemetry còn ~104 km/h, số N.
3. ~17:00:36–38: nắp capo trắng che kính; tốc độ giảm 75→43 km/h.
4. ~17:00:40: dừng 0 km/h, P, đèn hazard.
5. Hạn chế cold-path: va chạm là **ego–lead**; YOLO không “thấy” xe ego như một track trong khung.

### Kết quả pipeline (max_frames đủ toàn clip, prior làn 3,5 m)

* `metric_reliable=true` (prior giả định, không khảo sát).
* DRPF: **2 COLLISION + 1 NEAR_MISS** (lặp lại hai lần).
* Cold-path: `insufficient_evidence` — *“Quỹ đạo đứt trong cửa sổ va chạm; không nội suy để giải pháp y.”* (đúng với nắp capo che kính / mất track).
* Chưa `accepted`. Không dùng mô phỏng để thay.

## Bước đối chiếu (Hughes Park — clip dài nhất trong bộ cũ)

1. **Khung sớm (~0–60):** đường đa làn, dashcam, chưa thấy va chạm.
2. **Khung giữa (~230–460):** cụm đèn đỏ/xanh khẩn cấp phía trước; xe cảnh sát lệch làn.
3. **Khung muộn:** hiện trường dừng; **không** quan sát được hai quỹ đạo xe đang lao vào nhau trong ±2 s.
4. **Kết luận thao tác:** dùng được như “clip thật gần chủ đề va chạm / hiện trường”, **chưa** đủ điều kiện nghiệm cold-path theo cổng hiện tại.

## Clip đã tải thêm (09/12/2026 buổi tối)

| Clip | Quan sát | Cold-path V2V? |
| --- | --- | --- |
| `egm_temmuz_2022_kaza1.webm` | KGYS Adana: xe vs người nằm đường | Không (không phải cặp xe–xe) |
| `cbp_rainbow_bridge_full.webm` | Bản đầy đủ vẫn ~5 s booth; chưa thấy hai xe va liên tục | Không |
| `kranj_rover_clio_crash.webm` | Dashcam tiếp cận hiện trường (biển báo va chạm, cảnh sát) | Yếu (hậu quả / tắc đường) |
| PLOS `traffic_accidents_pmed_s001` | **Mô phỏng dummy** — đã xóa, không dùng làm video thật | Từ chối |

## CADP góc cố định (10/12/2026)

| Clip | Quan sát | Pipeline đo được |
| --- | --- | --- |
| `cadp_full_Ac4k5qc-fr0.mp4` | CAM01 đêm: giao lộ trống → T-bone ~03:45:53 → khói/vỡ | metric true + override đêm/`max_age`; **cold-path `accepted`** (cặp `67/68`, RMSE 1.028 m) |
| `cadp_ytproxy_GpvLzopst8.mp4` | Sector 5: giao lộ hỗn hợp, xe máy ngã | metric true; COLLISION; cold reject vì khoảng trống track tới 71 khung (không nội suy) |
| `cadp_full_08PPPXtzN4A.mp4` | MnDOT cao tốc tuyết, mất lái / đâm lề | metric true; **không** có cặp COLLISION DRPF trong lần đo |
| `highway_400sb_crash.webm` | Garmin dashcam tuyết; nhiều xe phía trước | metric true; 2 COLLISION; cold reject (cửa sổ trước/sau < 8 mẫu; fallback ranked vẫn thiếu) |
| `cadp_clip_axVjc_pacheco_crash.mp4` | F1 Libert Pacheco: nhiều xe, quay/vỡ | metric true; chỉ NEAR_MISS trong lần đo (chưa COLLISION) |
| `cadp_clip_p8e_ptz423_crash.mp4` | PTZ423: xe xanh quay trên cao tốc | Kết quả cold-path cũ đã rút. Mốc ở đoạn tua và tiếp xúc chưa xác nhận. |
| `cadp_clip_9kj6_lannon_pileup.mp4` | US 41/45 Lannon Rd tuyết B/W; cụm xe | metric true + COLLISION; cold reject (quỹ đạo đứt / cửa sổ ngắn) — đối chứng thất bại trung thực |
| `cadp_clip_l_eiP_overturn.mp4` | Cao tốc CCTV, ùn quanh xe tải đã lật | Kết quả cold-path đã rút. Mốc 50,24 s nằm sau sự cố. |
| `cadp_clip_NQnq_i35_pileup.mp4` | CCTV đường tuyết I-35 | Kết quả cold-path đã rút. Chưa thấy va chạm mới ở 53,9 s và video phát nhanh khoảng 5×. |

Nhãn temporal CADP: `data/labels/cadp/annotations_stage1.json`. Chi tiết provenance: `data/raw_videos/CADP_NOTICE.md`.

Lần chạy PTZ423 cũ xếp hạng COLLISION theo `peak_drpf` và tìm được cặp đủ mẫu. Đối chiếu video gốc bên dưới đã loại mốc của lần chạy đó khỏi kết quả sử dụng.

### `cadp_clip_p8e_ptz423_crash` — bước khung hình (đối chiếu thủ công)

Clip extract CADP `p8eC0tzGJYQ` (PTZ423 GHD, 2014-03-29). Timestamp camera ~08:46. Ảnh bằng chứng pipeline: `data/runs/cadp_ptz423_p8e_spinout_r1_{pre,impact,post}.jpg` và `p8e_fix_*.jpg`.

1. **Pre (~t+8→14 s absolute / đầu extract):** cao tốc nhiều làn + vùng gore chevron; dòng xe đi xa camera; xe xanh chưa nằm ngang.
2. **Đoạn cần rà (~08:46:28–31 theo đồng hồ camera):** xe xanh/coupe quay ngang đáy khung. Sau đó hatch đỏ/cam ở sát xe trắng kéo trailer “TUZA” tại vùng vạch chéo.
3. **Post:** utility+trailer và hatch vẫn cụm; người/đỗ lệch có thể xuất hiện; track ID đổi nhiều (inventory: `fragmented_tracks` cao) — cold-path dựa fallback ranked tới cặp đủ ±2 s.
4. **Mốc cũ đã rút.** Đối chiếu tương quan ảnh xám trên vùng xe ở clip raw 29,97 fps cho thấy frame 605 (~20,19 s) lặp frame 226 (~7,54 s, tương quan khoảng 0,9991). Xe trắng kéo rơ-moóc áp sát hatch đỏ ở mốc này, sau đoạn xe xanh xoay ngang. Độ rõ của video chưa đủ để xác nhận tiếp xúc. Báo cáo cũ giữ lại để truy vết. [Báo cáo đã rút](cadp_ptz423_p8e_spinout_cold_path_report.md)
5. **Dự thảo rà soát.** Xem lượt đầu khoảng 5,1–7,8 s. Khung 152–194 có xe xanh xoay ngang và lướt sát hatch đỏ, còn khung 214–232 là lúc xe trắng kéo rơ-moóc áp sát hatch. Showroom giữ khung 0–278 (~9,3 s), trước đoạn chuyển mờ sang tua lại. Bản full có cùng đoạn chuyển.

### `motor_weaving` — gợi ý cho người duyệt

Xem hết video gốc 7 giây. Rà kỹ khung 30–105 (1,0–3,5 s), khi Suzuki xám lách cạnh xe tải phủ bạt, và 120–195 (4,0–6,5 s), khi camera nghiêng sát xe tải cam. Các khung lấy mẫu chưa thấy tiếp xúc rõ. Kết quả vẫn chờ duyệt. [Video MOTOR](../raw_videos/motor_weaving_01_027.mp4)

### `cadp_clip_l_eiP_overturn` — bước khung hình (đối chiếu thủ công)

Clip extract CADP `l_eiP8sk_KQ` (cao tốc CCTV, cửa sổ ~310–430 s). Ảnh bằng chứng: `data/runs/cadp_leip_overturn_r1_{pre,impact,post}.jpg`.

**Kết quả đã rút.** Cả ba ảnh mốc quanh 50,24 s thuộc đoạn sau sự cố: xe tải đã lật, camera đổi góc rồi zoom. Công bố kết quả pháp y và What-If bị khóa cho các lần chạy lại. [Báo cáo đã rút](cadp_leip_overturn_cold_path_report.md)

### `cadp_clip_NQnq_i35_pileup` — bước khung (đối chiếu thủ công)

CADP `NQnqQ4Txe0s` (I-35 @ E Lincoln Way, tuyết). Extract ~90–210 s. Ảnh: `data/runs/cadp_nq_i35_pileup_r1_{pre,impact,post}.jpg`.

**Kết quả đã rút.** Tại 53,9 s chưa thấy va chạm mới. Đồng hồ camera đi từ 12:37:59 đến 12:38:49 trong 10 giây phát, tương ứng khoảng 5×. Công bố kết quả pháp y và What-If bị khóa cho các lần chạy lại. [Báo cáo đã rút](cadp_nq_i35_pileup_cold_path_report.md)

### `cadp_full_Ac4k5qc-fr0` — bước khung (đối chiếu thủ công)

CADP CAM01 đêm T-bone. Ảnh: `data/runs/cadp_vivu_Ac4k5qc_tbone_r1_{pre,impact,post}.jpg`.

1. **Pre:** giao lộ trống / xe tiếp cận.
2. **Impact:** cặp `67/68`, confidence `0.400`, RMSE `1.028` m; What-If `collision_avoided=false` ở giới hạn thử.
3. Override đêm + `max_age` dài hơn lần đo reject trước. Báo cáo: `data/runs/cadp_vivu_Ac4k5qc_tbone_cold_path_report.md`.

## Việc còn thiếu để đóng Giai đoạn D

* Mục tiêu tối thiểu ba clip còn mở. Giữ báo cáo l_eiP và NQ I-35 để truy vết hai kết quả đã rút.
* SAMURAI chỉ khi ablation chứng minh cần (vẫn `not_enabled`).
* Không khẳng định pháp lý vượt dữ liệu camera / prior giả định 3,5 m.
