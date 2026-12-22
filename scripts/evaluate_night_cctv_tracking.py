"""Score VIVU's published vehicle tracks on the reviewed test frames from 6 to 10 s."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import sys

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.evaluate_night_cctv_detection import DEFAULT_DATASET, VIVU_SOURCE, VIVU_STREAM
from src.annotation_tool import AnnotationStore, VIVU_VEHICLE_CLASSES
from src.core.atomic_io import atomic_write_json
from src.evaluation.event_benchmark import DEFAULT_CATALOG
from src.perception.track_schema import bbox_iou
from src.perception.video_tracker import TRACKING_IMAGE_SIZE


DEFAULT_OUTPUT = PROJECT_ROOT / "data" / "runs" / "night_cctv_tracking_benchmark.json"
ImageBox = tuple[float, float, float, float]
TrackBoxes = dict[int, ImageBox]


def _add_box(boxes: TrackBoxes, track_id: int, coords: ImageBox) -> None:
    width, height = TRACKING_IMAGE_SIZE
    if type(track_id) is not int or track_id < 0 or track_id in boxes:
        raise ValueError("Track IDs must be distinct non-negative integers within each frame.")
    x1, y1, x2, y2 = coords
    if not (0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height):
        raise ValueError("Track box is outside the tracking image or has zero area.")
    boxes[track_id] = coords


def _trackeval_metrics(truth: list[TrackBoxes], predictions: list[TrackBoxes]) -> dict:
    from trackeval.metrics import CLEAR, HOTA, Identity

    gt_ids = sorted({track_id for frame in truth for track_id in frame})
    predicted_ids = sorted({track_id for frame in predictions for track_id in frame})
    gt_index = {track_id: index for index, track_id in enumerate(gt_ids)}
    pred_index = {track_id: index for index, track_id in enumerate(predicted_ids)}
    data = {
        "num_timesteps": len(truth),
        "num_gt_ids": len(gt_index),
        "num_tracker_ids": len(pred_index),
        "num_gt_dets": sum(map(len, truth)),
        "num_tracker_dets": sum(map(len, predictions)),
        "gt_ids": [np.array([gt_index[track_id] for track_id in frame], dtype=int) for frame in truth],
        "tracker_ids": [np.array([pred_index[track_id] for track_id in frame], dtype=int) for frame in predictions],
        "similarity_scores": [
            np.array([[bbox_iou(a, b) for b in predicted.values()] for a in expected.values()], dtype=float)
            .reshape(len(expected), len(predicted))
            for expected, predicted in zip(truth, predictions, strict=True)
        ],
    }
    identity = Identity({"THRESHOLD": 0.5, "PRINT_CONFIG": False}).eval_sequence(data)
    clear = CLEAR({"THRESHOLD": 0.5, "PRINT_CONFIG": False}).eval_sequence(data)
    hota = HOTA().eval_sequence(data)
    return {
        "idf1_iou_0_5": float(identity["IDF1"]),
        "mota_iou_0_5": float(clear["MOTA"]),
        "hota": float(np.mean(hota["HOTA"])),
        "id_switches_iou_0_5": int(clear["IDSW"]),
        "fragmentations_iou_0_5": int(clear["Frag"]),
        "tp_iou_0_5": int(clear["CLR_TP"]),
        "fp_iou_0_5": int(clear["CLR_FP"]),
        "fn_iou_0_5": int(clear["CLR_FN"]),
    }


def _remove_predictions_matching_unknown(
    predicted: TrackBoxes, known: TrackBoxes, unknown: list[ImageBox]
) -> int:
    if not unknown or not predicted:
        return 0
    from scipy.optimize import linear_sum_assignment

    candidates = [
        track_id for track_id, box in sorted(predicted.items())
        if all(bbox_iou(box, known_box) < 0.5 for known_box in known.values())
    ]
    if not candidates:
        return 0
    iou = np.array([[bbox_iou(box, predicted[track_id]) for track_id in candidates] for box in unknown])
    # Prefer the most valid matches first, then the largest total IoU.
    valid = iou >= 0.5
    scores = np.where(valid, min(iou.shape) + iou, 0.0)
    rows, columns = linear_sum_assignment(scores, maximize=True)
    removed = 0
    for row, column in zip(rows, columns, strict=True):
        if valid[row, column]:
            del predicted[candidates[column]]
            removed += 1
    return removed


def evaluate_tracking(dataset_root: Path, bundle: dict) -> dict:
    store = AnnotationStore(dataset_root, tracking_review=True)
    if Path(bundle["source"]) != Path(VIVU_SOURCE):
        raise ValueError("The prediction stream must use the same original video as the VIVU test split.")
    if tuple(store.manifest["target_size"]) != TRACKING_IMAGE_SIZE:
        raise ValueError("Test labels and prediction boxes must use the same tracking image size.")
    rows = store.images
    if any(Path(row["source_video"]) != Path(VIVU_SOURCE) for row in rows):
        raise ValueError("The reviewed frames must come from the original VIVU video.")
    frame_indices = [row["frame_idx"] for row in rows]
    if len(frame_indices) != len(set(frame_indices)):
        raise ValueError("VIVU test manifest contains repeated frame indices.")
    timestamps, frames = bundle["timestamps"], bundle["frames"]
    if len(timestamps) != len(frames):
        raise ValueError("Prediction frames and timestamps have different lengths.")

    truth: list[TrackBoxes] = []
    predictions: list[TrackBoxes] = []
    blockers = []
    unknown_boxes = unknown_frames = removed_predictions = 0
    for row in rows:
        index = row["frame_idx"]
        if index < 0 or index >= len(frames) or not math.isclose(timestamps[index], row["timestamp_s"], abs_tol=0.001):
            raise ValueError(f"Prediction stream is missing or misaligned at VIVU frame {index}.")
        try:
            known, unknown = store.reviewed_vehicle_annotation(row)
            expected = {
                track_id: (box.x1, box.y1, box.x2, box.y2)
                for track_id, box in known.items()
            }
        except (OSError, KeyError, TypeError, ValueError) as exc:
            blockers.append({"frame_idx": index, "image": row["image"], "reason": str(exc)})
            continue
        predicted: TrackBoxes = {}
        for vehicle in frames[index]:
            if vehicle["cls"] in VIVU_VEHICLE_CLASSES or vehicle["cls"] == "suv":
                _add_box(predicted, vehicle["id"], tuple(vehicle["bbox"]))
        if unknown:
            unknown_boxes += len(unknown)
            unknown_frames += 1
            removed_predictions += _remove_predictions_matching_unknown(
                predicted, expected, [(box.x1, box.y1, box.x2, box.y2) for box in unknown]
            )
        truth.append(expected)
        predictions.append(predicted)

    ground_truth_counts = Counter(track_id for frame in truth for track_id in frame)
    repeated_tracks = sum(count >= 2 for count in ground_truth_counts.values())
    status = "evaluated"
    if not rows:
        status = "blocked_empty_test_window"
    elif blockers:
        status = "blocked_missing_reviewed_track_labels"
    elif not repeated_tracks:
        status = "blocked_no_repeated_ground_truth_tracks"
    tracking = bundle.get("tracking") or {}
    return {
        "status": status,
        "dataset_id": store.manifest.get("dataset_id"),
        "stream_id": bundle["stream_id"],
        "source_video": bundle["source"],
        "tracker": tracking.get("tracker"),
        "detector": tracking.get("detector"),
        "detector_checkpoint": tracking.get("detector_checkpoint"),
        "detector_imgsz": tracking.get("detector_imgsz"),
        "detector_confidence": tracking.get("detector_confidence"),
        "scope": {
            "implementation": "TrackEval",
            "split": "test",
            "manifest_tag": "vivu_collision_window",
            "matching": "vehicle_only_class_agnostic_bbox_iou",
            "unknown_identity_policy": "exclude_from_gt_and_suppress_one_prediction_per_box_at_iou_0_5_unless_matching_known_gt",
            "prediction_stage": "post_filter_3d_input",
            "target_frame_indices": frame_indices,
            "consecutive_source_frames": all(b == a + 1 for a, b in zip(frame_indices, frame_indices[1:])),
        },
        "coverage": {
            "required_frames": len(rows),
            "frames_ready_for_scoring": len(truth),
            "gt_vehicle_boxes_in_ready_frames": sum(ground_truth_counts.values()),
            "gt_vehicle_ids_seen_in_two_or_more_ready_frames": repeated_tracks,
            "unknown_identity_vehicle_boxes_in_ready_frames": unknown_boxes,
            "frames_with_unknown_identity_vehicle_boxes": unknown_frames,
            "predictions_suppressed_for_unknown_identity": removed_predictions,
        },
        "blockers": blockers,
        "metrics": _trackeval_metrics(truth, predictions) if status == "evaluated" else None,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    parser.add_argument("--stream-id", default=VIVU_STREAM)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    catalog = json.loads(args.catalog.read_text(encoding="utf-8"))
    report = evaluate_tracking(args.dataset, catalog[args.stream_id])
    atomic_write_json(args.output, report, indent=2)
    print(json.dumps({"status": report["status"], **report["coverage"], "metrics": report["metrics"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
