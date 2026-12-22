"""Operational video alerts and operator decisions stored separately from analysis."""

from __future__ import annotations

import json
import math
import sqlite3
from collections import defaultdict
from collections.abc import Iterable
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Literal
from uuid import NAMESPACE_URL, uuid4, uuid5

from pydantic import BaseModel, Field, StringConstraints


ReviewStatus = Literal["in_review", "confirmed", "dismissed", "insufficient_evidence"]
EventTime = Annotated[float, Field(strict=True)]


class CreateEventRequest(BaseModel):
    stream_id: str
    time_s: EventTime
    note: str | None = None


class ReviewEventRequest(BaseModel):
    status: ReviewStatus
    reviewer: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    note: str
    time_s: EventTime | None = None


class EventReview(BaseModel):
    status: ReviewStatus
    reviewer: str
    note: str
    time_s: float
    updated_at: str


class Event(BaseModel):
    id: str
    stream_id: str
    stream_title: str
    kind: Literal["collision", "near_miss", "manual"]
    source: Literal["system", "manual"]
    status: Literal["new"] | ReviewStatus = "new"
    time_s: float
    duration_s: float
    video_url: str
    original_video_url: str | None = None
    thumbnail_url: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    reviewer: str | None = None
    note: str | None = None
    detector: str | None = None
    tracker: str | None = None
    metric_reliable: bool
    history: list[EventReview] = Field(default_factory=list)


class EventNotFound(Exception):
    pass


class InvalidEvent(Exception):
    pass


