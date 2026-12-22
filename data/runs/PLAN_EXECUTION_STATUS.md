# Plan execution status

- Generated: `2026-12-22T09:35:06.214557+00:00`
- Overall: **in_progress**

## Annotation

- Images: `610`
- Reviewed labels: `30`
- Pending labels: `580`
- Frames with assisted drafts: `75`
- Dataset gate: `blocked_annotation_incomplete`
- Annotation audit: `blocked_annotation_incomplete`
- Fine-tuning inputs (475 train and validation images): `blocked_annotation_incomplete`
- Detection test inputs (135 images): `blocked_annotation_incomplete`

## Event labels

- Status: `blocked_missing_reviewed_labels`
- Eligible samples: `0`
- Excluded samples: `3`

## VIVU tracking benchmark

- Last report: `evaluated`
- Frames ready in the last report: `30/30`
- Metrics: `IDF1=0.125`, HOTA=`0.14158399553323234`, MOTA=`0.0`, ID switches=`0`.

## GCP

- Status: `pending`
- Point counts: `{'total': 0, 'fit': 0, 'validation': 0}`

## Detection threshold

- Dataset: `TUMTraf-Accid3nD`
- Frames paired: `240`
- Recommended threshold by F1: `0.1`

## VIVU

- Cold-path: `insufficient_evidence`
- Metric reliable: `False`
- Forensics present: `False`
- What-If present: `False`
- Manual review candidate tracks: `1`
- Raw frames with >=2 detections: `59`
- Frames with >=2 non-border boxes after filtering: `23`
- Tracker window reports: `[{'configuration': 'bytetrack_default_high_track_thresh', 'frames_with_two_or_more_tracks': 19, 'tracks_with_at_least_10_observations': 2}, {'configuration': 'bytetrack_low_track_thresh', 'frames_with_two_or_more_tracks': 16, 'tracks_with_at_least_10_observations': 2}, {'configuration': 'bytetrack_low_all_thresh', 'frames_with_two_or_more_tracks': 16, 'tracks_with_at_least_10_observations': 2}, {'configuration': 'boosttrack', 'frames_with_two_or_more_tracks': 37, 'tracks_with_at_least_10_observations': 2}, {'configuration': 'botsort', 'frames_with_two_or_more_tracks': 0, 'tracks_with_at_least_10_observations': 1}]`
- Reviewed stage diagnostic: `30/30` frames; detector/tracker/3D matches = `[('detector', 22), ('tracker_output', 7), ('viewer_3d_input', 4)]`.
- Threshold trial: `[{'confidence': 0.1, 'idf1': 0.125, 'hota': 0.14158399553323234, 'mota': 0.0, 'tp': 4, 'fp': 4, 'fn': 36, 'source': 'data/runs/night_cctv_tracking_benchmark.json'}, {'confidence': 0.05, 'idf1': 0.1509433962264151, 'hota': 0.1873530360353552, 'mota': -0.025, 'tp': 6, 'fp': 7, 'fn': 34, 'source': 'data/runs/vivu_yolo11n_640_conf005_tracking_benchmark.json'}]`.

## PTZ423 and catalog

- PTZ423: `insufficient_evidence`, `279` first-pass frames, `9.28 s`.
- Streams with accepted crash analysis: `0`.

## Next actions

- Review and save the prioritized annotation queue for fine-tuning.
- Record exact event time and crash pair for reviewed collision clips.
- Validate a continuous real collision clip before publishing another 3D crash analysis.
- Verify the VIVU intersection and measurement source before collecting four fit GCPs and two independent validation GCPs.
- Fine-tune after train and validation labels are ready. Run the test benchmark after the held-out labels are ready.
