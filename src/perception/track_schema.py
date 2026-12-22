"""Normalized tracking observations and quality metrics.

BoxMOT row layout stays inside this adapter. Downstream kinematics only sees
track identifiers, classes, and boxes.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Dict, Iterable, Mapping, Sequence

import numpy as np


MAX_TRACK_GAP_FRAMES = 5
MIN_DERIVATIVE_FRAMES = 10


def bbox_iou(
    first: tuple[float, float, float, float],
    second: tuple[float, float, float, float],
) -> float:
    """Return IoU for xyxy boxes without depending on a detector library."""
    left = max(float(first[0]), float(second[0]))
    top = max(float(first[1]), float(second[1]))
    right = min(float(first[2]), float(second[2]))
    bottom = min(float(first[3]), float(second[3]))
    intersection = max(0.0, right - left) * max(0.0, bottom - top)
    if intersection <= 0.0:
        return 0.0
    first_area = max(0.0, float(first[2]) - float(first[0])) * max(0.0, float(first[3]) - float(first[1]))
    second_area = max(0.0, float(second[2]) - float(second[0])) * max(0.0, float(second[3]) - float(second[1]))
    union = first_area + second_area - intersection
    return intersection / union if union > 0.0 else 0.0


def bbox_touches_border(
    bbox: tuple[float, float, float, float],
    image_width: int,
    image_height: int,
    margin: float = 8.0,
) -> bool:
    x1, y1, x2, y2 = (float(value) for value in bbox)
    return x1 <= margin or y1 <= margin or x2 >= image_width - margin or y2 >= image_height - margin


def point_in_polygon(point: tuple[float, float], polygon: Sequence[Sequence[float]] | None) -> bool:
    """Small ray-cast helper; polygon coordinates are in resized image pixels."""
    if not polygon or len(polygon) < 3:
        return True
    x, y = float(point[0]), float(point[1])
    inside = False
    previous = polygon[-1]
    for current in polygon:
        x1, y1 = float(previous[0]), float(previous[1])
        x2, y2 = float(current[0]), float(current[1])
        crosses = (y1 > y) != (y2 > y)
        if crosses:
            x_at_y = (x2 - x1) * (y - y1) / ((y2 - y1) or 1e-12) + x1
            if x < x_at_y:
                inside = not inside
        previous = current
    return inside


def filter_detection_rows(
    rows: Sequence[Sequence[float]],
    image_width: int,
    image_height: int,
    road_roi: Sequence[Sequence[float]] | None = None,
    ignore_rois: Sequence[Sequence[Sequence[float]]] | None = None,
    border_margin: float = 8.0,
    allow_border_grace: bool = True,
    duplicate_iou: float = 0.80,
) -> tuple[np.ndarray, list[dict]]:
    """Filter detector xyxy/conf/class rows before they reach the tracker.

    The detector may still return a vehicle at the image boundary when it is
    genuinely entering the scene. ``allow_border_grace`` keeps the highest
    confidence boundary box while removing duplicate/static candidates.
    """
    if not rows:
        return np.empty((0, 6), dtype=np.float64), []
    candidates: list[tuple[list[float], dict]] = []
    rejected: list[dict] = []
    for index, row in enumerate(rows):
        values = [float(value) for value in row]
        if len(values) < 6:
            rejected.append({"index": index, "reason": "invalid_row"})
            continue
        box = tuple(values[:4])
        foot = ((box[0] + box[2]) * 0.5, box[3])
        reason = None
        if not point_in_polygon(foot, road_roi):
            reason = "outside_road_roi"
        elif any(point_in_polygon(foot, polygon) for polygon in (ignore_rois or [])):
            reason = "inside_ignore_roi"
        if reason:
            rejected.append({"index": index, "reason": reason, "bbox": list(box)})
            continue
        boundary = bbox_touches_border(box, image_width, image_height, border_margin)
        candidates.append((values[:6], {"index": index, "bbox": list(box), "border_touch": boundary}))

    # Confidence-ordered, class-agnostic NMS prevents bus/truck/car duplicates.
    candidates.sort(key=lambda item: item[0][4], reverse=True)
    kept: list[tuple[list[float], dict]] = []
    for values, meta in candidates:
        duplicate = next((kept_meta for kept_values, kept_meta in kept if bbox_iou(tuple(values[:4]), tuple(kept_values[:4])) >= duplicate_iou), None)
        if duplicate is not None:
            rejected.append({"index": meta["index"], "reason": "duplicate_iou", "bbox": meta["bbox"], "duplicate_of": duplicate["index"]})
            continue
        kept.append((values, meta))

    # Preserve one best boundary candidate only when it is the only candidate;
    # a boundary duplicate should not create a second track.
    if not allow_border_grace:
        boundary_kept = [(values, meta) for values, meta in kept if meta["border_touch"]]
        for values, meta in boundary_kept:
            kept.remove((values, meta))
            rejected.append({"index": meta["index"], "reason": "border_touch", "bbox": meta["bbox"]})

    output = (
        np.asarray([values for values, _ in kept], dtype=np.float64)
        if kept
        else np.empty((0, 6), dtype=np.float64)
    )
    return output, rejected


def sanitize_track_observations(
    observations_by_track: Mapping[int, Sequence[TrackObservation]],
    image_width: int,
    image_height: int,
    border_margin: float = 8.0,
    static_edge_min_observations: int = 12,
    static_edge_max_center_span_px: float = 20.0,
    duplicate_iou: float = 0.80,
    duplicate_overlap_ratio: float = 0.60,
    stitch_fragments: bool = False,
) -> tuple[dict[int, list[TrackObservation]], dict]:
    """Normalize class history and reject static-edge or duplicate tracks."""
    input_border_observations = sum(
        bbox_touches_border(item.bbox, image_width, image_height, border_margin)
        for observations in observations_by_track.values()
        for item in observations
    )
    input_observations = sum(len(observations) for observations in observations_by_track.values())
    normalized: dict[int, list[TrackObservation]] = {}
    class_corrections = 0
    motion_outlier_observations = 0
    rejected_reasons: dict[int, str] = {}
    for track_id, observations in observations_by_track.items():
        ordered = sorted(observations, key=lambda item: item.frame_idx)
        if not ordered:
            continue
        counts: dict[str, int] = {}
        for observation in ordered:
            counts[observation.class_name] = counts.get(observation.class_name, 0) + 1
        majority_class = max(counts, key=counts.get)
        corrected = []
        for observation in ordered:
            if observation.class_name != majority_class:
                class_corrections += 1
            corrected.append(replace(observation, class_name=majority_class))

        corrected, outlier_count = _drop_motion_outliers(corrected)
        motion_outlier_observations += outlier_count
        if not corrected:
            rejected_reasons[int(track_id)] = "motion_outlier_track"
            continue

        border_ratio = sum(
            bbox_touches_border(observation.bbox, image_width, image_height, border_margin)
            for observation in corrected
        ) / len(corrected)
        centers = np.asarray(
            [[(item.bbox[0] + item.bbox[2]) * 0.5, (item.bbox[1] + item.bbox[3]) * 0.5] for item in corrected],
            dtype=np.float64,
        )
        center_span = float(np.max(np.ptp(centers, axis=0))) if len(centers) else 0.0
        if (
            len(corrected) >= static_edge_min_observations
            and border_ratio >= 0.75
            and center_span <= static_edge_max_center_span_px
        ):
            rejected_reasons[int(track_id)] = "static_edge_track"
            continue
        normalized[int(track_id)] = corrected

    frame_map: dict[int, list[TrackObservation]] = {}
    for observations in normalized.values():
        for observation in observations:
            frame_map.setdefault(observation.frame_idx, []).append(observation)
    common_counts: dict[tuple[int, int], int] = {}
    overlap_counts: dict[tuple[int, int], int] = {}
    for frame_observations in frame_map.values():
        for first_index in range(len(frame_observations)):
            for second_index in range(first_index + 1, len(frame_observations)):
                first = frame_observations[first_index]
                second = frame_observations[second_index]
                pair = tuple(sorted((first.track_id, second.track_id)))
                common_counts[pair] = common_counts.get(pair, 0) + 1
                if bbox_iou(first.bbox, second.bbox) >= duplicate_iou:
                    overlap_counts[pair] = overlap_counts.get(pair, 0) + 1

    duplicate_pairs = []
    for pair, common in common_counts.items():
        overlap = overlap_counts.get(pair, 0)
        if overlap < 3 or overlap / common < duplicate_overlap_ratio:
            continue
        first_id, second_id = pair
        if first_id not in normalized or second_id not in normalized:
            continue
        first_score = _track_strength(normalized[first_id])
        second_score = _track_strength(normalized[second_id])
        rejected_id = second_id if first_score >= second_score else first_id
        rejected_reasons[rejected_id] = f"duplicate_track:{first_id}/{second_id}"
        normalized.pop(rejected_id, None)
        duplicate_pairs.append({"pair": [first_id, second_id], "overlap_frames": overlap, "common_frames": common})

    fragment_merges: list[dict] = []
    if stitch_fragments:
        normalized, fragment_merges = link_track_fragments(normalized)

    output_border_observations = sum(
        bbox_touches_border(item.bbox, image_width, image_height, border_margin)
        for observations in normalized.values()
        for item in observations
    )
    output_observations = sum(len(observations) for observations in normalized.values())
    return normalized, {
        "input_track_count": len(observations_by_track),
        "output_track_count": len(normalized),
        "input_observation_count": input_observations,
        "output_observation_count": output_observations,
        "input_border_observation_rate": round(input_border_observations / input_observations, 4) if input_observations else 0.0,
        "output_border_observation_rate": round(output_border_observations / output_observations, 4) if output_observations else 0.0,
        "rejected_track_ids": sorted(rejected_reasons),
        "rejected_track_reasons": {str(key): value for key, value in sorted(rejected_reasons.items())},
        "class_corrections": class_corrections,
        "motion_outlier_observations": motion_outlier_observations,
        "duplicate_pairs": duplicate_pairs,
        "fragment_merges": fragment_merges,
    }


def _drop_motion_outliers(observations: Sequence[TrackObservation]) -> tuple[list[TrackObservation], int]:
    """Drop consecutive-frame teleports while preserving normal fast motion."""
    if not observations:
        return [], 0
    accepted = [observations[0]]
    rejected = 0
    for observation in observations[1:]:
        previous = accepted[-1]
        frame_gap = max(1, observation.frame_idx - previous.frame_idx)
        previous_center = np.asarray(
            [(previous.bbox[0] + previous.bbox[2]) * 0.5, (previous.bbox[1] + previous.bbox[3]) * 0.5],
            dtype=np.float64,
        )
        current_center = np.asarray(
            [(observation.bbox[0] + observation.bbox[2]) * 0.5, (observation.bbox[1] + observation.bbox[3]) * 0.5],
            dtype=np.float64,
        )
        previous_diag = float(np.hypot(previous.bbox[2] - previous.bbox[0], previous.bbox[3] - previous.bbox[1]))
        current_diag = float(np.hypot(observation.bbox[2] - observation.bbox[0], observation.bbox[3] - observation.bbox[1]))
        allowed_jump = max(60.0, 2.5 * max(previous_diag, current_diag)) * frame_gap
        if frame_gap <= MAX_TRACK_GAP_FRAMES and float(np.linalg.norm(current_center - previous_center)) > allowed_jump:
            rejected += 1
            continue
        accepted.append(observation)
    return accepted, rejected


def _track_strength(observations: Sequence[TrackObservation]) -> tuple[float, int]:
    confidences = [item.confidence for item in observations if item.confidence is not None]
    mean_confidence = float(np.mean(confidences)) if confidences else 0.0
    return mean_confidence, len(observations)


def link_track_fragments(
    observations_by_track: Mapping[int, Sequence[TrackObservation]],
    max_gap_frames: int = 3,
    max_size_ratio: float = 1.8,
) -> tuple[dict[int, list[TrackObservation]], list[dict]]:
    """Join only short, spatially continuous same-class track fragments.

    This is deliberately conservative. It never joins overlapping frame ranges,
    different majority classes, or fragments separated by a large gap.
    """
    tracks = {
        int(track_id): sorted(list(observations), key=lambda item: item.frame_idx)
        for track_id, observations in observations_by_track.items()
        if observations
    }
    merges: list[dict] = []
    while True:
        candidates: list[tuple[float, int, int, int, float]] = []
        ids = sorted(tracks)
        for first_index, first_id in enumerate(ids):
            first = tracks[first_id]
            first_last = first[-1]
            first_class = _majority_track_class(first)
            for second_id in ids[first_index + 1:]:
                second = tracks[second_id]
                second_first = second[0]
                second_class = _majority_track_class(second)
                if first_class != second_class:
                    continue
                if first_last.frame_idx < second_first.frame_idx:
                    left_id, left, right_id, right = first_id, first, second_id, second
                elif second[-1].frame_idx < first[0].frame_idx:
                    left_id, left, right_id, right = second_id, second, first_id, first
                else:
                    continue
                gap = right[0].frame_idx - left[-1].frame_idx - 1
                if gap < 0 or gap > max_gap_frames:
                    continue
                left_box = left[-1].bbox
                right_box = right[0].bbox
                left_center = np.asarray([(left_box[0] + left_box[2]) * 0.5, (left_box[1] + left_box[3]) * 0.5])
                right_center = np.asarray([(right_box[0] + right_box[2]) * 0.5, (right_box[1] + right_box[3]) * 0.5])
                left_diag = float(np.hypot(left_box[2] - left_box[0], left_box[3] - left_box[1]))
                right_diag = float(np.hypot(right_box[2] - right_box[0], right_box[3] - right_box[1]))
                size_ratio = max(left_diag, right_diag) / max(1.0, min(left_diag, right_diag))
                if size_ratio > max_size_ratio:
                    continue
                allowed = max(60.0, 1.5 * max(left_diag, right_diag)) * (gap + 1)
                distance = float(np.linalg.norm(right_center - left_center))
                if distance > allowed:
                    continue
                candidates.append((distance / allowed + 0.1 * gap, left_id, right_id, gap, distance))
        if not candidates:
            break
        candidates.sort(key=lambda item: item[0])
        _, left_id, right_id, gap, distance = candidates[0]
        if left_id not in tracks or right_id not in tracks:
            continue
        left = tracks[left_id]
        right = tracks[right_id]
        canonical_id = left_id if _track_strength(left) >= _track_strength(right) else right_id
        merged = sorted(
            [replace(item, track_id=canonical_id) for item in left + right],
            key=lambda item: item.frame_idx,
        )
        tracks[canonical_id] = merged
        removed_id = right_id if canonical_id == left_id else left_id
        tracks.pop(removed_id, None)
        merges.append({"kept_id": canonical_id, "removed_id": removed_id, "gap_frames": gap, "center_distance_px": round(distance, 3)})
    return tracks, merges


def _majority_track_class(observations: Sequence[TrackObservation]) -> str:
    counts: dict[str, int] = {}
    for item in observations:
        counts[item.class_name] = counts.get(item.class_name, 0) + 1
    return max(counts, key=counts.get) if counts else "unknown"


@dataclass(frozen=True)
class TrackObservation:
    frame_idx: int
    track_id: int
    bbox: tuple[float, float, float, float]
    class_name: str
    confidence: float | None = None


def normalize_boxmot_rows(
    rows: Iterable[Sequence[float]] | None,
    frame_idx: int,
    class_map: Mapping[int, str],
) -> list[TrackObservation]:
    if rows is None:
        return []
    observations = []
    for row in rows:
        values = list(row)
        if len(values) < 5:
            continue
        class_code = int(values[6]) if len(values) > 6 else 2
        confidence = float(values[5]) if len(values) > 5 else None
        observations.append(
            TrackObservation(
                frame_idx=frame_idx,
                track_id=int(values[4]),
                bbox=(float(values[0]), float(values[1]), float(values[2]), float(values[3])),
                class_name=class_map.get(class_code, "car"),
                confidence=confidence,
            )
        )
    return observations


def split_on_gaps(
    frame_indices: Sequence[int],
    max_gap_frames: int = MAX_TRACK_GAP_FRAMES,
) -> list[list[int]]:
    """Return index groups whose successive frames are close enough to differentiate."""
    if len(frame_indices) == 0:
        return []
    groups = [[0]]
    for index in range(1, len(frame_indices)):
        if frame_indices[index] - frame_indices[index - 1] > max_gap_frames:
            groups.append([index])
        else:
            groups[-1].append(index)
    return groups


def fragmentation_report(
    frame_ids_by_track: Mapping[int, Sequence[int]],
    max_gap_frames: int = MAX_TRACK_GAP_FRAMES,
) -> dict:
    fragmented_tracks = 0
    longest_gap = 0
    for frames in frame_ids_by_track.values():
        ordered = sorted(int(frame) for frame in frames)
        gaps = 0
        for previous, current in zip(ordered, ordered[1:]):
            missing = current - previous - 1
            longest_gap = max(longest_gap, missing)
            if current - previous > max_gap_frames:
                gaps += 1
        if gaps:
            fragmented_tracks += 1
    return {
        "track_count": len(frame_ids_by_track),
        "fragmented_tracks": fragmented_tracks,
        "longest_gap_frames": longest_gap,
    }


def count_id_switches(
    predictions: Mapping[int, Sequence[tuple[int, tuple[float, float, float, float]]]],
    ground_truth: Mapping[int, Sequence[tuple[int, tuple[float, float, float, float]]]],
    iou_min: float = 0.5,
) -> int:
    """Count MOT-style identity changes when a ground-truth object changes matched track."""
    last_match: dict[int, int] = {}
    switches = 0
    for frame in sorted(set(predictions).intersection(ground_truth)):
        used: set[int] = set()
        for truth_id, truth_box in ground_truth[frame]:
            best_index = None
            best_track = None
            best_iou = iou_min
            for index, (track_id, box) in enumerate(predictions[frame]):
                if index in used:
                    continue
                overlap = _iou(truth_box, box)
                if overlap >= best_iou:
                    best_iou = overlap
                    best_index = index
                    best_track = track_id
            if best_index is None or best_track is None:
                continue
            used.add(best_index)
            previous = last_match.get(truth_id)
            if previous is not None and previous != best_track:
                switches += 1
            last_match[truth_id] = best_track
    return switches


def detector_baseline(device_type: str) -> dict:
    cuda = device_type == "cuda"
    obb_trial = "deferred_until_cuda"
    if cuda:
        # Prefer measured trial artifact when present.
        try:
            from pathlib import Path
            import json

            trial = Path(__file__).resolve().parents[2] / "data" / "runs" / "gtx1650_obb_trial.json"
            if trial.is_file():
                payload = json.loads(trial.read_text(encoding="utf-8"))
                obb_trial = str(payload.get("decision") or "pending_cuda_comparison")
            else:
                obb_trial = "pending_cuda_comparison"
        except Exception:
            obb_trial = "pending_cuda_comparison"
    return {
        "detector": "yolo11n",
        "tracker": "boosttrack",
        "schema": "normalized_track_v1",
        "device": device_type,
        "gpu_target_measured": cuda,
        "obb_trial": obb_trial,
    }


def _iou(
    first: tuple[float, float, float, float],
    second: tuple[float, float, float, float],
) -> float:
    left = max(first[0], second[0])
    top = max(first[1], second[1])
    right = min(first[2], second[2])
    bottom = min(first[3], second[3])
    intersection = max(0.0, right - left) * max(0.0, bottom - top)
    if intersection <= 0.0:
        return 0.0
    first_area = max(0.0, first[2] - first[0]) * max(0.0, first[3] - first[1])
    second_area = max(0.0, second[2] - second[0]) * max(0.0, second[3] - second[1])
    union = first_area + second_area - intersection
    if union <= 0.0:
        return 0.0
    return intersection / union
