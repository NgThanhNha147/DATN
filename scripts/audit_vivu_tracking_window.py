"""Compare tracker retention inside the VIVU impact window."""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from typing import Any

import cv2
import numpy as np
import torch

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.core.atomic_io import atomic_write_json
from src.perception.track_schema import filter_detection_rows, normalize_boxmot_rows
from src.perception.video_tracker import COCO_TO_VN_CLASS, _build_boxmot_tracker


DEFAULT_VIDEO = PROJECT_ROOT / "data" / "raw_videos" / "cadp_full_Ac4k5qc-fr0.mp4"
DEFAULT_WEIGHTS = PROJECT_ROOT / "data" / "weights" / "yolo11n.pt"
DEFAULT_OUTPUT = PROJECT_ROOT / "data" / "runs" / "vivu_tracking_window_audit.json"
ROAD_ROI = [[0, 210], [380, 170], [960, 175], [960, 540], [0, 540]]
IGNORE_ROIS = [[[875, 0], [960, 0], [960, 215], [875, 215]]]


def run_configuration(
    video_path: Path,
    weights: Path,
    tracker_name: str,
    yolo_conf: float,
    det_thresh: float,
    start_s: float,
    end_s: float,
    device: str,
    tracker_overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    from ultralytics import YOLO

    capture = cv2.VideoCapture(str(video_path))
    fps = float(capture.get(cv2.CAP_PROP_FPS) or 30.0)
    start_frame = int(round(start_s * fps))
    end_frame = int(round(end_s * fps))
    capture.set(cv2.CAP_PROP_POS_FRAMES, start_frame)
    detector = YOLO(str(weights))
    tracker = _build_boxmot_tracker(tracker_name, det_thresh, 24, 3, tracker_overrides or {})
    observations: dict[int, list[int]] = {}
    filtered_counts: list[int] = []
    raw_counts: list[int] = []
    frame_track_counts: list[int] = []
    dev_str = "0" if device == "cuda" else "cpu"
    for frame_idx in range(start_frame, end_frame + 1):
        ok, frame = capture.read()
        if not ok:
            break
        frame_bgr = cv2.resize(frame, (960, 540))
        result = detector.predict(
            frame_bgr,
            device=dev_str,
            conf=yolo_conf,
            iou=0.50,
            classes=[1, 2, 3, 5, 7],
            verbose=False,
        )[0]
        rows = []
        if result.boxes is not None and len(result.boxes) > 0:
            xyxy = result.boxes.xyxy.cpu().numpy()
            confs = result.boxes.conf.cpu().numpy()
            classes = result.boxes.cls.cpu().numpy()
            rows = [[box[0], box[1], box[2], box[3], score, cls] for box, score, cls in zip(xyxy, confs, classes)]
        raw_counts.append(len(rows))
        filtered, _ = filter_detection_rows(
            rows, 960, 540, road_roi=ROAD_ROI, ignore_rois=IGNORE_ROIS,
            border_margin=12.0, allow_border_grace=True, duplicate_iou=0.80,
        )
        filtered_counts.append(int(len(filtered)))
        tracks = tracker.update(filtered, frame_bgr)
        normalized = normalize_boxmot_rows(tracks, frame_idx, COCO_TO_VN_CLASS)
        ids = set()
        for observation in normalized:
            observations.setdefault(observation.track_id, []).append(frame_idx)
            ids.add(observation.track_id)
        frame_track_counts.append(len(ids))
    capture.release()
    detector = None
    tracker = None
    counts = Counter(len(frames) for frames in observations.values())
    return {
        "tracker": tracker_name,
        "yolo_conf": yolo_conf,
        "det_thresh": det_thresh,
        "window_s": [start_s, end_s],
        "frame_count": len(frame_track_counts),
        "raw_detection_mean": round(float(np.mean(raw_counts)), 4) if raw_counts else 0.0,
        "filtered_detection_mean": round(float(np.mean(filtered_counts)), 4) if filtered_counts else 0.0,
        "frames_with_two_or_more_tracks": sum(value >= 2 for value in frame_track_counts),
        "track_count": len(observations),
        "tracks_with_at_least_3_observations": sum(len(frames) >= 3 for frames in observations.values()),
        "tracks_with_at_least_10_observations": sum(len(frames) >= 10 for frames in observations.values()),
        "observation_histogram": {str(key): value for key, value in sorted(counts.items())},
        "track_observations": {str(key): len(value) for key, value in sorted(observations.items())},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", type=Path, default=DEFAULT_VIDEO)
    parser.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--start-s", type=float, default=7.5)
    parser.add_argument("--end-s", type=float, default=9.5)
    args = parser.parse_args()
    device = "cuda" if torch.cuda.is_available() else "cpu"
    configurations = [
        ("bytetrack_default_high_track_thresh", "bytetrack", 0.10, 0.10, {}),
        ("bytetrack_low_track_thresh", "bytetrack", 0.10, 0.10, {"track_thresh": 0.10}),
        ("bytetrack_low_all_thresh", "bytetrack", 0.08, 0.08, {"track_thresh": 0.08}),
        ("boosttrack", "boosttrack", 0.10, 0.10, {}),
        ("botsort", "botsort", 0.10, 0.10, {}),
    ]
    reports = []
    for label, tracker, conf, thresh, overrides in configurations:
        report = run_configuration(args.video, args.weights, tracker, conf, thresh, args.start_s, args.end_s, device, overrides)
        report["configuration"] = label
        reports.append(report)
    payload = {
        "schema_version": "1.0",
        "device": device,
        "reports": reports,
        "interpretation": "Raw detector coverage is separated from track retention. This audit does not label the crash pair.",
    }
    atomic_write_json(args.output, payload, indent=2)
    print(json.dumps(reports, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
