"""Write timed human rehearsal rows — does not invent durations."""

from __future__ import annotations

import re
from pathlib import Path

DEFAULT_SCRIPT = "ADVISOR_SPEAKING_SCRIPT_10MIN.md"


def normalize_duration(raw: str) -> str:
    text = str(raw).strip()
    if re.fullmatch(r"\d{1,2}:\d{2}", text):
        minutes, seconds = text.split(":")
        sec = int(seconds)
        if sec >= 60:
            raise ValueError("seconds in duration must be 00–59")
        return f"{int(minutes)}:{sec:02d}"
    if re.fullmatch(r"\d+(\.\d+)?", text):
        total = float(text)
        minutes = int(total)
        sec = int(round((total - minutes) * 60))
        if sec == 60:
            minutes += 1
            sec = 0
        return f"{minutes}:{sec:02d}"
    raise ValueError("duration must look like 9:48 or 9.8 (decimal minutes)")


def duration_to_seconds(duration: str) -> int:
    normalized = normalize_duration(duration)
    minutes, seconds = normalized.split(":")
    return int(minutes) * 60 + int(seconds)


def write_rehearsal_row(
    log_path: Path,
    *,
    date: str,
    duration: str,
    script: str = DEFAULT_SCRIPT,
    slips: str = "—",
    next_fix: str = "—",
) -> str:
    duration_norm = normalize_duration(duration)
    row = (
        f"| {date.strip()} | {duration_norm} | `{script.strip() or DEFAULT_SCRIPT}` | "
        f"{(slips or '—').strip() or '—'} | {(next_fix or '—').strip() or '—'} |"
    )
    text = log_path.read_text(encoding="utf-8") if log_path.is_file() else ""
    if not text.strip():
        text = (
            "# Human timed rehearsal log\n\n"
            "| Date | Duration (min:sec) | Script used | Main slips | Next fix |\n"
            "| --- | ---: | --- | --- | --- |\n"
            "| _pending_ | — | `ADVISOR_SPEAKING_SCRIPT_10MIN.md` | — | Run once |\n"
        )
    if "| _pending_" in text:
        text = re.sub(r"\| _pending_ \|[^\n]*\n", row + "\n", text, count=1)
    elif date.strip() in text and duration_norm in text:
        pass
    else:
        text = re.sub(
            r"(\| --- \| ---: \| --- \| --- \| --- \|\n)",
            r"\1" + row + "\n",
            text,
            count=1,
        )
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text(text, encoding="utf-8")
    return row
