"""Human rehearsal log writer must not invent durations."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.reporting.human_rehearsal_log import normalize_duration, write_rehearsal_row


def test_normalize_and_replace_pending() -> None:
    assert normalize_duration("9:48") == "9:48"
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "HUMAN_REHEARSAL_LOG.md"
        path.write_text(
            "# Human timed rehearsal log\n\n"
            "| Date | Duration (min:sec) | Script used | Main slips | Next fix |\n"
            "| --- | ---: | --- | --- | --- |\n"
            "| _pending_ | — | `ADVISOR_SPEAKING_SCRIPT_10MIN.md` | — | Run once |\n",
            encoding="utf-8",
        )
        row = write_rehearsal_row(path, date="2026-12-11", duration="9:48", slips="OK", next_fix="none")
        text = path.read_text(encoding="utf-8")
        assert "_pending_" not in text
        assert "9:48" in text
        assert "OK" in row


if __name__ == "__main__":
    test_normalize_and_replace_pending()
    print("HUMAN REHEARSAL LOG TESTS PASSED")
