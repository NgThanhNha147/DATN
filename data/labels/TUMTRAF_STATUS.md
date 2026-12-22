# TUMTraf status (Phase E)

**Status: train1_2_3_4_5_cameras_evaluated** — Accid3nD train1–5 complete + evaluated. Frames: 12475 / 4221 / 16049 / 22540 / **11924**; present-trains micro-avg **67209** frames, vehicle F1≈**0.71**. Metrics are **not** a finished Chapter 4 international accuracy table (no CADP HD box P/R; no VN independent labels).

Checked: 2026-12-11 (local clock).

| Item | Detail |
| --- | --- |
| Accid3nD `train1.zip`…`train5.zip` | **Complete** under `data/raw_videos/tumtraf_accid3nd/` |
| train5 expected / actual | **8841778208** bytes (exact; no `.aria2`) |
| OpenLABEL on disk | **Yes (sample)** — 240 paired JSON+JPG under `data/labels/tumtraf/` |
| Full Accid3nD unpack | **No** — streamed zip eval |
| TUMTraf A9 portal | Registration required |
| License | CC BY-NC-SA 4.0 |
| Notice | `data/raw_videos/TUMTRAF_NOTICE.md` |

## Train1–5 eval (present)

| Split | Frames | Vehicle F1 | Artifact |
| --- | ---: | ---: | --- |
| train1 | 12475 | ≈0.7072 | `tumtraf_train1_detection.json` |
| train2 | 4221 | ≈0.7349 | `tumtraf_train2_detection.json` |
| train3 | 16049 | ≈0.7276 | `tumtraf_train3_detection.json` |
| train4 | 22540 | ≈0.7364 | `tumtraf_train4_detection.json` |
| train5 | **11924** | ≈**0.6545** | `tumtraf_train5_detection.json` |
| present agg | **67209** | ≈**0.7149** | `tumtraf_trains_present_detection.json` |

Regenerate one split: `python -m src.evaluation.tumtraf_sequence_detection --all-trainN`  
Or: `python scripts/eval_trainN_when_ready.py --train N`

Do **not** present these F1 numbers as a finished Chapter 4 international accuracy table.

## Registry

`src/evaluation/dataset_registry.py` → `international_labeled` = `partial`; `present_sources` = **CADP** + **TUMTraf-Accid3nD**.
