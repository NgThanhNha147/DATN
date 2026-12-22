"""Scope decision writer — no invented options; tests use tempfile only."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile

import pytest
from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.reporting.scope_decision import write_scope_decisions
from src.api import server as api_server
from src.api.server import app

REAL_GCP = PROJECT_ROOT / "data" / "runs" / "GCP_SCOPE_DECISION_SIGNED.md"
REAL_CH4 = PROJECT_ROOT / "data" / "runs" / "CHAPTER4_SCOPE_DECISION_SIGNED.md"


def test_write_scope_decisions_tmp() -> None:
    with tempfile.TemporaryDirectory() as directory:
        runs = Path(directory)
        paths = write_scope_decisions(
            runs,
            gcp="A",
            ch4="B",
            author="TN",
            advisor="Advisor",
            date="2026-12-11",
            ch4_extras="CADP HD boxes",
        )
        gcp_text = paths["gcp"].read_text(encoding="utf-8")
        ch4_text = paths["ch4"].read_text(encoding="utf-8")
        assert "SELECTED: A" in gcp_text
        assert "SELECTED: B" in ch4_text
        assert "CADP HD boxes" in ch4_text


def test_ch4_b_requires_extras() -> None:
    with tempfile.TemporaryDirectory() as directory:
        with pytest.raises(ValueError, match="ch4_extras"):
            write_scope_decisions(
                Path(directory),
                gcp="A",
                ch4="B",
                author="TN",
                advisor="Advisor",
                date="2026-12-11",
                ch4_extras="",
            )


def test_api_scope_rejects_confirm_false() -> None:
    existed_gcp = REAL_GCP.is_file()
    existed_ch4 = REAL_CH4.is_file()
    with TestClient(app) as client:
        denied = client.post(
            "/api/advisor/scope",
            json={
                "confirm": False,
                "gcp": "A",
                "ch4": "A",
                "author": "TN",
                "advisor": "Advisor",
                "date": "2026-12-11",
            },
        )
        assert denied.status_code == 400
    # Must not create fabricated SIGNED as a side effect of confirm=false
    if not existed_gcp:
        assert not REAL_GCP.is_file()
    if not existed_ch4:
        assert not REAL_CH4.is_file()


def test_api_scope_accept_writes_tmp(monkeypatch: pytest.MonkeyPatch) -> None:
    with tempfile.TemporaryDirectory() as directory:
        data_dir = Path(directory) / "data"
        data_dir.mkdir(parents=True, exist_ok=True)
        monkeypatch.setattr(api_server, "DATA_DIR", data_dir)

        with TestClient(app) as client:
            ok = client.post(
                "/api/advisor/scope",
                json={
                    "confirm": True,
                    "gcp": "A",
                    "ch4": "A",
                    "author": "TN",
                    "advisor": "Advisor",
                    "date": "2026-12-11",
                },
            )
            assert ok.status_code == 200, ok.text
            body = ok.json()
            assert body["ok"] is True
            assert body["gcp_option"] == "A"
            assert body["chapter4_option"] == "A"
            gcp_path = data_dir / "runs" / "GCP_SCOPE_DECISION_SIGNED.md"
            ch4_path = data_dir / "runs" / "CHAPTER4_SCOPE_DECISION_SIGNED.md"
            assert gcp_path.is_file()
            assert ch4_path.is_file()
            assert "SELECTED: A" in gcp_path.read_text(encoding="utf-8")
            assert "SELECTED: A" in ch4_path.read_text(encoding="utf-8")

        # confirm=true wrote under monkeypatched DATA_DIR only — never fabricate real SIGNED
        assert not REAL_GCP.is_file()
        assert not REAL_CH4.is_file()


if __name__ == "__main__":
    test_write_scope_decisions_tmp()
    test_ch4_b_requires_extras()
    print("SCOPE DECISION UNIT TESTS PASSED")
