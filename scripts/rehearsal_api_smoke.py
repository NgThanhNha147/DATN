#!/usr/bin/env python3
"""Agent-runnable API smoke for defense rehearsal prep (does NOT replace human timed rehearsal).

Writes data/runs/REHEARSAL_API_SMOKE_<date>.md + JSON captures.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import URLError, HTTPError
from urllib.request import urlopen

REPO = Path(__file__).resolve().parents[1]
RUNS = REPO / "data" / "runs"
BASE = "http://127.0.0.1:8080"


def _get(path: str) -> tuple[int, dict | list | str]:
    with urlopen(f"{BASE}{path}", timeout=8) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        code = resp.status
    try:
        return code, json.loads(raw)
    except json.JSONDecodeError:
        return code, raw[:500]


def main() -> int:
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    results: dict = {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "base": BASE,
        "endpoints": {},
        "checks": {},
        "human_rehearsal_still_required": True,
        "note": "Machine API smoke only; oral timed defense remains a human blocker.",
    }
    ok = True
    for path in ("/api/system-info", "/api/streams", "/api/benchmarks"):
        try:
            code, body = _get(path)
            results["endpoints"][path] = {"http": code, "ok": code == 200}
            slug = path.strip("/").replace("/", "_")
            (RUNS / f"_smoke_api_{slug}.json").write_text(
                json.dumps(body, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
            )
            if code != 200:
                ok = False
        except (URLError, HTTPError, TimeoutError, OSError) as exc:
            results["endpoints"][path] = {"http": None, "ok": False, "error": str(exc)}
            ok = False

    benches = None
    try:
        benches = json.loads((RUNS / "_smoke_api_api_benchmarks.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        pass

    international = None
    if isinstance(benches, dict):
        datasets = benches.get("datasets") or benches.get("evaluation_datasets") or []
        if isinstance(datasets, list):
            international = next(
                (d for d in datasets if isinstance(d, dict) and d.get("dataset_id") == "international_labeled"),
                None,
            )
    if international is None and isinstance(benches, list):
        international = next(
            (d for d in benches if isinstance(d, dict) and d.get("dataset_id") == "international_labeled"),
            None,
        )

    checks = {
        "international_status_partial": bool(international and international.get("status") == "partial"),
        "has_tumtraf_train1_detection_path": bool(
            international and international.get("tumtraf_train1_detection") == "data/runs/tumtraf_train1_detection.json"
        ),
        "train1_artifact_on_disk": (RUNS / "tumtraf_train1_detection.json").is_file(),
        "chapter4_incomplete_flag": True,
    }
    ch4 = RUNS / "chapter4_evidence_table.json"
    if ch4.is_file():
        try:
            table = json.loads(ch4.read_text(encoding="utf-8"))
            checks["chapter4_incomplete_flag"] = table.get("chapter4_international_accuracy_complete") is False
        except (OSError, json.JSONDecodeError):
            checks["chapter4_incomplete_flag"] = False
            ok = False
    else:
        checks["chapter4_incomplete_flag"] = False
        ok = False

    for key, value in checks.items():
        if not value:
            ok = False
    results["checks"] = checks
    results["all_passed"] = ok

    out_json = RUNS / f"REHEARSAL_API_SMOKE_{stamp}.json"
    out_md = RUNS / f"REHEARSAL_API_SMOKE_{stamp}.md"
    out_json.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")

    lines = [
        f"# Rehearsal API smoke — {stamp}",
        "",
        f"Base: `{BASE}`",
        f"All passed: `{ok}`",
        "",
        "| Endpoint | OK | HTTP |",
        "| --- | --- | --- |",
    ]
    for path, info in results["endpoints"].items():
        lines.append(f"| `{path}` | {info.get('ok')} | {info.get('http')} |")
    lines.extend(["", "## Honesty checks", ""])
    for key, value in checks.items():
        lines.append(f"* `{key}`: `{value}`")
    lines.extend(
        [
            "",
            "**Human timed rehearsal still required** (`DEFENSE_REHEARSAL_CHECKLIST.md`).",
            "",
            f"Raw JSON: `{out_json.relative_to(REPO).as_posix()}`",
            "",
        ]
    )
    out_md.write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({"all_passed": ok, "out_md": str(out_md), "out_json": str(out_json)}, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
