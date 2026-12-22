from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.evaluation.event_benchmark import evaluate_events
from src.evaluation.event_labeler import (
    main,
    register_negative_clip,
    update_label,
    validate_document,
    validate_label,
    write_label_update,
)


def document() -> dict:
    return {
        "schema_version": "1.0",
        "dataset_id": "collision_events_v1",
        "samples": [
            {
                "sample_id": "hit",
                "stream_id": "demo",
                "annotation_status": "review_window_only",
                "has_collision": True,
                "impact_time_s": None,
                "crash_pair_track_ids": None,
                "provenance": {"source": "human_review", "reviewed_by": None, "reviewed_at": None},
            }
        ],
    }


def test_pending_review_is_neutral_until_reviewed(tmp_path: Path) -> None:
    pending = {
        "sample_id": "queued",
        "stream_id": "traffic",
        "video_path": "raw.mp4",
        "annotation_status": "pending_review",
        "has_collision": None,
        "impact_time_s": None,
        "crash_pair_track_ids": None,
        "provenance": {"source": None, "reviewed_by": None, "reviewed_at": None},
    }
    payload = document()
    payload["samples"] = [pending]
    assert validate_document(payload) == []
    report = evaluate_events(payload, {"samples": [{"sample_id": "queued", "event_detected": False}]})
    assert report["coverage"]["eligible_samples"] == 0
    assert report["metrics"]["tn"] == 0
    assert "annotation_status=pending_review" in report["excluded_samples"][0]["reasons"]
    pending["has_collision"] = False
    assert "samples[0].pending_review requires has_collision=null" in validate_document(payload)
    pending["has_collision"] = None
    path = tmp_path / "events.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    updated = write_label_update(path, sample_id="queued", reviewer="reviewer", has_collision=False)
    assert updated["samples"][0]["annotation_status"] == "verified_no_collision"
    assert validate_document(updated) == []


