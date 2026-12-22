"""Smoke tests for Accid3nD MOT ID-switch sample helper (no GPU required)."""

from __future__ import annotations

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.evaluation.tumtraf_id_switch_sample import (
    DEFAULT_CAMERA,
    DEFAULT_IMAGE_ROOT,
    DEFAULT_LABEL_ROOT,
    compute_mot_metrics,
    list_camera_pairs,
    load_openlabel_tracked_vehicle_boxes,
)
import cv2


def test_camera_pairs_and_tracked_gt_boxes() -> None:
    pairs = list_camera_pairs(DEFAULT_LABEL_ROOT, DEFAULT_IMAGE_ROOT, DEFAULT_CAMERA)
    assert len(pairs) >= 8
    label_path, image_path = pairs[0]
    frame = cv2.imread(str(image_path))
    assert frame is not None
    height, width = frame.shape[:2]
    tracked, mode = load_openlabel_tracked_vehicle_boxes(label_path, width, height)
    assert mode != "empty"
    assert tracked
    assert all(isinstance(tid, int) and len(box) == 4 for tid, box in tracked)


def test_mot_metrics_penalize_identity_switch() -> None:
    box = (0.0, 0.0, 20.0, 20.0)
    truth = {0: [(1, box)], 1: [(1, box)]}
    stable = compute_mot_metrics({0: [(10, box)], 1: [(10, box)]}, truth)
    switched = compute_mot_metrics({0: [(10, box)], 1: [(11, box)]}, truth)
    assert stable["idf1_iou_0_5"] == 1.0
    assert stable["hota"] == 1.0
    assert switched["idf1_iou_0_5"] == 0.5
    assert switched["mota_iou_0_5"] == 0.5


if __name__ == "__main__":
    test_camera_pairs_and_tracked_gt_boxes()
    test_mot_metrics_penalize_identity_switch()
    print("TUMTRAF ID SWITCH SAMPLE TESTS PASSED")
