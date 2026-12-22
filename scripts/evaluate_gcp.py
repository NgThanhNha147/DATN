#!/usr/bin/env python3
"""Evaluate a filled ground-control-point template.

Examples
--------
python scripts/evaluate_gcp.py data/calibrations/demo_cadp_vivu_tbone_gcp_template.json
python scripts/evaluate_gcp.py template.json --json-out data/runs/gcp.json --markdown-out data/runs/gcp.md
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.calibration.gcp_report import evaluate_gcp_file, write_gcp_report  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate GCP measurements and report homography RMSE.")
    parser.add_argument("template", type=Path, help="filled GCP JSON template")
    parser.add_argument("--json-out", type=Path, help="optional JSON report path")
    parser.add_argument("--markdown-out", type=Path, help="optional Markdown report path")
    args = parser.parse_args()

    report = evaluate_gcp_file(args.template)
    if args.json_out:
        write_gcp_report(report, args.json_out, args.markdown_out)
    elif args.markdown_out:
        args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
        args.markdown_out.write_text(report.markdown + "\n", encoding="utf-8")
    print(report.markdown)
    return 0 if report.payload["status"] == "passed" else 2


if __name__ == "__main__":
    raise SystemExit(main())