def test_interactive_review_uses_registered_video(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from src.evaluation import event_labeler

    payload = document()
    payload["samples"][0]["video_path"] = "data/raw_videos/clip.mp4"
    path = tmp_path / "events.json"
    path.write_text(json.dumps(payload), encoding="utf-8")

    def mock_video(video, **kwargs):
        assert video == Path("data/raw_videos/clip.mp4")
        return 4.25

    monkeypatch.setattr(event_labeler, "review_video", mock_video)
    assert main(["--labels", str(path), "--sample-id", "hit", "--reviewer", "a", "--has-collision", "--interactive"]) == 0
    assert json.loads(path.read_text(encoding="utf-8"))["samples"][0]["impact_time_s"] == 4.25


def test_collision_update_records_exact_time_pair_and_reviewer() -> None:
    updated = update_label(
        document(),
        sample_id="hit",
        reviewer="reviewer-a",
        has_collision=True,
        impact_time_s=4.25,
        crash_pair_track_ids=[12, "19"],
        tracker_run_id="run-a",
        reviewed_at="2026-12-21T10:00:00+07:00",
    )
    sample = updated["samples"][0]
    assert sample["annotation_status"] == "verified_exact"
    assert sample["impact_time_s"] == 4.25
    assert sample["crash_pair_track_ids"] == [12, 19]
    assert sample["tracker_run_id"] == "run-a"
    assert sample["provenance"]["reviewed_by"] == "reviewer-a"
    assert validate_label(sample) == []


def test_reviewed_time_can_be_saved_while_pair_is_unavailable(tmp_path: Path) -> None:
    source = tmp_path / "labels.json"
    source.write_text(json.dumps(document()), encoding="utf-8")
    assert main([
        "--labels", str(source), "--sample-id", "hit", "--reviewer", "reviewer-a",
        "--has-collision", "--impact-time-s", "4.25",
    ]) == 0
    sample = json.loads(source.read_text(encoding="utf-8"))["samples"][0]
    assert sample["impact_time_s"] == 4.25
    assert sample["crash_pair_track_ids"] is None
    assert sample["tracker_run_id"] is None


def test_replay_time_cannot_be_saved_or_scored() -> None:
    payload = document()
    payload["samples"][0]["analysis_end_s"] = 9.3
    with pytest.raises(ValueError, match="analysis_end_s cutoff"):
        update_label(payload, sample_id="hit", reviewer="a", has_collision=True, impact_time_s=20.187)
    reviewed = update_label(payload, sample_id="hit", reviewer="a", has_collision=True, impact_time_s=7.541)
    replay_prediction = {"samples": [{"sample_id": "hit", "event_detected": True, "impact_time_s": 20.187}]}
    report = evaluate_events(reviewed, replay_prediction)
    assert report["metrics"]["fn"] == 1
    assert report["metrics"]["fp"] == 0
    reviewed["samples"][0]["impact_time_s"] = 20.187
    assert evaluate_events(reviewed, replay_prediction)["excluded_samples"] == [
        {"sample_id": "hit", "reasons": ["label_outside_analysis_segment"]}
    ]


def test_no_collision_update_clears_event_fields() -> None:
    original = document()
    original["samples"][0].update({"impact_time_s": 2.0, "crash_pair_track_ids": [1, 2]})
    updated = update_label(
        original,
        sample_id="hit",
        reviewer="reviewer-b",
        has_collision=False,
        reviewed_at="2026-12-21T10:00:00Z",
    )
    sample = updated["samples"][0]
    assert sample["annotation_status"] == "verified_no_collision"
    assert sample["impact_time_s"] is None
    assert sample["crash_pair_track_ids"] is None
    assert validate_label(sample) == []


def test_invalid_exact_label_reports_required_fields() -> None:
    errors = validate_label(
        {
            "sample_id": "hit",
            "annotation_status": "verified_exact",
            "has_collision": True,
            "impact_time_s": None,
            "crash_pair_track_ids": [4],
            "provenance": {"source": "human_review", "reviewed_by": "a", "reviewed_at": "bad"},
        }
    )
    assert any("impact_time_s" in error for error in errors)
    assert any("exactly two" in error for error in errors)
    assert any("ISO-8601" in error for error in errors)


def test_write_label_update_is_atomic_and_keeps_review_window(tmp_path: Path) -> None:
    source = tmp_path / "labels.json"
    target = tmp_path / "out.json"
    source.write_text(json.dumps(document()), encoding="utf-8")
    written = write_label_update(
        source,
        target,
        sample_id="hit",
        reviewer="reviewer-a",
        has_collision=False,
        reviewed_at="2026-12-21T10:00:00Z",
    )
    payload = json.loads(target.read_text(encoding="utf-8"))
    assert payload == written
    assert json.loads(source.read_text(encoding="utf-8"))["samples"][0]["annotation_status"] == "review_window_only"
    assert validate_document(payload) == []


def test_update_unknown_sample_fails() -> None:
    with pytest.raises(KeyError, match="unknown sample_id"):
        update_label(document(), sample_id="missing", reviewer="a", has_collision=False)


def test_document_allows_multiple_navigation_only_rows() -> None:
    payload = document()
    payload["samples"].append({
        "sample_id": "second",
        "annotation_status": "review_window_only",
        "has_collision": False,
        "impact_time_s": None,
        "crash_pair_track_ids": None,
        "provenance": {"source": "human_review", "reviewed_by": None, "reviewed_at": None},
    })

    assert validate_document(payload) == []


def test_register_negative_clip_adds_explicit_stream_and_video() -> None:
    payload = register_negative_clip(
        document(),
        sample_id="calm",
        stream_id="run_calm",
        video_path="data/raw_videos/calm.mp4",
        reviewer="reviewer-c",
        reviewed_at="2026-12-21T10:00:00Z",
    )
    sample = payload["samples"][-1]
    assert sample["stream_id"] == "run_calm"
    assert sample["video_path"] == "data/raw_videos/calm.mp4"
    assert sample["annotation_status"] == "verified_no_collision"
    assert validate_document(payload) == []


def test_cli_register_negative_writes_separate_document(tmp_path: Path) -> None:
    source = tmp_path / "labels.json"
    target = tmp_path / "reviewed.json"
    source.write_text(json.dumps(document()), encoding="utf-8")
    assert main([
        "--labels", str(source),
        "--output", str(target),
        "--register-negative",
        "--sample-id", "calm-cli",
        "--stream-id", "run-cli",
        "--video", "data/raw_videos/calm-cli.mp4",
        "--reviewer", "reviewer-cli",
        "--reviewed-at", "2026-12-21T10:00:00Z",
    ]) == 0
    payload = json.loads(target.read_text(encoding="utf-8"))
    assert payload["samples"][-1]["sample_id"] == "calm-cli"
    assert payload["samples"][-1]["video_path"] == "data/raw_videos/calm-cli.mp4"
