from __future__ import annotations

import json
from pathlib import Path

from src.annotation_tool import AnnotationStore


def test_annotation_store_loads_pretrack_ids_for_prelabels(tmp_path: Path) -> None:
    root = tmp_path / "dataset"
    (root / "images" / "test").mkdir(parents=True)
    (root / "annotations" / "prelabels" / "labels" / "test").mkdir(parents=True)
    (root / "images" / "test" / "a.jpg").write_bytes(b"x")
    (root / "annotations" / "prelabels" / "labels" / "test" / "a.txt").write_text("2 0.5 0.5 0.2 0.3\n", encoding="utf-8")
    (root / "annotations" / "pretracks.json").write_text(json.dumps({
        "frames": {"images/test/a.jpg": {"boxes": [{"track_id": 42, "class_id": 2, "bbox": [40, 35, 60, 65]}]}}
    }), encoding="utf-8")
    (root / "manifest.json").write_text(json.dumps({
        "dataset_id": "test",
        "classes": ["person", "bicycle", "car", "motorcycle", "bus", "truck"],
        "target_size": [100, 100],
        "images": [{"image": "images/test/a.jpg", "label": "labels/test/a.txt", "frame_idx": 1}],
    }), encoding="utf-8")

    store = AnnotationStore(root)
    boxes = store.load_boxes(store.images[0], 100, 100)

    assert boxes[0].track_id == 42
