"""Extract a video-disjoint night/CCTV dataset for manual YOLO annotation."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import sys

import cv2
import numpy as np


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.core.atomic_io import atomic_write_json


DATASET_ROOT = PROJECT_ROOT / "data" / "labels" / "night_cctv_v1"
TARGET_SIZE = (960, 540)
VIVU_IMPACT_REVIEW_S = (7.9, 8.3)
SOURCES = [
    {
        "key": "zenodo_night_rlr",
        "path": "data/raw_videos/zenodo_rlr_occasions.mp4",
        "split": "train",
        "count": 225,
    },
    {
        "key": "cadp_ptz423",
        "path": "data/raw_videos/cadp_full_p8eC0tzGJYQ.mp4",
        "split": "train",
        "count": 125,
    },
    {
        "key": "cadp_mndot",
        "path": "data/raw_videos/cadp_full_08PPPXtzN4A.mp4",
        "split": "val",
        "count": 125,
    },
    {
        "key": "cadp_vivu",
        "path": "data/raw_videos/cadp_full_Ac4k5qc-fr0.mp4",
        "split": "test",
        "count": 125,
        "priority_times_s": [6.0, 6.5, 7.0, 7.25, 7.5, 7.75, 8.0, 8.25, 8.5, 8.75, 9.0, 9.5, 10.0],
    },
]


def _sample_indices(frame_count: int, fps: float, count: int, priority_times_s: list[float] | None) -> list[int]:
    uniform = np.linspace(0, max(0, frame_count - 1), num=max(1, count), dtype=int).tolist()
    priority = [int(round(time_s * fps)) for time_s in (priority_times_s or [])]
    selected = sorted({int(np.clip(index, 0, max(0, frame_count - 1))) for index in uniform + priority})
    if len(selected) > count:
        priority_set = set(priority)
        remaining = [index for index in selected if index not in priority_set]
        keep_remaining = max(0, count - len(priority_set))
        if keep_remaining and remaining:
            positions = np.linspace(0, len(remaining) - 1, num=keep_remaining, dtype=int)
            selected = sorted(priority_set | {remaining[position] for position in positions})
        else:
            selected = sorted(priority_set)[:count]
    return selected


def _vivu_impact_indices(fps: float) -> range:
    start, end = VIVU_IMPACT_REVIEW_S
    return range(math.ceil(start * fps), math.floor(end * fps) + 1)


def _write_frame(dataset_root: Path, source: dict, frame: np.ndarray, frame_idx: int, fps: float) -> dict:
    name = f"{source['key']}__f{frame_idx:06d}"
    image_path = dataset_root / "images" / source["split"] / f"{name}.jpg"
    label_path = dataset_root / "labels" / source["split"] / f"{name}.txt"
    image_path.parent.mkdir(parents=True, exist_ok=True)
    label_path.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(image_path), cv2.resize(frame, TARGET_SIZE), [cv2.IMWRITE_JPEG_QUALITY, 92]):
        raise OSError(f"Could not write {image_path}")
    timestamp_s = frame_idx / fps
    return {
        "image": image_path.relative_to(dataset_root).as_posix(),
        "label": label_path.relative_to(dataset_root).as_posix(),
        "split": source["split"],
        "source_key": source["key"],
        "source_video": source["path"],
        "frame_idx": frame_idx,
        "timestamp_s": round(timestamp_s, 3),
        "tags": ["vivu_collision_window"] if source["key"] == "cadp_vivu" and 6.0 <= timestamp_s <= 10.0 else [],
        "annotation_status": "pending",
    }


def extend_vivu_impact(dataset_root: Path = DATASET_ROOT) -> list[dict]:
    """Append the frames missing from VIVU's contact window to the held-out split."""
    manifest_path = dataset_root / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    source = next(item for item in manifest["sources"] if item["key"] == "cadp_vivu")
    if source["split"] != "test" or manifest["target_size"] != list(TARGET_SIZE):
        raise ValueError("Expected VIVU in the test split on the 960×540 image grid.")
    records = manifest["images"]
    existing = {item["frame_idx"] for item in records if item["source_key"] == source["key"]}
    fps = float(source["fps"])
    missing = [index for index in _vivu_impact_indices(fps) if index not in existing]
    if not missing:
        return []

    capture = cv2.VideoCapture(str(PROJECT_ROOT / source["path"]))
    new_records = []
    try:
        for index in missing:
            capture.set(cv2.CAP_PROP_POS_FRAMES, index)
            ok, frame = capture.read()
            if not ok:
                raise ValueError(f"Could not read VIVU frame {index}.")
            new_records.append(_write_frame(dataset_root, source, frame, index, fps))
    finally:
        capture.release()

    records.extend(new_records)
    source["written"] = len(existing) + len(new_records)
    atomic_write_json(manifest_path, manifest, indent=2)
    return new_records


def prepare_dataset(dataset_root: Path = DATASET_ROOT) -> dict:
    manifest_path = dataset_root / "manifest.json"
    previous = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file() else {}
    prior_records = {item["image"]: item for item in previous.get("images", [])}
    records = []
    source_summary = []
    for source in SOURCES:
        video_path = PROJECT_ROOT / source["path"]
        if not video_path.is_file():
            source_summary.append({**source, "status": "missing"})
            continue
        capture = cv2.VideoCapture(str(video_path))
        fps = float(capture.get(cv2.CAP_PROP_FPS) or 25.0)
        frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        selected = _sample_indices(frame_count, fps, int(source["count"]), source.get("priority_times_s"))
        if source["key"] == "cadp_vivu":
            selected = sorted(set(selected) | {index for index in _vivu_impact_indices(fps) if index < frame_count})
        written = 0
        for frame_idx in selected:
            capture.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
            ok, frame = capture.read()
            if not ok:
                continue
            record = _write_frame(dataset_root, source, frame, frame_idx, fps)
            prior = prior_records.get(record["image"])
            if prior and prior["source_video"] == record["source_video"] and prior.get("annotation_status"):
                record["annotation_status"] = prior["annotation_status"]
            records.append(record)
            written += 1
        capture.release()
        source_summary.append({**source, "status": "extracted", "written": written, "fps": fps, "frame_count": frame_count})

    dataset_root.mkdir(parents=True, exist_ok=True)
    manifest = {
        "dataset_id": "night_cctv_v1",
        "annotation_status": "pending_manual_boxes_and_track_ids",
        "classes": ["person", "bicycle", "car", "motorcycle", "bus", "truck"],
        "split_policy": "video_disjoint",
        "target_size": list(TARGET_SIZE),
        "sources": source_summary,
        "images": records,
    }
    atomic_write_json(manifest_path, manifest, indent=2)
    (dataset_root / "data.yaml").write_text(
        "\n".join([
            "train: images/train",
            "val: images/val",
            "test: images/test",
            "names:",
            "  0: person",
            "  1: bicycle",
            "  2: car",
            "  3: motorcycle",
            "  4: bus",
            "  5: truck",
            "",
        ]),
        encoding="utf-8",
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extend-vivu-impact", action="store_true", help="fill missing held-out frames from 7.9 to 8.3 s")
    if parser.parse_args().extend_vivu_impact:
        records = extend_vivu_impact()
        print(json.dumps({"dataset": str(DATASET_ROOT), "added_test_frames": [item["frame_idx"] for item in records]}, indent=2))
        return
    result = prepare_dataset()
    counts = {split: sum(item["split"] == split for item in result["images"]) for split in ("train", "val", "test")}
    print(json.dumps({"dataset": str(DATASET_ROOT), "counts": counts, "status": result["annotation_status"]}, indent=2))


if __name__ == "__main__":
    main()
