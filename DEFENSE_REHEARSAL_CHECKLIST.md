# Defense rehearsal checklist — offline, evidence-matched

**Catalog verified:** 22/12/2026  
**Purpose:** Timed dry-run before hội đồng. Use only cached catalog, cold-path reports, and numbers already in repo. Do **not** invent GTX 1650 FPS/VRAM, surveyed calibration, or Chapter 4 international accuracy.

**Companion docs:** `SLIDE_BAO_VE.md`, `DE_CUONG_VA_KICH_BAN_THAO_TAC.md`, `data/labels/cadp/MANIFEST.md`, `data/runs/OFFLINE_REHEARSAL_NOTES.md`  
**Tonight (advisor):** `data/runs/TONIGHT_OPEN_THESE.md`, `DEMO_CLICK_PATH_TONIGHT.md`, `ADVISOR_SPEAKING_SCRIPT_10MIN.md`  
**Timed timer UI:** `http://127.0.0.1:8080/advisor/rehearsal` (Start → ≥60s → Stop → Confirm) — or stopwatch + fill log below  
**Log result here:** `data/runs/HUMAN_REHEARSAL_LOG.md` (replace `_pending_`)  
**Canonical path:** repo root (this file).

---

## 1. Truth snapshot (do not soft-pedal)

| Topic | Current evidence |
| --- | --- |
| CADP technical runs | Two archived reports with an assumed **3.5 m lane prior** (`cadp_leip_overturn`, `cadp_nq_i35_pileup`) |
| SAMURAI | `not_enabled` — `data/runs/SAMURAI_ABLATION_DECISION.md` |
| GTX 1650 | **Measured** — E2E (warmup) **~49.3 FPS** / VRAM **56.2 MB** (`gtx1650_e2e_boosttrack.json`); OBB **defer** (`gtx1650_obb_trial.json`); Ch.4 evidence `CHAPTER4_EVIDENCE_TABLE.md` |
| International labels | `international_labeled=partial` (CADP Stage-1 + practice + Accid3nD train1–5); `cadp_label_coverage.json` (`boxes_present=false`) |
| TUMTraf labeled | train1–5 agg **67209** frames F1≈0.71 (`tumtraf_trains_present_detection.json`); Ch.4 incomplete (CADP box / VN) |
| Launch | `start_system.bat` → uvicorn **8080**; optional Rerun web **9090** (skipped if `rerun` CLI missing) |
| UI catalog demo | Five real clips in `data/streams_catalog.json`. Use PTZ423 and VIVU to show `insufficient_evidence`. The live catalog has no `accepted` case. |

---

## 2. Pre-flight (T−30 … T−10 min) — silent setup

1. Confirm `.venv` exists; do **not** reinstall packages mid-rehearsal.
2. Confirm offline media: `python -m pytest tests/test_offline_demo_package.py -q` (or spot-check `data/streams/*.mp4`, `data/rrd/*`, catalog keys).
3. Open (but do not recompute):
   - Primary CADP technical report: `data/runs/cadp_leip_overturn_cold_path_report.md`
   - Backup CADP reports: `cadp_leip_overturn_cold_path_report.md`, `cadp_nq_i35_pileup_cold_path_report.md`
   - Probe: `data/runs/device_probe.json`
   - SAMURAI decision: `data/runs/SAMURAI_ABLATION_DECISION.md`
4. Optional sanity (coverage only, not accuracy): `python -m src.evaluation.cadp_coverage`
5. Disconnect or ignore Internet for the timed block; demo must use local `127.0.0.1`.

---

## 3. Timed offline rehearsal (~20–25 min wall clock)

Target **software demo ~8 min** (matches `SLIDE_BAO_VE.md`). Remaining time is slide read-through + Q-prep. Times are wall-clock rehearsal slots, not claimed inference FPS.

