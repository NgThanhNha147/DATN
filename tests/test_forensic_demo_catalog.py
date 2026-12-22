import json
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_forensic_demo_catalog_contains_replayable_cases() -> None:
    catalog_path = PROJECT_ROOT / "data" / "runs" / "forensic_demo_catalog" / "catalog.json"
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    assert set(catalog) == {"demo_forensic_phunhuan", "demo_forensic_khuatduytien"}
    for stream_id, bundle in catalog.items():
        assert bundle["is_forensic_demo"] is True
        assert "Mô phỏng nội bộ" in bundle["title"]
        assert bundle["cold_path"]["status"] == "accepted"
        assert bundle["forensics"]
        assert bundle["what_if"]
        assert len(bundle["crashed_pair"]) == 2
        assert (PROJECT_ROOT / "data" / "streams" / f"{stream_id}.mp4").is_file()
