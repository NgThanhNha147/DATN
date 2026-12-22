# Provenance `night_cctv_v1`

## Image sources

| Split | Source video | Images | Role | Verification |
| --- | --- | ---: | --- | --- |
| train | `data/raw_videos/zenodo_rlr_occasions.mp4` | 225 | Night traffic training sample | Local file matches the Zenodo release byte-for-byte. [Zenodo record](https://zenodo.org/records/14041920) |
| train | `data/raw_videos/cadp_full_p8eC0tzGJYQ.mp4` | 125 | CADP PTZ423 practice sample | Clip ID `p8eC0tzGJYQ` matches CADP Stage 1. |
| val | `data/raw_videos/cadp_full_08PPPXtzN4A.mp4` | 125 | CADP MnDOT practice sample | Clip ID `08PPPXtzN4A` matches CADP Stage 1. |
| test | `data/raw_videos/cadp_full_Ac4k5qc-fr0.mp4` | 135 | Held-out VIVU benchmark window | Same source is kept out of train and validation. |

The split is by video, so adjacent frames from one source do not appear in multiple splits. The first three rows total 475 train and validation images. The test row contains the 135 held-out images, including the 30 images used for the tracking benchmark.

## Label status

The 30 VIVU tracking images have reviewed box and track-ID labels. The remaining 580 images are not ready for training or detection benchmarking. YOLO prelabels and assisted drafts are suggestions only. They are not counted as ground truth.

CADP Stage 1 supplies temporal segment bounds, not frame-level vehicle boxes. The public CADP material checked for this project did not provide a verified frame-to-box mapping for the selected PTZ423 and MnDOT samples. No external boxes were copied into this dataset.

## Reproduction

```powershell
.\.venv\Scripts\python.exe scripts/prepare_night_cctv_dataset.py
.\.venv\Scripts\python.exe scripts/audit_annotations.py
.\.venv\Scripts\python.exe scripts/evaluate_night_cctv_detection.py
```

Training is intentionally blocked until every train and validation image has a reviewed label. The held-out VIVU test labels are reviewed separately.
