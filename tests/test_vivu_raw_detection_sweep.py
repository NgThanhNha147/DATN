from __future__ import annotations

from scripts.sweep_vivu_raw_detection import sweep


def test_sweep_result_declares_raw_detection_scope(monkeypatch) -> None:
    def fake_audit(*, confidence, **_kwargs):
        return {
            "frame_count": 2,
            "frames_with_two_or_more_vehicles": 1 if confidence < 0.2 else 0,
            "class_counts": {"car": 2},
            "detections": [{"detections": [{"class_name": "car"}]}, {"detections": []}],
        }

    monkeypatch.setattr("scripts.sweep_vivu_raw_detection.audit_raw_detections", fake_audit)
    report = sweep((0.1, 0.3))

    assert report["thresholds"][0]["frames_with_two_or_more_detections"] == 1
    assert "precision or recall on VIVU" in report["claims_not_made"]
