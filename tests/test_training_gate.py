from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.train_night_cctv_yolo import verify_annotations


def _dataset(tmp_path: Path, **labels: str | None) -> Path:
    root = tmp_path / "dataset"
    images = []
    for split, text in labels.items():
        image = f"images/{split}/a.jpg"
        label = f"labels/{split}/a.txt"
        (root / image).parent.mkdir(parents=True)
        (root / label).parent.mkdir(parents=True)
        (root / image).write_bytes(b"x")
        if text is not None:
            (root / label).write_text(text, encoding="utf-8")
        images.append({
            "image": image, "label": label, "split": split,
            "annotation_status": "annotated" if split != "test" else "pending",
        })
    (root / "manifest.json").write_text(json.dumps({"images": images}), encoding="utf-8")
    return root


@pytest.mark.parametrize("split", ["train", "val"])
def test_training_gate_rejects_missing_manual_labels(tmp_path: Path, split: str) -> None:
    labels = dict.fromkeys(("train", "val"), "")
    labels[split] = None
    with pytest.raises(RuntimeError, match="missing"):
        verify_annotations(_dataset(tmp_path, **labels))


def test_training_gate_rejects_invalid_yolo_labels(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="Invalid YOLO"):
        verify_annotations(_dataset(tmp_path, train="bad row\n", val=""))


def test_training_gate_rejects_missing_images(tmp_path: Path) -> None:
    root = _dataset(tmp_path, train="", val="")
    (root / "images/val/a.jpg").unlink()
    with pytest.raises(RuntimeError, match="images are missing"):
        verify_annotations(root)


def test_training_gate_accepts_reviewed_train_and_val_with_unreviewed_test(tmp_path: Path) -> None:
    result = verify_annotations(_dataset(tmp_path, train="2 0.5 0.5 0.4 0.4\n", val="", test=""))

    assert result["images"] == 2
    assert result["splits"] == {"train": 1, "val": 1}
    assert result["negative_frames"] == 1
    assert result["invalid"] == 0


def test_training_gate_requires_val_split(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="splits are missing: val"):
        verify_annotations(_dataset(tmp_path, train=""))


@pytest.mark.parametrize("status", ["pending", None])
def test_training_gate_requires_explicit_review_in_train(tmp_path: Path, status: str | None) -> None:
    root = _dataset(tmp_path, train="", val="")
    path = root / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if status is None:
        del manifest["images"][0]["annotation_status"]
    else:
        manifest["images"][0]["annotation_status"] = status
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(RuntimeError, match="labels need review"):
        verify_annotations(root)
