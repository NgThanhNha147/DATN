"""
Regenerable Chapter 4 *evidence* table (provenance-linked, honesty-preserving).

This is NOT a claim that international accuracy is complete. It aggregates:
* internal simulation scores from benchmark_results.json
* CADP Stage-1 coverage (no box P/R)
* TUMTraf sample detection (small-n)
* GTX 1650 measured FPS/VRAM artifacts

Regenerate:
  python -m src.evaluation.chapter4_evidence_table
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RUNS = PROJECT_ROOT / "data" / "runs"
OUT_JSON = RUNS / "chapter4_evidence_table.json"
OUT_MD = RUNS / "CHAPTER4_EVIDENCE_TABLE.md"


def _load(path: Path) -> Dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def build_table() -> Dict[str, Any]:
    bench = _load(PROJECT_ROOT / "data" / "benchmark_results.json") or {}
    cadp = _load(RUNS / "cadp_label_coverage.json") or {}
    tumtraf_det = _load(RUNS / "tumtraf_sample_detection.json") or {}
    tumtraf_seq = _load(RUNS / "tumtraf_sequence_detection.json") or {}
    tumtraf_train1 = _load(RUNS / "tumtraf_train1_detection.json") or {}
    tumtraf_train2 = _load(RUNS / "tumtraf_train2_detection.json") or {}
    tumtraf_train3 = _load(RUNS / "tumtraf_train3_detection.json") or {}
    tumtraf_train4 = _load(RUNS / "tumtraf_train4_detection.json") or {}
    tumtraf_train5 = _load(RUNS / "tumtraf_train5_detection.json") or {}
    tumtraf_trains_agg = _load(RUNS / "tumtraf_trains_present_detection.json") or {}
    tumtraf_id_switch = _load(RUNS / "tumtraf_id_switch_sample.json") or {}
    tumtraf_cov = _load(RUNS / "tumtraf_sample_coverage.json") or {}
    gtx_e2e = _load(RUNS / "gtx1650_e2e_boosttrack.json") or {}
    gtx_obb = _load(RUNS / "gtx1650_obb_trial.json") or {}
    probe = _load(RUNS / "device_probe.json") or {}

    parallax = bench.get("parallax_ablation") or {}
    smoother = bench.get("smoother_ablation") or {}
    conflict = bench.get("conflict_detection_benchmark") or {}
    solver = bench.get("pytorch_forensic_solver") or {}
    international = bench.get("international_labeled_sample") or {}

    rows = [
        {
            "section": "simulation_with_ground_truth",
            "metric": "parallax_free_mae_m",
            "value": parallax.get("parallax_free_mae_m"),
            "source": "data/benchmark_results.json#parallax_ablation",
            "claim_level": "internal_simulation",
        },
        {
            "section": "simulation_with_ground_truth",
            "metric": "trajectory_ade_m",
            "value": smoother.get("trajectory_ade_m"),
            "source": "data/benchmark_results.json#smoother_ablation",
            "claim_level": "internal_simulation",
        },
        {
            "section": "simulation_with_ground_truth",
            "metric": "asymmetric_drpf_fsm_f1",
            "value": conflict.get("asymmetric_drpf_fsm_f1"),
            "source": "data/benchmark_results.json#conflict_detection_benchmark",
            "claim_level": "internal_simulation",
        },
        {
            "section": "simulation_with_ground_truth",
            "metric": "pre_impact_speed_mape_pct",
            "value": solver.get("pre_impact_speed_mape_pct"),
            "source": "data/benchmark_results.json#pytorch_forensic_solver",
            "claim_level": "same_model_self_consistency",
        },
        {
            "section": "international_labeled_partial",
            "metric": "cadp_boxes_present",
            "value": cadp.get("boxes_present"),
            "source": "data/runs/cadp_label_coverage.json",
            "claim_level": "coverage_only",
        },
        {
            "section": "international_labeled_partial",
            "metric": "tumtraf_sample_frames",
            "value": tumtraf_det.get("frames_paired") or international.get("tumtraf_frames_paired"),
            "source": "data/runs/tumtraf_sample_detection.json",
            "claim_level": "sample_not_full_accid3nd",
        },
        {
            "section": "international_labeled_partial",
            "metric": "tumtraf_sample_vehicle_f1_iou0.5",
            "value": (tumtraf_det.get("vehicle_class_agnostic_iou") or {}).get("f1")
            or international.get("tumtraf_vehicle_f1"),
            "source": "data/runs/tumtraf_sample_detection.json",
            "claim_level": "sample_not_chapter4_complete",
        },
        {
            "section": "international_labeled_partial",
            "metric": "tumtraf_sequence_frames",
            "value": tumtraf_seq.get("frames_evaluated"),
            "source": "data/runs/tumtraf_sequence_detection.json",
            "claim_level": "one_camera_sequence_not_all_trains",
        },
        {
            "section": "international_labeled_partial",
            "metric": "tumtraf_sequence_vehicle_f1_iou0.5",
            "value": (tumtraf_seq.get("vehicle_class_agnostic_iou") or {}).get("f1"),
            "source": "data/runs/tumtraf_sequence_detection.json",
            "claim_level": "one_camera_sequence_not_all_trains",
        },
        {
            "section": "international_labeled_partial",
            "metric": "tumtraf_train1_frames",
            "value": tumtraf_train1.get("frames_evaluated"),
            "source": "data/runs/tumtraf_train1_detection.json",
            "claim_level": "accid3nd_train_split_detection",
        },
        {
            "section": "international_labeled_partial",
            "metric": "tumtraf_train1_vehicle_f1_iou0.5",
            "value": (tumtraf_train1.get("vehicle_class_agnostic_iou") or {}).get("f1"),
            "source": "data/runs/tumtraf_train1_detection.json",
            "claim_level": "accid3nd_train_split_detection",
        },
        {
            "section": "international_labeled_partial",
            "metric": "tumtraf_train1_camera_sequences",
            "value": len(tumtraf_train1.get("sequences") or [])
            if isinstance(tumtraf_train1.get("sequences"), list)
            else tumtraf_train1.get("sequences"),
            "source": "data/runs/tumtraf_train1_detection.json",
            "claim_level": "accid3nd_train_split_detection",
        },
        {
            "section": "international_labeled_partial",
            "metric": "tumtraf_train2_frames",
            "value": tumtraf_train2.get("frames_evaluated"),
            "source": "data/runs/tumtraf_train2_detection.json",
            "claim_level": "accid3nd_train_split_detection",
        },
        {
            "section": "international_labeled_partial",
            "metric": "tumtraf_train2_vehicle_f1_iou0.5",
            "value": (tumtraf_train2.get("vehicle_class_agnostic_iou") or {}).get("f1"),
            "source": "data/runs/tumtraf_train2_detection.json",
            "claim_level": "accid3nd_train_split_detection",
        },
        {
            "section": "international_labeled_partial",
            "metric": "tumtraf_train3_frames",
            "value": tumtraf_train3.get("frames_evaluated"),
            "source": "data/runs/tumtraf_train3_detection.json",
            "claim_level": "accid3nd_train_split_detection",
        },
        {
            "section": "international_labeled_partial",
            "metric": "tumtraf_train3_vehicle_f1_iou0.5",
            "value": (tumtraf_train3.get("vehicle_class_agnostic_iou") or {}).get("f1"),
            "source": "data/runs/tumtraf_train3_detection.json",
            "claim_level": "accid3nd_train_split_detection",
        },
        {
            "section": "international_labeled_partial",
            "metric": "tumtraf_train4_frames",
            "value": tumtraf_train4.get("frames_evaluated"),
            "source": "data/runs/tumtraf_train4_detection.json",
            "claim_level": "accid3nd_train_split_detection",
        },
        {
            "section": "international_labeled_partial",
            "metric": "tumtraf_train4_vehicle_f1_iou0.5",
            "value": (tumtraf_train4.get("vehicle_class_agnostic_iou") or {}).get("f1"),
            "source": "data/runs/tumtraf_train4_detection.json",
            "claim_level": "accid3nd_train_split_detection",
        },
        {
            "section": "international_labeled_partial",
            "metric": "tumtraf_train5_frames",
            "value": tumtraf_train5.get("frames_evaluated"),
            "source": "data/runs/tumtraf_train5_detection.json",
            "claim_level": "accid3nd_train_split_detection",
        },
        {
            "section": "international_labeled_partial",
            "metric": "tumtraf_train5_vehicle_f1_iou0.5",
            "value": (tumtraf_train5.get("vehicle_class_agnostic_iou") or {}).get("f1"),
            "source": "data/runs/tumtraf_train5_detection.json",
            "claim_level": "accid3nd_train_split_detection",
        },
        {
            "section": "international_labeled_partial",
            "metric": "tumtraf_trains_present_frames",
            "value": tumtraf_trains_agg.get("frames_evaluated"),
            "source": "data/runs/tumtraf_trains_present_detection.json",
            "claim_level": "accid3nd_train1_to_5_not_chapter4_complete",
        },
        {
            "section": "international_labeled_partial",
            "metric": "tumtraf_trains_present_vehicle_f1_iou0.5",
            "value": (tumtraf_trains_agg.get("vehicle_class_agnostic_iou") or {}).get("f1"),
            "source": "data/runs/tumtraf_trains_present_detection.json",
            "claim_level": "accid3nd_train1_to_5_not_chapter4_complete",
        },
        {
            "section": "international_labeled_partial",
            "metric": "tumtraf_id_switch_sample_frames",
            "value": tumtraf_id_switch.get("frames_evaluated"),
            "source": "data/runs/tumtraf_id_switch_sample.json",
            "claim_level": "accid3nd_sample_mot_id_switch_not_leaderboard",
        },
        {
            "section": "international_labeled_partial",
            "metric": "tumtraf_id_switch_sample_count",
            "value": tumtraf_id_switch.get("id_switches"),
            "source": "data/runs/tumtraf_id_switch_sample.json",
            "claim_level": "accid3nd_sample_mot_id_switch_not_leaderboard",
        },
        {
            "section": "international_labeled_partial",
            "metric": "tumtraf_inventory_objects",
            "value": (tumtraf_cov.get("inventory") or {}).get("objects_total")
            or international.get("inventory_objects"),
            "source": "data/runs/tumtraf_sample_coverage.json",
            "claim_level": "sample_inventory",
        },
        {
            "section": "performance_gtx1650",
            "metric": "e2e_yolo_boosttrack_fps",
            "value": gtx_e2e.get("fps"),
            "source": "data/runs/gtx1650_e2e_boosttrack.json",
            "claim_level": "measured_on_gtx1650",
        },
        {
            "section": "performance_gtx1650",
            "metric": "e2e_vram_peak_allocated_mb",
            "value": gtx_e2e.get("vram_peak_allocated_mb"),
            "source": "data/runs/gtx1650_e2e_boosttrack.json",
            "claim_level": "measured_on_gtx1650",
        },
        {
            "section": "performance_gtx1650",
            "metric": "obb_trial_decision",
            "value": gtx_obb.get("decision"),
            "source": "data/runs/gtx1650_obb_trial.json",
            "claim_level": "measured_trial",
        },
    ]

    return {
        "title": "Chapter 4 evidence table (regenerable)",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "device_probe": probe,
        "international_status": "partial",
        "chapter4_international_accuracy_complete": False,
        "claims_not_made": [
            "cadp_box_precision_recall",
            "vn_independent_labeled_accuracy",
            "surveyed_gcp_calibration",
        ],
        "rows": rows,
        "regenerate": "python -m src.evaluation.chapter4_evidence_table",
    }


def render_markdown(table: Dict[str, Any]) -> str:
    lines = [
        "# Chapter 4 evidence table (regenerable)",
        "",
        f"Generated: `{table.get('generated_at_utc')}`",
        "",
        f"**International accuracy complete:** `{table.get('chapter4_international_accuracy_complete')}` "
        f"(status `{table.get('international_status')}`).",
        "",
        "| Section | Metric | Value | Source | Claim level |",
        "| --- | --- | --- | --- | --- |",
    ]
    for row in table.get("rows") or []:
        lines.append(
            f"| {row.get('section')} | `{row.get('metric')}` | {row.get('value')} | "
            f"`{row.get('source')}` | {row.get('claim_level')} |"
        )
    lines.extend(
        [
            "",
            "## Explicit non-claims",
            "",
        ]
    )
    for item in table.get("claims_not_made") or []:
        lines.append(f"* `{item}`")
    lines.extend(
        [
            "",
            f"Regenerate: `{table.get('regenerate')}`",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    table = build_table()
    OUT_JSON.write_text(json.dumps(table, indent=2) + "\n", encoding="utf-8")
    OUT_MD.write_text(render_markdown(table), encoding="utf-8")
    print(json.dumps({"rows": len(table["rows"]), "out_json": str(OUT_JSON), "out_md": str(OUT_MD)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
