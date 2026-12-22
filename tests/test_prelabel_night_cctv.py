from __future__ import annotations

import json
from pathlib import Path

from src.annotation_tool import AnnotationStore


def test_annotation_store_loads_prelabels_without_marking_frame_reviewed(tmp_path: Path) -> None:
    root = tmp_path / "dataset"
    (root / "images" / "test").mkdir(parents=True)
    (root / "labels" / "test").mkdir(parents=True)
    (root / "annotations" / "prelabels" / "labels" / "test").mkdir(parents=True)
    (root / "images" / "test" / "a.jpg").write_bytes(b"placeholder")
    (root / "manifest.json").write_text(
        json.dumps({
            "dataset_id": "test",
            "classes": ["car"],
            "images": [{"image": "images/test/a.jpg", "label": "labels/test/a.txt", "annotation_status": "pending"}],
        }),
        encoding="utf-8",
    )
    (root / "annotations" / "prelabels" / "labels" / "test" / "a.txt").write_text(
        "0 0.500000 0.500000 0.200000 0.300000\n", encoding="utf-8"
    )

    store = AnnotationStore(root)
    boxes = store.load_boxes(store.images[0], 100, 100)

    assert len(boxes) == 1
    assert boxes[0].class_id == 0
    assert store.images[0]["annotation_status"] == "pending"
    assert not store.label_path(store.images[0]).exists()
