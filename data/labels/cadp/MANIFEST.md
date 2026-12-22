# CADP label / clip manifest (Phase E — partial)

Research / non-commercial only (Shah et al.). Not Vietnamese field CCTV.  
Not a Chapter 4 international accuracy table.

## Present

| Asset | Path | Role |
| --- | --- | --- |
| Stage-1 temporal windows | `annotations_stage1.json` | Accident segment bounds (BeaverDam-style timestamps) |
| Duration segments | `duration_segments.txt` | Release duration metadata |
| Label coverage artifact | `data/runs/cadp_label_coverage.json` | Honest Stage-1 counts only (no box P/R, no ADE/FDE) |
| Practice clips | `data/raw_videos/CADP_NOTICE.md` | Fixed-camera extracts registered in `VIDEO_SPECS` |

## Regenerate label coverage

```text
python -m src.evaluation.cadp_coverage
```

Writes `data/runs/cadp_label_coverage.json` from `annotations_stage1.json` (video / traffic-camera segment counts and keyframe duration stats). Also refreshed when running `python -m src.evaluation.benchmark_suite`. Coverage is not a Chapter 4 accuracy table.

## Withdrawn technical runs

The l_eiP run selected a time after the truck had overturned. The NQ I-35 run selected an unconfirmed event in footage playing at about 5× real time. Both reports retain the original output for traceability.

| Clip key | CADP id | Report |
| --- | --- | --- |
| `cadp_leip_overturn` | `l_eiP8sk_KQ` | `data/runs/cadp_leip_overturn_cold_path_report.md` |
| `cadp_nq_i35_pileup` | `NQnqQ4Txe0s` | `data/runs/cadp_nq_i35_pileup_cold_path_report.md` |

VIVU (`Ac4k5qc-fr0`) currently reports `insufficient_evidence` and `metric_reliable=false`. The old accepted run was withdrawn after review found the wrong vehicle pair and impact time. [Current run comparison](../../runs/vivu_upgrade_before_after.json) · [Clip provenance](../../raw_videos/CADP_NOTICE.md#nguồn-clip-vivu-và-tình-trạng-điểm-đo)

PTZ423 (`p8eC0tzGJYQ`) uses only the first pass, frames 0–278. The previous result was withdrawn because frame 605 is a slow-motion replay of frame 226 and contact is unconfirmed. The live catalog has no accepted case. [Frame review](../../runs/MANUAL_COLLISION_STEPTHROUGH.md)

## Absent / not claimed

* Full CADP HD spatio-temporal boxes for detection/tracking ADE–style tables
* TUMTraf-Accid3nD / TUMTraf-A labeled OpenLABEL packages (see `data/raw_videos/TUMTRAF_NOTICE.md` and `data/labels/TUMTRAF_STATUS.md`; Accid3nD share is public but multi-GB only; A9 portal still registration-gated)
* Surveyed ground control replacing the 3.5 m lane-width prior
* GTX 1650 FPS/VRAM (Torch build is CPU-only here)

## Registry

`src/evaluation/dataset_registry.py` → `international_labeled` status = `partial`.
