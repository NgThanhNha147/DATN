"""Normalized tracking observations and quality metrics.

BoxMOT row layout stays inside this adapter. Downstream kinematics only sees
track identifiers, classes, and boxes.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, Mapping, Sequence


MAX_TRACK_GAP_FRAMES = 5
MIN_DERIVATIVE_FRAMES = 10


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
    return {
        "detector": "yolo11n",
        "tracker": "boosttrack",
        "schema": "normalized_track_v1",
        "device": device_type,
        "gpu_target_measured": cuda,
        "obb_trial": "pending_cuda_comparison" if cuda else "deferred_until_cuda",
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
