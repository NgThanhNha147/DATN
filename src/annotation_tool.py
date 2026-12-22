"""Manual annotation helpers and a small Tkinter annotator for night_cctv_v1.

The on-disk YOLO files intentionally keep the standard five fields
``class cx cy width height``. Track IDs and event notes are stored in the
adjacent ``annotations`` directory in ``records.json``, ``mot.csv`` and
``events.jsonl`` so existing training scripts continue to read the labels.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Iterable, Sequence

from src.core.atomic_io import atomic_write_json, atomic_write_text


VIVU_VEHICLE_CLASSES = {"bicycle", "car", "motorcycle", "bus", "truck"}
PROJECT_ROOT = Path(__file__).resolve().parents[1]


def vivu_tracking_frames(records: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Select the same held-out collision window used by the tracking benchmark."""
    return sorted(
        (
            record for record in records
            if record.get("split") == "test"
            and record.get("source_key") == "cadp_vivu"
            and "vivu_collision_window" in (record.get("tags") or [])
        ),
        key=lambda record: record["frame_idx"],
    )


def _read_source_context(video_path: Path, frame_idx: int) -> list[tuple[int, Any]]:
    """Decode the original frame and its neighbors three frames away."""
    import cv2

    capture = cv2.VideoCapture(str(video_path))
    try:
        if not capture.isOpened():
            raise OSError(f"Không mở được video nguồn: {video_path.name}")
        frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        if not 0 <= frame_idx < frame_count:
            raise ValueError("Khung cần gán nhãn nằm ngoài video nguồn.")
        indices = (max(0, frame_idx - 3), frame_idx, min(frame_count - 1, frame_idx + 3))
        frames = []
        for index in dict.fromkeys(indices):
            if not capture.set(cv2.CAP_PROP_POS_FRAMES, index):
                raise OSError(f"Không tìm được khung {index} trong video nguồn.")
            ok, frame = capture.read()
            if not ok:
                raise OSError(f"Không đọc được khung {index} trong video nguồn.")
            frames.append((index, cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)))
        return frames
    finally:
        capture.release()


@dataclass
class Box:
    """A pixel-space rectangle and its semantic label."""

    class_id: int
    x1: float
    y1: float
    x2: float
    y2: float
    track_id: int | None = None
    identity_unknown: bool = False

    def clipped(self, width: float, height: float) -> "Box":
        x1, x2 = sorted((max(0.0, min(width, self.x1)), max(0.0, min(width, self.x2))))
        y1, y2 = sorted((max(0.0, min(height, self.y1)), max(0.0, min(height, self.y2))))
        return Box(self.class_id, x1, y1, x2, y2, self.track_id, self.identity_unknown)

    def to_yolo(self, width: float, height: float) -> tuple[float, float, float, float]:
        box = self.clipped(width, height)
        return ((box.x1 + box.x2) / 2 / width, (box.y1 + box.y2) / 2 / height,
                (box.x2 - box.x1) / width, (box.y2 - box.y1) / height)


def parse_yolo(text: str, width: int, height: int, *, strict: bool = True) -> list[Box]:
    """Parse standard YOLO rows, accepting an optional sixth track-id field."""
    boxes: list[Box] = []
    for line_no, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        fields = line.split()
        if len(fields) not in (5, 6):
            if strict:
                raise ValueError(f"YOLO line {line_no} has {len(fields)} fields, expected 5 or 6")
            continue
        try:
            cls = int(fields[0])
            cx, cy, w, h = (float(value) for value in fields[1:5])
            track = int(fields[5]) if len(fields) == 6 else None
        except (TypeError, ValueError) as exc:
            if strict:
                raise ValueError(f"invalid YOLO line {line_no}: {line!r}") from exc
            continue
        if cls < 0 or w < 0 or h < 0 or not all(0 <= value <= 1 for value in (cx, cy, w, h)):
            if strict:
                raise ValueError(f"out-of-range YOLO line {line_no}: {line!r}")
            continue
        boxes.append(Box(cls, (cx - w / 2) * width, (cy - h / 2) * height,
                         (cx + w / 2) * width, (cy + h / 2) * height, track))
    return boxes


