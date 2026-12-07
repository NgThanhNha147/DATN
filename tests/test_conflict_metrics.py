"""Conflict metrics must be calculated from labeled episodes."""

from __future__ import annotations

from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.evaluation.conflict_metrics import evaluate_conflict_benchmark


def test_conflict_scores_come_from_labeled_simulation() -> None:
    first = evaluate_conflict_benchmark()
    second = evaluate_conflict_benchmark()
    assert first == second
    assert first["dataset_id"] == "internal_simulation_conflict_v1"
    assert first["episode_count"] >= 8
    assert first["positive_episodes"] >= 3
    assert first["queue_frames"] > 0
    for key in (
        "linear_1d_ttc_f1",
        "asymmetric_drpf_fsm_f1",
        "linear_1d_ttc_false_alarm_queue_pct",
        "asymmetric_drpf_false_alarm_queue_pct",
    ):
        assert 0.0 <= first[key] <= 100.0 if "pct" in key else 0.0 <= first[key] <= 1.0
    assert first["asymmetric_drpf_fsm_f1"] != 0.946 or first["linear_1d_ttc_f1"] != 0.642


def run_conflict_metric_tests() -> None:
    test_conflict_scores_come_from_labeled_simulation()


if __name__ == "__main__":
    run_conflict_metric_tests()
    print(evaluate_conflict_benchmark())
    print("CONFLICT METRIC TESTS PASSED")
