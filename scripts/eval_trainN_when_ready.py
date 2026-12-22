#!/usr/bin/env python3
"""When trainN.zip is complete (exact bytes, no .aria2): eval all cameras, refresh aggregate + Ch.4.

Usage:
  python scripts/eval_trainN_when_ready.py --train 3
  python scripts/eval_trainN_when_ready.py --train 3 --wait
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

from src.evaluation.chapter4_evidence_table import OUT_JSON, OUT_MD, build_table, render_markdown
from src.evaluation.tumtraf_sequence_detection import (
    EXPECTED_TRAIN_BYTES,
    TRAIN_OUT,
    aggregate_train_reports,
    evaluate_train_all_cameras,
    train_zip_path,
)


def _status(train_n: int) -> dict:
    path = train_zip_path(train_n)
    control = path.with_suffix(path.suffix + ".aria2")
    expected = EXPECTED_TRAIN_BYTES.get(train_n)
    size = path.stat().st_size if path.is_file() else 0
    aria2_active = control.is_file()
    complete = expected is not None and size == expected and not aria2_active
    return {
        "train": train_n,
        "path": str(path),
        "bytes": size,
        "expected": expected,
        "aria2_control_present": aria2_active,
        "complete": complete,
    }


def _log(obj: object) -> None:
    print(obj if isinstance(obj, str) else json.dumps(obj, indent=2), flush=True)


def _eval(train_n: int) -> dict:
    path = train_zip_path(train_n)
    with zipfile.ZipFile(path, "r") as zf:
        names = zf.namelist()
        if not any(n.endswith(".json") and "/labels/" in n.replace("\\", "/") for n in names):
            raise RuntimeError(f"no OpenLABEL members found in {path}")
    report = evaluate_train_all_cameras(train_n=train_n)
    out = TRAIN_OUT[train_n]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    reports = []
    for n, art in sorted(TRAIN_OUT.items()):
        if not art.is_file():
            continue
        loaded = json.loads(art.read_text(encoding="utf-8"))
        if not loaded.get("train_split"):
            loaded["train_split"] = n
        reports.append(loaded)
    if not any(int(r.get("train_split") or 0) == train_n for r in reports):
        reports.append(report)
    agg = aggregate_train_reports(reports)
    agg_path = REPO / "data" / "runs" / "tumtraf_trains_present_detection.json"
    agg_path.write_text(json.dumps(agg, indent=2) + "\n", encoding="utf-8")
    table = build_table()
    OUT_JSON.write_text(json.dumps(table, indent=2) + "\n", encoding="utf-8")
    OUT_MD.write_text(render_markdown(table), encoding="utf-8")
    return {
        "train": train_n,
        "frames_evaluated": report["frames_evaluated"],
        "sequences": len(report["sequences"]),
        "vehicle_f1": report["vehicle_class_agnostic_iou"].get("f1"),
        "agg_frames": agg["frames_evaluated"],
        "agg_vehicle_f1": agg["vehicle_class_agnostic_iou"].get("f1"),
        "trains_included": agg.get("trains_included"),
        "wrote": str(out),
        "aggregate": str(agg_path),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--train", type=int, required=True, choices=sorted(EXPECTED_TRAIN_BYTES))
    parser.add_argument("--wait", action="store_true")
    parser.add_argument("--poll-seconds", type=int, default=60)
    args = parser.parse_args()
    st = _status(args.train)
    _log(st)
    if not st["complete"]:
        if not args.wait:
            _log("incomplete — re-run with --wait after download finishes")
            return 2
        while True:
            time.sleep(max(15, args.poll_seconds))
            st = _status(args.train)
            _log(st)
            if st["complete"]:
                break
    summary = _eval(args.train)
    _log(summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