def serialize_yolo(boxes: Sequence[Box], width: int, height: int, *, include_track_id: bool = False) -> str:
    """Serialize boxes with deterministic six-decimal normalized coordinates."""
    rows: list[str] = []
    for box in boxes:
        cx, cy, w, h = box.to_yolo(width, height)
        fields = [str(int(box.class_id)), f"{cx:.6f}", f"{cy:.6f}", f"{w:.6f}", f"{h:.6f}"]
        if include_track_id and box.track_id is not None:
            fields.append(str(int(box.track_id)))
        rows.append(" ".join(fields))
    return ("\n".join(rows) + "\n") if rows else ""


def mot_rows(record: dict[str, Any], boxes: Iterable[Box], width: int, height: int) -> list[list[Any]]:
    """Create MOTChallenge rows using the source frame number and pixel boxes."""
    frame = int(record.get("frame_idx") or 0) + 1
    rows = []
    for box in boxes:
        if box.track_id is None:
            continue
        clipped = box.clipped(width, height)
        rows.append([record.get("source_key", ""), frame, int(box.track_id),
                     round(clipped.x1, 3), round(clipped.y1, 3),
                     round(clipped.x2 - clipped.x1, 3), round(clipped.y2 - clipped.y1, 3),
                     1.0, int(box.class_id)])
    return rows


def vivu_vehicle_tracks(boxes: Iterable[Box], classes: Sequence[str]) -> dict[int, Box]:
    """Check reviewed vehicle identities and return the ones with a confirmed ID."""
    tracks: dict[int, Box] = {}
    for index, box in enumerate(boxes, start=1):
        if type(box.class_id) is not int or not 0 <= box.class_id < len(classes):
            raise ValueError("Saved annotation contains an unknown class.")
        if type(box.identity_unknown) is not bool:
            raise ValueError(f"Box {index} has an invalid unknown-ID flag.")
        if box.identity_unknown:
            if box.track_id is not None or classes[box.class_id] not in VIVU_VEHICLE_CLASSES:
                raise ValueError(f"Box {index} can have an unknown ID only if it is a vehicle and its ID is empty.")
            continue
        if classes[box.class_id] not in VIVU_VEHICLE_CLASSES:
            continue
        if box.track_id is None:
            raise ValueError(f"Vehicle box {index} still needs a track ID.")
        if type(box.track_id) is not int or box.track_id < 0 or box.track_id in tracks:
            raise ValueError("Vehicle track IDs must be distinct non-negative integers in this frame.")
        tracks[box.track_id] = box
    return tracks


