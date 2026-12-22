from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from scripts.evaluate_night_cctv_detection import (
    CLASSES,
    VIVU_SOURCE,
    VIVU_SOURCE_KEY,
    VIVU_STREAM,
    VIVU_VIDEO,
    _class_id_mapping,
    _preimpact_window,
    _remap_prediction,
    inspect_dataset,
    run_validation,
    verify_loaded_split,
    write_report,
)

import torch
import pytest


def _dataset(tmp_path: Path, labels: dict[str, str]) -> Path:
    root = tmp_path / "night"
    (root / "images" / "test").mkdir(parents=True)
    (root / "labels" / "test").mkdir(parents=True)
    records = []
    for name, content in labels.items():
        image = root / "images" / "test" / f"{name}.jpg"
        label = root / "labels" / "test" / f"{name}.txt"
        image.write_bytes(b"image")
        label.write_text(content, encoding="utf-8")
        records.append({
            "image": f"images/test/{name}.jpg", "label": f"labels/test/{name}.txt", "split": "test",
            "annotation_status": "annotated",
        })
    (root / "manifest.json").write_text(json.dumps({"dataset_id": "test", "annotation_status": "manual", "images": records}), encoding="utf-8")
    return root


def test_incomplete_labels_block_benchmark(tmp_path: Path) -> None:
    root = tmp_path / "night"
    (root / "images" / "test").mkdir(parents=True)
    (root / "manifest.json").write_text(json.dumps({"images": [{"image": "images/test/a.jpg", "label": "labels/test/a.txt", "split": "test"}]}), encoding="utf-8")

    inspection = inspect_dataset(root)

    assert inspection["status"] == "blocked_annotation_incomplete"
    assert len(inspection["missing_labels"]) == 1


def test_valid_yolo_labels_are_ready(tmp_path: Path) -> None:
    root = _dataset(tmp_path, {"a": "2 0.5 0.5 0.2 0.3\n", "negative": ""})

    inspection = inspect_dataset(root)

    assert inspection["status"] == "ready"
    assert inspection["empty_negative_labels"] == 1


def test_pending_label_file_does_not_open_benchmark_gate(tmp_path: Path) -> None:
    root = _dataset(tmp_path, {"a": "2 0.5 0.5 0.2 0.3\n"})
    path = root / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["images"][0]["annotation_status"] = "pending"
    path.write_text(json.dumps(manifest), encoding="utf-8")

    inspection = inspect_dataset(root)
    assert inspection["status"] == "blocked_annotation_incomplete"
    assert inspection["unreviewed_labels"] == ["labels/test/a.txt"]


def test_loaded_split_must_match_reviewed_images_and_class_order(tmp_path: Path) -> None:
    root = _dataset(tmp_path, {"a": ""})
    image = str(root / "images/test/a.jpg")
    names = dict(enumerate(CLASSES))
    verify_loaded_split(root, "test", [image], names)
    with pytest.raises(RuntimeError, match="differ from the reviewed manifest"):
        verify_loaded_split(root, "test", [image, str(root / "images/test/extra.jpg")], names)
    with pytest.raises(RuntimeError, match="class order"):
        verify_loaded_split(root, "test", [image], dict(enumerate(reversed(CLASSES))))


def test_write_report_records_blocker_without_running_model(tmp_path: Path) -> None:
    root = _dataset(tmp_path, {"a": "bad\n"})
    output = tmp_path / "report.json"

    report = write_report(root, output_path=output)

    assert report["status"] == "blocked_annotation_incomplete"
    assert output.is_file()


