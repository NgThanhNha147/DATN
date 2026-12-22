"""Generate ByteTrack track-ID suggestions for sampled night-CCTV frames."""

from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from typing import Any

import cv2
import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.annotation_tool import AnnotationStore
from src.core.atomic_io import atomic_write_json
from src.perception.track_schema import filter_detection_rows
from src.perception.video_tracker import COCO_TO_VN_CLASS, _build_boxmot_tracker


DEFAULT_DATASET = PROJECT_ROOT / "data" / "labels" / "night_cctv_v1"
DEFAULT_WEIGHTS = PROJECT_ROOT / "data" / "weights" / "yolo11n.pt"
ROAD_ROI = [[0, 210], [380, 170], [960, 175], [960, 540], [0, 540]]
IGNORE_ROIS = [[[875, 0], [960, 0], [960, 215], [875, 215]]]
VN_TO_DATASET_ID = {"person": 0, "bicycle": 1, "car": 2, "motorcycle": 3, "bus": 4, "truck": 5}


def generate_pretracks(dataset_root: Path = DEFAULT_DATASET, weights: Path = DEFAULT_WEIGHTS, device: str | None = None) -> dict[str, Any]:
    from ultralytics import YOLO

    store = AnnotationStore(dataset_root)
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in store.images:
        grouped[str(record["source_video"])].append(record)
    detector = YOLO(str(weights))
    output: dict[str, dict[str, Any]] = {}
    report = {"schema_version": "1.0", "generated_at_utc": datetime.now(timezone.utc).isoformat(), "weights": str(weights), "sources": {}, "frames_with_track_suggestions": 0}
    for source_path, records in grouped.items():
        video_path = PROJECT_ROOT / source_path
        if not video_path.is_file():
            report["sources"][source_path] = {"status": "missing"}
            continue
        target_by_frame = {int(record["frame_idx"]): record for record in records}
        max_frame = max(target_by_frame)
        capture = cv2.VideoCapture(str(video_path))
        fps = float(capture.get(cv2.CAP_PROP_FPS) or 30.0)
        tracker = _build_boxmot_tracker("bytetrack", 0.10, 24, 3, {"track_thresh": 0.10})
        capture_count = 0
        matched_frames = 0
        for frame_idx in range(max_frame + 1):
            ok, frame = capture.read()
            if not ok:
                break
            frame_bgr = cv2.resize(frame, (960, 540))
            result = detector.predict(frame_bgr, device=("0" if device == "cuda" else (device or "cpu")), conf=0.10, iou=0.50, classes=[1, 2, 3, 5, 7], verbose=False)[0]
            rows = []
            if result.boxes is not None and len(result.boxes) > 0:
                boxes = result.boxes.xyxy.cpu().numpy()
                confs = result.boxes.conf.cpu().numpy()
                classes = result.boxes.cls.cpu().numpy()
                rows = [[box[0], box[1], box[2], box[3], score, cls] for box, score, cls in zip(boxes, confs, classes)]
            filtered, _ = filter_detection_rows(rows, 960, 540, road_roi=(ROAD_ROI if source_path.endswith("Ac4k5qc-fr0.mp4") else None), ignore_rois=(IGNORE_ROIS if source_path.endswith("Ac4k5qc-fr0.mp4") else None), border_margin=12.0, duplicate_iou=0.80)
            tracks = tracker.update(filtered, frame_bgr)
            if frame_idx not in target_by_frame:
                continue
            record = target_by_frame[frame_idx]
            suggestions = []
            for row in tracks:
                values = list(row)
                if len(values) < 5:
                    continue
                class_code = int(values[6]) if len(values) > 6 else 2
                suggestions.append({
                    "track_id": int(values[4]),
                    "class_id": int(VN_TO_DATASET_ID.get(COCO_TO_VN_CLASS.get(class_code, "car"), 2)),
                    "bbox": [round(float(value), 3) for value in values[:4]],
                    "confidence": round(float(values[5]), 6) if len(values) > 5 else None,
                })
            output[str(record["image"])] = {"source_video": source_path, "frame_idx": frame_idx, "timestamp_s": round(frame_idx / fps, 6), "boxes": suggestions}
            matched_frames += 1
        capture.release()
        report["sources"][source_path] = {"status": "processed", "target_frames": len(records), "suggested_frames": matched_frames, "max_frame": max_frame}
        report["frames_with_track_suggestions"] += matched_frames
    payload = {"schema_version": "1.0", "generated_at_utc": report["generated_at_utc"], "weights": str(weights), "frames": output}
    atomic_write_json(dataset_root / "annotations" / "pretracks.json", payload, indent=2)
    atomic_write_json(dataset_root / "annotations" / "pretracks_report.json", report, indent=2)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS)
    parser.add_argument("--device", default="cuda")
    args = parser.parse_args()
    report = generate_pretracks(args.dataset, args.weights, args.device)
    print(json.dumps({"frames_with_track_suggestions": report["frames_with_track_suggestions"], "sources": report["sources"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
