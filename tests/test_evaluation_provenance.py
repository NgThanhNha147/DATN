"""Benchmark provenance must name its dataset and must not invent the missing groups."""

from __future__ import annotations

from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.evaluation.dataset_registry import evaluation_datasets
from src.evaluation.summary_stats import summarize


def test_three_evidence_groups_stay_distinct() -> None:
    datasets = evaluation_datasets()
    groups = {item["group"] for item in datasets}
    assert groups == {
        "simulation_with_ground_truth",
        "international_labeled",
        "vietnam_practice",
    }
    international = [item for item in datasets if item["group"] == "international_labeled"]
    vietnam = [item for item in datasets if item["group"] == "vietnam_practice"]
    assert len(international) == 1 and international[0]["status"] == "absent"
    assert vietnam[0]["status"] == "present_unlabeled"
    assert all(item["status"] == "present" for item in datasets if item["group"] == "simulation_with_ground_truth")


def test_confidence_interval_uses_the_sample() -> None:
    summary = summarize([1.0, 2.0, 3.0])
    assert summary["n"] == 3
    assert summary["mean"] == 2.0
    assert summary["ci95_low"] < summary["mean"] < summary["ci95_high"]


def test_mape_denominator_is_not_hardcoded() -> None:
    source = (PROJECT_ROOT / "src" / "evaluation" / "benchmark_suite.py").read_text(encoding="utf-8")
    assert "/ 52.0" not in source
    assert "evaluation_datasets()" in source
    assert "write_benchmark_results" in source


def run_evaluation_provenance_tests() -> None:
    test_three_evidence_groups_stay_distinct()
    test_confidence_interval_uses_the_sample()
    test_mape_denominator_is_not_hardcoded()


if __name__ == "__main__":
    run_evaluation_provenance_tests()
    print("EVALUATION PROVENANCE TESTS PASSED")
