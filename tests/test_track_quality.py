"""Tests for normalized tracks, identity metrics, and gap handling."""

from __future__ import annotations

from pathlib import Path
import sys

import numpy as np


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.perception.track_schema import (
    bbox_iou,
    bbox_touches_border,
    count_id_switches,
    detector_baseline,
    filter_detection_rows,
    fragmentation_report,
    normalize_boxmot_rows,
    sanitize_track_observations,
    link_track_fragments,
    split_on_gaps,
    TrackObservation,
)
from src.perception.video_annotator import speed_badge
from src.perception.video_tracker import (
    COCO_TO_VN_CLASS,
    _build_boxmot_tracker,
    _build_monitoring_overlay_frames,
    vehicle_class_mapping,
)
from src.kinematics.piecewise_rts import stabilize_heading


def test_boxmot_rows_are_normalized_without_leaking_layout() -> None:
    rows = np.array([[10, 20, 40, 80, 7, 0.91, 2, 4]], dtype=np.float64)
    observations = normalize_boxmot_rows(rows, frame_idx=3, class_map={2: "car"})
    assert len(observations) == 1
    assert observations[0].track_id == 7
    assert observations[0].class_name == "car"
    assert observations[0].confidence == 0.91
    assert observations[0].bbox == (10.0, 20.0, 40.0, 80.0)


def test_detector_class_mapping_handles_coco_and_night_checkpoints() -> None:
    coco = {0: "person", 1: "bicycle", 2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}
    night = {0: "person", 1: "bicycle", 2: "car", 3: "motorcycle", 4: "bus", 5: "truck"}
    assert vehicle_class_mapping(coco) == COCO_TO_VN_CLASS
    assert vehicle_class_mapping(night) == {1: "motorcycle", 2: "car", 3: "motorcycle", 4: "bus", 5: "truck"}


def test_detection_filter_applies_roi_ignore_zone_and_class_agnostic_nms() -> None:
    rows = [
        [100, 100, 200, 220, 0.91, 2],
        [102, 102, 201, 221, 0.62, 7],
        [800, 20, 950, 190, 0.88, 5],
        [20, 20, 60, 60, 0.95, 2],
    ]
    road = [[0, 80], [960, 80], [960, 540], [0, 540]]
    ignore = [[[760, 0], [960, 0], [960, 240], [760, 240]]]
    kept, rejected = filter_detection_rows(rows, 960, 540, road_roi=road, ignore_rois=ignore)
    assert kept.shape == (1, 6)
    assert kept[0, 4] == 0.91
    assert {item["reason"] for item in rejected} == {"duplicate_iou", "inside_ignore_roi", "outside_road_roi"}
    assert bbox_iou((100, 100, 200, 220), (102, 102, 201, 221)) > 0.8
    assert bbox_touches_border((0, 100, 50, 200), 960, 540)


def test_long_gap_splits_before_derivatives() -> None:
    frames = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33]
    groups = split_on_gaps(frames, max_gap_frames=5)
    assert groups == [list(range(10)), list(range(10, 20))]
    for group in groups:
        assert all(frames[group[index]] - frames[group[index - 1]] <= 5 for index in range(1, len(group)))


def test_track_sanitizer_removes_static_edge_and_normalizes_class_history() -> None:
    static_rows = np.array(
        [[900, 20, 959, 190, 10, 0.30, 7, 0] for _ in range(12)],
        dtype=np.float64,
    )
    moving_rows = np.array(
        [[100 + frame * 5, 200, 180 + frame * 5, 300, 20, 0.80, 2 if frame < 7 else 7, 0] for frame in range(12)],
        dtype=np.float64,
    )
    tracks = {10: [], 20: []}
    for frame in range(12):
        tracks[10].extend(normalize_boxmot_rows(static_rows[frame:frame + 1], frame, {7: "truck"}))
        tracks[20].extend(normalize_boxmot_rows(moving_rows[frame:frame + 1], frame, {2: "car", 7: "truck"}))
    cleaned, report = sanitize_track_observations(tracks, 960, 540, border_margin=8)
    assert 10 not in cleaned
    assert {item.class_name for item in cleaned[20]} == {"car"}
    assert report["rejected_track_reasons"]["10"] == "static_edge_track"
    assert report["class_corrections"] == 5
    assert report["input_border_observation_rate"] == 0.5
    assert report["output_border_observation_rate"] == 0.0


def test_fragmentation_and_identity_switch_counts() -> None:
    report = fragmentation_report({1: [0, 1, 2, 12], 2: [0, 1, 2]})
    assert report["fragmented_tracks"] == 1
    assert report["longest_gap_frames"] == 9

    box = (0.0, 0.0, 20.0, 20.0)
    predictions = {0: [(10, box)], 1: [(11, box)]}
    truth = {0: [(1, box)], 1: [(1, box)]}
    assert count_id_switches(predictions, truth) == 1
    assert count_id_switches({0: [(10, box)], 1: [(10, box)]}, truth) == 0


