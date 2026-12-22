from pathlib import Path
import json

import pytest

from src.annotation_tool import AnnotationStore, Box, parse_yolo, serialize_yolo


def test_yolo_round_trip_with_clipping_and_optional_track_id():
    text = serialize_yolo([Box(2, -4, 10, 54, 70, 7)], 100, 100)
    assert text == "2 0.270000 0.400000 0.540000 0.600000\n"
    boxes = parse_yolo(text, 100, 100)
    assert boxes[0].class_id == 2
    assert boxes[0].track_id is None
    tracked = parse_yolo("2 0.25 0.4 0.54 0.6 7\n", 100, 100)
    assert tracked[0].track_id == 7


def test_yolo_parser_rejects_malformed_rows():
    with pytest.raises(ValueError, match="5 or 6"):
        parse_yolo("0 0.5 0.5 0.2\n", 100, 100)
    with pytest.raises(ValueError, match="out-of-range"):
        parse_yolo("0 1.5 0.5 0.2 0.2\n", 100, 100)


def test_store_writes_label_mot_events_and_resume_state(tmp_path: Path):
    root = tmp_path / "night_cctv_v1"
    (root / "images/train").mkdir(parents=True)
    image_path = root / "images/train/frame.jpg"
    image_path.write_bytes(b"placeholder")
    manifest = {
        "dataset_id": "night_cctv_v1",
        "classes": ["car"],
        "images": [{"image": "images/train/frame.jpg", "label": "labels/train/frame.txt",
                    "split": "train", "source_key": "cam", "frame_idx": 4,
                    "timestamp_s": 1.25, "tags": ["night"], "annotation_status": "pending"}],
    }
    (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    store = AnnotationStore(root)
    box = Box(0, 10, 20, 50, 70, 3)
    store.save_frame(store.images[0], [box], 100, 100,
                     event={"type": "near_miss", "severity": 2}, index=0)
    assert (root / "labels/train/frame.txt").read_text() == "0 0.300000 0.450000 0.400000 0.500000\n"
    assert "cam,5,3,10,20,40,50,1.0,0" in (root / "annotations/mot.csv").read_text()
    event = json.loads((root / "annotations/events.jsonl").read_text().splitlines()[0])
    assert event["event"]["type"] == "near_miss"
    assert json.loads((root / "annotations/session.json").read_text())["index"] == 0
    assert json.loads((root / "manifest.json").read_text())["images"][0]["annotation_status"] == "annotated"
    resumed = AnnotationStore(root)
    assert resumed.resume_index() == 0
    assert resumed.load_boxes(resumed.images[0], 100, 100)[0].track_id == 3


def test_assisted_draft_is_opt_in_and_read_only_until_save(tmp_path: Path):
    record = {"image": "images/test/frame.jpg", "label": "labels/test/frame.txt", "annotation_status": "pending"}
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps({"classes": ["car"], "images": [record]}), encoding="utf-8")
    annotations = tmp_path / "annotations"
    annotations.mkdir()
    draft_path = annotations / "vivu_assisted_review_draft.json"
    store = AnnotationStore(tmp_path)
    assert store.load_assisted_draft(record, 100, 100) is None

    annotation = {"width": 100, "height": 100, "boxes": [
        {"class_id": 0, "x1": 20, "y1": 30, "x2": 40, "y2": 60, "track_id": None},
    ]}
    empty_record = {"image": "images/test/empty.jpg"}
    draft_path.write_text(json.dumps({"frames": {
        record["image"]: {"note": "Partial car", "annotation": annotation},
        empty_record["image"]: {"note": "Only headlight glare", "annotation": {**annotation, "boxes": []}},
    }}), encoding="utf-8")
    assert store.load_boxes(record, 100, 100) == []
    assert store.load_assisted_draft(empty_record, 100, 100) == ("Only headlight glare", [])
    label_path = store.label_path(record)
    label_path.parent.mkdir(parents=True)
    original_label = "0 0.500000 0.500000 0.200000 0.200000\n"
    label_path.write_text(original_label, encoding="utf-8")

    note, boxes = store.load_assisted_draft(record, 100, 100)
    assert note == "Partial car"
    assert boxes == [Box(0, 20, 30, 40, 60)]
    assert store.load_boxes(record, 100, 100) == [Box(0, 40, 40, 60, 60)]
    assert label_path.read_text() == original_label
    assert not store.records_path.exists()
    assert not store.state_path.exists()
    assert json.loads(manifest_path.read_text())["images"][0]["annotation_status"] == "pending"
    with pytest.raises(ValueError, match="dimensions"):
        store.load_assisted_draft(record, 99, 100)

    store.save_frame(record, boxes, 100, 100)
    assert store.load_boxes(record, 100, 100) == boxes
    assert json.loads(store.records_path.read_text())["frames"][record["image"]]["boxes"][0]["track_id"] is None


def test_unknown_vehicle_keeps_detection_label_and_has_no_mot_track(tmp_path: Path):
    row = {
        "image": "images/test/frame.jpg", "label": "labels/test/frame.txt", "split": "test",
        "source_key": "cadp_vivu", "frame_idx": 281, "tags": ["vivu_collision_window"],
        "annotation_status": "pending",
    }
    manifest = {"classes": ["car"], "target_size": [960, 540], "images": [row]}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    store = AnnotationStore(tmp_path, tracking_review=True)
    vehicle = Box(0, 10, 10, 100, 90, identity_unknown=True)
    store.save_frame(store.images[0], [vehicle.clipped(960, 540)], 960, 540)
    restored = AnnotationStore(tmp_path, tracking_review=True)
    tracks, unknown = restored.reviewed_vehicle_annotation(restored.images[0])
    assert tracks == {} and unknown == [vehicle]
    assert len(store.label_path(row).read_text().split()) == 5
    assert len((tmp_path / "annotations/mot.csv").read_text().splitlines()) == 1
