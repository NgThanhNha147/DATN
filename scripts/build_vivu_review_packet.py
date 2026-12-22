"""Build a human-review packet for the VIVU collision window."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys
from typing import Any

import cv2
import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.core.atomic_io import atomic_write_json, atomic_write_text
from src.evaluation.event_benchmark import tracker_run_id


DEFAULT_CATALOG = PROJECT_ROOT / "data" / "streams_catalog.json"
DEFAULT_STREAM = "demo_cadp_vivu_tbone"
DEFAULT_OUTPUT = PROJECT_ROOT / "data" / "runs" / "vivu_manual_review_packet.json"
DEFAULT_MARKDOWN = PROJECT_ROOT / "data" / "runs" / "vivu_manual_review_packet.md"
DEFAULT_CONTACT_SHEET = PROJECT_ROOT / "data" / "runs" / "vivu_manual_review_contact_sheet.jpg"


def summarize_candidates(
    bundle: dict[str, Any],
    start_s: float = 7.5,
    end_s: float = 9.5,
) -> dict[str, Any]:
    timestamps = [float(value) for value in bundle.get("timestamps") or []]
    frames = bundle.get("frames") or []
    tracks: dict[int, dict[str, Any]] = {}
    selected_frames: list[dict[str, Any]] = []
    for frame_idx, timestamp in enumerate(timestamps):
        if not start_s <= timestamp <= end_s or frame_idx >= len(frames):
            continue
        vehicles = frames[frame_idx] or []
        selected_frames.append({"frame_idx": frame_idx, "timestamp_s": timestamp, "vehicle_count": len(vehicles)})
        for vehicle in vehicles:
            track_id = int(vehicle.get("id", -1))
            candidate = tracks.setdefault(
                track_id,
                {
                    "track_id": track_id,
                    "classes": defaultdict(int),
                    "observations": 0,
                    "confidence_values": [],
                    "frames": [],
                    "bbox_union": None,
                },
            )
            candidate["observations"] += 1
            candidate["classes"][str(vehicle.get("cls", "unknown"))] += 1
            if vehicle.get("detection_confidence") is not None:
                candidate["confidence_values"].append(float(vehicle["detection_confidence"]))
            candidate["frames"].append(frame_idx)
            bbox = vehicle.get("bbox")
            if bbox and len(bbox) == 4:
                values = [float(value) for value in bbox]
                if candidate["bbox_union"] is None:
                    candidate["bbox_union"] = values
                else:
                    candidate["bbox_union"] = [
                        min(candidate["bbox_union"][0], values[0]),
                        min(candidate["bbox_union"][1], values[1]),
                        max(candidate["bbox_union"][2], values[2]),
                        max(candidate["bbox_union"][3], values[3]),
                    ]
    output_tracks = []
    for track in tracks.values():
        classes = dict(track.pop("classes"))
        confidence_values = track.pop("confidence_values")
        track["majority_class"] = max(classes, key=classes.get) if classes else "unknown"
        track["class_counts"] = classes
        track["mean_detection_confidence"] = round(float(np.mean(confidence_values)), 6) if confidence_values else None
        track["min_detection_confidence"] = round(float(min(confidence_values)), 6) if confidence_values else None
        track["max_detection_confidence"] = round(float(max(confidence_values)), 6) if confidence_values else None
        track["frames"] = [int(value) for value in track["frames"]]
        output_tracks.append(track)
    output_tracks.sort(key=lambda item: (-int(item["observations"]), int(item["track_id"])))
    return {
        "stream_id": bundle.get("stream_id"),
        "tracker_run_id": tracker_run_id(bundle),
        "window_s": [float(start_s), float(end_s)],
        "selected_frame_count": len(selected_frames),
        "frames": selected_frames,
        "track_candidates": output_tracks,
        "review_policy": [
            "Use this packet to choose candidate IDs only after comparing the video and boxes frame by frame.",
            "The packet does not label the impact time or crash pair automatically.",
            "Record the exact time after human review. Attach a pair only when both track IDs are verified against this tracker run.",
        ],
    }


def make_contact_sheet(bundle: dict[str, Any], output_path: Path, start_s: float, end_s: float) -> list[int]:
    video_path = PROJECT_ROOT / "data" / "streams" / f"{bundle['stream_id']}.mp4"
    if not video_path.is_file():
        raise FileNotFoundError(video_path)
    fps = float(bundle.get("fps") or 30.0)
    timestamps = [float(value) for value in bundle.get("timestamps") or []]
    frames = bundle.get("frames") or []
    indices = [
        index for index, timestamp in enumerate(timestamps)
        if start_s <= timestamp <= end_s and index % max(1, int(round(fps * 0.5))) == 0
    ]
    capture = cv2.VideoCapture(str(video_path))
    tiles: list[np.ndarray] = []
    for frame_idx in indices:
        capture.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
        ok, frame = capture.read()
        if not ok:
            continue
        frame = cv2.resize(frame, (480, 270))
        scale_x = 480.0 / 960.0
        scale_y = 270.0 / 540.0
        for vehicle in frames[frame_idx] if frame_idx < len(frames) else []:
            bbox = vehicle.get("bbox")
            if not bbox:
                continue
            x1, y1, x2, y2 = [int(value) for value in bbox]
            cv2.rectangle(frame, (round(x1 * scale_x), round(y1 * scale_y)), (round(x2 * scale_x), round(y2 * scale_y)), (0, 255, 0), 2)
            label = f"#{vehicle.get('id')} {vehicle.get('cls', '')}"
            cv2.putText(frame, label, (round(x1 * scale_x), max(14, round(y1 * scale_y) - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 0), 1, cv2.LINE_AA)
        cv2.putText(frame, f"frame={frame_idx} t={timestamps[frame_idx]:.3f}s", (8, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 1, cv2.LINE_AA)
        tiles.append(frame)
    capture.release()
    if not tiles:
        raise RuntimeError("No frames selected for contact sheet")
    while len(tiles) % 2:
        tiles.append(np.zeros_like(tiles[0]))
    rows = [np.hstack(tiles[index:index + 2]) for index in range(0, len(tiles), 2)]
    sheet = np.vstack(rows)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(output_path), sheet)
    return indices


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    parser.add_argument("--stream-id", default=DEFAULT_STREAM)
    parser.add_argument("--start-s", type=float, default=7.5)
    parser.add_argument("--end-s", type=float, default=9.5)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--markdown", type=Path, default=DEFAULT_MARKDOWN)
    parser.add_argument("--contact-sheet", type=Path, default=DEFAULT_CONTACT_SHEET)
    args = parser.parse_args()
    catalog = json.loads(args.catalog.read_text(encoding="utf-8"))
    bundle = catalog[args.stream_id]
    report = summarize_candidates(bundle, args.start_s, args.end_s)
    selected_indices = make_contact_sheet(bundle, args.contact_sheet, args.start_s, args.end_s)
    report["contact_sheet"] = str(args.contact_sheet)
    report["contact_sheet_frame_indices"] = selected_indices
    atomic_write_json(args.output, report, indent=2)
    lines = [
        "# VIVU manual review packet",
        "",
        f"- Window: `{args.start_s:.3f}–{args.end_s:.3f} s`",
        f"- Candidate tracks: `{len(report['track_candidates'])}`",
        f"- Tracker run ID: `{report['tracker_run_id']}`",
        f"- Contact sheet: `{args.contact_sheet}`",
        "",
        "## Track candidates",
        "",
    ]
    for item in report["track_candidates"]:
        lines.append(f"- Track `{item['track_id']}` class `{item['majority_class']}`, observations `{item['observations']}`, mean confidence `{item['mean_detection_confidence']}`")
    lines.extend(["", "The packet is a review aid. It does not create event labels."])
    atomic_write_text(args.markdown, "\n".join(lines) + "\n")
    print(json.dumps({"track_candidates": len(report["track_candidates"]), "contact_sheet": str(args.contact_sheet), "output": str(args.output)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
