"""Record advisor/author GCP + Chapter 4 scope decisions — does not invent choices."""

from __future__ import annotations

from pathlib import Path


GCP_SIGNED_NAME = "GCP_SCOPE_DECISION_SIGNED.md"
CH4_SIGNED_NAME = "CHAPTER4_SCOPE_DECISION_SIGNED.md"


def gcp_body(opt: str, author: str, advisor: str, date: str) -> str:
    chosen = "A" if opt.upper() == "A" else "B"
    return f"""# GCP scope decision — SIGNED

Date: {date}
Author: {author}
Advisor: {advisor}

SELECTED: {chosen}

## Choice

{"### Option A — Keep assumed 3.5 m lane prior (out of thesis scope for surveyed GCP)" if chosen == "A" else "### Option B — Provide surveyed GCP / measured lane width"}

{"Cold-path CADP accepted clips remain labeled assumed 3.5 m. Do not claim surveyed GCP or field-calibrated metres." if chosen == "A" else "Surveyed points or taped lane width required under data/calibrations/ with provenance; re-run cold-path before metric field claims."}

[x] Chọn Option {chosen}

Ký tắt tác giả: {author}  Thầy: {advisor}  Ngày: {date}
"""


def ch4_body(opt: str, author: str, advisor: str, date: str, extras: str = "") -> str:
    chosen = "A" if opt.upper() == "A" else "B"
    extras_line = extras.strip() or "(listed by advisor)"
    return f"""# Chapter 4 international scope — SIGNED

Date: {date}
Author: {author}
Advisor: {advisor}

SELECTED: {chosen}

## Context

Accid3nD train1–5 evaluated (67209 frames, F1≈0.71). CADP coverage/practice only (no HD boxes). No VN independent labels. chapter4_international_accuracy_complete remains false unless extras close gaps.

## Choice

{"### Option A — Accept thesis scope (Accid3nD train1–5 + CADP coverage + simulation)" if chosen == "A" else "### Option B — Require extras before locking Chapter 4"}

{"Do not claim CADP box P/R or VN field CCTV accuracy tables." if chosen == "A" else f"Required extras: {extras_line}"}

[x] Chọn Option {chosen}

Ký tắt tác giả: {author}  Thầy: {advisor}  Ngày: {date}
"""


def normalize_option(raw: str, *, field: str) -> str:
    value = str(raw or "").strip().upper()
    if value not in {"A", "B"}:
        raise ValueError(f"{field} must be A or B")
    return value


def write_scope_decisions(
    runs_dir: Path,
    *,
    gcp: str,
    ch4: str,
    author: str,
    advisor: str,
    date: str,
    ch4_extras: str = "",
) -> dict[str, Path]:
    """Write SIGNED markdown files. Raises ValueError on invalid input."""
    gcp_opt = normalize_option(gcp, field="gcp")
    ch4_opt = normalize_option(ch4, field="ch4")
    author_s = (author or "").strip()
    advisor_s = (advisor or "").strip()
    date_s = (date or "").strip()
    if not author_s:
        raise ValueError("author is required")
    if not advisor_s:
        raise ValueError("advisor is required")
    if not date_s:
        raise ValueError("date is required")
    extras = (ch4_extras or "").strip()
    if ch4_opt == "B" and not extras:
        raise ValueError("ch4 B requires ch4_extras")

    runs_dir.mkdir(parents=True, exist_ok=True)
    gcp_path = runs_dir / GCP_SIGNED_NAME
    ch4_path = runs_dir / CH4_SIGNED_NAME
    gcp_path.write_text(gcp_body(gcp_opt, author_s, advisor_s, date_s), encoding="utf-8")
    ch4_path.write_text(ch4_body(ch4_opt, author_s, advisor_s, date_s, extras), encoding="utf-8")
    return {"gcp": gcp_path, "ch4": ch4_path}
