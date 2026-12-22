#!/usr/bin/env python3
"""Record a timed human rehearsal into HUMAN_REHEARSAL_LOG.md.

Does NOT invent a rehearsal. Caller must pass a real stopwatch duration.

Example:
  python scripts/record_human_rehearsal.py --date 2026-12-11 --duration 9:48 --slips "OK" --next "none"
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from src.reporting.human_rehearsal_log import (  # noqa: E402
    DEFAULT_SCRIPT,
    write_rehearsal_row,
)

LOG = REPO / "data" / "runs" / "HUMAN_REHEARSAL_LOG.md"


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--date", required=True, help="YYYY-MM-DD")
    p.add_argument("--duration", required=True, help="mm:ss or decimal minutes")
    p.add_argument("--script", default=DEFAULT_SCRIPT)
    p.add_argument("--slips", default="—")
    p.add_argument("--next", dest="next_fix", default="—")
    p.add_argument("--apply", action="store_true", help="Also run apply_signed_scope_gates.py")
    args = p.parse_args()

    try:
        row = write_rehearsal_row(
            LOG,
            date=args.date,
            duration=args.duration,
            script=args.script,
            slips=args.slips,
            next_fix=args.next_fix,
        )
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc

    print(f"Wrote rehearsal row → {LOG.relative_to(REPO)}")
    print(row)

    if args.apply:
        from scripts.apply_signed_scope_gates import main as apply_main

        return int(apply_main() or 0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
