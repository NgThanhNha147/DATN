"""Tests for normalized tracks, identity metrics, and gap handling."""

from __future__ import annotations

from pathlib import Path
import sys

import numpy as np


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.perception.track_schema import (
    count_id_switches,
    detector_baseline,
    fragmentation_report,
    normalize_boxmot_rows,
    split_on_gaps,
)
from src.perception.video_annotator import speed_badge


def test_boxmot_rows_are_normalized_without_leaking_layout() -> None:
    rows = np.array([[10, 20, 40, 80, 7, 0.91, 2, 4]], dtype=np.float64)
    observations = normalize_boxmot_rows(rows, frame_idx=3, class_map={2: "car"})
    assert len(observations) == 1
    assert observations[0].track_id == 7
    assert observations[0].class_name == "car"
    assert observations[0].confidence == 0.91
    assert observations[0].bbox == (10.0, 20.0, 40.0, 80.0)


def test_long_gap_splits_before_derivatives() -> None:
    frames = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33]
    groups = split_on_gaps(frames, max_gap_frames=5)
    assert groups == [list(range(10)), list(range(10, 20))]
    for group in groups:
        assert all(frames[group[index]] - frames[group[index - 1]] <= 5 for index in range(1, len(group)))


def test_fragmentation_and_identity_switch_counts() -> None:
    report = fragmentation_report({1: [0, 1, 2, 12], 2: [0, 1, 2]})
    assert report["fragmented_tracks"] == 1
    assert report["longest_gap_frames"] == 9

    box = (0.0, 0.0, 20.0, 20.0)
    predictions = {0: [(10, box)], 1: [(11, box)]}
    truth = {0: [(1, box)], 1: [(1, box)]}
    assert count_id_switches(predictions, truth) == 1
    assert count_id_switches({0: [(10, box)], 1: [(10, box)]}, truth) == 0


def test_cpu_baseline_does_not_claim_obb_or_target_gpu() -> None:
    baseline = detector_baseline("cpu")
    assert baseline["detector"] == "yolo11n"
    assert baseline["gpu_target_measured"] is False
    assert baseline["obb_trial"] == "deferred_until_cuda"


def test_missing_metric_speed_is_not_rendered_as_zero() -> None:
    assert "chưa hiệu chuẩn" in speed_badge({"id": 4, "cls_label": "Ô tô con", "speed_mps": None})
    assert "36 km/h" in speed_badge({"id": 4, "cls_label": "Ô tô con", "speed_mps": 10.0})


def run_track_quality_tests() -> None:
    test_boxmot_rows_are_normalized_without_leaking_layout()
    test_long_gap_splits_before_derivatives()
    test_fragmentation_and_identity_switch_counts()
    test_cpu_baseline_does_not_claim_obb_or_target_gpu()
    test_missing_metric_speed_is_not_rendered_as_zero()


if __name__ == "__main__":
    run_track_quality_tests()
    print("TRACK QUALITY TESTS PASSED")
