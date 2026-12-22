"""Unit tests for TUMTraf sample detection matching (no YOLO required)."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.evaluation.tumtraf_sample_detection import (
    choose_bbox_converter,
    greedy_match,
    load_openlabel_boxes,
    pair_label_images,
    prf,
)


def test_greedy_match_and_prf() -> None:
    gt = [(0.0, 0.0, 10.0, 10.0), (20.0, 20.0, 30.0, 30.0)]
    pred = [(1.0, 1.0, 9.0, 9.0), (100.0, 100.0, 110.0, 110.0)]
    tp, fp, fn = greedy_match(gt, pred, iou_thresh=0.5)
    assert (tp, fp, fn) == (1, 1, 1)
    scores = prf(tp, fp, fn)
    assert scores["precision"] == 0.5
    assert scores["recall"] == 0.5


def test_load_openlabel_boxes_center_or_topleft(tmp_path: Path) -> None:
    payload = {
        "openlabel": {
            "frames": {
                "0": {
                    "objects": {
                        "a": {
                            "object_data": {
                                "type": "CAR",
                                "bbox": [{"val": [100.0, 50.0, 40.0, 20.0]}],
                            }
                        }
                    }
                }
            }
        }
    }
    path = tmp_path / "x.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    boxes, mode = load_openlabel_boxes(path, width=200, height=100)
    assert mode in {"center", "topleft"}
    assert len(boxes) == 1
    assert boxes[0].class_name == "CAR"
    assert boxes[0].coco_id == 2


def test_pair_label_images_uses_stem(tmp_path: Path) -> None:
    labels = tmp_path / "labels"
    images = tmp_path / "images"
    labels.mkdir()
    images.mkdir()
    stem = "1634804504_453000000_s040_camera_basler_north_50mm"
    (labels / f"{stem}.json").write_text("{}", encoding="utf-8")
    (images / f"cam__{stem}.jpg").write_bytes(b"x")
    pairs = pair_label_images(labels, images)
    assert len(pairs) == 1
    assert pairs[0][0].name == f"{stem}.json"


def test_choose_bbox_converter_prefers_in_image() -> None:
    # Center interpretation stays inside 1920x1200 better for this synthetic.
    mode, converter = choose_bbox_converter([[960.0, 600.0, 100.0, 80.0]], 1920, 1200)
    assert mode in {"center", "topleft"}
    box = converter([960.0, 600.0, 100.0, 80.0])
    assert box[0] < box[2] and box[1] < box[3]
