"""Locate missed vehicle boxes across the VIVU pipeline on reviewed frames."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from scipy.optimize import linear_sum_assignment

from src.annotation_tool import AnnotationStore
from src.perception.track_schema import bbox_iou


STAGES = ("detector", "tracker_input", "tracker_output", "quality_filtered_tracks", "viewer_3d_input")
IOU_MIN = 0.5
ImageBox = tuple[float, float, float, float]


def load_reviewed_vivu_frames(dataset_root: Path, source_video: str, image_size: tuple[int, int]) -> dict:
    store = AnnotationStore(dataset_root, tracking_review=True)
    if tuple(store.manifest["target_size"]) != image_size:
        raise ValueError("Annotation coordinates do not match the tracking image size.")
    reviewed = {}
    pending = []
    for row in store.images:
        if Path(row["source_video"]) != Path(source_video):
            raise ValueError("VIVU review frames refer to a different video.")
        index = row["frame_idx"]
        try:
            tracks, unknown = store.reviewed_vehicle_annotation(row)
        except (OSError, KeyError, TypeError, ValueError):
            pending.append(index)
            continue
        reviewed[index] = {
            "timestamp_s": row["timestamp_s"],
            "boxes": [(box.x1, box.y1, box.x2, box.y2) for box in (*tracks.values(), *unknown)],
        }
    return {"reviewed": reviewed, "pending": pending}


def _match_boxes(truth: list[ImageBox], boxes: list[ImageBox]) -> set[int]:
    if not truth or not boxes:
        return set()
    ious = np.array([[bbox_iou(reference, prediction) for prediction in boxes] for reference in truth])
    allowed = ious >= IOU_MIN
    costs = np.where(allowed, 1.0 - ious, len(truth) + 1.0)
    rows, columns = linear_sum_assignment(costs)
    return {int(row) for row, column in zip(rows, columns, strict=True) if allowed[row, column]}


def summarize_vivu_stage_diagnostics(labels: dict, bundle: dict) -> dict:
    diagnostics = bundle.get("tracking_diagnostics") or {}
    reviewed = labels["reviewed"]
    totals = {stage: {"matched_boxes": 0, "unmatched_output_boxes": 0} for stage in STAGES}
    missing_in_3d = dict.fromkeys(STAGES, 0)
    frame_details = []
    for index, sample in reviewed.items():
        if index not in diagnostics or abs(sample["timestamp_s"] - bundle["timestamps"][index]) > 0.001:
            raise ValueError(f"Diagnostic output is missing or misaligned at frame {index}.")
        trace = diagnostics[index]
        truth = sample["boxes"]
        predictions = {stage: trace[stage] for stage in STAGES[:-1]}
        predictions["viewer_3d_input"] = [vehicle["bbox"] for vehicle in bundle["frames"][index]]
        matches = {stage: _match_boxes(truth, predictions[stage]) for stage in STAGES}
        for stage, matched in matches.items():
            totals[stage]["matched_boxes"] += len(matched)
            totals[stage]["unmatched_output_boxes"] += len(predictions[stage]) - len(matched)
        missed_boxes = []
        for box_index, box in enumerate(truth):
            if box_index in matches["viewer_3d_input"]:
                continue
            first_miss = next(stage for stage in STAGES if box_index not in matches[stage])
            missing_in_3d[first_miss] += 1
            missed_boxes.append({"reference_bbox": box, "first_unmatched_stage": first_miss})
        frame_details.append({
            "frame_idx": index,
            "timestamp_s": sample["timestamp_s"],
            "reviewed_vehicle_boxes": len(truth),
            "matched_boxes_by_stage": {stage: len(matched) for stage, matched in matches.items()},
            "vehicles_missing_in_3d": missed_boxes,
            "pretracker_rejections": trace["pretracker_rejections"],
        })
    return {
        "status": "diagnostic" if reviewed else "blocked_missing_reviewed_track_labels",
        "scope": "Reviewed VIVU tracking frames. Box matching is class agnostic, uses IoU, and includes visible vehicles reviewed with an unknown ID. This is a stage diagnostic.",
        "iou_min": IOU_MIN,
        "reviewed_frames": len(reviewed),
        "reviewed_vehicle_boxes": sum(row["reviewed_vehicle_boxes"] for row in frame_details),
        "pending_frame_indices": labels["pending"],
        "stages": totals if reviewed else None,
        "first_unmatched_stage_for_boxes_missing_in_3d": missing_in_3d if reviewed else None,
        "frames": frame_details,
    }
