"""CADP Stage-1 coverage aggregation must stay honest and fast on tiny fixtures."""

from __future__ import annotations

from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.evaluation.cadp_coverage import (
    TRAFFIC_CAMERA_TYPE,
    compute_cadp_label_coverage,
    segment_duration_seconds,
)
from src.evaluation.dataset_registry import evaluation_datasets


MINI_ANNOTATIONS = {
    "clip_a.mp4": [
        {
            "type": TRAFFIC_CAMERA_TYPE,
            "keyframes": [
                {"frame": 0.0, "state": "Start"},
                {"frame": 10.5, "state": "End"},
            ],
        },
        {
            "type": TRAFFIC_CAMERA_TYPE,
            "keyframes": [
                {"frame": 1.0, "state": "Start"},
                {"frame": 4.0, "state": "End"},
            ],
        },
    ],
    "clip_b.mp4": [
        {
            "type": "Other view",
            "keyframes": [
                {"frame": 0.0, "state": "Start"},
                {"frame": 2.0, "state": "End"},
            ],
        }
    ],
    "empty.mp4": [],
    "incomplete.mp4": [
        {
            "type": TRAFFIC_CAMERA_TYPE,
            "keyframes": [{"frame": 3.0, "state": "Start"}],
        }
    ],
}


def test_segment_duration_from_keyframes() -> None:
    assert segment_duration_seconds(MINI_ANNOTATIONS["clip_a.mp4"][0]) == 10.5
    assert segment_duration_seconds(MINI_ANNOTATIONS["incomplete.mp4"][0]) is None


def test_compute_cadp_label_coverage_on_mini_dict() -> None:
    coverage = compute_cadp_label_coverage(MINI_ANNOTATIONS)
    assert coverage["metric_scope"] == "label_coverage_only"
    assert coverage["boxes_present"] is False
    assert "precision_recall_on_cadp_boxes" in coverage["claims_not_made"]
    assert "ade_fde_on_cadp" in coverage["claims_not_made"]
    assert coverage["video_keys_in_json"] == 4
    assert coverage["annotated_videos"] == 3
    assert coverage["videos_with_traffic_camera_segments"] == 2
    assert coverage["total_segments"] == 4
    assert coverage["traffic_camera_segments"] == 3
    assert coverage["segment_type_counts"][TRAFFIC_CAMERA_TYPE] == 3
    assert coverage["segment_type_counts"]["Other view"] == 1
    assert coverage["segments_with_duration"] == 3
    assert coverage["segments_missing_duration"] == 1
    assert coverage["segment_duration_seconds"]["n"] == 3
    assert coverage["segment_duration_seconds"]["mean"] == 5.167
    assert coverage["segment_duration_seconds"]["min"] == 2.0
    assert coverage["segment_duration_seconds"]["max"] == 10.5


def test_registry_points_at_coverage_artifact() -> None:
    international = next(
        item for item in evaluation_datasets() if item["dataset_id"] == "international_labeled"
    )
    assert international["status"] == "partial"
    assert international["coverage"] == "data/runs/cadp_label_coverage.json"
    assert "CADP" in international["present_sources"]
    assert "TUMTraf-Accid3nD" in international["present_sources"]
    assert "no CADP box Precision/Recall or ADE/FDE" in international["limits"]
    assert international.get("tumtraf_sequence_detection") == "data/runs/tumtraf_sequence_detection.json"
    assert international.get("tumtraf_train1_detection") == "data/runs/tumtraf_train1_detection.json"
    assert international.get("tumtraf_train2_detection") == "data/runs/tumtraf_train2_detection.json"
    assert international.get("tumtraf_trains_present_detection") == "data/runs/tumtraf_trains_present_detection.json"
    assert "tumtraf_sequence_detection" in international["limits"] or "sequence" in international["limits"].lower()
    assert "tumtraf_train1_detection" in international["limits"] or "--all-train1" in international["limits"]
    assert "tumtraf_train2_detection" in international["limits"] or "--all-train2" in international["limits"]
    assert "tumtraf_trains_present_detection" in international["limits"]


def run_cadp_coverage_tests() -> None:
    test_segment_duration_from_keyframes()
    test_compute_cadp_label_coverage_on_mini_dict()
    test_registry_points_at_coverage_artifact()


if __name__ == "__main__":
    run_cadp_coverage_tests()
    print("CADP COVERAGE TESTS PASSED")
