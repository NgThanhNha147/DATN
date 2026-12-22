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
        "external_practice_unlabeled",
    }
    international = [item for item in datasets if item["group"] == "international_labeled"]
    practice = [item for item in datasets if item["group"] == "external_practice_unlabeled"]
    assert len(international) == 1 and international[0]["status"] == "partial"
    assert international[0]["coverage"] == "data/runs/cadp_label_coverage.json"
    assert set(international[0]["present_sources"]) == {"CADP", "TUMTraf-Accid3nD"}
    assert "no Chapter 4 international accuracy table" in international[0]["limits"]
    assert practice[0]["status"] == "present_unlabeled"
    assert "signal-queue and cut-in practice present" in practice[0]["limits"]
    assert "assumed 3.5 m lane-width prior" in practice[0]["limits"]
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
