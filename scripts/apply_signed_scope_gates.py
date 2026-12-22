#!/usr/bin/env python3
"""Apply gate status updates ONLY when signed scope files exist.

Does not invent signatures. Safe to re-run.

Detects options via (first match wins):
  - line containing ``SELECTED: A`` / ``SELECTED: B``
  - checked box ``[x]`` / ``☑`` near ``Option A`` or ``Option B``
  - ``Chọn Option A`` / ``Chọn Option B`` with ``[x]`` / ``☑`` on same line

Usage:
  python scripts/apply_signed_scope_gates.py
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
RUNS = REPO / "data" / "runs"
GCP_SIGNED = RUNS / "GCP_SCOPE_DECISION_SIGNED.md"
CH4_SIGNED = RUNS / "CHAPTER4_SCOPE_DECISION_SIGNED.md"
GOAL_GATE = RUNS / "GOAL_GATE_STATUS_2026-12-11.md"
GCP_GATE = RUNS / "GCP_CALIBRATION_GATE.md"
OUT = RUNS / "SIGNED_SCOPE_APPLY_STATUS.json"
REHEARSAL = RUNS / "HUMAN_REHEARSAL_LOG.md"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def detect_option(text: str) -> str | None:
    if not text.strip():
        return None
    m = re.search(r"SELECTED:\s*([ABab])\b", text)
    if m:
        return m.group(1).upper()
    for opt in ("A", "B"):
        patterns = [
            rf"^\s*(?:\[x\]|☑|\[X\])\s*.*Option\s*{opt}\b",
            rf"^\s*(?:\[x\]|☑|\[X\])\s*.*Chọn\s+Option\s*{opt}\b",
            rf"Option\s*{opt}[^\n]*(?:\[x\]|☑)",
        ]
        for pat in patterns:
            if re.search(pat, text, flags=re.IGNORECASE | re.MULTILINE):
                return opt
    return None


def rehearsal_pending(text: str) -> bool:
    return bool(re.search(r"\|\s*_pending_\s*\|", text))


def _patch_goal_gate(gcp_opt: str | None, ch4_opt: str | None, rehearsal_done: bool) -> list[str]:
    actions: list[str] = []
    if not GOAL_GATE.is_file():
        return ["GOAL_GATE_STATUS missing — skip patch"]
    text = GOAL_GATE.read_text(encoding="utf-8")
    original = text

    if gcp_opt == "A":
        text = re.sub(
            r"\| C Surveyed GCP prior \| \*\*[^*]+\*\* \|[^\n]*\|",
            "| C Surveyed GCP prior | **Out of scope (Option A signed)** | "
            "`GCP_SCOPE_DECISION_SIGNED.md` — assumed 3.5 m kept; no surveyed GCP claim |",
            text,
            count=1,
        )
        actions.append("GOAL_GATE: GCP → Out of scope (Option A)")
    elif gcp_opt == "B":
        text = re.sub(
            r"\| C Surveyed GCP prior \| \*\*[^*]+\*\* \|[^\n]*\|",
            "| C Surveyed GCP prior | **In progress (Option B signed)** | "
            "`GCP_SCOPE_DECISION_SIGNED.md` — survey required before metric field claims |",
            text,
            count=1,
        )
        actions.append("GOAL_GATE: GCP → In progress (Option B)")

    if ch4_opt == "A":
        text = re.sub(
            r"\| E Regenerable benchmarks \| \*\*[^*]+\*\* \|[^\n]*\|",
            "| E Regenerable benchmarks | **Scoped accepted (Option A signed)** | "
            "Accid3nD train1–5 + CADP coverage; `CHAPTER4_SCOPE_DECISION_SIGNED.md`; "
            "still not CADP box P/R or VN GT |",
            text,
            count=1,
        )
        actions.append("GOAL_GATE: Ch.4 scope → Scoped accepted (Option A)")
    elif ch4_opt == "B":
        text = re.sub(
            r"\| E Regenerable benchmarks \| \*\*[^*]+\*\* \|[^\n]*\|",
            "| E Regenerable benchmarks | **Extras required (Option B signed)** | "
            "See `CHAPTER4_SCOPE_DECISION_SIGNED.md` for mandated additions |",
            text,
            count=1,
        )
        actions.append("GOAL_GATE: Ch.4 scope → Extras required (Option B)")

    if rehearsal_done:
        text = re.sub(
            r"\| F Human timed rehearsal \| \*\*[^*]+\*\* \|[^\n]*\|",
            "| F Human timed rehearsal | **Met (logged)** | `HUMAN_REHEARSAL_LOG.md` |",
            text,
            count=1,
        )
        actions.append("GOAL_GATE: rehearsal → Met")

    if text != original:
        GOAL_GATE.write_text(text, encoding="utf-8")
        actions.append(f"wrote {GOAL_GATE.name}")
    return actions


def _patch_gcp_calibration_gate(gcp_opt: str | None) -> list[str]:
    if gcp_opt != "A" or not GCP_GATE.is_file():
        return []
    text = GCP_GATE.read_text(encoding="utf-8")
    if "Option A signed" in text:
        return ["GCP_CALIBRATION_GATE already notes Option A"]
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    note = (
        f"\n\n## Scope decision ({stamp})\n\n"
        f"**Option A signed** — see `GCP_SCOPE_DECISION_SIGNED.md`. "
        f"Surveyed-GCP remains out of thesis scope; keep assumed 3.5 m wording.\n"
    )
    GCP_GATE.write_text(text.rstrip() + note, encoding="utf-8")
    return ["appended Option A note to GCP_CALIBRATION_GATE.md"]


def main() -> int:
    gcp_text = _read(GCP_SIGNED)
    ch4_text = _read(CH4_SIGNED)
    gcp_opt = detect_option(gcp_text) if gcp_text.strip() else None
    ch4_opt = detect_option(ch4_text) if ch4_text.strip() else None
    reh_text = _read(REHEARSAL)
    reh_done = bool(reh_text) and not rehearsal_pending(reh_text)

    status: dict = {
        "checked_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "gcp_signed_file_present": bool(gcp_text.strip()),
        "chapter4_signed_file_present": bool(ch4_text.strip()),
        "gcp_option": gcp_opt,
        "chapter4_option": ch4_opt,
        "rehearsal_logged": reh_done,
        "actions": [],
        "still_blocking_goal_complete": [],
        "note": (
            "Does not set chapter4_international_accuracy_complete=true. "
            "Option A only records scoped acceptance in GOAL_GATE."
        ),
    }

    if not gcp_text.strip():
        status["still_blocking_goal_complete"].append("missing_GCP_SCOPE_DECISION_SIGNED.md")
        status["actions"].append("print GCP_SCOPE_DECISION_FOR_ADVISOR_SIGN.md")
    elif gcp_opt is None:
        status["still_blocking_goal_complete"].append("GCP_SIGNED_present_but_option_unclear")
        status["actions"].append("add line `SELECTED: A` or `SELECTED: B` to signed GCP file")
    else:
        status["actions"].extend(_patch_goal_gate(gcp_opt, None, False))
        status["actions"].extend(_patch_gcp_calibration_gate(gcp_opt))
        if gcp_opt == "B":
            status["still_blocking_goal_complete"].append("GCP_Option_B_survey_not_delivered")

    if not ch4_text.strip():
        status["still_blocking_goal_complete"].append("missing_CHAPTER4_SCOPE_DECISION_SIGNED.md")
        status["actions"].append("print CHAPTER4_SCOPE_DECISION_FOR_ADVISOR_SIGN.md")
    elif ch4_opt is None:
        status["still_blocking_goal_complete"].append("CHAPTER4_SIGNED_present_but_option_unclear")
        status["actions"].append("add line `SELECTED: A` or `SELECTED: B` to signed Ch.4 file")
    else:
        status["actions"].extend(_patch_goal_gate(None, ch4_opt, False))
        if ch4_opt == "B":
            status["still_blocking_goal_complete"].append("CHAPTER4_Option_B_extras_not_done")

    if not reh_done:
        status["still_blocking_goal_complete"].append("human_timed_rehearsal_unlogged")
    else:
        status["actions"].extend(_patch_goal_gate(None, None, True))

    # Re-run combined patch once if multiple opts present (avoid partial double writes)
    if gcp_opt or ch4_opt or reh_done:
        # already patched incrementally; fine
        pass

    OUT.write_text(json.dumps(status, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(status, indent=2))
    # exit 0 always — blockers are data, not script failure
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