class OperationalEventStore:
    def __init__(self, path: Path):
        self.path = path

    @contextmanager
    def _connect(self, *, write: bool = False):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS events (
                    id TEXT PRIMARY KEY,
                    snapshot TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS event_reviews (
                    id INTEGER PRIMARY KEY,
                    event_id TEXT NOT NULL REFERENCES events(id),
                    status TEXT NOT NULL,
                    reviewer TEXT NOT NULL,
                    note TEXT NOT NULL,
                    time_s REAL NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS event_reviews_event_id ON event_reviews(event_id);
            """)
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db

    def list_events(self, streams: dict[str, dict]) -> list[Event]:
        projected = _system_events(streams)
        with self._connect() as db:
            events = {
                row["id"]: Event.model_validate_json(row["snapshot"])
                for row in db.execute("SELECT id, snapshot FROM events")
            }
            history = defaultdict(list)
            for row in db.execute("SELECT * FROM event_reviews ORDER BY id"):
                history[row["event_id"]].append(EventReview(**dict(row)))
        # Uploaded streams live in memory. Save discoveries so their alerts survive a restart.
        self._remember([event for event_id, event in projected.items() if event_id not in events])
        events.update(projected)
        return sorted(
            (_with_history(event, history[event.id]) for event in events.values()),
            key=lambda event: (event.stream_id, event.time_s, event.id),
        )

    def get_event(self, event_id: str, streams: dict[str, dict]) -> Event:
        projected = _system_events(streams).get(event_id)
        with self._connect() as db:
            event = projected or _stored_event(db, event_id)
            history = _read_history(db, event_id)
            if projected is None:
                return _with_history(event, history)
            stored = db.execute("SELECT 1 FROM events WHERE id = ?", (event_id,)).fetchone()
        if stored is None:
            self._remember([event])
        return _with_history(event, history)

    def _remember(self, events: list[Event]) -> None:
        if events:
            with self._connect(write=True) as db:
                _save_snapshots(db, events)

    def create_event(self, request: CreateEventRequest, streams: dict[str, dict]) -> Event:
        stream = streams.get(request.stream_id)
        if stream is None:
            raise EventNotFound("Stream not found.")

        fields = _video_fields(request.stream_id, stream)
        if fields is None:
            raise InvalidEvent("Stream has no usable video timeline.")
        _check_time(request.time_s, fields["duration_s"])

        now = datetime.now(timezone.utc).isoformat()
        event = Event(
            id=f"manual-{uuid4()}", kind="manual", source="manual",
            time_s=request.time_s, note=request.note, created_at=now, updated_at=now,
            **fields,
        )
        with self._connect(write=True) as db:
            db.execute("INSERT INTO events VALUES (?, ?)", (event.id, event.model_dump_json()))
        return event

    def review_event(self, event_id: str, request: ReviewEventRequest, streams: dict[str, dict]) -> Event:
        projected = _system_events(streams).get(event_id)
        with self._connect(write=True) as db:
            event = projected or _stored_event(db, event_id)
            history = _read_history(db, event_id)
            current = _with_history(event, history)
            time_s = current.time_s if request.time_s is None else request.time_s
            _check_time(time_s, event.duration_s)
            review = EventReview(
                status=request.status, reviewer=request.reviewer, note=request.note,
                time_s=time_s, updated_at=datetime.now(timezone.utc).isoformat(),
            )
            _save_snapshots(db, [event])
            db.execute(
                """INSERT INTO event_reviews (event_id, status, reviewer, note, time_s, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (event.id, review.status, review.reviewer, review.note, review.time_s, review.updated_at),
            )
            return _with_history(event, [*history, review])


def _save_snapshots(db: sqlite3.Connection, events: Iterable[Event]) -> None:
    db.executemany(
        "INSERT INTO events (id, snapshot) VALUES (?, ?) ON CONFLICT(id) DO NOTHING",
        ((event.id, event.model_dump_json()) for event in events),
    )


def _stored_event(db: sqlite3.Connection, event_id: str) -> Event:
    row = db.execute("SELECT snapshot FROM events WHERE id = ?", (event_id,)).fetchone()
    if row is None:
        raise EventNotFound("Event not found.")
    return Event.model_validate_json(row["snapshot"])


def _read_history(db: sqlite3.Connection, event_id: str) -> list[EventReview]:
    return [
        EventReview(**dict(row))
        for row in db.execute("SELECT * FROM event_reviews WHERE event_id = ? ORDER BY id", (event_id,))
    ]


def _with_history(event: Event, history: list[EventReview]) -> Event:
    if not history:
        return event
    return event.model_copy(update={**history[-1].model_dump(), "history": history})


def _check_time(time_s: float, duration_s: float) -> None:
    if not 0 <= time_s <= duration_s:
        raise InvalidEvent(f"time_s must be between 0 and {duration_s} seconds inclusive.")


def _video_fields(stream_id: str, stream: dict) -> dict | None:
    duration = stream.get("duration_s")
    video_url = stream.get("video_url")
    if not isinstance(duration, (int, float)) or not math.isfinite(duration) or duration < 0:
        return None
    if not isinstance(video_url, str) or not video_url.strip():
        return None
    tracking = stream.get("tracking") or {}
    evidence = stream.get("evidence_snapshots") or {}
    return {
        "stream_id": stream_id,
        "stream_title": stream.get("title") or stream_id,
        "duration_s": duration,
        "video_url": video_url,
        "original_video_url": stream.get("original_video_url"),
        "thumbnail_url": stream.get("thumbnail_url") or evidence.get("overview"),
        "detector": tracking.get("detector"),
        "tracker": tracking.get("tracker"),
        "metric_reliable": (stream.get("calibration") or {}).get("metric_reliable") is True,
    }


def _system_events(streams: dict[str, dict]) -> dict[str, Event]:
    events = {}
    for stream_id, stream in streams.copy().items():
        incidents = stream.get("incidents") or []
        if not incidents:
            continue
        fields = _video_fields(stream_id, stream)
        if fields is None:
            continue
        # Prepared MP4s carry a source path. Uploaded MP4s carry detector and tracker metadata.
        recorded_source = str(stream.get("source") or "").startswith("data/raw_videos/")
        if not (recorded_source or (fields["detector"] and fields["tracker"])):
            continue

        for incident in incidents:
            kind = {"COLLISION": "collision", "NEAR_MISS": "near_miss"}.get(incident.get("incident_type"))
            start, time_s, end = (incident.get(key) for key in ("start_time_s", "timestamp_s", "end_time_s"))
            if kind is None or not all(type(value) in (int, float) for value in (start, time_s, end)):
                continue
            if not 0 <= start <= time_s <= end <= fields["duration_s"]:
                continue
            # The analyzer numbers incidents by order. Use the evidence to identify an alert across reordering.
            identity = json.dumps([
                "operational-event", stream_id, kind, float(start), float(time_s), float(end),
                sorted(incident.get("vehicle_ids") or []),
            ])
            event_id = f"system-{uuid5(NAMESPACE_URL, identity)}"
            events[event_id] = Event(id=event_id, kind=kind, source="system", time_s=time_s, **fields)
    return events
