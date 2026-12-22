from __future__ import annotations

from scripts.build_vivu_review_packet import summarize_candidates


def test_review_packet_summarizes_tracks_without_labeling_event() -> None:
    bundle = {
        "stream_id": "demo",
        "timestamps": [7.5, 7.6, 8.0],
        "frames": [
            [{"id": 5, "cls": "car", "detection_confidence": 0.2, "bbox": [0, 0, 20, 20]}],
            [{"id": 5, "cls": "car", "detection_confidence": 0.4, "bbox": [2, 0, 22, 20]}],
            [{"id": 6, "cls": "truck", "detection_confidence": 0.8, "bbox": [100, 0, 150, 40]}],
        ],
    }

    report = summarize_candidates(bundle, 7.5, 8.0)

    assert len(report["track_candidates"]) == 2
    assert report["track_candidates"][0]["track_id"] == 5
    assert report["tracker_run_id"] == summarize_candidates(bundle, 7.6, 8.0)["tracker_run_id"]
    bundle["frames"][0][0]["bbox"] = [1, 1, 21, 21]
    assert report["tracker_run_id"] != summarize_candidates(bundle, 7.5, 8.0)["tracker_run_id"]
    assert report["review_policy"]
