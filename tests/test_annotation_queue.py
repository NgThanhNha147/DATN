from __future__ import annotations

import json
from pathlib import Path

from scripts.build_annotation_queue import build_queue
from src.annotation_tool import AnnotationStore, Box


def test_queue_prioritizes_collision_window_and_gui_can_load_it(tmp_path: Path) -> None:
    root = tmp_path / "dataset"
    (root / "images" / "test").mkdir(parents=True)
    (root / "labels" / "test").mkdir(parents=True)
    (root / "annotations" / "prelabels" / "labels" / "test").mkdir(parents=True)
    records = []
    for name, tags in (("ordinary", []), ("collision", ["vivu_collision_window"])):
        image = f"images/test/{name}.jpg"
        label = f"labels/test/{name}.txt"
        (root / image).write_bytes(b"x")
        (root / "annotations" / "prelabels" / "labels" / "test" / f"{name}.json").write_text(
            json.dumps({"box_count": 1, "confidence_scores": [0.4]}), encoding="utf-8"
        )
        records.append({"image": image, "label": label, "source_key": "cadp_vivu" if tags else "other", "tags": tags, "annotation_status": "pending"})
    (root / "manifest.json").write_text(json.dumps({"dataset_id": "test", "images": records}), encoding="utf-8")
    queue_path = root / "annotations" / "review_queue.json"

    payload = build_queue(root, queue_path)
    store = AnnotationStore(root, queue_path=queue_path)

    assert payload["items"][0]["image"].endswith("collision.jpg")
    assert store.images[0]["image"].endswith("collision.jpg")
    store.save_position(0, store.images[0])
    payload["items"].reverse()
    queue_path.write_text(json.dumps(payload), encoding="utf-8")
    assert AnnotationStore(root, queue_path=queue_path).resume_index() == 1


def test_queue_detects_existing_label_and_updates_after_save(tmp_path: Path) -> None:
    root = tmp_path / "dataset"
    (root / "images" / "test").mkdir(parents=True)
    (root / "labels" / "test").mkdir(parents=True)
    (root / "annotations" / "prelabels" / "labels" / "test").mkdir(parents=True)
    image = "images/test/frame.jpg"
    label = "labels/test/frame.txt"
    (root / image).write_bytes(b"x")
    (root / label).write_text("0 0.5 0.5 0.2 0.2\n", encoding="utf-8")
    (root / "annotations" / "prelabels" / "labels" / "test" / "frame.json").write_text(
        json.dumps({"box_count": 1, "confidence_scores": [0.4]}), encoding="utf-8"
    )
    (root / "manifest.json").write_text(json.dumps({
        "dataset_id": "test",
        "target_size": [100, 100],
        "classes": ["car"],
        "images": [{"image": image, "label": label, "annotation_status": "pending"}],
    }), encoding="utf-8")
    queue_path = root / "annotations" / "review_queue.json"
    payload = build_queue(root, queue_path)
    assert payload["items"][0]["reviewed"] is False

    store = AnnotationStore(root, queue_path=queue_path)
    store.save_frame(store.images[0], [Box(0, 10, 10, 30, 30)], 100, 100)
    queue = json.loads(queue_path.read_text(encoding="utf-8"))
    assert queue["items"][0]["reviewed"] is True
    assert queue["items"][0]["reviewed_boxes"] == 1
