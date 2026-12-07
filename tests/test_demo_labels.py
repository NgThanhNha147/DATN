"""Demo stream names must not present internal simulations as live Vietnamese cameras."""

from __future__ import annotations

from pathlib import Path
import json
import sys


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def test_catalog_labels_are_simulations() -> None:
    catalog = json.loads((PROJECT_ROOT / "data" / "streams_catalog.json").read_text(encoding="utf-8"))
    assert len(catalog) >= 3
    for stream in catalog.values():
        title = stream["title"]
        location = stream["location_name"]
        assert "GTX 1650" not in title
        assert "TP.HCM" not in title
        assert "Hà Nội" not in title
        assert "Mô phỏng" in title or "mẫu ngoài" in title
        assert "mô phỏng" in location or "mẫu" in location


def run_demo_label_tests() -> None:
    test_catalog_labels_are_simulations()


if __name__ == "__main__":
    run_demo_label_tests()
    print("DEMO LABEL TESTS PASSED")
