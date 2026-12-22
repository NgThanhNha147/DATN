"""Rebuild the deterministic forensic demo cases without touching the live catalog."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.perception.vn_streams_generator import build_all_initial_streams


CASE_IDS = (
    ("cam_hcm_phunhuan", "demo_forensic_phunhuan", "CAM-01 giao cắt"),
    ("cam_hn_khuatduytien", "demo_forensic_khuatduytien", "CAM-02 ô tô và xe máy"),
)


def build(output_root: Path = PROJECT_ROOT) -> dict[str, dict]:
    data_dir = output_root / "data"
    source_catalog = json.loads((data_dir / "streams_catalog.json").read_text(encoding="utf-8"))
    with TemporaryDirectory(prefix="forensic-demo-") as temporary:
        temporary_root = Path(temporary)
        (temporary_root / "streams").mkdir()
        (temporary_root / "rrd").mkdir()
        (temporary_root / "streams_catalog.json").write_text(
            json.dumps({"cam_real_yolo_gpu": source_catalog["cam_real_yolo_gpu"]}, ensure_ascii=False),
            encoding="utf-8",
        )
        generated = build_all_initial_streams(temporary_root, rebuild_simulations=True)

        output_catalog: dict[str, dict] = {}
        output_streams = data_dir / "streams"
        output_rrd = data_dir / "rrd"
        output_catalog_dir = data_dir / "runs" / "forensic_demo_catalog"
        output_streams.mkdir(parents=True, exist_ok=True)
        output_rrd.mkdir(parents=True, exist_ok=True)
        output_catalog_dir.mkdir(parents=True, exist_ok=True)

        for source_id, stream_id, case_name in CASE_IDS:
            bundle = dict(generated[source_id])
            bundle.update({
                "stream_id": stream_id,
                "title": f"Pháp y 3D · Mô phỏng nội bộ · {case_name}",
                "location_name": "Mô phỏng nội bộ, không phải camera hiện trường",
                "video_url": f"/media/streams/{stream_id}.mp4",
                "rrd_url": f"/media/rrd/{stream_id}.rrd",
                "is_forensic_demo": True,
            })
            bundle["evidence_snapshots"] = {
                key: value.replace(source_id, stream_id)
                for key, value in (bundle.get("evidence_snapshots") or {}).items()
            }
            output_catalog[stream_id] = bundle

            for suffix in (".mp4", "_thumb.jpg", "_pre.jpg", "_impact.jpg", "_post.jpg", "_rest.jpg"):
                source = temporary_root / "streams" / f"{source_id}{suffix}"
                if source.is_file():
                    shutil.copyfile(source, output_streams / f"{stream_id}{suffix}")
            source_rrd = temporary_root / "rrd" / f"{source_id}.rrd"
            if source_rrd.is_file():
                shutil.copyfile(source_rrd, output_rrd / f"{stream_id}.rrd")

        (output_catalog_dir / "catalog.json").write_text(
            json.dumps(output_catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    return output_catalog


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=PROJECT_ROOT)
    args = parser.parse_args()
    catalog = build(args.root.resolve())
    print(json.dumps({
        key: {
            "video": (args.root / "data" / "streams" / f"{key}.mp4").is_file(),
            "forensics": bool(bundle.get("forensics")),
            "what_if": bool(bundle.get("what_if")),
            "impact_time_s": (bundle.get("forensics") or {}).get("impact_time_s"),
        }
        for key, bundle in catalog.items()
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
