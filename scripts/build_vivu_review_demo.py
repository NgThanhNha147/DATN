"""Build the VIVU presentation from reviewed boxes and the local source video."""

from __future__ import annotations

import csv
import json
from pathlib import Path
import shutil
import subprocess

import cv2


ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "web_ui"
OUTPUT = ROOT / "data" / "runs" / "vivu_review_demo"
SOURCE = ROOT / "data" / "raw_videos" / "cadp_full_Ac4k5qc-fr0.mp4"
ANNOTATIONS = ROOT / "data" / "labels" / "night_cctv_v1" / "annotations" / "mot.csv"
REVIEW_FRAME = 240


def main() -> None:
    with ANNOTATIONS.open(encoding="utf-8", newline="") as labels:
        tracks: dict[int, list[dict]] = {1: [], 2: []}
        for row in csv.DictReader(labels):
            frame, track_id = int(row["frame"]), int(row["track_id"])
            if row["source_key"] == "cadp_vivu" and track_id in tracks and 233 <= frame <= 268:
                box = [float(row[key]) for key in ("x", "y", "width", "height")]
                tracks[track_id].append({"frame": frame, "box": box})

    for samples in tracks.values():
        samples.sort(key=lambda item: item["frame"])
    boxes = [next(sample["box"] for sample in samples if sample["frame"] == REVIEW_FRAME) for samples in tracks.values()]
    left = max(box[0] for box in boxes)
    right = min(box[0] + box[2] for box in boxes)
    top = max(box[1] for box in boxes)
    bottom = min(box[1] + box[3] for box in boxes)
    if left >= right or top >= bottom:
        raise ValueError("The reviewed boxes do not overlap at the reference frame.")

    capture = cv2.VideoCapture(str(SOURCE))
    try:
        fps = capture.get(cv2.CAP_PROP_FPS)
        width, height = capture.get(cv2.CAP_PROP_FRAME_WIDTH), capture.get(cv2.CAP_PROP_FRAME_HEIGHT)
    finally:
        capture.release()
    if not 29.99 <= fps <= 30.01 or height <= 0 or abs(width / height - 16 / 9) > 0.01:
        raise ValueError("The VIVU source needs the reviewed 30 fps and 16:9 frame geometry.")

    OUTPUT.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "node", "-e",
            "require('esbuild').buildSync({entryPoints: ['demo/vivuReview.ts'],"
            "bundle: true, minify: true, outfile: process.argv[1]})",
            str(OUTPUT / "review.js"),
        ],
        cwd=UI,
        check=True,
    )
    payload = {"fps": fps, "frame": REVIEW_FRAME, "region": [left, top, right - left, bottom - top], "tracks": tracks}
    (OUTPUT / "review.json").write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    shutil.copyfile(UI / "demo" / "vivuReview.html", OUTPUT / "index.html")
    print("http://127.0.0.1:8080/media/runs/vivu_review_demo/index.html")


if __name__ == "__main__":
    main()
