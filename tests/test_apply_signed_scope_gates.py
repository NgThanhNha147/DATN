"""Unit tests for signed-scope option detection (no invented signatures)."""

from __future__ import annotations

from scripts.apply_signed_scope_gates import detect_option, rehearsal_pending


def test_detect_selected_line() -> None:
    assert detect_option("SELECTED: A\n") == "A"
    assert detect_option("SELECTED: B\n") == "B"


def test_detect_checked_box() -> None:
    assert detect_option("[x] Chọn Option A — giữ assumed\n") == "A"
    assert detect_option("☑ Option B — đi đo\n") == "B"


def test_detect_empty() -> None:
    assert detect_option("") is None
    assert detect_option("Option A\nOption B\n") is None


def test_rehearsal_pending() -> None:
    assert rehearsal_pending("| _pending_ | — | script |") is True
    assert rehearsal_pending("| 2026-12-11 | 10:05 | script | ok |") is False
