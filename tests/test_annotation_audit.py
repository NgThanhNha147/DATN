from __future__ import annotations

import json
from pathlib import Path

from scripts.audit_annotations import audit_annotations
from src.annotation_tool import AnnotationStore


def test_audit_reports_pending_frames_and_suggestions(tmp_path: Path) -> None:
    root = tmp_path / "dataset"
    (root / "images" / "test").mkdir(parents=True)
    (root / "labels" / "test").mkdir(parents=True)
    (root / "annotations" / "prelabels" / "labels" / "test").mkdir(parents=True)
    (root / "images" / "test" / "a.jpg").write_bytes(b"x")
    (root / "annotations" / "prelabels" / "labels" / "test" / "a.txt").write_text(
        "2 0.5 0.5 0.2 0.3\n", encoding="utf-8"
    )
    (root / "manifest.json").write_text(json.dumps({
        "dataset_id": "test",
        "target_size": [100, 100],
        "images": [{"image": "images/test/a.jpg", "label": "labels/test/a.txt", "source_key": "test"}],
    }), encoding="utf-8")

    report = audit_annotations(root)

    assert report["status"] == "blocked_annotation_incomplete"
    assert report["coverage"]["pending_frames"] == 1
    assert report["coverage"]["suggestion_frames"] == 1
    assert report["coverage"]["suggested_boxes"] == 1


def test_audit_compares_saved_manual_label_to_suggestion(tmp_path: Path) -> None:
    root = tmp_path / "dataset"
    (root / "images" / "test").mkdir(parents=True)
    (root / "labels" / "test").mkdir(parents=True)
    (root / "annotations" / "prelabels" / "labels" / "test").mkdir(parents=True)
    (root / "images" / "test" / "a.jpg").write_bytes(b"x")
    (root / "labels" / "test" / "a.txt").write_text("2 0.5 0.5 0.2 0.3\n", encoding="utf-8")
    (root / "annotations" / "prelabels" / "labels" / "test" / "a.txt").write_text(
        "2 0.5 0.5 0.2 0.3\n", encoding="utf-8"
    )
    (root / "manifest.json").write_text(json.dumps({
        "dataset_id": "test",
        "target_size": [100, 100],
        "images": [{"image": "images/test/a.jpg", "label": "labels/test/a.txt", "source_key": "test"}],
    }), encoding="utf-8")

    report = audit_annotations(root)

    assert report["status"] == "ready"
    assert report["frames"][0]["comparison"]["mean_iou"] == 1.0