def test_evaluation_scopes_label_gate_and_requires_real_split(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from scripts import evaluate_night_cctv_detection as evaluator

    root = _dataset(tmp_path, {"a": ""})
    path = root / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["images"].append({"image": "images/val/b.jpg", "label": "labels/val/b.txt", "split": "val"})
    path.write_text(json.dumps(manifest), encoding="utf-8")
    weights = tmp_path / "weights.pt"
    weights.touch()
    monkeypatch.setattr(evaluator, "run_validation", lambda *args, **kwargs: {"split": kwargs["split"]})

    assert inspect_dataset(root)["status"] == "blocked_annotation_incomplete"
    report = write_report(root, weights, tmp_path / "out.json", run=True, split="test")
    assert report["status"] == "evaluated"
    assert report["dataset"]["split_counts"] == {"test": 1}
    with pytest.raises(RuntimeError, match="blocked_annotation_incomplete"):
        write_report(root, weights, tmp_path / "out.json", run=True, split="val")
    assert inspect_dataset(root, splits=("train",))["missing_splits"] == ["train"]


def test_scoped_evaluation_rejects_source_reuse_across_splits(tmp_path: Path) -> None:
    root = _dataset(tmp_path, {"a": ""})
    path = root / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["images"][0].update(source_video="video/a.mp4", source_key="test-video")
    manifest["images"].append({
        "image": "images/val/b.jpg", "label": "labels/val/b.txt", "split": "val",
        "source_video": "video/./a.mp4", "source_key": "different-key",
    })
    path.write_text(json.dumps(manifest), encoding="utf-8")
    report = inspect_dataset(root, splits=("test",))

    assert report["status"] == "blocked_cross_split_sources"
    assert report["cross_split_sources"][0]["kind"] == "source_video"
    assert report["cross_split_sources"][0]["splits"] == ["test", "val"]


def test_validation_class_mapping_aligns_coco_checkpoint_to_night_dataset() -> None:
    mapping = _class_id_mapping(
        {0: "person", 1: "bicycle", 2: "car", 3: "motorcycle", 5: "bus", 7: "truck"},
        ["person", "bicycle", "car", "motorcycle", "bus", "truck"],
    )

    assert mapping == {0: 0, 1: 1, 2: 2, 3: 3, 5: 4, 7: 5}


def test_remap_prediction_drops_classes_missing_from_declared_dataset() -> None:
    prediction = {
        "bboxes": torch.zeros((2, 4)),
        "conf": torch.tensor([0.8, 0.7]),
        "cls": torch.tensor([2.0, 7.0]),
        "extra": torch.zeros((2, 0)),
    }

    remapped = _remap_prediction(prediction, {2: 2})

    assert remapped["cls"].tolist() == [2]
    assert remapped["conf"].tolist() == pytest.approx([0.8])


@pytest.mark.parametrize("scenario", ["verified", "review_window", "wrong_source", "bad_provenance", "no_boxes"])
def test_preimpact_recall_uses_reviewed_source_frames_in_existing_validation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, scenario: str,
) -> None:
    import ultralytics

    root = _dataset(tmp_path, dict.fromkeys(("start", "empty", "impact", "other", "pending"), ""))
    manifest_path = root / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    for item, timestamp in zip(manifest["images"], (8, 9, 10, 9, 9), strict=True):
        filename = Path(item["image"]).stem
        item.update(
            source_key=VIVU_SOURCE_KEY,
            source_video="other.mp4" if filename == "other" else VIVU_SOURCE,
            annotation_status="pending" if filename == "pending" else "annotated",
            timestamp_s=timestamp,
        )
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    labels = tmp_path / "events.json"
    labels.write_text(json.dumps({"samples": [{
        "sample_id": "vivu",
        "stream_id": VIVU_STREAM,
        "video_path": "other.mp4" if scenario == "wrong_source" else VIVU_VIDEO,
        "annotation_status": "review_window_only" if scenario == "review_window" else "verified_exact",
        "has_collision": True,
        "impact_time_s": 10,
        "provenance": {
            "source": "human_review",
            "reviewed_by": "tester",
            "reviewed_at": "broken" if scenario == "bad_provenance" else "2026-12-21T01:00:00+00:00",
        },
    }]}), encoding="utf-8")

    if scenario in {"review_window", "wrong_source", "bad_provenance"}:
        frames, summary = _preimpact_window(root, "test", labels, 0.5)
        assert not frames
        assert summary["status"] == "missing_verified_impact"
        assert summary["recall"] is None
        return

    calls = []

    class FakeYOLO:
        def __init__(self, weights):
            pass

        def val(self, *, validator, **kwargs):
            calls.append(kwargs)
            names = dict(enumerate(CLASSES))
            model_validator = validator.__new__(validator)
            model_validator.iouv = torch.linspace(0.5, 0.95, 10)
            model_validator.niou = 10
            model_validator.vehicle_ids = [1, 2, 3, 4, 5]
            for row in manifest["images"]:
                image = root / row["image"]
                if image.stem == "empty" or scenario == "no_boxes":
                    gt_classes = torch.empty(0)
                    gt_boxes = torch.empty((0, 4))
                else:
                    gt_classes = torch.tensor([2., 2., 2., 0.])
                    gt_boxes = torch.tensor([[0., 0., 2., 2.], [3., 0., 5., 2.], [6., 0., 8., 2.], [9., 0., 11., 2.]])
                result = model_validator._process_batch({
                    "cls": torch.tensor([2., 0., 4., 2.]),
                    "bboxes": torch.tensor([[0., 0., 2., 2.], [9., 0., 11., 2.], [6., 0., 8., 2.], [3., 0., 5., 2.]]),
                    "conf": torch.tensor([0.9, 0.8, 0.7, 0.4]),
                }, {"cls": gt_classes, "bboxes": gt_boxes, "im_file": str(image)})
                if image.stem == "start" and scenario == "verified":
                    assert result["tp"][:, 0].tolist() == [True, True, False, True]
            return SimpleNamespace(
                evaluated_images=5, names=names,
                box=SimpleNamespace(ap_class_index=[], ap=[], mp=0.5, mr=0.6, map50=0.7, map=0.4),
            )

    monkeypatch.setattr(ultralytics, "YOLO", FakeYOLO)
    report = run_validation(tmp_path / "weights.pt", root, None, event_labels=labels, preimpact_confidence=0.5)
    assert len(calls) == 1
    assert "conf" not in calls[0]
    assert report["map50"] == 0.7
    metric = report["vivu_preimpact_vehicle_recall"]
    assert metric["reviewed_frames"] == 2
    assert metric["window_s"] == [8, 10]
    if scenario == "no_boxes":
        assert metric["status"] == "no_vehicle_ground_truth"
        assert metric["gt_vehicle_boxes"] == metric["true_positives"] == 0
        assert metric["recall"] is None
    else:
        assert metric["status"] == "evaluated"
        assert metric["gt_vehicle_boxes"] == 3
        assert metric["true_positives"] == 1
        assert metric["recall"] == 0.333333


