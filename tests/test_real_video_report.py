"""The real-video report must keep measured fields and drop the frame payload."""

from __future__ import annotations

from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.perception.real_video_report import compact_run_report


def test_compact_report_drops_frames_and_keeps_measurements() -> None:
    report = compact_run_report(
        {
            "stream_id": "sample",
            "fps": 12.5,
            "duration_s": 30.16,
            "frames": [{"id": 1}],
            "timestamps": [0.0, 0.08],
            "calibration": {"metric_reliable": False, "confidence": 0.1},
            "tracking": {"device": "cpu", "fps": 4.2, "vram_allocated_mb": 0.0, "track_count": 3},
            "incidents": [{"incident_type": "NEAR_MISS"}, {"incident_type": "NEAR_MISS"}],
            "cold_path": {"status": "insufficient_evidence", "reasons": ["calibration"], "samurai": "not_enabled"},
        }
    )
    assert "frames" not in report
    assert report["tracking"]["device"] == "cpu"
    assert report["tracking"]["vram_allocated_mb"] == 0.0
    assert report["incident_types"] == {"NEAR_MISS": 2}
    assert report["cold_path_status"] == "insufficient_evidence"
    assert report["samurai"] == "not_enabled"


def run_real_video_report_tests() -> None:
    test_compact_report_drops_frames_and_keeps_measurements()


if __name__ == "__main__":
    run_real_video_report_tests()
    print("REAL VIDEO REPORT TESTS PASSED")