@dataclass
class AnnotationStore:
    """Manifest-backed persistence with atomic writes and resumable state."""

    dataset_root: Path
    queue_path: Path | None = None
    tracking_review: bool = False
    manifest: dict[str, Any] = field(init=False)
    records: dict[str, dict[str, Any]] = field(init=False, default_factory=dict)
    state_path: Path = field(init=False)
    records_path: Path = field(init=False)

    def __post_init__(self) -> None:
        self.dataset_root = Path(self.dataset_root)
        manifest_path = self.dataset_root / "manifest.json"
        self.manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        state_file = "session_vivu_tracking.json" if self.tracking_review else "session.json"
        self.state_path = self.dataset_root / "annotations" / state_file
        self.records_path = self.dataset_root / "annotations" / "records.json"
        if self.records_path.exists():
            payload = json.loads(self.records_path.read_text(encoding="utf-8"))
            self.records = payload.get("frames", payload if isinstance(payload, dict) else {})

    @property
    def images(self) -> list[dict[str, Any]]:
        images = list(self.manifest.get("images", []))
        if self.tracking_review:
            return vivu_tracking_frames(images)
        if self.queue_path is None or not Path(self.queue_path).exists():
            return images
        queue = json.loads(Path(self.queue_path).read_text(encoding="utf-8"))
        ordered_keys = [str(item.get("image")) for item in queue.get("items", [])]
        by_key = {str(item.get("image")): item for item in images}
        ordered = [by_key[key] for key in ordered_keys if key in by_key]
        ordered_keys_set = set(ordered_keys)
        ordered.extend(item for item in images if str(item.get("image")) not in ordered_keys_set)
        return ordered

    def image_path(self, record: dict[str, Any]) -> Path:
        return self.dataset_root / Path(record["image"])

    def label_path(self, record: dict[str, Any]) -> Path:
        return self.dataset_root / Path(record["label"])

    def is_reviewed(self, record: dict[str, Any]) -> bool:
        return record.get("annotation_status", "annotated") == "annotated" and self.label_path(record).is_file()

    def reviewed_vehicle_annotation(self, record: dict[str, Any]) -> tuple[dict[int, Box], list[Box]]:
        """Read known tracks and visible vehicles with unknown identity from a reviewed frame."""
        if record.get("annotation_status") != "annotated" or not self.is_reviewed(record):
            raise ValueError("Frame has no reviewed YOLO label.")
        saved = self.records.get(record["image"])
        if saved is None or not isinstance(saved.get("boxes"), list):
            raise ValueError("Frame has no saved annotation record with track IDs.")
        if saved.get("source_key") != record["source_key"] or saved.get("frame_idx") != record["frame_idx"]:
            raise ValueError("Saved annotation refers to a different source frame.")
        width, height = self.manifest["target_size"]
        if (saved.get("width"), saved.get("height")) != (width, height):
            raise ValueError("Saved annotation uses a different image size.")
        boxes = [Box(**item) for item in saved["boxes"]]
        tracks = vivu_vehicle_tracks(boxes, self.manifest["classes"])
        unknown = [box for box in boxes if box.identity_unknown]
        for box in (*tracks.values(), *unknown):
            if not (0 <= box.x1 < box.x2 <= width and 0 <= box.y1 < box.y2 <= height):
                raise ValueError("Track box is outside the tracking image or has zero area.")
        saved_yolo = self.label_path(record).read_text(encoding="utf-8")
        if sorted(saved_yolo.splitlines()) != sorted(serialize_yolo(boxes, width, height).splitlines()):
            raise ValueError("YOLO label and saved annotation record differ.")
        return tracks, unknown

    def reviewed_vehicle_tracks(self, record: dict[str, Any]) -> dict[int, Box]:
        return self.reviewed_vehicle_annotation(record)[0]

    def is_review_complete(self, record: dict[str, Any]) -> bool:
        if not self.tracking_review:
            return self.is_reviewed(record)
        try:
            self.reviewed_vehicle_annotation(record)
        except (OSError, KeyError, TypeError, ValueError):
            return False
        return True

    def prelabel_path(self, record: dict[str, Any]) -> Path:
        """Return an optional detector suggestion path, separate from reviewed labels."""
        return self.dataset_root / "annotations" / "prelabels" / Path(record["label"])

    def pretrack_path(self) -> Path:
        return self.dataset_root / "annotations" / "pretracks.json"

    def load_assisted_draft(self, record: dict[str, Any], width: int, height: int) -> tuple[str, list[Box]] | None:
        """Read an optional VIVU proposal for this image without changing saved labels."""
        path = self.dataset_root / "annotations" / "vivu_assisted_review_draft.json"
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        try:
            draft = payload["frames"].get(record["image"])
            if draft is None:
                return None
            annotation = draft["annotation"]
            if (annotation["width"], annotation["height"]) != (width, height):
                raise ValueError("Draft image dimensions do not match the open image")
            note = draft["note"]
            if not isinstance(note, str) or not isinstance(annotation["boxes"], list):
                raise ValueError("Expected a draft note and a list of boxes")
            boxes = [Box(**box) for box in annotation["boxes"]]
            class_count = len(self.manifest.get("classes", []))
            for box in boxes:
                if type(box.class_id) is not int or not 0 <= box.class_id < class_count:
                    raise ValueError("Draft box class is outside the manifest class list")
                if not (0 <= box.x1 < box.x2 <= width and 0 <= box.y1 < box.y2 <= height):
                    raise ValueError("Draft box coordinates are outside the image or have zero area")
                if box.track_id is not None and type(box.track_id) is not int:
                    raise ValueError("Draft track ID must be an integer or null")
                if box.identity_unknown is not False:
                    raise ValueError("Only a reviewer can mark a vehicle ID as unknown.")
        except (AttributeError, KeyError, TypeError) as exc:
            raise ValueError("Invalid assisted draft structure") from exc
        return note, boxes

    def load_boxes(self, record: dict[str, Any], width: int, height: int) -> list[Box]:
        key = record["image"]
        saved = self.records.get(key, {})
        if saved.get("boxes") is not None:
            return [Box(**box) for box in saved["boxes"]]
        path = self.label_path(record)
        if path.exists():
            return parse_yolo(path.read_text(encoding="utf-8"), width, height)
        suggestion = self.prelabel_path(record)
        boxes = parse_yolo(suggestion.read_text(encoding="utf-8"), width, height) if suggestion.exists() else []
        if boxes and self.pretrack_path().exists():
            payload = json.loads(self.pretrack_path().read_text(encoding="utf-8"))
            tracked = payload.get("frames", {}).get(str(record.get("image"))) or []
            if isinstance(tracked, dict):
                tracked = tracked.get("boxes") or []
            used: set[int] = set()
            for box in boxes:
                best_index = None
                best_iou = 0.5
                current = (box.x1, box.y1, box.x2, box.y2)
                for index, candidate in enumerate(tracked):
                    if index in used:
                        continue
                    candidate_box = candidate.get("bbox") or []
                    if len(candidate_box) != 4:
                        continue
                    left = max(current[0], float(candidate_box[0]))
                    top = max(current[1], float(candidate_box[1]))
                    right = min(current[2], float(candidate_box[2]))
                    bottom = min(current[3], float(candidate_box[3]))
                    intersection = max(0.0, right - left) * max(0.0, bottom - top)
                    area_a = max(0.0, current[2] - current[0]) * max(0.0, current[3] - current[1])
                    area_b = max(0.0, float(candidate_box[2]) - float(candidate_box[0])) * max(0.0, float(candidate_box[3]) - float(candidate_box[1]))
                    union = area_a + area_b - intersection
                    overlap = intersection / union if union else 0.0
                    if overlap >= best_iou:
                        best_iou = overlap
                        best_index = index
                if best_index is not None:
                    box.track_id = int(tracked[best_index]["track_id"])
                    used.add(best_index)
        return boxes

    def resume_index(self, images: Sequence[dict[str, Any]] | None = None) -> int:
        images = self.images if images is None else images
        if self.state_path.exists():
            try:
                state = json.loads(self.state_path.read_text(encoding="utf-8"))
                if state.get("image"):
                    for index, record in enumerate(images):
                        if record["image"] == state["image"]:
                            return index
                else:
                    index = int(state.get("index", 0))
                    return max(0, min(index, max(0, len(images) - 1)))
            except (ValueError, TypeError, json.JSONDecodeError):
                pass
        for index, record in enumerate(images):
            if not self.is_review_complete(record):
                return index
        return 0

    def save_frame(self, record: dict[str, Any], boxes: Sequence[Box], width: int, height: int,
                   *, event: dict[str, Any] | None = None, index: int | None = None) -> None:
        class_count = len(self.manifest.get("classes", []))
        for box in boxes:
            if class_count and not 0 <= int(box.class_id) < class_count:
                raise ValueError(f"class_id {box.class_id} is outside the manifest class list")
            if box.x1 == box.x2 or box.y1 == box.y2:
                raise ValueError("annotation boxes must have non-zero width and height")
        label_path = self.label_path(record)
        atomic_write_text(label_path, serialize_yolo(boxes, width, height))
        key = record["image"]
        frame = {"boxes": [asdict(box) for box in boxes], "width": int(width), "height": int(height),
                 "source_key": record.get("source_key"), "frame_idx": record.get("frame_idx"),
                 "timestamp_s": record.get("timestamp_s"), "tags": list(record.get("tags", []))}
        if event:
            frame["event"] = event
        else:
            frame.pop("event", None)
        self.records[key] = frame
        atomic_write_json(self.records_path, {"dataset_id": self.manifest.get("dataset_id"), "frames": self.records}, indent=2)
        self._write_mot()
        self._write_events()
        for item in self.manifest.get("images", []):
            if item.get("image") == key:
                item["annotation_status"] = "annotated"
                break
        record["annotation_status"] = "annotated"
        atomic_write_json(self.dataset_root / "manifest.json", self.manifest, indent=2)
        self._update_queue_item(key, len(boxes))
        if index is not None:
            atomic_write_json(self.state_path, {"index": int(index), "image": key}, indent=2)

    def _update_queue_item(self, image_key: str, box_count: int) -> None:
        """Keep an existing review queue in sync after a successful save."""
        if self.queue_path is None or not Path(self.queue_path).is_file():
            return
        queue_path = Path(self.queue_path)
        payload = json.loads(queue_path.read_text(encoding="utf-8"))
        changed = False
        for item in payload.get("items") or []:
            if str(item.get("image")) != image_key:
                continue
            item["reviewed"] = True
            item["reviewed_boxes"] = int(box_count)
            changed = True
            break
        if changed:
            atomic_write_json(queue_path, payload, indent=2)

    def save_position(self, index: int, record: dict[str, Any] | None = None) -> None:
        """Persist the next frame cursor independently of an annotation save."""
        if record is None:
            images = self.images
            if not images:
                return
            index = max(0, min(int(index), len(images) - 1))
            record = images[index]
        atomic_write_json(self.state_path, {"index": index, "image": record["image"]}, indent=2)

    def _write_mot(self) -> None:
        rows: list[list[Any]] = []
        for key, frame in self.records.items():
            rows.extend(mot_rows(frame, [Box(**box) for box in frame.get("boxes", [])],
                                 int(frame.get("width", 1)), int(frame.get("height", 1))))
        rows.sort(key=lambda row: (str(row[0]), int(row[1]), int(row[2])))
        output = ["source_key,frame,track_id,x,y,width,height,confidence,class_id"]
        output.extend(",".join(map(str, row)) for row in rows)
        atomic_write_text(self.dataset_root / "annotations" / "mot.csv", "\n".join(output) + "\n")

    def _write_events(self) -> None:
        output: list[str] = []
        for key, frame in self.records.items():
            event = frame.get("event")
            tags = frame.get("tags", [])
            if event or tags:
                output.append(json.dumps({"image": key, "source_key": frame.get("source_key"),
                                          "frame_idx": frame.get("frame_idx"), "timestamp_s": frame.get("timestamp_s"),
                                          "tags": tags, "event": event or {}}, ensure_ascii=False))
        atomic_write_text(self.dataset_root / "annotations" / "events.jsonl", "\n".join(output) + ("\n" if output else ""))