def test_fragment_linker_joins_short_spatially_continuous_same_class_segments() -> None:
    first = TrackObservation(0, 10, (100.0, 100.0, 160.0, 180.0), "car", 0.8)
    first_next = TrackObservation(1, 10, (105.0, 100.0, 165.0, 180.0), "car", 0.8)
    second = TrackObservation(3, 20, (115.0, 100.0, 175.0, 180.0), "car", 0.7)

    linked, merges = link_track_fragments({10: [first, first_next], 20: [second]})

    assert len(linked) == 1
    assert len(linked[10]) == 3
    assert merges[0]["removed_id"] == 20


def test_track_sanitizer_drops_consecutive_frame_teleport() -> None:
    rows = np.array(
        [
            [100, 100, 160, 180, 30, 0.9, 2, 0],
            [105, 100, 165, 180, 30, 0.9, 2, 0],
            [800, 100, 860, 180, 30, 0.9, 2, 0],
        ],
        dtype=np.float64,
    )
    track = []
    for frame in range(3):
        track.extend(normalize_boxmot_rows(rows[frame:frame + 1], frame, {2: "car"}))

    cleaned, report = sanitize_track_observations({30: track}, 960, 540)

    assert [item.frame_idx for item in cleaned[30]] == [0, 1]
    assert report["motion_outlier_observations"] == 1


def test_cpu_baseline_does_not_claim_obb_or_target_gpu() -> None:
    baseline = detector_baseline("cpu")
    assert baseline["detector"] == "yolo11n"
    assert baseline["gpu_target_measured"] is False
    assert baseline["obb_trial"] == "deferred_until_cuda"


def test_tracker_factory_supports_benchmark_candidates() -> None:
    assert _build_boxmot_tracker("boosttrack", 0.1, 24, 3, {}).__class__.__name__ == "BoostTrack"
    assert _build_boxmot_tracker("bytetrack", 0.1, 24, 3, {}).__class__.__name__ == "ByteTrack"
    assert _build_boxmot_tracker("botsort", 0.1, 24, 3, {}).__class__.__name__ == "BotSort"


def test_missing_metric_speed_is_not_rendered_as_zero() -> None:
    assert "chưa hiệu chuẩn" in speed_badge({"id": 4, "cls_label": "Ô tô con", "speed_mps": None})
    assert "36 km/h" in speed_badge({"id": 4, "cls_label": "Ô tô con", "speed_mps": 10.0})


def test_short_confirmed_tracks_are_2d_monitoring_only() -> None:
    observations = {
        7: [
            (frame, "car", (10.0 + frame, 20.0, 40.0 + frame, 70.0), 0.75)
            for frame in range(4)
        ],
        8: [
            (frame, "truck", (100.0 + frame, 30.0, 160.0 + frame, 100.0), 0.85)
            for frame in range(12)
        ],
    }
    frames, report = _build_monitoring_overlay_frames(observations, frame_count=12, min_hits=3)

    short = next(vehicle for vehicle in frames[0] if vehicle["id"] == 7)
    long = next(vehicle for vehicle in frames[0] if vehicle["id"] == 8)
    assert short["monitoring_only"] is True
    assert short["speed_mps"] is None
    assert long["monitoring_only"] is False
    assert report["short_segment_count"] == 1
    assert report["used_for_risk_or_forensics"] is False
    assert report["included_in_3d"] is False


def run_track_quality_tests() -> None:
    test_boxmot_rows_are_normalized_without_leaking_layout()
    test_detection_filter_applies_roi_ignore_zone_and_class_agnostic_nms()
    test_track_sanitizer_removes_static_edge_and_normalizes_class_history()
    test_long_gap_splits_before_derivatives()
    test_fragmentation_and_identity_switch_counts()
    test_cpu_baseline_does_not_claim_obb_or_target_gpu()
    test_tracker_factory_supports_benchmark_candidates()
    test_missing_metric_speed_is_not_rendered_as_zero()
    test_low_speed_heading_holds_and_angle_wrap_stays_stable()


def test_low_speed_heading_holds_and_angle_wrap_stays_stable() -> None:
    velocity_heading = np.array([3.12, -3.12, 2.4, -2.1, 1.8])
    speed = np.array([3.0, 3.0, 0.2, 0.1, 0.0])
    heading = stabilize_heading(velocity_heading, speed, dt=0.1)
    assert abs(heading[1] - heading[0]) < 0.2
    assert np.allclose(heading[2:], heading[1])


if __name__ == "__main__":
    run_track_quality_tests()
    print("TRACK QUALITY TESTS PASSED")
