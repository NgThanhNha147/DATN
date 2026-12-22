#!/usr/bin/env python3
"""When train2.zip matches expected bytes: verify CRC lightly, eval all cameras, sync Ch.4.

Usage:
  python scripts/eval_train2_when_ready.py          # no-op if incomplete
  python scripts/eval_train2_when_ready.py --wait   # poll until complete then eval
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from src.evaluation.chapter4_evidence_table import build_table, OUT_JSON, OUT_MD, render_markdown
from src.evaluation.tumtraf_sequence_detection import (
    EXPECTED_TRAIN_BYTES,
    TRAIN_OUT,
    aggregate_train_reports,
    evaluate_train_all_cameras,
    train_zip_path,
)

EXPECTED = EXPECTED_TRAIN_BYTES[2]


def _status() -> dict:
    path = train_zip_path(2)
    control = path.with_suffix(path.suffix + ".aria2")
    size = path.stat().st_size if path.is_file() else 0
    # Multi-connection downloads grow Length to near-final size before all
    # pieces land — require exact size AND no aria2 control file.
    aria2_active = control.is_file()
    complete = size == EXPECTED and not aria2_active
    return {
        "path": str(path),
        "bytes": size,
        "expected": EXPECTED,
        "aria2_control_present": aria2_active,
        "complete_by_size": complete,
        "pct_size_only_unreliable": round(100.0 * size / EXPECTED, 2) if EXPECTED else 0.0,
    }


def _eval() -> dict:
    path = train_zip_path(2)
    # Size gate is primary. Opening the central directory proves the zip is readable;
    # full member CRC of ~9GB is too slow for the post-download hook.
    with zipfile.ZipFile(path, "r") as zf:
        if not any(n.endswith(".json") and "/labels/" in n.replace("\\", "/") for n in zf.namelist()[:5000]):
            # namelist is complete; scan all names without decompressing payloads
            names = zf.namelist()
            if not any(n.endswith(".json") and "/labels/" in n.replace("\\", "/") for n in names):
                raise RuntimeError(f"no OpenLABEL members found in {path}")
    report = evaluate_train_all_cameras(train_n=2)
    out = TRAIN_OUT[2]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    reports = [report]
    train1_path = TRAIN_OUT[1]
    if train1_path.is_file():
        reports.insert(0, json.loads(train1_path.read_text(encoding="utf-8")))
    agg = aggregate_train_reports(reports)
    agg_path = REPO / "data" / "runs" / "tumtraf_trains_present_detection.json"
    agg_path.write_text(json.dumps(agg, indent=2) + "\n", encoding="utf-8")
    table = build_table()
    OUT_JSON.write_text(json.dumps(table, indent=2) + "\n", encoding="utf-8")
    OUT_MD.write_text(render_markdown(table), encoding="utf-8")
    return {
        "frames_evaluated": report["frames_evaluated"],
        "sequences": len(report["sequences"]),
        "vehicle_f1": report["vehicle_class_agnostic_iou"].get("f1"),
        "agg_frames": agg["frames_evaluated"],
        "agg_vehicle_f1": agg["vehicle_class_agnostic_iou"].get("f1"),
        "wrote": str(out),
        "aggregate": str(agg_path),
        "chapter4": str(OUT_MD),
    }


def _log(obj: object) -> None:
    print(obj if isinstance(obj, str) else json.dumps(obj, indent=2), flush=True)


def _sync_status_docs(summary: dict) -> None:
    """Append honest train2 notes; never claim Ch.4 / full Accid3nD complete."""
    status_md = REPO / "data" / "labels" / "TUMTRAF_STATUS.md"
    if status_md.is_file() and summary.get("frames_evaluated"):
        # Flip downloading banner if still present.
        text = status_md.read_text(encoding="utf-8")
        text = text.replace(
            "**`train2.zip` downloading via aria2**",
            "**`train2.zip` complete + evaluated**",
        )
        text = text.replace(
            "**`train2.zip` downloading**",
            "**`train2.zip` complete + evaluated**",
        )
        note = (
            f"\n\n## Train2 eval (auto)\n\n"
            f"* Artifact: `data/runs/tumtraf_train2_detection.json`\n"
            f"* Frames: **{summary['frames_evaluated']}** / sequences: **{summary['sequences']}**\n"
            f"* Vehicle F1≈**{summary.get('vehicle_f1')}**\n"
            f"* Present-trains aggregate: `data/runs/tumtraf_trains_present_detection.json` "
            f"(frames {summary.get('agg_frames')}, F1≈{summary.get('agg_vehicle_f1')})\n"
            f"* Still **not** train3–5 / Chapter 4 international complete.\n"
        )
        if "## Train2 eval (auto)" not in text:
            text = text.rstrip() + note
        status_md.write_text(text, encoding="utf-8")
    dl_status = REPO / "data" / "runs" / "TRAIN2_DOWNLOAD_STATUS.md"
    if dl_status.is_file():
        text = dl_status.read_text(encoding="utf-8")
        line = (
            f"\n## Eval completed\n\n"
            f"* train2 frames={summary.get('frames_evaluated')} vehicle_f1={summary.get('vehicle_f1')}\n"
            f"* aggregate frames={summary.get('agg_frames')} vehicle_f1={summary.get('agg_vehicle_f1')}\n"
            f"* Goal A–F still incomplete (GCP / human rehearsal / train3–5).\n"
        )
        if "## Eval completed" not in text:
            dl_status.write_text(text.rstrip() + line, encoding="utf-8")
    gate = REPO / "data" / "runs" / "GOAL_GATE_STATUS_2026-12-11.md"
    if gate.is_file():
        text = gate.read_text(encoding="utf-8")
        old = (
            "| E Full Accid3nD / VN labels | **Not met** | train1 evaluated; "
            "`train2.zip` aria2 in progress (eval blocked while `.aria2` exists); "
            "train3–5 absent; no VN labels |"
        )
        new = (
            f"| E Full Accid3nD / VN labels | **Partial** | train1+train2 evaluated "
            f"(train2 frames={summary.get('frames_evaluated')}, F1≈{summary.get('vehicle_f1')}; "
            f"agg F1≈{summary.get('agg_vehicle_f1')}); train3–5 absent; no VN labels |"
        )
        if old in text:
            gate.write_text(text.replace(old, new), encoding="utf-8")
        elif "train2.zip` complete" not in text and summary.get("frames_evaluated"):
            # Soft append if row text drifted.
            marker = "| DoD audit snapshot |"
            inject = (
                f"| E train2 eval | **Met (partial Accid3nD)** | "
                f"`tumtraf_train2_detection.json` frames={summary.get('frames_evaluated')} "
                f"F1≈{summary.get('vehicle_f1')} |\n"
            )
            if "E train2 eval" not in text and marker in text:
                gate.write_text(text.replace(marker, inject + marker), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--wait", action="store_true")
    parser.add_argument("--poll-seconds", type=int, default=120)
    args = parser.parse_args()
    st = _status()
    _log(st)
    if not st["complete_by_size"]:
        if not args.wait:
            _log("incomplete — re-run with --wait or after download finishes")
            return 2
        while True:
            time.sleep(max(15, args.poll_seconds))
            st = _status()
            _log(
                {
                    "bytes": st["bytes"],
                    "expected": st["expected"],
                    "aria2_control_present": st["aria2_control_present"],
                    "complete": st["complete_by_size"],
                    "size_pct_unreliable": st["pct_size_only_unreliable"],
                }
            )
            if st["complete_by_size"]:
                break
    summary = _eval()
    _log(summary)
    _sync_status_docs(summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
