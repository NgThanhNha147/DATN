from __future__ import annotations

from scripts.plan_status import build_status, render_markdown


def test_plan_status_reflects_current_blockers() -> None:
    status = build_status()

    assert status["overall_status"] == "in_progress"
    annotation = status["annotation"]
    assert annotation["reviewed_label_files"] + annotation["pending_label_files"] == annotation["total_images"]
    assert status["annotation"]["pending_label_files"] > 0
    assert status["event_labels"]["status"] == "blocked_missing_reviewed_labels"
    assert status["gcp"]["status"] == "pending"
    assert status["vivu"]["cold_path_status"] == "insufficient_evidence"
    assert "prioritized annotation queue" in render_markdown(status)
