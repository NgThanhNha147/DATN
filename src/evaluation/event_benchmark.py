"""Evaluate collision events only from independently reviewed labels.

The evaluator deliberately excludes review windows and pending annotations from
metrics. This keeps a human reference used for video navigation separate from
an exact event label that can support a thesis accuracy claim.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import math
from pathlib import Path
from typing import Any, Mapping, Sequence

from src.core.atomic_io import atomic_write_json

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_LABELS = PROJECT_ROOT / "data" / "labels" / "collision_events_v1.json"
DEFAULT_CATALOG = PROJECT_ROOT / "data" / "streams_catalog.json"
DEFAULT_OUTPUT = PROJECT_ROOT / "data" / "runs" / "event_benchmark.json"
ELIGIBLE_STATUSES = {"verified_exact", "verified_no_collision"}


def _safe_div(numerator: int, denominator: int) -> float | None:
    return round(numerator / denominator, 4) if denominator else None


def _mean(values: Sequence[float]) -> float | None:
    return round(sum(values) / len(values), 4) if values else None


def _pair(value: Any) -> tuple[str, str] | None:
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        return None
    if any(type(item) not in (int, str) or not str(item).strip() for item in value):
        return None
    first, second = sorted(str(item).strip() for item in value)
    return (first, second) if first != second else None


def tracker_run_id(bundle: Mapping[str, Any]) -> str | None:
    """Identify the namespace of cached track IDs from the source and track output."""
    tracking = bundle.get("tracking") or {}
    if not bundle.get("frames") or not bundle.get("timestamps"):
        return None
    artifact = {
        "stream_id": bundle.get("stream_id"),
        "video_url": bundle.get("video_url"),
        "tracker": tracking.get("tracker"),
        "detector": tracking.get("detector"),
        "timestamps": bundle["timestamps"],
        "frames": bundle["frames"],
    }
    encoded = json.dumps(artifact, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return f"sha256:{sha256(encoded).hexdigest()}"


def _valid_time(value: Any) -> bool:
    return type(value) in (float, int) and math.isfinite(value) and value >= 0


def within_analysis_segment(sample: Mapping[str, Any], timestamp: float) -> bool:
    end = sample.get("analysis_end_s")
    return end is None or (_valid_time(end) and timestamp < end)


def label_is_eligible(sample: Mapping[str, Any]) -> tuple[bool, list[str]]:
    """Return whether a label is independent and exact enough for metrics."""
    reasons: list[str] = []
    status = str(sample.get("annotation_status") or "pending")
    provenance = sample.get("provenance") or {}
    if status not in ELIGIBLE_STATUSES:
        reasons.append(f"annotation_status={status}")
    if provenance.get("source") != "human_review":
        reasons.append("missing_human_review_source")
    if not provenance.get("reviewed_by"):
        reasons.append("missing_reviewer")
    if not provenance.get("reviewed_at"):
        reasons.append("missing_review_timestamp")

    has_collision = sample.get("has_collision")
    if status == "verified_exact":
        if has_collision is not True:
            reasons.append("verified_exact_requires_collision")
        if not _valid_time(sample.get("impact_time_s")):
            reasons.append("missing_exact_impact_time")
        elif not within_analysis_segment(sample, sample["impact_time_s"]):
            reasons.append("label_outside_analysis_segment")
    if status == "verified_no_collision" and has_collision is not False:
        reasons.append("verified_no_collision_requires_false_label")
    return not reasons, reasons


def predictions_from_catalog(catalog: Mapping[str, Any], labels: Mapping[str, Any]) -> dict[str, Any]:
    """Convert cached AI output to the event-prediction schema."""
    samples: list[dict[str, Any]] = []
    for label in labels.get("samples") or []:
        stream_id = str(label.get("stream_id") or label.get("sample_id"))
        bundle = catalog.get(stream_id) or {}
        cold_path = bundle.get("cold_path") or {}
        forensics = bundle.get("forensics") or {}
        status = cold_path.get("status") or ("unknown" if bundle else "missing_stream")
        accepted = status == "accepted"
        samples.append(
            {
                "sample_id": label.get("sample_id"),
                "stream_id": stream_id,
                "source": "ai_output",
                "event_detected": {"accepted": True, "no_collision": False}.get(status),
                "impact_time_s": forensics.get("impact_time_s") if accepted else None,
                "crash_pair_track_ids": bundle.get("crashed_pair") if accepted else None,
                "tracker_run_id": tracker_run_id(bundle),
                "cold_path_status": status,
            }
        )
    return {"schema_version": "1.0", "source": "cached_stream_catalog", "samples": samples}


def evaluate_events(
    labels: Mapping[str, Any],
    predictions: Mapping[str, Any],
    time_tolerance_s: float = 1.0,
) -> dict[str, Any]:
    """Compute clip-level event and matched-event timing/pair metrics."""
    prediction_by_id = {
        str(item.get("sample_id")): item for item in predictions.get("samples") or []
    }
    tp = fp = fn = tn = 0
    abstained_positive = abstained_negative = 0
    impact_errors: list[float] = []
    pair_results: list[bool] = []
    excluded: list[dict[str, Any]] = []
    evaluated: list[dict[str, Any]] = []

    for sample in labels.get("samples") or []:
        sample_id = str(sample.get("sample_id"))
        eligible, reasons = label_is_eligible(sample)
        if not eligible:
            excluded.append({"sample_id": sample_id, "reasons": reasons})
            continue

        prediction = prediction_by_id.get(sample_id) or {}
        predicted_event = prediction.get("event_detected")
        prediction_status = prediction.get("cold_path_status")
        abstention_reason = None
        if prediction_status not in (None, "accepted", "no_collision"):
            abstention_reason = str(prediction_status)
        elif sample.get("stream_id") and prediction.get("stream_id") and prediction["stream_id"] != sample["stream_id"]:
            abstention_reason = "stream_mismatch"
        elif type(predicted_event) is not bool:
            abstention_reason = "invalid_prediction" if prediction else "missing_prediction"
        elif prediction_status is not None and predicted_event != (prediction_status == "accepted"):
            abstention_reason = "inconsistent_prediction_status"
        elif predicted_event and not _valid_time(prediction.get("impact_time_s")):
            abstention_reason = "missing_or_invalid_impact_time"
        elif predicted_event and not within_analysis_segment(sample, prediction["impact_time_s"]):
            abstention_reason = "prediction_outside_analysis_segment"
        if abstention_reason:
            predicted_event = None
        has_collision = bool(sample.get("has_collision"))
        matched = False
        timing_error = None
        pair_result = None
        pair_reason = None

        if predicted_event is None:
            if has_collision:
                abstained_positive += 1
                fn += 1
            else:
                abstained_negative += 1
        elif has_collision and predicted_event:
            timing_error = abs(float(prediction["impact_time_s"]) - float(sample["impact_time_s"]))
            matched = timing_error <= time_tolerance_s
            if matched:
                tp += 1
                impact_errors.append(float(timing_error))
                truth_pair = _pair(sample.get("crash_pair_track_ids"))
                reference_run = sample.get("tracker_run_id")
                prediction_run = prediction.get("tracker_run_id")
                if truth_pair is None:
                    pair_reason = "missing_reviewed_pair"
                elif any(not isinstance(run, str) or not run.strip() for run in (reference_run, prediction_run)):
                    pair_reason = "missing_tracker_run_id"
                elif reference_run != prediction_run:
                    pair_reason = "tracker_run_mismatch"
                else:
                    pair_result = truth_pair == _pair(prediction.get("crash_pair_track_ids"))
                    pair_results.append(pair_result)
            else:
                fp += 1
                fn += 1
        elif has_collision:
            fn += 1
        elif predicted_event:
            fp += 1
        else:
            tn += 1

        evaluated.append(
            {
                "sample_id": sample_id,
                "has_collision": has_collision,
                "event_detected": predicted_event,
                "abstention_reason": abstention_reason,
                "matched_within_tolerance": matched,
                "impact_time_error_s": round(timing_error, 4) if timing_error is not None else None,
                "crash_pair_correct": pair_result,
                "crash_pair_unscored_reason": pair_reason,
            }
        )

    eligible_positive = sum(1 for row in evaluated if row["has_collision"])
    eligible_negative = len(evaluated) - eligible_positive
    pair_correct = sum(pair_results)
    ready = eligible_positive > 0 and eligible_negative > abstained_negative and bool(pair_results)
    status = "ready" if ready else ("partial" if evaluated else "blocked_missing_reviewed_labels")
    return {
        "schema_version": "1.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "dataset_id": labels.get("dataset_id"),
        "status": status,
        "time_tolerance_s": float(time_tolerance_s),
        "label_policy": {
            "eligible_statuses": sorted(ELIGIBLE_STATUSES),
            "review_window_only_is_metric_label": False,
            "requires_human_reviewer_and_timestamp": True,
            "pair_requires_matching_tracker_run_id": True,
            "abstention_on_collision_counts_as_miss": True,
            "abstention_on_no_collision_does_not_count_as_true_negative": True,
        },
        "coverage": {
            "total_samples": len(labels.get("samples") or []),
            "eligible_samples": len(evaluated),
            "eligible_collision_samples": eligible_positive,
            "eligible_no_collision_samples": eligible_negative,
            "excluded_samples": len(excluded),
            "pair_labeled_matched_events": len(pair_results),
            "decided_samples": len(evaluated) - abstained_positive - abstained_negative,
            "abstained_collision_samples": abstained_positive,
            "abstained_no_collision_samples": abstained_negative,
        },
        "metrics": {
            "event_precision": _safe_div(tp, tp + fp),
            "event_recall": _safe_div(tp, tp + fn),
            "event_f1": _safe_div(2 * tp, 2 * tp + fp + fn),
            "impact_time_mae_s": _mean(impact_errors),
            "impact_time_max_error_s": round(max(impact_errors), 4) if impact_errors else None,
            "correct_crash_pair_accuracy": _safe_div(pair_correct, len(pair_results)),
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "tn": tn,
        },
        "evaluated_samples": evaluated,
        "excluded_samples": excluded,
        "claims_not_made": [
            "review windows are not AI ground truth",
            "no VIVU event accuracy until exact reviewed time and pair labels exist",
            "tracker IDs are run-specific and require manual verification before pair scoring",
        ],
    }


def write_report(
    labels_path: Path = DEFAULT_LABELS,
    catalog_path: Path = DEFAULT_CATALOG,
    output_path: Path = DEFAULT_OUTPUT,
    predictions_path: Path | None = None,
    time_tolerance_s: float = 1.0,
) -> dict[str, Any]:
    labels = json.loads(labels_path.read_text(encoding="utf-8"))
    if predictions_path is None:
        catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
        predictions = predictions_from_catalog(catalog, labels)
    else:
        predictions = json.loads(predictions_path.read_text(encoding="utf-8"))
    report = evaluate_events(labels, predictions, time_tolerance_s=time_tolerance_s)
    atomic_write_json(output_path, report, ensure_ascii=False, indent=2)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--labels", type=Path, default=DEFAULT_LABELS)
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    parser.add_argument("--predictions", type=Path)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--time-tolerance-s", type=float, default=1.0)
    args = parser.parse_args()
    report = write_report(
        labels_path=args.labels,
        catalog_path=args.catalog,
        predictions_path=args.predictions,
        output_path=args.output,
        time_tolerance_s=args.time_tolerance_s,
    )
    print(json.dumps({"status": report["status"], **report["coverage"], **report["metrics"]}, indent=2))


if __name__ == "__main__":
    main()
