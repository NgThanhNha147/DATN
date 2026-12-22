#!/usr/bin/env python3
"""Poll for signed scope / rehearsal artifacts and run apply_signed_scope_gates.

Does not invent signatures. Exits 0 when still_blocking_goal_complete is empty.

Usage:
  python scripts/watch_signed_scope_gates.py --poll-seconds 30
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
APPLY = REPO / "scripts" / "apply_signed_scope_gates.py"
AUDIT = REPO / "scripts" / "goal_close_audit.py"
STATUS = REPO / "data" / "runs" / "SIGNED_SCOPE_APPLY_STATUS.json"
CLEARED = REPO / "data" / "runs" / "HUMAN_BLOCKERS_CLEARED.json"
PY = REPO / ".venv" / "Scripts" / "python.exe"


def _python() -> str:
    return str(PY if PY.is_file() else sys.executable)


def _run_apply() -> dict:
    subprocess.run([_python(), str(APPLY)], cwd=str(REPO), check=False)
    if not STATUS.is_file():
        return {"still_blocking_goal_complete": ["apply_did_not_write_status"]}
    return json.loads(STATUS.read_text(encoding="utf-8"))


def _run_close_audit() -> dict:
    subprocess.run([_python(), str(AUDIT)], cwd=str(REPO), check=False)
    audit_path = REPO / "data" / "runs" / "GOAL_CLOSE_AUDIT.json"
    if not audit_path.is_file():
        return {"ready_to_mark_goal_complete": False}
    return json.loads(audit_path.read_text(encoding="utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--poll-seconds", type=int, default=30)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    while True:
        status = _run_apply()
        blockers = status.get("still_blocking_goal_complete") or []
        print(json.dumps({"blockers": blockers, "actions": status.get("actions")}, indent=2), flush=True)
        if not blockers:
            audit = _run_close_audit()
            payload = {
                "cleared_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "still_blocking_goal_complete": [],
                "ready_to_mark_goal_complete": bool(audit.get("ready_to_mark_goal_complete")),
                "next": "Tell the agent: da ky + dien tap xong — de UpdateGoal complete",
            }
            CLEARED.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
            print("ALL_HUMAN_BLOCKERS_CLEARED", flush=True)
            print(json.dumps(payload, indent=2), flush=True)
            return 0 if payload["ready_to_mark_goal_complete"] else 3
        if args.once:
            return 2
        time.sleep(max(10, args.poll_seconds))


if __name__ == "__main__":
    raise SystemExit(main())
