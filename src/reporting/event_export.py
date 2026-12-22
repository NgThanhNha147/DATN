"""Build a small evidence archive from an event's local stream video."""

from __future__ import annotations

import io
import json
import re
import subprocess
import tempfile
from pathlib import Path
from zipfile import ZipFile

_VIDEO_PREFIX = "/media/streams/"
_PATH_PART = re.compile(r"[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*")
_CONTEXT_S = 5
_MAX_EVENT_BYTES = 256 * 1024
_MAX_CLIP_BYTES = 3 * 1024 * 1024
_MAX_EXPORT_BYTES = 4 * 1024 * 1024
_FFMPEG_TIMEOUT_S = 20


class EventExportError(RuntimeError):
    """The event or its local media could not be exported."""


def _source_path(video_url: object, data_dir: Path) -> Path:
    if video_url is None or video_url == "":
        raise FileNotFoundError("Event has no local stream video.")
    if not isinstance(video_url, str) or not video_url.startswith(_VIDEO_PREFIX):
        raise EventExportError("Invalid event video_url. Expected /media/streams/<video>.mp4.")
    parts = video_url[len(_VIDEO_PREFIX):].split("/")
    if not all(_PATH_PART.fullmatch(part) for part in parts) or not parts[-1].lower().endswith(".mp4"):
        raise EventExportError("Invalid local stream video path.")

    try:
        root = data_dir.resolve() / "streams"
        source = root.joinpath(*parts).resolve()
    except (OSError, RuntimeError) as exc:
        raise EventExportError("Could not resolve the local stream video.") from exc
    if not source.is_relative_to(root) or source.suffix.lower() != ".mp4":
        raise EventExportError("Event video path does not resolve to an MP4 under data_dir/streams.")
    try:
        is_file = source.is_file()
    except OSError as exc:
        raise EventExportError("Could not access the local stream video.") from exc
    if not is_file:
        raise FileNotFoundError("Local stream video is unavailable.")
    return source


def _run_ffmpeg(executable: str, operation: str, *args: str) -> bytes:
    try:
        result = subprocess.run(
            [executable, "-nostdin", "-hide_banner", "-nostats", "-loglevel", "info",
             "-xerror", "-filter_threads", "1", *args],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            check=True,
            timeout=_FFMPEG_TIMEOUT_S,
        )
    except subprocess.TimeoutExpired as exc:
        raise EventExportError(f"Timed out while {operation}.") from exc
    except (OSError, subprocess.CalledProcessError) as exc:
        raise EventExportError(f"FFmpeg failed while {operation}.") from exc
    return result.stderr


def _encode_clip(executable: str, source: Path, clip: Path, start: float, end: float) -> list[float]:
    seek = max(0.0, start)
    filters = (
        f"trim=start={seek:.6f}:end={end:.6f},"
        "select='isnan(prev_selected_t)+gte(t-prev_selected_t,0.033)',"
        "scale=w='min(960,iw)':h='min(540,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2,"
        "showinfo=checksum=0,setpts=PTS-STARTPTS"
    )
    # Preserve source PTS through showinfo, then start the exported MP4 at zero.
    log = _run_ffmpeg(
        executable, "encoding the local video excerpt",
        "-copyts", "-start_at_zero", "-ss", f"{seek:.6f}", "-t", f"{end - seek:.6f}",
        "-protocol_whitelist", "file", "-f", "mov", "-enable_drefs", "0", "-threads", "2", "-i", str(source),
        "-map", "0:V:0", "-map_metadata", "-1", "-map_chapters", "-1", "-vf", filters,
        "-fps_mode", "passthrough", "-enc_time_base", "filter", "-c:v", "libx264",
        "-threads", "2", "-preset", "veryfast",
        "-crf", "24", "-maxrate", "1500k", "-bufsize", "1500k", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", "-fs", str(_MAX_CLIP_BYTES), str(clip),
    )
    time_base = re.search(rb"config in time_base: (\d+)/(\d+)", log)
    pts = re.findall(rb"\bn:\s*\d+\s+pts:\s*(-?\d+)\s+pts_time:", log)
    if not time_base or not pts or not clip.is_file() or not clip.stat().st_size:
        raise EventExportError("Local stream video has no decodable frames in the requested range.")
    if clip.stat().st_size >= _MAX_CLIP_BYTES:
        raise EventExportError("Video excerpt exceeds the size limit.")
    numerator, denominator = map(int, time_base.groups())
    return [int(value) * numerator / denominator for value in pts]


