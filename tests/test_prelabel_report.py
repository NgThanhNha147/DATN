from __future__ import annotations

from pathlib import Path

from PIL import Image

from scripts.prelabel_night_cctv import generate_prelabels


def test_prelabel_report_has_audit_fields_when_model_is_stubbed(tmp_path: Path, monkeypatch) -> None:
    dataset = tmp_path / "dataset"
    (dataset / "images" / "test").mkdir(parents=True)
    (dataset / "labels" / "test").mkdir(parents=True)
    Image.new("RGB", (32, 24), color="black").save(dataset / "images" / "test" / "a.jpg")
    (dataset / "manifest.json").write_text(
        '{"dataset_id":"test","classes":["car"],"images":[{"image":"images/test/a.jpg","label":"labels/test/a.txt","split":"test"}]}',
        encoding="utf-8",
    )
    weights = tmp_path / "weights.pt"
    weights.write_bytes(b"weights")

    class Boxes:
        xyxy = type("Array", (), {"cpu": lambda self: self, "numpy": lambda self: [[1, 2, 20, 30]]})()
        conf = type("Array", (), {"cpu": lambda self: self, "numpy": lambda self: [0.5]})()
        cls = type("Array", (), {"cpu": lambda self: self, "numpy": lambda self: [2]})()

        def __len__(self):
            return 1

    class Result:
        boxes = Boxes()

    class Model:
        def __init__(self, _path):
            pass

        def predict(self, *args, **kwargs):
            return [Result()]

    monkeypatch.setattr("ultralytics.YOLO", Model)

    report = generate_prelabels(dataset, weights)

    assert report["class_counts"]["2"] == 1
    assert report["confidence_summary"]["median"] == 0.5
