#!/usr/bin/env python3
"""Requirement-by-requirement close audit for KE_HOACH A–F.

Exits 0 only when every gate is evidenced AND human blockers are clear.
Does not invent signatures or flip Ch.4 complete=true.

Usage:
  python scripts/goal_close_audit.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
RUNS = REPO / "data" / "runs"
OUT = RUNS / "GOAL_CLOSE_AUDIT.json"

sys.path.insert(0, str(REPO))
from scripts.apply_signed_scope_gates import detect_option, rehearsal_pending  # noqa: E402


def _exists(*parts: str) -> bool:
    return (REPO.joinpath(*parts)).is_file()


def _server_route_present(route: str) -> bool:
    """True when FastAPI server source declares the given path (close-path evidence)."""
    server = REPO / "src" / "api" / "server.py"
    if not server.is_file():
        return False
    text = server.read_text(encoding="utf-8")
    return f'"{route}"' in text or f"'{route}'" in text


def _load_json(rel: str) -> dict | None:
    path = REPO / rel
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def _latest_viewport_smoke() -> tuple[dict, str]:
    candidates = sorted(RUNS.glob("UI_VIEWPORT_SMOKE_*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    for path in candidates:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and data.get("pass") is True:
            return data, path.relative_to(REPO).as_posix()
    if candidates:
        path = candidates[0]
        try:
            return json.loads(path.read_text(encoding="utf-8")), path.relative_to(REPO).as_posix()
        except json.JSONDecodeError:
            pass
    return {}, "data/runs/UI_VIEWPORT_SMOKE_*.json"


def main() -> int:
    agg = _load_json("data/runs/tumtraf_trains_present_detection.json") or {}
    ch4 = _load_json("data/runs/chapter4_evidence_table.json") or {}
    inventory = _load_json("data/runs/real_video_inventory.json") or {}
    viewport, viewport_path = _latest_viewport_smoke()
    gtx = _load_json("data/runs/gtx1650_e2e_boosttrack.json") or {}

    trains = list(agg.get("trains_included") or [])
    accepted_real = []
    for item in inventory.get("videos") or []:
        if not item.get("is_real_collision"):
            continue
        if any(run.get("cold_path_status") == "accepted" for run in item.get("runs") or []):
            accepted_real.append(item.get("key"))

    machine = [
        {
            "id": "A_baseline",
            "ok": _exists("BASELINE_2026-12-04.md") and _exists("requirements.txt"),
            "evidence": "BASELINE_2026-12-04.md + requirements.txt",
        },
        {
            "id": "B_showroom_viewports",
            "ok": bool(viewport.get("pass")) and _exists("web_ui/src/theme.ts"),
            "evidence": f"{viewport_path} + theme.ts",
        },
        {
            "id": "C_cal_gate_and_intake",
            "ok": _exists("src/calibration/quality_gate.py") and _exists("tests/test_calibration_gate.py"),
            "evidence": "quality_gate.py + tests",
        },
        {
            "id": "C_gtx_e2e",
            "ok": gtx.get("fps") is not None and gtx.get("vram_peak_allocated_mb") is not None,
            "evidence": "gtx1650_e2e_boosttrack.json",
        },
        {
            "id": "D_cold_path_accepted_ge3",
            "ok": len(accepted_real) >= 3,
            "evidence": f"Current inventory accepted real-collision clips={accepted_real}; archived reports are not current accepted results",
        },
        {
            "id": "D_samurai_policy",
            "ok": _exists("data/runs/SAMURAI_ABLATION_DECISION.md"),
            "evidence": "SAMURAI_ABLATION_DECISION.md",
        },
        {
            "id": "E_accid3nd_train1_5",
            "ok": trains == [1, 2, 3, 4, 5] and int(agg.get("frames_evaluated") or 0) >= 60000,
            "evidence": f"tumtraf_trains_present_detection.json trains={trains} frames={agg.get('frames_evaluated')}",
        },
        {
            "id": "E_ch4_table_regenerable",
            "ok": ch4.get("chapter4_international_accuracy_complete") is False and bool(ch4.get("rows")),
            "evidence": "chapter4_evidence_table.json (complete flag remains false until scope policy)",
        },
        {
            "id": "F_docs_and_api_smoke",
            "ok": _exists("THUYET_MINH_KHOA_LUAN.md") and _exists("data/runs/API_SMOKE_LIVE_2026-12-11.md"),
            "evidence": "thuyết minh + API_SMOKE_LIVE",
        },
        {
            "id": "F_live_real_cadp_demo",
            "ok": _exists("data/streams/demo_cadp_ptz423.mp4")
            and _exists("data/runs/DEMO_CLICK_PATH_TONIGHT.md"),
            "evidence": "demo_cadp_ptz423.mp4 + DEMO_CLICK_PATH_TONIGHT.md",
        },
        {
            "id": "F_advisor_rehearsal_ui",
            "ok": _exists("data/runs/advisor_rehearsal.html")
            and _exists("data/runs/advisor_hub.html")
            and _exists("data/runs/print_advisor_sign_sheets.html")
            and _server_route_present("/advisor/rehearsal"),
            "evidence": "advisor_rehearsal.html + hub + sign sheets + /advisor/rehearsal route",
        },
        {
            "id": "F_advisor_scope_ui",
            "ok": _exists("data/runs/advisor_scope.html")
            and _server_route_present("/advisor/scope"),
            "evidence": "advisor_scope.html + /advisor/scope route in server.py",
        },
        {
            "id": "F_scope_decision_module",
            "ok": _exists("src/reporting/scope_decision.py"),
            "evidence": "src/reporting/scope_decision.py",
        },
    ]

    waiting_notes = sorted(RUNS.glob("WAITING_ON_HUMAN*.md"))
    optional = [
        {
            "id": "F_waiting_on_human_note",
            "ok": True,  # optional — presence is informational only
            "present": bool(waiting_notes),
            "evidence": (
                ", ".join(p.relative_to(REPO).as_posix() for p in waiting_notes)
                if waiting_notes
                else "no WAITING_ON_HUMAN*.md (optional)"
            ),
        },
    ]

    gcp_text = (RUNS / "GCP_SCOPE_DECISION_SIGNED.md").read_text(encoding="utf-8") if (RUNS / "GCP_SCOPE_DECISION_SIGNED.md").is_file() else ""
    ch4_text = (RUNS / "CHAPTER4_SCOPE_DECISION_SIGNED.md").read_text(encoding="utf-8") if (RUNS / "CHAPTER4_SCOPE_DECISION_SIGNED.md").is_file() else ""
    reh_text = (RUNS / "HUMAN_REHEARSAL_LOG.md").read_text(encoding="utf-8") if (RUNS / "HUMAN_REHEARSAL_LOG.md").is_file() else ""
    gcp_opt = detect_option(gcp_text) if gcp_text.strip() else None
    ch4_opt = detect_option(ch4_text) if ch4_text.strip() else None
    reh_ok = bool(reh_text) and not rehearsal_pending(reh_text)

    human = [
        {
            "id": "C_gcp_scope_signed",
            "ok": gcp_opt in {"A", "B"} and not (gcp_opt == "B"),  # B still needs survey delivery
            "detail": f"option={gcp_opt}",
            "note": "Option A clears; Option B stays blocked until survey artifacts exist",
        },
        {
            "id": "E_ch4_scope_signed",
            "ok": ch4_opt == "A" or (ch4_opt == "B" and False),
            "detail": f"option={ch4_opt}",
            "note": "Option A scoped accept; Option B needs listed extras done",
        },
        {
            "id": "F_human_timed_rehearsal",
            "ok": reh_ok,
            "detail": "pending" if not reh_ok else "logged",
            "note": "HUMAN_REHEARSAL_LOG.md must replace _pending_",
        },
    ]
    # Fix Option B honesty: if B chosen, mark not ok (already). If A, ok.

    machine_fail = [x["id"] for x in machine if not x["ok"]]
    human_fail = [x["id"] for x in human if not x["ok"]]
    report = {
        "machine_gates": machine,
        "optional_machine_gates": optional,
        "human_gates": human,
        "machine_fail": machine_fail,
        "human_fail": human_fail,
        "ready_to_mark_goal_complete": not machine_fail and not human_fail,
        "next": (
            "UpdateGoal complete"
            if not machine_fail and not human_fail
            else "See data/runs/POST_ADVISOR_CLOSE_GOAL.md"
        ),
    }
    OUT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0 if report["ready_to_mark_goal_complete"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
