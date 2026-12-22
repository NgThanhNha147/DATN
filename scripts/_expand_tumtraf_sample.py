#!/usr/bin/env python3
"""Expand paired TUMTraf OpenLABEL+image sample across cameras (not full ingest)."""

from __future__ import annotations

import json
import zipfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ZIP = ROOT / "data" / "raw_videos" / "tumtraf_accid3nd" / "train1.zip"
LABEL = ROOT / "data" / "labels" / "tumtraf"
IMG = ROOT / "data" / "raw_videos" / "tumtraf_accid3nd" / "images"
PER_CAMERA = 80
CAMERAS = (
    "s040_camera_basler_north_50mm",
    "s040_camera_basler_north_16mm",
    "s050_camera_basler_south_50mm",
)


def main() -> int:
    LABEL.mkdir(parents=True, exist_ok=True)
    IMG.mkdir(parents=True, exist_ok=True)
    for old in LABEL.glob("*.json"):
        if old.name != "SAMPLE_EXTRACT_MANIFEST.json":
            old.unlink()

    selected: list[str] = []
    with zipfile.ZipFile(ZIP) as zf:
        names = set(zf.namelist())
        by_cam: dict[str, list[str]] = defaultdict(list)
        for n in zf.namelist():
            if "/labels/" not in n.replace("\\", "/") or not n.endswith(".json"):
                continue
            for cam in CAMERAS:
                if cam in n:
                    by_cam[cam].append(n)
                    break
        for cam in CAMERAS:
            for member in sorted(by_cam[cam])[:PER_CAMERA]:
                selected.append(member)

        paired = 0
        for member in selected:
            cam = Path(member).parts[2] if len(Path(member).parts) > 2 else "cam"
            out = LABEL / f"{cam}__{Path(member).name}"
            out.write_bytes(zf.read(member))
            img_member = member.replace("/labels/", "/images/").replace(".json", ".jpg")
            if img_member in names:
                iout = IMG / f"{Path(img_member).parent.name}__{Path(img_member).name}"
                iout.write_bytes(zf.read(img_member))
                paired += 1

    manifest = {
        "extracted": True,
        "count_openlabel": len(selected),
        "count_images": paired,
        "paired_to_labels": True,
        "per_camera": PER_CAMERA,
        "cameras": list(CAMERAS),
        "warning": "multi-camera sample only — NOT full Accid3nD ingest",
    }
    (LABEL / "SAMPLE_EXTRACT_MANIFEST.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
