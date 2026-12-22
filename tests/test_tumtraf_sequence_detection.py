"""Smoke test for Accid3nD sequence streaming eval (tiny max_frames)."""

from __future__ import annotations

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.evaluation.dataset_registry import evaluation_datasets
from src.evaluation.tumtraf_sequence_detection import (
    EXPECTED_TRAIN_BYTES,
    ZIP_PATH,
    aggregate_train_reports,
    assert_train_zip_ready,
    evaluate_sequence_from_zip,
    evaluate_train_all_cameras,
    list_label_prefixes,
    train_zip_path,
)
import pytest


def test_sequence_eval_runs_two_frames_when_zip_present() -> None:
    if not ZIP_PATH.is_file():
        return
    report = evaluate_sequence_from_zip(max_frames=2)
    assert report["frames_evaluated"] >= 1
    assert "vehicle_class_agnostic_iou" in report
    assert "full_accid3nd_all_trains_eval" in report["claims_not_made"]


def test_train1_label_prefixes_when_zip_present() -> None:
    if not ZIP_PATH.is_file():
        return
    prefixes = list_label_prefixes()
    assert len(prefixes) >= 1
    assert any("labels" in p and "camera" in p for p in prefixes)


def test_registry_points_at_sequence_and_train1_artifacts() -> None:
    international = next(
        item for item in evaluation_datasets() if item["dataset_id"] == "international_labeled"
    )
    assert international.get("tumtraf_sequence_detection") == "data/runs/tumtraf_sequence_detection.json"
    assert international.get("tumtraf_train1_detection") == "data/runs/tumtraf_train1_detection.json"
    assert international.get("tumtraf_train2_detection") == "data/runs/tumtraf_train2_detection.json"
    assert "tumtraf_train1_detection" in international["limits"] or "--all-train1" in international["limits"]
    assert "--all-train2" in international["limits"] or "tumtraf_train2_detection" in international["limits"]


def test_incomplete_train2_zip_refuses_eval() -> None:
    path = train_zip_path(2)
    if not path.is_file():
        return
    control = path.with_suffix(path.suffix + ".aria2")
    if path.stat().st_size == EXPECTED_TRAIN_BYTES[2] and not control.is_file():
        return
    with pytest.raises(ValueError, match="downloading|incomplete"):
        assert_train_zip_ready(2)


def test_aggregate_train_reports_micro_avg() -> None:
    a = {
        "train_split": 1,
        "frames_evaluated": 10,
        "gt_objects_total": 5,
        "sequences": [{"x": 1}],
        "vehicle_class_agnostic_iou": {"tp": 1, "fp": 1, "fn": 1, "f1": 0.5},
        "class_aware_iou": {"tp": 1, "fp": 0, "fn": 0, "f1": 1.0},
    }
    b = {
        "train_split": 2,
        "frames_evaluated": 20,
        "gt_objects_total": 7,
        "sequences": [{"x": 1}, {"x": 2}],
        "vehicle_class_agnostic_iou": {"tp": 3, "fp": 1, "fn": 1, "f1": 0.75},
        "class_aware_iou": {"tp": 2, "fp": 1, "fn": 1, "f1": 0.67},
    }
    agg = aggregate_train_reports([a, b])
    assert agg["frames_evaluated"] == 30
    assert agg["trains_included"] == [1, 2]
    assert agg["vehicle_class_agnostic_iou"]["tp"] == 4
