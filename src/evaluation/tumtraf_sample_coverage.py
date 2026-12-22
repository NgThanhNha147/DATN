"""
Honest TUMTraf-Accid3nD *sample* inventory (OpenLABEL on disk only).

Counts frames/objects and annotation modalities present in the extracted sample.
Does NOT compute Precision/Recall, mAP, ADE, or FDE — sample is not a Chapter 4
accuracy set and train1.zip is not fully unpacked.

Regenerate:
  python -m src.evaluation.tumtraf_sample_coverage
"""

from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_LABEL_ROOT = PROJECT_ROOT / "data" / "labels" / "tumtraf"
DEFAULT_IMAGE_ROOT = PROJECT_ROOT / "data" / "raw_videos" / "tumtraf_accid3nd" / "images"
DEFAULT_MANIFEST = DEFAULT_LABEL_ROOT / "SAMPLE_EXTRACT_MANIFEST.json"
DEFAULT_OUT = PROJECT_ROOT / "data" / "runs" / "tumtraf_sample_coverage.json"


def _iter_label_files(label_root: Path) -> List[Path]:
    files = sorted(
        p
        for p in label_root.glob("*.json")
        if p.name != "SAMPLE_EXTRACT_MANIFEST.json" and p.is_file()
    )
    return files


def _object_modalities(object_data: Mapping[str, Any]) -> set[str]:
    mods: set[str] = set()
    if object_data.get("cuboid"):
        mods.add("cuboid")
    bbox = object_data.get("bbox")
    if bbox:
        mods.add("bbox")
    poly2d = object_data.get("poly2d")
    if poly2d:
        mods.add("poly2d")
    return mods


def inventory_openlabel_files(paths: Iterable[Path]) -> Dict[str, Any]:
    path_list = list(paths)
    type_counts: Counter[str] = Counter()
    modality_counts: Counter[str] = Counter()
    files_with_openlabel = 0
    files_unreadable = 0
    total_frames = 0
    total_objects = 0
    schema_versions: Counter[str] = Counter()

    for path in path_list:
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            files_unreadable += 1
            continue
        openlabel = raw.get("openlabel") if isinstance(raw, dict) else None
        if not isinstance(openlabel, Mapping):
            files_unreadable += 1
            continue
        files_with_openlabel += 1
        meta = openlabel.get("metadata") or {}
        if isinstance(meta, Mapping):
            ver = str(meta.get("schema_version") or "unknown")
            schema_versions[ver] += 1
        frames = openlabel.get("frames") or {}
        if not isinstance(frames, Mapping):
            continue
        for _fid, frame in frames.items():
            if not isinstance(frame, Mapping):
                continue
            total_frames += 1
            objects = frame.get("objects") or {}
            if not isinstance(objects, Mapping):
                continue
            for _oid, obj in objects.items():
                if not isinstance(obj, Mapping):
                    continue
                object_data = obj.get("object_data") or {}
                if not isinstance(object_data, Mapping):
                    continue
                total_objects += 1
                obj_type = str(object_data.get("type") or "UNKNOWN")
                type_counts[obj_type] += 1
                for mod in _object_modalities(object_data):
                    modality_counts[mod] += 1

    return {
        "label_files_scanned": len(path_list),
        "label_files_openlabel": files_with_openlabel,
        "label_files_unreadable_or_non_openlabel": files_unreadable,
        "frames_total": total_frames,
        "objects_total": total_objects,
        "object_types": dict(sorted(type_counts.items())),
        "modality_object_counts": dict(sorted(modality_counts.items())),
        "schema_versions": dict(sorted(schema_versions.items())),
    }


def compute_tumtraf_sample_coverage(
    label_root: Path = DEFAULT_LABEL_ROOT,
    image_root: Path = DEFAULT_IMAGE_ROOT,
    manifest_path: Path = DEFAULT_MANIFEST,
) -> Dict[str, Any]:
    label_files = _iter_label_files(label_root)
    inventory = inventory_openlabel_files(label_files)

    image_files = sorted(image_root.glob("*")) if image_root.is_dir() else []
    image_files = [p for p in image_files if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}]

    manifest: Dict[str, Any] | None = None
    if manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            manifest = None

    return {
        "metric_scope": "sample_label_inventory_only",
        "dataset": "TUMTraf-Accid3nD",
        "ingest_status": "sample_extracted",
        "boxes_used_for_detection_metrics": False,
        "claims_not_made": [
            "chapter_4_international_accuracy_table_from_inventory_alone",
            "map_on_full_tumtraf",
            "ade_fde_on_tumtraf",
            "full_accid3nd_train_ingest",
        ],
        "related_detection_eval": "python -m src.evaluation.tumtraf_sample_detection",
        "label_root": str(label_root.as_posix()),
        "image_root": str(image_root.as_posix()),
        "paired_sample_images": len(image_files),
        "sample_manifest_present": manifest is not None,
        "sample_manifest_counts": {
            "count_openlabel": (manifest or {}).get("count_openlabel"),
            "count_images": (manifest or {}).get("count_images"),
        },
        "inventory": inventory,
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "regenerate": "python -m src.evaluation.tumtraf_sample_coverage",
    }


def write_coverage(path: Path = DEFAULT_OUT) -> Dict[str, Any]:
    coverage = compute_tumtraf_sample_coverage()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(coverage, indent=2) + "\n", encoding="utf-8")
    return coverage


def main() -> int:
    coverage = write_coverage()
    print(json.dumps(coverage, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
