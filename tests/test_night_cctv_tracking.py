from pathlib import Path
import json

import pytest

from scripts.evaluate_night_cctv_detection import VIVU_SOURCE, VIVU_SOURCE_KEY
from scripts.evaluate_night_cctv_tracking import evaluate_tracking
from src.annotation_tool import AnnotationStore, Box


@pytest.fixture
def tracking_sample(tmp_path: Path) -> tuple[Path, dict]:
    images = [
        {
            "image": f"images/test/{index}.jpg",
            "label": f"labels/test/{index}.txt",
            "split": "test",
            "source_key": VIVU_SOURCE_KEY,
            "source_video": VIVU_SOURCE,
            "tags": ["vivu_collision_window"],
            "frame_idx": index,
            "timestamp_s": index / 30,
            "annotation_status": "pending",
        }
        for index in range(3)
    ]
    document = {"target_size": [960, 540], "images": images, "classes": ["person", "car"]}
    (tmp_path / "manifest.json").write_text(json.dumps(document), encoding="utf-8")
    store = AnnotationStore(tmp_path)
    for row in store.images:
        boxes = [Box(1, 10, 10, 30, 30, 17)] if row["frame_idx"] < 2 else []
        store.save_frame(row, boxes, 960, 540)
    bundle = {
        "source": VIVU_SOURCE,
        "stream_id": "vivu-test",
        "timestamps": [row["timestamp_s"] for row in images],
        "frames": [[{"cls": "car", "id": 61, "bbox": [10, 10, 30, 30]}] for _ in images],
    }
    return tmp_path, bundle


def test_scores_pipeline_id_switch_and_false_positive_on_empty_frame(tracking_sample) -> None:
    root, bundle = tracking_sample
    bundle["frames"][1][0]["id"] = 94
    report = evaluate_tracking(root, bundle)
    assert report["status"] == "evaluated"
    assert report["scope"]["target_frame_indices"] == [0, 1, 2]
    assert report["metrics"]["idf1_iou_0_5"] == pytest.approx(0.4)
    assert report["metrics"]["id_switches_iou_0_5"] == 1
    assert report["metrics"]["fp_iou_0_5"] == 1
    assert report["metrics"]["tp_iou_0_5"] == 2


def test_incomplete_identity_labels_withhold_the_whole_score(tracking_sample) -> None:
    root, bundle = tracking_sample
    store = AnnotationStore(root)
    store.save_frame(store.images[1], [Box(1, 10, 10, 30, 30)], 960, 540)

    report = evaluate_tracking(root, bundle)
    assert report["status"] == "blocked_missing_reviewed_track_labels"
    assert report["coverage"]["frames_ready_for_scoring"] == 2
    assert report["metrics"] is None
    assert "needs a track ID" in report["blockers"][0]["reason"]
    focused_store = AnnotationStore(root, tracking_review=True)
    assert focused_store.resume_index() == 1
    assert not focused_store.is_review_complete(focused_store.images[1])


def test_unknown_identity_ignores_one_prediction_and_protects_known_match(tracking_sample) -> None:
    root, bundle = tracking_sample
    store = AnnotationStore(root)
    store.save_frame(
        store.images[0],
        [
            Box(1, 10, 10, 30, 30, 17),
            Box(1, 10, 10, 30, 30, identity_unknown=True),
            Box(1, 50, 10, 70, 30, identity_unknown=True),
        ],
        960, 540,
    )
    bundle["frames"][0].extend([
        {"cls": "car", "id": 65, "bbox": [50, 10, 70, 30]},
        {"cls": "car", "id": 70, "bbox": [51, 10, 71, 30]},
    ])

    report = evaluate_tracking(root, bundle)
    assert report["status"] == "evaluated"
    assert report["coverage"]["gt_vehicle_boxes_in_ready_frames"] == 2
    assert report["coverage"]["unknown_identity_vehicle_boxes_in_ready_frames"] == 2
    assert report["coverage"]["frames_with_unknown_identity_vehicle_boxes"] == 1
    assert report["coverage"]["predictions_suppressed_for_unknown_identity"] == 1
    assert report["metrics"]["fp_iou_0_5"] == 2
    assert report["metrics"]["tp_iou_0_5"] == 2


def test_rejects_misaligned_predictions(tracking_sample) -> None:
    root, bundle = tracking_sample
    bundle["timestamps"][1] = 0.25
    with pytest.raises(ValueError, match="misaligned"):
        evaluate_tracking(root, bundle)


def test_focused_review_orders_only_tracking_frames_and_resumes_separately(tracking_sample) -> None:
    root, bundle = tracking_sample
    manifest_path = root / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["images"].reverse()
    manifest["images"].append({"image": "images/val/11.jpg", "split": "val", "source_key": "cadp_mndot"})
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    general = AnnotationStore(root)
    general.save_position(0, general.images[0])
    focus = AnnotationStore(root, tracking_review=True)
    assert [row["frame_idx"] for row in focus.images] == [0, 1, 2]
    assert focus.resume_index() == 0

    focus.save_position(1, focus.images[1])
    assert focus.resume_index() == 1
    assert general.resume_index() == 0
    assert evaluate_tracking(root, bundle)["scope"]["target_frame_indices"] == [0, 1, 2]