def _snapshots(executable: str, clip: Path, times: list[float], timestamp: float) -> dict[str, tuple[Path, float]]:
    closest = min(range(len(times)), key=lambda index: abs(times[index] - timestamp))
    frames = {"start": 0, "event": closest, "end": len(times) - 1}
    indices = sorted(set(frames.values()))
    selection = "+".join(f"eq(n,{index})" for index in indices)
    _run_ffmpeg(
        executable, "extracting the snapshot frames",
        "-protocol_whitelist", "file", "-i", str(clip), "-vf", f"select='{selection}'",
        "-fps_mode", "passthrough", "-c:v", "mjpeg", "-q:v", "3", "-start_number", "0",
        str(clip.parent / "frame-%d.jpg"),
    )
    images = {index: clip.parent / f"frame-{number}.jpg" for number, index in enumerate(indices)}
    if any(not path.is_file() or not path.stat().st_size for path in images.values()):
        raise EventExportError("Could not extract the expected snapshot frames from the excerpt.")
    return {f"snapshots/{role}.jpg": (images[index], times[index]) for role, index in frames.items()}


def build_event_export(event: dict, data_dir: Path) -> bytes:
    """Return a ZIP for an operational event with a canonical video_url and numeric time_s.

    Missing media raises FileNotFoundError. Invalid input and export failures
    raise EventExportError.
    """
    source = _source_path(event.get("video_url"), data_dir)
    timestamp = event.get("time_s")
    # FFmpeg represents seek offsets as signed 64-bit microseconds.
    if type(timestamp) not in (int, float) or not 0 <= timestamp < 9e12:
        raise EventExportError("Event time_s must be a finite non-negative video time in seconds.")
    start, end = timestamp - _CONTEXT_S, timestamp + _CONTEXT_S
    try:
        event_json = json.dumps(event, ensure_ascii=False, allow_nan=False, indent=2).encode("utf-8")
    except (TypeError, ValueError, RecursionError) as exc:
        raise EventExportError("Event metadata could not be encoded as JSON.") from exc
    if len(event_json) > _MAX_EVENT_BYTES:
        raise EventExportError("Event metadata exceeds the size limit.")

    try:
        import imageio_ffmpeg

        executable = imageio_ffmpeg.get_ffmpeg_exe()
    except (ImportError, OSError, RuntimeError) as exc:
        raise EventExportError("FFmpeg is unavailable for event export.") from exc

    try:
        with tempfile.TemporaryDirectory(prefix="event-export-") as temp_dir:
            clip = Path(temp_dir) / "clip.mp4"
            times = _encode_clip(executable, source, clip, start, end)
            snapshots = _snapshots(executable, clip, times, timestamp)
            details = {"Event ID": "id", "Stream": "stream_title", "Event type": "kind", "Review status": "status"}
            summary = [
                "Event evidence export", "",
                *(f"{label}: {event[key]}" for label, key in details.items() if event.get(key)),
                f"Source video: {event['video_url']}",
                f"Event time: {timestamp:.6f} s",
                f"Requested range: {start:.6f} to {end:.6f} s",
                f"Actual frame range: {times[0]:.6f} to {times[-1]:.6f} s",
                "Times are on the source video timeline. The actual range lists the first and last included frames.",
                "clip.mp4 is a video-only excerpt. event.json contains the event record.", "",
                "Snapshot frame times (event.jpg is the closest exported frame to the event time)",
                *(f"{name}: {time:.6f} s" for name, (_, time) in snapshots.items()),
                "",
            ]
            archive = io.BytesIO()
            with ZipFile(archive, "w") as bundle:
                bundle.writestr("event.json", event_json)
                bundle.writestr("summary.txt", "\n".join(summary))
                bundle.write(clip, "clip.mp4")
                for name, (path, _) in snapshots.items():
                    bundle.write(path, name)
            if archive.tell() > _MAX_EXPORT_BYTES:
                raise EventExportError("Event export exceeds the ZIP size limit.")
            return archive.getvalue()
    except OSError as exc:
        raise EventExportError("Could not read or write event export media.") from exc
