from __future__ import annotations

from src.evaluation.event_benchmark import evaluate_events, label_is_eligible, predictions_from_catalog


def _provenance() -> dict:
    return {
        "source": "human_review",
        "reviewed_by": "reviewer-a",
        "reviewed_at": "2026-12-16T10:00:00+07:00",
    }


def test_review_window_is_not_an_exact_metric_label() -> None:
    eligible, reasons = label_is_eligible(
        {
            "annotation_status": "review_window_only",
            "has_collision": True,
            "review_window_s": [7.5, 9.5],
            "provenance": {"source": "human_review"},
        }
    )
    assert eligible is False
    assert "annotation_status=review_window_only" in reasons
    assert "missing_exact_impact_time" not in reasons


def test_event_metrics_include_time_and_pair_accuracy() -> None:
    labels = {
        "dataset_id": "synthetic_test",
        "samples": [
            {
                "sample_id": "hit",
                "annotation_status": "verified_exact",
                "has_collision": True,
                "impact_time_s": 10.0,
                "crash_pair_track_ids": [1, 2],
                "tracker_run_id": "run-a",
                "provenance": _provenance(),
            },
            {
                "sample_id": "miss",
                "annotation_status": "verified_exact",
                "has_collision": True,
                "impact_time_s": 20.0,
                "provenance": _provenance(),
            },
            {
                "sample_id": "false_alarm",
                "annotation_status": "verified_no_collision",
                "has_collision": False,
                "provenance": _provenance(),
            },
        ],
    }
    predictions = {
        "samples": [
            {
                "sample_id": "hit",
                "event_detected": True,
                "impact_time_s": 10.4,
                "crash_pair_track_ids": [2, 1],
                "tracker_run_id": "run-a",
            },
            {"sample_id": "miss", "event_detected": False},
            {"sample_id": "false_alarm", "event_detected": True, "impact_time_s": 5.0},
        ]
    }

    report = evaluate_events(labels, predictions, time_tolerance_s=1.0)

    assert report["status"] == "ready"
    assert report["metrics"]["event_precision"] == 0.5
    assert report["metrics"]["event_recall"] == 0.5
    assert report["metrics"]["impact_time_mae_s"] == 0.4
    assert report["metrics"]["correct_crash_pair_accuracy"] == 1.0

    predictions["samples"][0]["tracker_run_id"] = "run-b"
    rerun = evaluate_events(labels, predictions)
    assert rerun["metrics"]["impact_time_mae_s"] == 0.4
    assert rerun["metrics"]["correct_crash_pair_accuracy"] is None
    assert rerun["evaluated_samples"][0]["crash_pair_unscored_reason"] == "tracker_run_mismatch"


def test_catalog_rejection_does_not_become_a_predicted_event() -> None:
    labels = {"samples": [{"sample_id": "vivu", "stream_id": "demo_cadp_vivu_tbone"}]}
    catalog = {
        "demo_cadp_vivu_tbone": {
            "cold_path": {"status": "insufficient_evidence"},
            "forensics": None,
            "crashed_pair": None,
        }
    }

    prediction = predictions_from_catalog(catalog, labels)["samples"][0]

    assert prediction["source"] == "ai_output"
    assert prediction["event_detected"] is None
    assert prediction["impact_time_s"] is None

    labels["samples"][0].update({
        "has_collision": False,
        "annotation_status": "verified_no_collision",
        "provenance": _provenance(),
    })
    for trial_catalog, expected_reason in [
        (catalog, "insufficient_evidence"),
        ({}, "missing_stream"),
    ]:
        report = evaluate_events(labels, predictions_from_catalog(trial_catalog, labels))
        assert report["metrics"]["tn"] == 0
        assert report["coverage"]["abstained_no_collision_samples"] == 1
        assert report["evaluated_samples"][0]["abstention_reason"] == expected_reason

    catalog["demo_cadp_vivu_tbone"]["cold_path"]["status"] = "no_collision"
    report = evaluate_events(labels, predictions_from_catalog(catalog, labels))
    assert report["metrics"]["tn"] == 1
