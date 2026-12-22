"""Showroom streams must be sourced videos, not internal simulations."""

from __future__ import annotations

import json
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SYNTHETIC_STREAM_IDS = {
    "cam_hcm_phunhuan",
    "cam_hn_khuatduytien",
    "cam_hcm_hangxanh",
}


def test_catalog_uses_only_sourced_demo_videos() -> None:
    catalog = json.loads(
        (PROJECT_ROOT / "data" / "streams_catalog.json").read_text(encoding="utf-8")
    )

    assert len(catalog) >= 3
    assert SYNTHETIC_STREAM_IDS.isdisjoint(catalog)

    for bundle in catalog.values():
        title = str(bundle["title"])
        location = str(bundle["location_name"])
        combined = f"{title} {location}"
        assert "M\u00f4 ph\u1ecfng" not in combined
        assert "TP.HCM" not in combined
        assert "H\u00e0 N\u1ed9i" not in combined
        assert any(
            source in combined
            for source in ("CADP", "Zenodo", "MOTOR", "m\u1eabu ngo\u00e0i")
        )


def run_demo_label_tests() -> None:
    """Compatibility entry point used by the aggregate core-pipeline test."""
    test_catalog_uses_only_sourced_demo_videos()


if __name__ == "__main__":
    run_demo_label_tests()
    print("DEMO LABEL TESTS PASSED")
