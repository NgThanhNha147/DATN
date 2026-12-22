from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy

from fastapi.testclient import TestClient

from src.reporting.operational_events import (
    CreateEventRequest,
    OperationalEventStore,
    ReviewEventRequest,
)


def _incident(kind="COLLISION", start=1, time=2, end=3):
    return {
        "incident_id": "INC-01",
        "incident_type": kind,
        "start_time_s": start,
        "timestamp_s": time,
        "end_time_s": end,
        "vehicle_ids": [1, 2],
    }


def _stream(*incidents):
    return {
        "title": "Road camera",
        "duration_s": 10,
        "video_url": "/media/streams/road.mp4",
        "evidence_snapshots": {"overview": "/media/streams/road_thumb.jpg"},
        "tracking": {"detector": "yolo11n", "tracker": "boosttrack"},
        "calibration": {"metric_reliable": False},
        "cold_path": {"status": "insufficient_evidence"},
        "forensics": None,
        "incidents": list(incidents),
    }


def test_system_projection_uses_only_valid_recorded_incidents(tmp_path):
    store = OperationalEventStore(tmp_path / "events.sqlite3")
    recorded = _stream(
        _incident(),
        _incident("NEAR_MISS", start=9, time=10, end=10),
        _incident("UNKNOWN"),
        _incident(start=-1),
        _incident(start=3),
        _incident(end=1),
        _incident(end=11),
        _incident(time=float("nan")),
    )
    simulated = _stream(_incident())
    simulated.pop("tracking")
    video_only = _stream()
    video_only["cold_path"]["status"] = "accepted"
    streams = {"road": recorded, "simulation": simulated, "no_incidents": video_only}

    events = store.list_events(streams)
    assert [(event.stream_id, event.kind, event.time_s) for event in events] == [
        ("road", "collision", 2), ("road", "near_miss", 10),
    ]
    collision, _ = events
    assert collision.source == "system" and collision.status == "new"
    assert collision.duration_s == 10 and collision.created_at is None
    assert collision.thumbnail_url == "/media/streams/road_thumb.jpg"
    assert (collision.detector, collision.tracker) == ("yolo11n", "boosttrack")
    assert collision.metric_reliable is False

    recorded["incidents"].reverse()
    recorded["incidents"][-1]["incident_id"] = "INC-08"
    restarted = OperationalEventStore(store.path)
    assert restarted.list_events(streams) == events
    assert restarted.list_events({}) == events

    detail_store = OperationalEventStore(tmp_path / "detail.sqlite3")
    assert detail_store.get_event(collision.id, streams) == collision
    assert detail_store.get_event(collision.id, {}) == collision


def test_manual_and_system_reviews_survive_reopening_sqlite(tmp_path):
    path = tmp_path / ".operational" / "events.sqlite3"
    store = OperationalEventStore(path)
    streams = {"road": _stream(_incident())}
    original_streams = deepcopy(streams)
    system_event, = store.list_events(streams)
    manual = store.create_event(CreateEventRequest(stream_id="road", time_s=0, note="Check glare"), streams)
    assert manual.kind == manual.source == "manual"
    assert manual.status == "new" and manual.created_at == manual.updated_at

    store.review_event(system_event.id, ReviewEventRequest(
        status="in_review", reviewer=" Lan ", note="Comparing frames", time_s=2.5,
    ), streams)
    confirmed = store.review_event(system_event.id, ReviewEventRequest(
        status="confirmed", reviewer="Minh", note="Impact visible",
    ), streams)
    deferred = store.review_event(manual.id, ReviewEventRequest(
        status="insufficient_evidence", reviewer="Minh", note="Occluded", time_s=10,
    ), streams)

    reopened = OperationalEventStore(path)
    assert reopened.get_event(system_event.id, streams) == confirmed
    assert reopened.list_events({}) == [confirmed, deferred]
    assert [(review.status, review.reviewer, review.note, review.time_s) for review in confirmed.history] == [
        ("in_review", "Lan", "Comparing frames", 2.5),
        ("confirmed", "Minh", "Impact visible", 2.5),
    ]
    assert confirmed.updated_at == confirmed.history[-1].updated_at
    assert confirmed.metric_reliable is False
    assert streams == original_streams


def test_concurrent_reviews_append_each_decision(tmp_path):
    store = OperationalEventStore(tmp_path / "events.sqlite3")
    streams = {"road": _stream()}
    event = store.create_event(CreateEventRequest(stream_id="road", time_s=4), streams)

    def review(index):
        return store.review_event(event.id, ReviewEventRequest(
            status="in_review", reviewer="Lan", note=f"Frame {index}",
        ), streams)

    with ThreadPoolExecutor(max_workers=4) as pool:
        responses = list(pool.map(review, range(8)))

    saved = store.get_event(event.id, streams)
    assert {item.note for item in saved.history} == {f"Frame {index}" for index in range(8)}
    assert sorted(len(response.history) for response in responses) == list(range(1, 9))
    assert saved.note == saved.history[-1].note


def test_event_routes_validate_and_return_events(monkeypatch, tmp_path):
    from src.api import server

    monkeypatch.setattr(server, "event_store", OperationalEventStore(tmp_path / "events.sqlite3"))
    monkeypatch.setattr(server, "STREAMS_DB", {"road": _stream()})
    client = TestClient(server.app)

    assert client.get("/api/events").json() == []
    assert client.get("/api/events/missing").status_code == 404
    assert client.post("/api/events", json={"stream_id": "missing", "time_s": 1}).status_code == 404
    for time_s in (-1, 10.01, True):
        assert client.post("/api/events", json={"stream_id": "road", "time_s": time_s}).status_code == 422
    assert client.post(
        "/api/events", content='{"stream_id":"road","time_s":1e309}',
        headers={"Content-Type": "application/json"},
    ).status_code == 422

    response = client.post("/api/events", json={"stream_id": "road", "time_s": 1, "note": "Check frame"})
    assert response.status_code == 201
    created = response.json()
    event_url = f"/api/events/{created['id']}"
    review = {"status": "dismissed", "reviewer": "Lan", "note": "Shadow", "time_s": 3}
    assert client.post("/api/events/missing/review", json=review).status_code == 404
    for invalid in ({"status": "new"}, {"reviewer": "  "}, {"time_s": 11}):
        assert client.post(f"{event_url}/review", json={**review, **invalid}).status_code == 422
    assert client.get(event_url).json() == created

    response = client.post(f"{event_url}/review", json=review)
    assert response.status_code == 200
    updated = response.json()
    assert updated["time_s"] == 3 and updated["status"] == "dismissed"
    assert updated["history"] == [{**review, "updated_at": updated["updated_at"]}]
    assert client.get(event_url).json() == server.get_event(created["id"]) == updated
    assert client.get("/api/events").json() == [updated]
