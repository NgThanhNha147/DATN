from __future__ import annotations

from scripts.audit_vivu_raw_detections import COCO_NAMES


def test_raw_detection_audit_declares_supported_vehicle_classes() -> None:
    assert COCO_NAMES[2] == "car"
    assert COCO_NAMES[3] == "motorcycle"
    assert 7 in COCO_NAMES
