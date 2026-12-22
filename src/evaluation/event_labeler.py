"""Human review tool for collision event labels.

The command line path supports both scripted review (useful for a review queue)
and an OpenCV frame-by-frame viewer.  Labels are validated before an atomic
write to ``data/labels/collision_events_v1.json``.

Examples::

    python -m src.evaluation.event_labeler --list
    python -m src.evaluation.event_labeler --sample-id vivu_tbone --reviewer nhan \
        --has-collision --impact-time-s 8.24
    python -m src.evaluation.event_labeler --sample-id cadp_ptz423 --reviewer nhan \
        --has-collision --interactive
    python -m src.evaluation.event_labeler --sample-id motor_weaving --reviewer nhan \
        --has-no-collision
    python -m src.evaluation.event_labeler --register-negative --sample-id calm_clip \
        --stream-id tracking_run --video data/streams/calm_clip.mp4 --reviewer nhan
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
from typing import Any, Mapping, Sequence

from src.core.atomic_io import atomic_write_json
from src.evaluation.event_benchmark import DEFAULT_LABELS, ELIGIBLE_STATUSES, within_analysis_segment


def _is_finite_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))


def _parse_timestamp(value: str | None) -> str:
    if value is None:
        return datetime.now(timezone.utc).isoformat()
    try:
        timestamp = datetime.fromisoformat(value.strip())
        if timestamp.utcoffset() is None:
            raise ValueError
    except (AttributeError, ValueError) as exc:
        raise ValueError("reviewed_at must be an ISO-8601 timestamp with a time zone") from exc
    return value.strip()


def _normalise_pair(value: Sequence[Any] | None) -> list[str | int]:
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ValueError("crash_pair_track_ids must contain exactly two track IDs")
    pair: list[str | int] = []
    for track_id in value:
        if isinstance(track_id, bool) or not isinstance(track_id, (str, int)) or not str(track_id).strip():
            raise ValueError("crash_pair_track_ids must contain two non-empty IDs")
        # Keep numeric IDs as integers to match the tracking and prediction schema.
        if isinstance(track_id, int):
            pair.append(track_id)
        else:
            text = str(track_id).strip()
            try:
                number = int(text)
            except ValueError:
                pair.append(text)
            else:
                pair.append(number if str(number) == text else text)
    if str(pair[0]) == str(pair[1]):
        raise ValueError("crash_pair_track_ids must contain two distinct IDs")
    return pair


def validate_label(sample: Mapping[str, Any]) -> list[str]:
    """Return schema errors for one human-reviewed event label."""
    errors: list[str] = []
    status = sample.get("annotation_status")
    if not isinstance(sample.get("sample_id"), str) or not sample.get("sample_id", "").strip():
        errors.append("sample_id must be a non-empty string")
    if status not in ELIGIBLE_STATUSES:
        errors.append("annotation_status must be verified_exact or verified_no_collision")
    if not isinstance(sample.get("has_collision"), bool):
        errors.append("has_collision must be boolean")
    elif status == "verified_exact" and sample["has_collision"] is not True:
        errors.append("verified_exact requires has_collision=true")
    elif status == "verified_no_collision" and sample["has_collision"] is not False:
        errors.append("verified_no_collision requires has_collision=false")

    impact = sample.get("impact_time_s")
    pair = sample.get("crash_pair_track_ids")
    run_id = sample.get("tracker_run_id")
    if run_id is not None and (not isinstance(run_id, str) or not run_id.strip() or pair is None):
        errors.append("tracker_run_id requires a non-empty string and a reviewed crash pair")
    if status == "verified_exact":
        if not _is_finite_number(impact) or float(impact) < 0:
            errors.append("verified_exact requires a non-negative finite impact_time_s")
        elif not within_analysis_segment(sample, impact):
            errors.append("impact_time_s must be before the analysis_end_s cutoff")
        if pair is not None:
            try:
                _normalise_pair(pair)
            except ValueError as exc:
                errors.append(str(exc))
    elif status == "verified_no_collision":
        if impact is not None:
            errors.append("verified_no_collision requires impact_time_s=null")
        if pair is not None:
            errors.append("verified_no_collision requires crash_pair_track_ids=null")

    provenance = sample.get("provenance")
    if not isinstance(provenance, Mapping):
        errors.append("provenance must be an object")
    else:
        if provenance.get("source") != "human_review":
            errors.append("provenance.source must be human_review")
        if not isinstance(provenance.get("reviewed_by"), str) or not provenance.get("reviewed_by", "").strip():
            errors.append("provenance.reviewed_by must be a non-empty string")
        reviewed_at = provenance.get("reviewed_at")
        if not isinstance(reviewed_at, str) or not reviewed_at.strip():
            errors.append("provenance.reviewed_at must be an ISO-8601 timestamp")
        else:
            try:
                _parse_timestamp(reviewed_at)
            except ValueError as exc:
                errors.append(str(exc))
    return errors


def validate_document(document: Mapping[str, Any]) -> list[str]:
    """Return schema errors for a collision event label document."""
    if not isinstance(document, Mapping):
        return ["document must be an object"]
    errors: list[str] = []
    if document.get("schema_version") != "1.0":
        errors.append("schema_version must be '1.0'")
    if not isinstance(document.get("dataset_id"), str) or not document.get("dataset_id", "").strip():
        errors.append("dataset_id must be a non-empty string")
    samples = document.get("samples")
    if not isinstance(samples, list):
        return errors + ["samples must be an array"]
    seen: set[str] = set()
    for index, sample in enumerate(samples):
        if not isinstance(sample, Mapping):
            errors.append(f"samples[{index}] must be an object")
            continue
        sample_id = str(sample.get("sample_id", ""))
        if sample_id in seen:
            errors.append(f"samples[{index}] duplicates sample_id={sample_id}")
        seen.add(sample_id)
        if sample.get("annotation_status") == "pending_review":
            errors.extend(f"samples[{index}].{message}" for message in _validate_pending_review(sample))
        elif sample.get("annotation_status") == "review_window_only":
            errors.extend(f"samples[{index}].{message}" for message in _validate_review_window(sample))
        else:
            errors.extend(f"samples[{index}].{message}" for message in validate_label(sample))
    return errors


def _validate_pending_review(sample: Mapping[str, Any]) -> list[str]:
    errors = []
    for key in ("sample_id", "stream_id", "video_path"):
        if not isinstance(sample.get(key), str) or not sample[key].strip():
            errors.append(f"{key} must be a non-empty string")
    for key in ("has_collision", "impact_time_s", "crash_pair_track_ids", "tracker_run_id"):
        if sample.get(key) is not None:
            errors.append(f"pending_review requires {key}=null")
    provenance = sample.get("provenance")
    if not isinstance(provenance, Mapping) or any(
        provenance.get(key) is not None for key in ("source", "reviewed_by", "reviewed_at")
    ):
        errors.append("pending_review requires empty reviewer provenance")
    return errors


def _validate_review_window(sample: Mapping[str, Any]) -> list[str]:
    """Allow navigation-only rows while still checking their identity and provenance."""
    errors: list[str] = []
    if not isinstance(sample.get("sample_id"), str) or not sample.get("sample_id", "").strip():
        errors.append("sample_id must be a non-empty string")
    if not isinstance(sample.get("has_collision"), bool):
        errors.append("has_collision must be boolean")
    provenance = sample.get("provenance")
    if not isinstance(provenance, Mapping) or provenance.get("source") != "human_review":
        errors.append("review_window_only requires provenance.source=human_review")
    return errors


def update_label(
    document: Mapping[str, Any],
    *,
    sample_id: str,
    reviewer: str,
    has_collision: bool,
    impact_time_s: float | None = None,
    crash_pair_track_ids: Sequence[Any] | None = None,
    tracker_run_id: str | None = None,
    notes: str | None = None,
    reviewed_at: str | None = None,
) -> dict[str, Any]:
    """Return a validated document with one reviewed sample updated."""
    if not isinstance(sample_id, str) or not sample_id.strip():
        raise ValueError("sample_id must be a non-empty string")
    if not isinstance(reviewer, str) or not reviewer.strip():
        raise ValueError("reviewer must be a non-empty string")
    if not isinstance(has_collision, bool):
        raise ValueError("has_collision must be boolean")
    pair = _normalise_pair(crash_pair_track_ids) if has_collision and crash_pair_track_ids is not None else None
    status = "verified_exact" if has_collision else "verified_no_collision"
    sample: dict[str, Any] = {}
    for current in document.get("samples") or []:
        if str(current.get("sample_id")) == sample_id:
            sample = dict(current)
            break
    if not sample:
        raise KeyError(f"unknown sample_id={sample_id}")
    sample.update(
        {
            "annotation_status": status,
            "has_collision": has_collision,
            "impact_time_s": impact_time_s if has_collision else None,
            "crash_pair_track_ids": pair,
            "tracker_run_id": tracker_run_id if has_collision else None,
            "provenance": {
                **(sample.get("provenance") or {}),
                "source": "human_review",
                "reviewed_by": reviewer.strip(),
                "reviewed_at": _parse_timestamp(reviewed_at),
            },
        }
    )
    if notes is not None:
        sample["provenance"]["notes"] = notes
    updated = dict(document)
    updated["samples"] = [sample if str(row.get("sample_id")) == sample_id else row for row in document.get("samples") or []]
    errors = validate_label(sample)
    if errors:
        raise ValueError("invalid label: " + "; ".join(errors))
    return updated


def write_label_update(labels_path: Path, output_path: Path | None = None, **kwargs: Any) -> dict[str, Any]:
    """Update and atomically write the label document, returning its payload."""
    labels_path = Path(labels_path)
    target = Path(output_path) if output_path is not None else labels_path
    document = json.loads(labels_path.read_text(encoding="utf-8"))
    existing_errors = validate_document(document)
    if existing_errors:
        raise ValueError("invalid label document: " + "; ".join(existing_errors))
    updated = update_label(document, **kwargs)
    errors = validate_document(updated)
    if errors:
        raise ValueError("invalid label document: " + "; ".join(errors))
    atomic_write_json(target, updated, ensure_ascii=False, indent=2)
    return updated


def register_negative_clip(
    document: Mapping[str, Any],
    *,
    sample_id: str,
    stream_id: str,
    video_path: str,
    reviewer: str,
    notes: str | None = None,
    reviewed_at: str | None = None,
) -> dict[str, Any]:
    """Append a reviewed no-collision clip with explicit stream and video paths."""
    if not isinstance(sample_id, str) or not sample_id.strip():
        raise ValueError("sample_id must be a non-empty string")
    if not isinstance(stream_id, str) or not stream_id.strip():
        raise ValueError("stream_id must be a non-empty string")
    if not isinstance(video_path, str) or not video_path.strip():
        raise ValueError("video_path must be a non-empty string")
    if any(row.get("sample_id") == sample_id.strip() for row in document.get("samples") or []):
        raise ValueError(f"sample_id already exists: {sample_id}")
    provenance: dict[str, Any] = {
        "source": "human_review",
        "reviewed_by": reviewer.strip() if isinstance(reviewer, str) else reviewer,
        "reviewed_at": _parse_timestamp(reviewed_at),
    }
    if notes is not None:
        provenance["notes"] = notes
    sample = {
        "sample_id": sample_id.strip(),
        "stream_id": stream_id.strip(),
        "video_path": video_path.strip(),
        "annotation_status": "verified_no_collision",
        "has_collision": False,
        "impact_time_s": None,
        "crash_pair_track_ids": None,
        "provenance": provenance,
    }
    errors = validate_label(sample)
    if errors:
        raise ValueError("invalid label: " + "; ".join(errors))
    updated = dict(document)
    updated["samples"] = [*list(document.get("samples") or []), sample]
    errors = validate_document(updated)
    if errors:
        raise ValueError("invalid label document: " + "; ".join(errors))
    return updated


def write_registered_negative(
    labels_path: Path,
    output_path: Path | None = None,
    **kwargs: Any,
) -> dict[str, Any]:
    """Register one no-collision clip and atomically write the label document."""
    labels_path = Path(labels_path)
    target = Path(output_path) if output_path is not None else labels_path
    document = json.loads(labels_path.read_text(encoding="utf-8"))
    errors = validate_document(document)
    if errors:
        raise ValueError("invalid label document: " + "; ".join(errors))
    updated = register_negative_clip(document, **kwargs)
    atomic_write_json(target, updated, ensure_ascii=False, indent=2)
    return updated


def review_video(
    video_path: Path,
    *,
    start_time_s: float = 0.0,
    step_s: float = 0.25,
    start_frame_idx: int | None = None,
    step_frames: int | None = None,
    analysis_end_s: float | None = None,
) -> float:
    """Open a small frame navigator and return the selected impact time.

    Keys: right/left seek by ``step_frames``, space toggles playback, ``i``
    accepts the current frame, and escape cancels. This function imports OpenCV
    lazily so scripted annotation and schema validation work in headless
    environments.
    """
    try:
        import cv2
    except ImportError as exc:
        raise RuntimeError("--interactive requires opencv-python") from exc
    capture = cv2.VideoCapture(str(video_path))
    if not capture.isOpened():
        raise OSError(f"cannot open video: {video_path}")
    fps = float(capture.get(cv2.CAP_PROP_FPS) or 25.0)
    frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    if analysis_end_s is not None:
        frame_count = min(frame_count, math.ceil(analysis_end_s * fps))
    if start_frame_idx is None:
        start_frame_idx = round(float(start_time_s) * fps)
    frame_idx = max(0, min(int(start_frame_idx), max(0, frame_count - 1)))
    if step_frames is None:
        step_frames = max(1, round(float(step_s) * fps))
    else:
        step_frames = max(1, int(step_frames))
    playing = False
    try:
        while True:
            capture.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
            ok, frame = capture.read()
            if not ok:
                break
            current = frame_idx / fps
            cv2.putText(frame, f"frame={frame_idx}  time={current:.6f}s  <-/-> frame  space play  i accept  esc cancel", (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 1, cv2.LINE_AA)
            cv2.imshow("collision event review", frame)
            raw_key = cv2.waitKeyEx(max(1, int(1000 / fps) if playing else 80))
            key = raw_key & 0xFF
            if key == 27:
                raise KeyboardInterrupt("review cancelled")
            if key in (ord("i"), 13):
                return round(current, 6)
            if key == 32:
                playing = not playing
            elif raw_key in (81, 2424832, 65361) or key == 2:
                frame_idx = max(0, frame_idx - step_frames)
                playing = False
            elif raw_key in (83, 2555904, 65363) or key == 3:
                frame_idx = min(max(0, frame_count - 1), frame_idx + step_frames)
                playing = False
            elif playing:
                frame_idx = min(max(0, frame_count - 1), frame_idx + 1)
    finally:
        capture.release()
        cv2.destroyAllWindows()
    raise RuntimeError("video ended before an impact time was selected")


def _pair_arg(value: str) -> list[str]:
    values = [item.strip() for item in value.split(",") if item.strip()]
    if len(values) != 2:
        raise argparse.ArgumentTypeError("expected two IDs separated by a comma")
    return values


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--labels", type=Path, default=DEFAULT_LABELS)
    parser.add_argument("--output", type=Path, help="write to a separate file instead of replacing --labels")
    parser.add_argument("--list", action="store_true", help="list samples and current review status")
    parser.add_argument("--register-negative", action="store_true", help="append a reviewed no-collision clip")
    parser.add_argument("--sample-id")
    parser.add_argument("--stream-id")
    parser.add_argument("--video-path", help="video path stored for a newly registered clip")
    parser.add_argument("--reviewer")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--has-collision", action="store_true")
    group.add_argument("--has-no-collision", action="store_true")
    parser.add_argument("--impact-time-s", type=float)
    parser.add_argument("--crash-pair-track-ids", type=_pair_arg)
    parser.add_argument("--tracker-run-id", help="ID from the review packet for the exact tracker result reviewed")
    parser.add_argument("--notes")
    parser.add_argument("--reviewed-at")
    parser.add_argument("--video")
    parser.add_argument("--interactive", action="store_true")
    parser.add_argument("--start-time-s", type=float, default=0.0)
    parser.add_argument("--step-s", type=float, default=0.25)
    parser.add_argument("--start-frame-idx", type=int)
    parser.add_argument("--step-frames", type=int, default=1)
    args = parser.parse_args(argv)
    document = json.loads(args.labels.read_text(encoding="utf-8"))
    if args.list:
        keys = ("sample_id", "annotation_status", "stream_id", "video_path", "duration_s", "analysis_end_s")
        print(json.dumps([{key: row.get(key) for key in keys} for row in document.get("samples", [])], indent=2))
        return 0
    if args.register_negative:
        registered_video = args.video_path or args.video
        if not args.sample_id or not args.reviewer or not args.stream_id or not registered_video:
            parser.error("--register-negative requires --sample-id, --stream-id, --video-path and --reviewer")
        if args.has_collision or args.crash_pair_track_ids is not None or args.impact_time_s is not None or args.tracker_run_id is not None:
            parser.error("--register-negative creates a no-collision label and cannot include event fields")
        write_registered_negative(
            args.labels,
            args.output,
            sample_id=args.sample_id,
            stream_id=args.stream_id,
            video_path=str(registered_video),
            reviewer=args.reviewer,
            notes=args.notes,
            reviewed_at=args.reviewed_at,
        )
        print(json.dumps({"status": "written", "sample_id": args.sample_id, "output": str(args.output or args.labels)}, indent=2))
        return 0
    if not args.sample_id or not args.reviewer or not (args.has_collision or args.has_no_collision):
        parser.error("--sample-id, --reviewer and one collision status are required")
    impact_time = args.impact_time_s
    if args.interactive:
        sample = next((row for row in document["samples"] if row.get("sample_id") == args.sample_id), {})
        video = args.video or sample.get("video_path")
        if not video:
            parser.error("--interactive requires a video path on the sample or --video")
        impact_time = review_video(
            Path(video),
            start_time_s=args.start_time_s,
            step_s=args.step_s,
            start_frame_idx=args.start_frame_idx,
            step_frames=args.step_frames,
            analysis_end_s=sample.get("analysis_end_s"),
        )
    if args.has_collision and impact_time is None:
        parser.error("collision review requires --impact-time-s or --interactive")
    if args.has_no_collision and (args.crash_pair_track_ids is not None or args.tracker_run_id is not None):
        parser.error("no-collision review cannot include a crash pair or tracker run ID")
    if (args.crash_pair_track_ids is None) != (args.tracker_run_id is None):
        parser.error("--crash-pair-track-ids and --tracker-run-id must be used together")
    updated = write_label_update(
        args.labels,
        args.output,
        sample_id=args.sample_id,
        reviewer=args.reviewer,
        has_collision=args.has_collision,
        impact_time_s=impact_time,
        crash_pair_track_ids=args.crash_pair_track_ids,
        tracker_run_id=args.tracker_run_id,
        notes=args.notes,
        reviewed_at=args.reviewed_at,
    )
    print(json.dumps({"status": "written", "sample_id": args.sample_id, "output": str(args.output or args.labels)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
