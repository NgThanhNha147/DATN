# Goal A–F — remaining blockers (honest)

Updated: 2026-12-22 — `goal_close_audit.py` reports one machine blocker plus three human/scope blockers. The live catalog has no accepted crash-analysis stream, so the goal remains active. **No UpdateGoal complete.**  
Hub: http://127.0.0.1:8080/advisor · Scope UI: http://127.0.0.1:8080/advisor/scope · Sign sheets: http://127.0.0.1:8080/advisor/sign-sheets · Rehearsal: http://127.0.0.1:8080/advisor/rehearsal · Demo monitoring: http://127.0.0.1:8080/?stream=demo_cadp_ptz423&tab=giam-sat

## Software / evidence already on disk

* Gates A, B, C except surveyed GCP, E Accid3nD train-split eval, F docs/API smoke: see the current `GOAL_CLOSE_AUDIT.json`. Archived CADP cold-path reports remain available for traceability and are not current accepted results.
* Accid3nD: **67209** frames micro-avg, vehicle F1≈**0.7149**.
* Live advisor demo stream: `demo_cadp_ptz423`, first pass only (279 frames). Contact is unconfirmed and the live catalog has no `accepted` case. [Demo script](DEMO_CLICK_PATH_TONIGHT.md)
* Media verified: `demo_cadp_ptz423.mp4` + `_{pre,impact,post,thumb}.jpg` + RRD `data/rrd/demo_cadp_ptz423.rrd` (HTTP 200).
* Map honesty: Giám sát ENU overlay = illustrative GIS pin; **3D reconstruction = Pháp y tab** (`UrbanMapTwin` disclaimer). Script + pitch + QA + click-path đồng bộ câu nói này.
* `verify_project.ps1` **PASSED** ~20:13 (lifespan + atomic catalog + Prior 3,5 m UI). Stale `_smoke_api_*.json` refreshed from live API.
* Watcher: single Hidden `watch_signed_scope_gates.py` (venv shim PID ~15652 + uv child; one logical instance).

## Blocked on human / advisor (agent cannot close alone)

| # | Blocker | What clears it | Artifact to write |
| --- | --- | --- | --- |
| 1 | Surveyed GCP **or** out-of-scope policy | Advisor/author pick Option A or B on `/advisor/scope` (confirm checkbox) | `GCP_SCOPE_DECISION_SIGNED.md` |
| 2 | Chapter 4 scope | Accept Accid3nD+CADP coverage (Option A) **or** list required extras (Option B) on `/advisor/scope` | `CHAPTER4_SCOPE_DECISION_SIGNED.md` |
| 3 | Timed defense/advisor rehearsal | Human runs `/advisor/rehearsal` (or stopwatch) and confirms | Fill `HUMAN_REHEARSAL_LOG.md` (no agent-invented duration) |

| 4 | Current accepted crash analysis | Verify a continuous real collision with an exact time and reviewed pair before publishing 3D | New reviewed event label and current accepted catalog run |

Machine check: `python scripts/apply_signed_scope_gates.py` → `SIGNED_SCOPE_APPLY_STATUS.json`.  
When signed files include `SELECTED: A|B`, the script patches `GOAL_GATE_STATUS_2026-12-11.md` (does **not** invent signatures or flip Ch.4 `complete=true`).

## Explicitly out of automatic completion

* Inventing surveyed metres / GCP points
* Marking `chapter4_international_accuracy_complete=true` without scope decision or new GT
* Treating machine API smoke as human rehearsal
