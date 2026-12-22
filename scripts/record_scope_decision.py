#!/usr/bin/env python3
"""Record advisor/author scope decisions into SIGNED markdown files.

Does NOT invent decisions. You must pass --gcp and --ch4 explicitly.

Examples:
  python scripts/record_scope_decision.py --gcp A --ch4 A --author "Thanh Nha" --advisor "Thay X" --date 2026-12-11
  python scripts/record_scope_decision.py --gcp B --ch4 B --author "TN" --advisor "..." --date 2026-12-11 --ch4-extras "CADP HD boxes"
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from src.reporting.scope_decision import write_scope_decisions  # noqa: E402

RUNS = REPO / "data" / "runs"


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--gcp", required=True, choices=["A", "B", "a", "b"])
    p.add_argument("--ch4", required=True, choices=["A", "B", "a", "b"])
    p.add_argument("--author", required=True)
    p.add_argument("--advisor", required=True)
    p.add_argument("--date", required=True, help="YYYY-MM-DD or local date string")
    p.add_argument("--ch4-extras", default="", help="Required if --ch4 B")
    p.add_argument("--apply", action="store_true", help="Also run apply_signed_scope_gates.py")
    args = p.parse_args()

    try:
        paths = write_scope_decisions(
            RUNS,
            gcp=args.gcp,
            ch4=args.ch4,
            author=args.author,
            advisor=args.advisor,
            date=args.date,
            ch4_extras=args.ch4_extras,
        )
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc

    print(f"wrote {paths['gcp']}")
    print(f"wrote {paths['ch4']}")
    if args.apply:
        import subprocess

        py = REPO / ".venv" / "Scripts" / "python.exe"
        exe = str(py if py.is_file() else sys.executable)
        subprocess.run([exe, str(REPO / "scripts" / "apply_signed_scope_gates.py")], cwd=str(REPO), check=False)
        subprocess.run([exe, str(REPO / "scripts" / "goal_close_audit.py")], cwd=str(REPO), check=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