def test_preimpact_threshold_uses_matching_validation_report(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from scripts import evaluate_night_cctv_detection as evaluator

    root = _dataset(tmp_path, {"a": ""})
    weights = tmp_path / "weights.pt"
    weights.touch()
    val_path = tmp_path / "val.json"
    val_report = {
        "status": "evaluated",
        "dataset": {"dataset_root": str(root)},
        "metrics": {
            "weights": str(weights),
            "split": "val",
            "imgsz": 960,
            "confidence_by_validation_f1": {"confidence": 0.42},
        },
    }
    def fake_validation(*args, **kwargs):
        return {
            "preimpact_confidence": kwargs["preimpact_confidence"],
            "preimpact_confidence_source": kwargs["preimpact_confidence_source"],
        }

    monkeypatch.setattr(evaluator, "run_validation", fake_validation)
    val_path.write_text(json.dumps(val_report), encoding="utf-8")
    report = write_report(
        root, weights, tmp_path / "out.json", run=True, confidence_val_report=val_path
    )
    assert report["metrics"]["preimpact_confidence"] == 0.42
    assert report["metrics"]["preimpact_confidence_source"] == str(val_path)

    val_report["metrics"]["split"] = "test"
    val_path.write_text(json.dumps(val_report), encoding="utf-8")
    with pytest.raises(ValueError, match="evaluated val report"):
        write_report(root, weights, tmp_path / "out.json", run=True, confidence_val_report=val_path)


def test_preimpact_window_uses_frame_precision_at_impact_boundary(tmp_path: Path) -> None:
    root = _dataset(tmp_path, {"start": "", "impact": ""})
    manifest_path = root / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["sources"] = [{"key": VIVU_SOURCE_KEY, "path": VIVU_SOURCE, "fps": 30}]
    for row, index in zip(manifest["images"], (178, 238), strict=True):
        row.update(
            source_key=VIVU_SOURCE_KEY, source_video=VIVU_SOURCE, annotation_status="annotated",
            frame_idx=index, timestamp_s=round(index / 30, 3),
        )
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    labels = tmp_path / "events.json"
    labels.write_text(json.dumps({"samples": [{
        "sample_id": "vivu",
        "stream_id": VIVU_STREAM,
        "video_path": VIVU_VIDEO,
        "annotation_status": "verified_exact",
        "has_collision": True,
        "impact_time_s": round(238 / 30, 6),
        "provenance": {"source": "human_review", "reviewed_by": "tester", "reviewed_at": "2026-12-21T01:00:00+00:00"},
    }]}), encoding="utf-8")

    frames, _ = _preimpact_window(root, "test", labels, 0.5)
    assert frames == {(root / "images/test/start.jpg").resolve()}