def run_gui(dataset_root: Path, queue_path: Path | None = None, *, tracking_review: bool = False) -> None:
    try:
        import tkinter as tk
        from tkinter import messagebox, ttk
        from PIL import Image, ImageTk
    except ImportError as exc:
        raise SystemExit("Tkinter and Pillow are required for the GUI") from exc

    store = AnnotationStore(dataset_root, queue_path=queue_path, tracking_review=tracking_review)
    images = store.images
    if not images:
        raise SystemExit("No images in the selected review set.")
    root = tk.Tk()
    root.title("VIVU tracking review" if tracking_review else "Night CCTV annotation")
    canvas = tk.Canvas(root, background="#202124", width=960, height=540)
    canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    panel = ttk.Frame(root, padding=8); panel.pack(side=tk.RIGHT, fill=tk.Y)
    class_var = tk.StringVar(value=store.manifest.get("classes", ["car"])[0])
    track_var = tk.StringVar(); event_var = tk.StringVar()
    unknown_identity_var = tk.BooleanVar()
    ttk.Label(panel, text="Class").pack(anchor="w")
    classes = store.manifest.get("classes", [])
    combo = ttk.Combobox(panel, textvariable=class_var, values=classes, state="readonly"); combo.pack(fill=tk.X)
    track_label = "Vehicle track ID" if tracking_review else "Track ID (optional)"
    ttk.Label(panel, text=track_label).pack(anchor="w", pady=(8, 0))
    track_entry = ttk.Entry(panel, textvariable=track_var)
    track_entry.pack(fill=tk.X)
    if tracking_review:
        unknown_identity_button = ttk.Checkbutton(
            panel, text="Thấy xe, chưa rõ ID", variable=unknown_identity_var, command=lambda: toggle_unknown_identity(),
        )
        unknown_identity_button.pack(anchor="w")
    ttk.Label(panel, text="Event JSON (optional)").pack(anchor="w", pady=(8, 0)); ttk.Entry(panel, textvariable=event_var).pack(fill=tk.X)
    status = ttk.Label(panel, text=""); status.pack(anchor="w", pady=8)
    index = store.resume_index(images)
    boxes: list[Box] = []
    image_size = (960, 540)
    display_scale = 1.0
    start: tuple[float, float] | None = None
    selected_index: int | None = None
    saved_boxes: list[Box] = []
    saved_event = ""
    assisted_draft: tuple[str, list[Box]] | None = None
    draft_loaded = False
    tracking_progress = ""

    def load() -> None:
        nonlocal boxes, image_size, display_scale, selected_index, start, saved_boxes, saved_event
        nonlocal assisted_draft, draft_loaded, tracking_progress
        selected_index = None
        start = None
        record = images[index]
        image = Image.open(store.image_path(record)).convert("RGB")
        image_size = image.size
        canvas_w = max(320, canvas.winfo_width()); canvas_h = max(240, canvas.winfo_height())
        scale = min(canvas_w / image.width, canvas_h / image.height, 1.0)
        display_scale = scale
        shown = image.resize((round(image.width * scale), round(image.height * scale)))
        photo = ImageTk.PhotoImage(shown); canvas.photo = photo; canvas.delete("all"); canvas.create_image(0, 0, image=photo, anchor="nw")
        boxes = store.load_boxes(record, *image_size)
        if tracking_review and not store.label_path(record).is_file():
            for box in boxes:
                box.track_id = None
        saved_boxes = [Box(**asdict(box)) for box in boxes]
        recorded_event = store.records.get(record["image"], {}).get("event")
        saved_event = json.dumps(recorded_event, ensure_ascii=False) if recorded_event else ""
        event_var.set(saved_event)
        track_var.set("")
        unknown_identity_var.set(False)
        assisted_draft = None
        draft_loaded = False
        try:
            assisted_draft = store.load_assisted_draft(record, *image_size)
            draft_note.configure(text=f"VIVU draft · Pending human review\n{assisted_draft[0]}" if assisted_draft else "")
        except (OSError, ValueError) as exc:
            draft_note.configure(text=f"Cannot read VIVU draft: {exc}")
        draft_button.configure(state="normal" if assisted_draft else "disabled")
        if tracking_review:
            reviewed = sum(store.is_review_complete(item) for item in images)
            tracking_progress = f"\nReviewed: {reviewed}/{len(images)}"
        draw_boxes()

    def draw_boxes() -> None:
        record = images[index]
        review = "Reviewed" if store.is_review_complete(record) else "Pending review"
        if draft_loaded:
            review = "Unsaved VIVU draft"
        frame = f"Frame {record['frame_idx']} · {record['timestamp_s']:.3f} s" if tracking_review else record["image"]
        status.configure(text=f"{index + 1}/{len(images)}  {review}  {len(boxes)} boxes\n{frame}{tracking_progress}")
        if tracking_review:
            unknown_identity_button.configure(state="normal" if selected_index is not None else "disabled")
            track_entry.configure(state="disabled" if unknown_identity_var.get() else "normal")
        canvas.delete("box")
        for number, box in enumerate(boxes):
            scale = display_scale
            outline = "#ffd166" if number == selected_index else "#00ff88"
            track = "?" if box.identity_unknown else box.track_id if box.track_id is not None else "-"
            canvas.create_rectangle(box.x1*scale, box.y1*scale, box.x2*scale, box.y2*scale, outline=outline, width=2, tags="box")
            canvas.create_text(box.x1*scale+4, box.y1*scale+4, anchor="nw", fill="#00ff88", text=f"{number + 1}: {classes[box.class_id]}#{track}", tags="box")

    def select_box(index: int) -> None:
        nonlocal selected_index
        selected_index = index
        box = boxes[index]
        class_var.set(classes[box.class_id])
        track_var.set("" if box.track_id is None else str(box.track_id))
        unknown_identity_var.set(box.identity_unknown)

    def press(event: Any, *, draw: bool = False) -> None:
        nonlocal start, selected_index
        if tracking_review and not apply_fields(redraw=False):
            return
        canvas.focus_set()
        point = (event.x / display_scale, event.y / display_scale)
        selected_index = None
        if not draw:
            selected_index = next((i for i in range(len(boxes) - 1, -1, -1)
                                   if boxes[i].x1 <= point[0] <= boxes[i].x2 and boxes[i].y1 <= point[1] <= boxes[i].y2), None)
        if selected_index is not None:
            select_box(selected_index)
        else:
            unknown_identity_var.set(False)
        start = point
        draw_boxes()

    def release(event: Any) -> None:
        nonlocal start, selected_index
        if start is None: return
        end = (event.x / display_scale, event.y / display_scale)
        start_pos, start = start, None
        if selected_index is not None:
            box = boxes[selected_index]
            dx, dy = end[0] - start_pos[0], end[1] - start_pos[1]
            if abs(dx) >= 4 or abs(dy) >= 4:
                boxes[selected_index] = Box(
                    box.class_id, box.x1 + dx, box.y1 + dy, box.x2 + dx, box.y2 + dy,
                    box.track_id, box.identity_unknown,
                )
                draw_boxes()
            return
        if abs(end[0]-start_pos[0]) < 4 or abs(end[1]-start_pos[1]) < 4: return
        try: track = int(track_var.get()) if track_var.get().strip() else None
        except ValueError: messagebox.showerror("Track ID", "Track ID must be an integer"); return
        boxes.append(Box(classes.index(class_var.get()), *start_pos, *end, track).clipped(*image_size))
        selected_index = len(boxes) - 1
        draw_boxes()

    def save() -> bool:
        if tracking_review and not apply_fields():
            return False
        event_payload = None
        if event_var.get().strip():
            try:
                event_payload = json.loads(event_var.get())
                if not isinstance(event_payload, dict):
                    raise ValueError("Event JSON must be an object")
            except ValueError as exc:
                messagebox.showerror("Event JSON", str(exc))
                return False
        try:
            boxes_to_save = boxes
            if tracking_review:
                if tuple(image_size) != tuple(store.manifest["target_size"]):
                    raise ValueError("The image size differs from the annotation manifest.")
                boxes_to_save = [box.clipped(*image_size) for box in boxes]
                vivu_vehicle_tracks(boxes_to_save, classes)
            store.save_frame(images[index], boxes_to_save, *image_size, event=event_payload, index=index)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Save annotation", str(exc))
            return False
        load()
        return True

    def apply_fields(*, redraw: bool = True) -> bool:
        if selected_index is None:
            return True
        selected = boxes[selected_index]
        name = class_var.get()
        track_text = track_var.get().strip()
        unknown_identity = unknown_identity_var.get() if tracking_review else (
            selected.identity_unknown and not track_text and name in VIVU_VEHICLE_CLASSES
        )
        try:
            track = int(track_text) if track_text and not unknown_identity else None
        except ValueError:
            messagebox.showerror("Track ID", "Track ID must be an integer")
            return False
        selected.class_id = classes.index(name)
        selected.track_id = track
        selected.identity_unknown = unknown_identity
        if redraw:
            draw_boxes()
        return True

    def toggle_unknown_identity() -> None:
        if unknown_identity_var.get():
            track_var.set("")
        apply_fields()

    def confirm_discard() -> bool:
        if tracking_review and selected_index is not None:
            selected = boxes[selected_index]
            current_id = "" if selected.track_id is None else str(selected.track_id)
            if (track_var.get().strip() != current_id or class_var.get() != classes[selected.class_id]
                    or unknown_identity_var.get() != selected.identity_unknown):
                return messagebox.askyesno("Unsaved changes", "Leave this frame without saving the edits?")
        if not draft_loaded and boxes == saved_boxes and event_var.get() == saved_event:
            return True
        return messagebox.askyesno("Unsaved changes", "Leave this frame without saving the edits?")

    def load_draft_boxes() -> None:
        nonlocal boxes, selected_index, start, draft_loaded
        if assisted_draft is None:
            return
        if boxes != saved_boxes and not messagebox.askyesno(
            "Replace unsaved boxes", "Replace the current box edits with the VIVU draft?"
        ):
            return
        boxes = [Box(**asdict(box)) for box in assisted_draft[1]]
        selected_index = start = None
        track_var.set("")
        unknown_identity_var.set(False)
        draft_loaded = True
        if tracking_review and len(boxes) == 1:
            select_box(0)
        draw_boxes()

    def open_frame(target: int) -> None:
        nonlocal index
        if 0 <= target < len(images) and confirm_discard():
            index = target
            load()
            store.save_position(index, images[index])

    def navigate(step: int) -> None:
        open_frame(index + step)

    def next_pending() -> None:
        for offset in range(1, len(images)):
            target = (index + offset) % len(images)
            if not store.is_review_complete(images[target]):
                open_frame(target)
                break

    def show_source_context() -> None:
        record = images[index]
        source_path = record.get("source_video")
        if not source_path:
            messagebox.showerror("Khung video", "Manifest chưa ghi đường dẫn video nguồn.", parent=root)
            return
        try:
            frames = _read_source_context(PROJECT_ROOT / source_path, record["frame_idx"])
        except (ImportError, OSError, ValueError) as exc:
            messagebox.showerror("Khung video", str(exc), parent=root)
            return
        preview = tk.Toplevel(root)
        preview.title("Đối chiếu khung hình gốc VIVU")
        preview.transient(root)
        preview.bind("<Escape>", lambda _: preview.destroy())
        image_width = min(424, (root.winfo_screenwidth() - 72) // len(frames))
        for column, (frame_idx, rgb) in enumerate(frames):
            image = Image.fromarray(rgb)
            image.thumbnail((image_width, 400), Image.Resampling.LANCZOS)
            photo = ImageTk.PhotoImage(image, master=preview)
            frame_name = f"Khung {frame_idx}"
            if frame_idx == record["frame_idx"]:
                frame_name += " · Đang gán nhãn"
            ttk.Label(preview, text=frame_name).grid(row=0, column=column, pady=(8, 4))
            tile = ttk.Label(preview, image=photo)
            tile.image = photo
            tile.grid(row=1, column=column, padx=4, pady=(0, 8))

    def reload_queue() -> None:
        nonlocal index
        if not confirm_discard():
            return
        current_key = images[index]["image"]
        refreshed = store.images
        if not refreshed:
            messagebox.showerror("Review queue", "The manifest contains no images.")
            return
        images[:] = refreshed
        index = next(
            (position for position, item in enumerate(images) if item["image"] == current_key),
            min(index, len(images) - 1),
        )
        load()
        store.save_position(index, images[index])

    def save_and_next() -> None:
        if save():
            navigate(1)

    def quit_gui() -> None:
        if confirm_discard():
            root.destroy()

    def delete_selected(_: Any = None) -> None:
        nonlocal selected_index
        if selected_index is not None:
            boxes.pop(selected_index)
            selected_index = None
            unknown_identity_var.set(False)
            draw_boxes()

    canvas.bind("<ButtonPress-1>", press)
    canvas.bind("<Shift-ButtonPress-1>", lambda event: press(event, draw=True))
    canvas.bind("<ButtonRelease-1>", release)
    canvas.bind("<Delete>", delete_selected)
    ttk.Button(panel, text="Apply class/track to selected", command=apply_fields).pack(fill=tk.X)
    ttk.Button(panel, text="Save", command=save).pack(fill=tk.X)
    ttk.Button(panel, text="Save & Next", command=save_and_next).pack(fill=tk.X, pady=(4, 0))
    ttk.Button(panel, text="Previous", command=lambda: navigate(-1)).pack(fill=tk.X, pady=(8, 0))
    ttk.Button(panel, text="Next", command=lambda: navigate(1)).pack(fill=tk.X)
    if tracking_review:
        ttk.Button(panel, text="Next pending", command=next_pending).pack(fill=tk.X, pady=(4, 0))
        ttk.Button(panel, text="Xem khung trước và sau", command=show_source_context).pack(fill=tk.X, pady=(4, 0))
        track_entry.bind("<Return>", lambda _: apply_fields())
    ttk.Button(panel, text="Reload review queue", command=reload_queue).pack(fill=tk.X, pady=(8, 0))
    ttk.Button(panel, text="Quit", command=quit_gui).pack(fill=tk.X, pady=(8, 0))
    draft_button = ttk.Button(panel, text="Load VIVU draft boxes", command=load_draft_boxes)
    draft_button.pack(fill=tk.X, pady=(8, 0))
    draft_note = ttk.Label(panel, wraplength=250, justify=tk.LEFT)
    draft_note.pack(anchor="w", pady=(4, 0))
    canvas.bind("<Left>", lambda _: navigate(-1))
    canvas.bind("<Right>", lambda _: navigate(1))
    canvas.bind("<space>", lambda _: save_and_next())
    root.bind("<Control-s>", lambda _: save())
    root.protocol("WM_DELETE_WINDOW", quit_gui)
    root.update_idletasks()
    load()
    canvas.focus_set()
    root.mainloop()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Annotate night_cctv_v1 images")
    parser.add_argument("--dataset", type=Path, default=Path("data/labels/night_cctv_v1"))
    review = parser.add_mutually_exclusive_group()
    review.add_argument("--queue", type=Path, help="review queue JSON generated by build_annotation_queue.py")
    review.add_argument("--vivu-tracking", action="store_true", help="review only the VIVU tracking benchmark frames in time order")
    parser.add_argument("--check", action="store_true", help="report pending/annotated counts without opening the GUI")
    args = parser.parse_args(argv)
    if args.check:
        store = AnnotationStore(args.dataset, queue_path=args.queue, tracking_review=args.vivu_tracking)
        images = store.images
        reviewed = sum(store.is_review_complete(record) for record in images)
        print(json.dumps({"dataset": str(args.dataset), "annotated": reviewed, "pending": len(images) - reviewed}))
        return 0
    run_gui(args.dataset, args.queue, tracking_review=args.vivu_tracking)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