| Clock | Duration | Action | Open / point at | Allowed line (short) |
| ---: | ---: | --- | --- | --- |
| 0:00 | 1 min | Launch | Double-click `start_system.bat` → http://127.0.0.1:8080 | “Một file bat mở hệ thống; Rerun 9090 là tùy chọn.” |
| 1:00 | 2 min | Slide 1–3 (scope) | `SLIDE_BAO_VE.md` #1–3 | Showroom, cổng hiệu chuẩn và tỉ lệ làn đường giả định. |
| 3:00 | 2.5 min | CADP PTZ423 | `demo_cadp_ptz423` | “Đây là 279 khung của lượt quay đầu. Mốc tiếp xúc đang chờ duyệt.” |
| 5:30 | 1.5 min | VIVU | `demo_cadp_vivu_tbone`, đoạn tham chiếu 7,5–9,5 giây | “Hai xe mờ và khó theo dõi ở đoạn va chạm. Hệ thống báo thiếu bằng chứng.” |
| 7:00 | 2 min | Cổng bằng chứng | Tab Pháp y trong PTZ423 | “Hệ thống giữ kết luận va chạm và What-If vì chưa xác nhận tiếp xúc.” |
| 9:00 | 1.5 min | Honest refuse path | `cam_real_yolo_gpu` (catalog) **or** `data/runs/real_traffic_cctv_report.json` | “Thiếu điểm tụ → không mét/giây. GTX 1650 E2E ~49,3 FPS / ~56 MB (detector-only ~23,7); báo cáo CCTV cũ vẫn có thể là lần CPU.” |
| 10:30 | 2.5 min | Đối chiếu video gốc | Mục PTZ423 trong `data/runs/MANUAL_COLLISION_STEPTHROUGH.md` | “Bản gốc có đoạn phát lại chậm. Em đã giữ lượt quay đầu để kiểm tra.” |
| 13:00 | 1.5 min | Ablation / Chương 4 honesty | `data/benchmark_results.json` numbers only as on slide 8; coverage JSON if asked | “F1 xung đột = 10 tình huống nội bộ. `international_labeled=partial`; không bảng box P/R CADP; TUMTraf chỉ sample OpenLABEL, chưa bảng accuracy.” |
| 14:30 | 1.5 min | Closing limitations | SAMURAI + GTX docs | “SAMURAI chưa bật. Số đo GTX 1650 ở phần dưới là lần chạy YOLO11n + BoostTrack trên video Zenodo.” |
| 16:00 | 2 min | Rerun / offline fallback drill | If 9090 up: open `.rrd` from catalog; if not: stay on 8080 hồ sơ | “Nếu Rerun thiếu, catalog + biên bản trên 8080 đủ demo.” |
| 18:00 | 5–7 min | Read aloud slides 1–10 once | `SLIDE_BAO_VE.md` | Stopwatch; note overruns. **Human-only.** |

**Rehearsal uses cached video and reports.** Quote GPU figures from the saved benchmark.

---

## 4. Archived cold-path technical runs

These runs passed the technical gate at the time. Their contact times remain unverified.

Open the report file; do **not** invent live speeds. Supporting stills when present: `data/runs/<key>_r1_{pre,impact,post}.jpg` and optional `_r1.mp4`.

| Short name | Inventory / run key | Report path |
| --- | --- | --- |
| CADP l_eiP | `cadp_leip_overturn` | `data/runs/cadp_leip_overturn_cold_path_report.md` |
| NQ I-35 | `cadp_nq_i35_pileup` | `data/runs/cadp_nq_i35_pileup_cold_path_report.md` |

**Calibration honesty (required line):** lane prior is **assumed 3.5 m**, not a surveyed ground-control measurement.

---

## 5. Showroom streams + What-If / forensics

| Stream | Role in demo |
| --- | --- |
| `demo_cadp_ptz423` | Lượt quay đầu, chưa đủ bằng chứng tiếp xúc |
| `demo_cadp_vivu_tbone` | Va chạm ban đêm, báo thiếu bằng chứng |
| `demo_zenodo_intersection` | Quan sát xe ở nút giao có đèn tín hiệu |
| `demo_motor_weaving` | Quan sát xe len và cắt làn |
| `cam_real_yolo_gpu` | Real upload path; calibration not metric-reliable |

Mở tab Pháp y trên PTZ423 để minh họa cổng bằng chứng và dùng các video ở bảng trên để trình bày phần nhận diện.

---

## 6. API smoke endpoints (localhost:8080)

After launch, confirm (agent smoke already captured 10/12/2026 in `data/runs/API_SMOKE_2026-12-10.md`):

| Endpoint | Expect |
| --- | --- |
| `GET /api/system-info` | 200; CPU Mode / stream catalog count |
| `GET /api/streams` | 200; five catalog streams |
| `GET /api/benchmarks` | 200; datasets + ablations; `international_labeled` = `partial` |

Raw captures: `data/runs/_smoke_api_system-info.json`, `_smoke_api_streams.json`, `_smoke_api_benchmarks.json`.

---

## 7. GTX 1650 / CUDA (measured on this machine — 10–11/12/2026)

**Facts to state:** Torch `2.14.1+cu126`; `cuda_available=true`; `gpu_name=NVIDIA GeForce GTX 1650`; `gtx_1650_measured=true` in `device_probe.json`.

* Detector-only: **~23.7 FPS**, VRAM peak **56.2 MB** (`gtx1650_perception_measure.json`).
* E2E YOLO11n+BoostTrack (warmup, Zenodo @960×540): **~49.3 FPS**, VRAM peak **56.2 MB** (`gtx1650_e2e_boosttrack.json`).

**Say:**  
“Chúng em đo trên GTX 1650: detector-only ~23,7 FPS; end-to-end YOLO+BoostTrack sau warmup ~49,3 FPS ở 960×540, VRAM peak ~56 MB. OBB thử rồi giữ YOLO AABB.”

**Do:** Point at `GPU_MEASUREMENT_STATUS.md` + both JSON artifacts. Prefer cached catalog for timed demo.

**Do not say:** invent live stage FPS/VRAM, or claim full Accid3nD / surveyed GCP.

---

## 8. What NOT to claim

* Full-pipeline FPS/VRAM equal to the **detector-only** 23.7 / 56.2 numbers without stating the scope.
* SAMURAI / SAM2 integrated or ablated for benefit (status is `not_enabled`).
* Địa điểm camera VIVU khi chưa xác minh được giao lộ.
* Prior **3,5 m** là điểm khảo sát hiện trường.
* `international_labeled` đầy đủ / bảng accuracy Chương 4 trên CADP boxes hoặc VN GT (CADP Stage-1 coverage only; TUMTraf Accid3nD train1–5 ~67209-frame detection present).
* Biên bản “đạt chuẩn giám định pháp lý” hoặc vận tốc pháp y khi cổng `insufficient_evidence`.
* Live YOLO timing numbers invented during the defense minute.

Allowed quantitative citations: `SLIDE_BAO_VE.md` slide 8 (`benchmark_results.json`), GTX measure JSON above, and label any older CCTV rates in `real_traffic_cctv_report.json` as **CPU-era** if torch field still says `+cpu`.

---

## 9. Phase F blockers that still need a human

These cannot be closed by more markdown alone. **Do not treat this package as “Phase F complete.”**

1. **Read aloud** full slide script once under time pressure; fix wording slips.
2. **Live demo timing** on the actual defense laptop (8080 + optional 9090); practice CAM switch order until ≤8 min software block.
3. **Projector / browser** dry-run at target resolution (1366×768 and 1920×1080); confirm viewport paint when the window is visible.
4. Optional later (not this checklist): CUDA wheel + probe on a real GTX 1650; surveyed lane prior; TUMTraf / full CADP boxes — only if P0 scope expands.

See also: `data/runs/OFFLINE_REHEARSAL_NOTES.md` (agent-runnable vs human-only).

---

## 10. Pass criteria for this rehearsal package

* [ ] `start_system.bat` reaches 8080 without network.
* [ ] Mở PTZ423 và VIVU. Nói đúng lý do VIVU báo thiếu bằng chứng.
* [ ] Khi mở báo cáo lịch sử CADP, nêu prior làn 3,5 m giả định và mốc tiếp xúc chưa xác nhận.
* [ ] CUDA-missing and GTX-unmeasured lines spoken without inventing FPS.
* [ ] SAMURAI stated as `not_enabled` with pointer to ablation decision file.
* [ ] `/api/system-info`, `/api/streams`, `/api/benchmarks` reachable on 8080.
* [ ] Wall-clock software demo ≤ ~8 min; full slide pass timed once (**human**).
