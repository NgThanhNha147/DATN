"""
Máy Chủ Ứng Dụng Trung Tâm (FastAPI Backend — Cổng 8080):
- Phục vụ trực tiếp giao diện React (Ant Design + R3F + ECharts); không tải lớp ENU/GIS.
- Cung cấp API luồng camera và tải lên MP4. YOLO11n + BoostTrack trên thiết bị PyTorch;
  GTX 1650 E2E đã đo trong `data/runs/gtx1650_e2e_boosttrack.json`.
- What-If khi cold-path accepted; xuất báo cáo & Rerun Deep Inspector.
"""

from __future__ import annotations

import json
import subprocess
import sys
from contextlib import asynccontextmanager
from datetime import date as date_cls
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
import uuid
import shutil
import time
from typing import Dict
from urllib.parse import quote
from fastapi import APIRouter, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
import numpy as np
from pydantic import BaseModel, Field

from src.api.camera_routes import CameraConfig, CameraRuntime, camera_router
from src.calibration.hybrid_calibrator import VEHICLE_DIMENSIONS_VN
from src.calibration.quality_gate import resolve_video_calibration
from src.core.vram_guard import VRAMGuard
from src.core.atomic_io import atomic_write_json
from src.crash_forensics.differentiable_solver import (
    PyTorchForensicResult,
    VehiclePhysicalBody,
    run_counterfactual_what_if,
)
from src.evaluation.benchmark_suite import run_comprehensive_ablation_benchmarks
from src.perception.video_intake import (
    VideoValidationError,
    create_analysis_job,
    inspect_video,
    load_analysis_job,
    mark_job_state,
    resolve_upload_max_frames,
    write_browser_preview,
)
from src.perception.video_tracker import TRACKING_IMAGE_SIZE, process_real_mp4_with_yolo_boosttrack
from src.perception.real_video_report import VIDEO_SPECS
from src.perception.vn_streams_generator import build_all_initial_streams
from src.reporting.forensic_reporter import build_forensic_report
from src.reporting.event_export import EventExportError, build_event_export
from src.reporting.human_rehearsal_log import duration_to_seconds, write_rehearsal_row
from src.reporting.operational_events import (
    CreateEventRequest,
    Event,
    EventNotFound,
    InvalidEvent,
    OperationalEventStore,
    ReviewEventRequest,
)
from src.reporting.scope_decision import write_scope_decisions
from src.visualization.rerun_exporter import export_stream_to_rrd

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = PROJECT_ROOT / "data"
UI_DIST_DIR = PROJECT_ROOT / "web_ui" / "dist"
RERUN_GRPC_URL = "rerun+http://127.0.0.1:9876/proxy"
OPERATIONAL_UPLOADS = PROJECT_ROOT / ".operational" / "uploads"
FORENSIC_DEMO_CATALOG = DATA_DIR / "runs" / "forensic_demo_catalog" / "catalog.json"

STREAMS_DB: Dict[str, Dict] = {}
BENCHMARK_CACHE: Dict | None = None
camera_runtime = CameraRuntime(PROJECT_ROOT / ".operational" / "cameras")
camera_analysis_lock = Lock()


def _media_file_exists(url: str | None) -> bool:
    if not url or not url.startswith("/media/"):
        return False
    path = (DATA_DIR / url.removeprefix("/media/")).resolve()
    return path.is_relative_to(DATA_DIR.resolve()) and path.is_file()


def _original_video_url(
    source: str | None, stream_id: str, duration_s: float, codec: str | None = None,
) -> str | None:
    if not source:
        return None
    path = (DATA_DIR / source.replace("\\", "/").removeprefix("data/")).resolve()
    allowed = any(path.is_relative_to((DATA_DIR / name).resolve()) for name in ("raw_videos", "uploads"))
    if not allowed or path.suffix.lower() != ".mp4" or not path.is_file():
        return None
    try:
        preview = DATA_DIR / "uploads" / "previews" / f"{stream_id}-{duration_s:.3f}.mp4"
        if not preview.is_file() or preview.stat().st_mtime_ns < path.stat().st_mtime_ns:
            codec = codec or inspect_video(path).codec
            if codec.lower() in {"avc1", "h264"}:
                return f"/media/{quote(path.relative_to(DATA_DIR.resolve()).as_posix())}"
            write_browser_preview(path, preview, max(0.1, duration_s))
    except (OSError, RuntimeError, VideoValidationError, subprocess.SubprocessError):
        return None
    return f"/media/{quote(preview.relative_to(DATA_DIR).as_posix())}"


@asynccontextmanager
async def _app_lifespan(_app: FastAPI):
    global STREAMS_DB, BENCHMARK_CACHE
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "streams").mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "rrd").mkdir(parents=True, exist_ok=True)
    STREAMS_DB = build_all_initial_streams(DATA_DIR)
    if FORENSIC_DEMO_CATALOG.is_file():
        try:
            forensic_catalog = json.loads(FORENSIC_DEMO_CATALOG.read_text(encoding="utf-8"))
            for stream_id, bundle in forensic_catalog.items():
                if bundle.get("is_forensic_demo") and _media_file_exists(bundle.get("video_url")):
                    STREAMS_DB[stream_id] = bundle
        except (OSError, ValueError, TypeError):
            pass
    for stream_id, bundle in STREAMS_DB.items():
        bundle["original_video_url"] = _original_video_url(
            bundle.get("source"), stream_id, bundle["duration_s"],
        )
    for file in OPERATIONAL_UPLOADS.glob("*.json"):
        try:
            bundle = json.loads(file.read_text(encoding="utf-8"))
            if bundle["stream_id"] == file.stem and _media_file_exists(bundle.get("video_url")):
                STREAMS_DB[bundle["stream_id"]] = bundle
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
    bench_file = DATA_DIR / "benchmark_results.json"
    if bench_file.exists():
        BENCHMARK_CACHE = json.loads(bench_file.read_text(encoding="utf-8"))
    else:
        BENCHMARK_CACHE = run_comprehensive_ablation_benchmarks()
        bench_file.write_text(json.dumps(BENCHMARK_CACHE, ensure_ascii=False, indent=2), encoding="utf-8")
    tracking_file = DATA_DIR / "runs" / "night_cctv_tracking_benchmark.json"
    if tracking_file.is_file():
        tracking = json.loads(tracking_file.read_text(encoding="utf-8"))
        BENCHMARK_CACHE["night_cctv_tracking"] = {
            "status": tracking.get("status"),
            "coverage": tracking.get("coverage"),
            "metrics": tracking.get("metrics"),
            "source": "data/runs/night_cctv_tracking_benchmark.json",
        }
    event_file = DATA_DIR / "runs" / "event_benchmark.json"
    if event_file.is_file():
        event = json.loads(event_file.read_text(encoding="utf-8"))
        BENCHMARK_CACHE["event_benchmark"] = {
            "status": event.get("status"),
            "coverage": event.get("coverage"),
            "metrics": event.get("metrics"),
            "source": "data/runs/event_benchmark.json",
        }
    try:
        camera_runtime.start()
        yield
    finally:
        camera_runtime.stop()


app = FastAPI(
    title="V-ForensicTwin API — DATN2026_ThanhNha",
    version="1.0.0",
    lifespan=_app_lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class WhatIfRequest(BaseModel):
    speed_limit_kmh: float = 50.0
    early_brake_s: float = 0.50
    enable_vlm: bool = False


class RehearsalLogRequest(BaseModel):
    confirm: bool = False
    duration: str
    date: str | None = None
    script: str = "ADVISOR_SPEAKING_SCRIPT_10MIN.md"
    slips: str = "—"
    next_fix: str = Field(default="—", alias="next_fix")

    model_config = {"populate_by_name": True}


class ScopeDecisionRequest(BaseModel):
    confirm: bool = False
    gcp: str
    ch4: str
    author: str
    advisor: str
    date: str | None = None
    ch4_extras: str = ""


def _report_bodies(bundle: dict) -> dict:
    pair = list(bundle.get("crashed_pair") or [])
    found: dict = {}
    if len(pair) == 2:
        for frame in bundle.get("frames") or []:
            for vehicle in frame:
                if vehicle.get("id") in pair and vehicle.get("id") not in found:
                    found[vehicle["id"]] = vehicle
            if len(found) == 2:
                break

    def pack(vehicle) -> tuple[str | None, float | None]:
        if not vehicle:
            return None, None
        dims = VEHICLE_DIMENSIONS_VN.get(vehicle.get("cls"), {})
        mass = dims.get("mass")
        return vehicle.get("cls_label"), float(mass) if mass is not None else None

    name_a, mass_a = pack(found.get(pair[0]) if len(pair) == 2 else None)
    name_b, mass_b = pack(found.get(pair[1]) if len(pair) == 2 else None)
    return {
        "body_a_name": name_a,
        "body_b_name": name_b,
        "body_a_mass": mass_a,
        "body_b_mass": mass_b,
    }


@app.get("/api/system-info")
def get_system_info() -> Dict:
    used_mb, total_mb = VRAMGuard.vram_status_mb()
    dev = VRAMGuard.get_device()
    gpu_name = "CPU Mode"
    if dev.type == "cuda":
        import torch
        gpu_name = torch.cuda.get_device_name(0)
    return {
        "project": "DATN2026_ThanhNha",
        "gpu_name": gpu_name,
        "vram_allocated_mb": used_mb,
        "vram_total_mb": total_mb,
        "rerun_inspector_url": "http://127.0.0.1:9090/?url=rerun%2Bhttp%3A%2F%2F127.0.0.1%3A9876%2Fproxy",
        "stream_count": len(STREAMS_DB),
    }


@app.get("/api/streams")
def list_streams() -> list[Dict]:
    out = []
    for sid, b in STREAMS_DB.items():
        has_crash = b.get("forensics") is not None
        nm_cnt = sum(1 for x in b.get("incidents", []) if x["incident_type"] == "NEAR_MISS")
        cold = b.get("cold_path") or {}
        cal = b.get("calibration") or {}
        thumbnail = (b.get("evidence_snapshots") or {}).get("overview")
        out.append(
            {
                "stream_id": sid,
                "title": b["title"],
                "location_name": b["location_name"],
                "duration_s": b["duration_s"],
                "fps": b["fps"],
                "has_collision": has_crash,
                "near_miss_count": nm_cnt,
                "incident_count": len(b.get("incidents", [])),
                "origin_lat": b["origin_lat"],
                "origin_lon": b["origin_lon"],
                "cold_path_status": cold.get("status"),
                "metric_reliable": cal.get("metric_reliable"),
                "thumbnail_url": thumbnail if _media_file_exists(thumbnail) else None,
                "video_available": _media_file_exists(b.get("video_url")),
                "is_forensic_demo": bool(b.get("is_forensic_demo")),
                "forensics_available": bool(b.get("forensics") and b.get("what_if")),
                "forensic_impact_time_s": (b.get("forensics") or {}).get("impact_time_s"),
                "forensic_pair": b.get("crashed_pair"),
            }
        )
    return out


@app.get("/api/streams/{stream_id}")
def get_stream_detail(stream_id: str) -> Dict:
    if stream_id not in STREAMS_DB:
        raise HTTPException(status_code=404, detail="Không tìm thấy luồng giám sát.")
    stream = STREAMS_DB[stream_id]
    if stream_id == "demo_cadp_vivu_tbone":
        spec = next(spec for spec in VIDEO_SPECS if spec["key"] == "cadp_vivu_Ac4k5qc_tbone")
        if stream.get("source") == spec["relative_path"]:
            filters = spec["tracker_overrides"]
            return {**stream, "perception_roi": {
                "image_size": TRACKING_IMAGE_SIZE,
                "road_roi": filters["road_roi"],
                "ignore_rois": filters["ignore_rois"],
            }}
    return stream


@app.post("/api/streams/{stream_id}/what-if")
def recompute_what_if(stream_id: str, req: WhatIfRequest) -> Dict:
    if stream_id not in STREAMS_DB:
        raise HTTPException(status_code=404, detail="Không tìm thấy luồng giám sát.")
    b = STREAMS_DB[stream_id]
    if not b.get("forensics") or not b.get("crashed_pair"):
        raise HTTPException(status_code=400, detail="Luồng này không có sự kiện va chạm cơ học để chạy What-If.")

    id_a, id_b = b["crashed_pair"]
    ts = np.array(b["timestamps"], dtype=np.float64)

    def _extract_track(vid: int) -> tuple[np.ndarray, np.ndarray, Dict]:
        xs, ys, hs = [], [], []
        meta = {}
        for f_vehs in b["frames"]:
            v_match = next(v for v in f_vehs if v["id"] == vid)
            xs.append(v_match["x"])
            ys.append(v_match["y"])
            hs.append(v_match["heading"])
            meta = v_match
        return np.column_stack([xs, ys]), np.array(hs), meta

    xy_a, psi_a, ma = _extract_track(id_a)
    xy_b, psi_b, mb = _extract_track(id_b)
    da = VEHICLE_DIMENSIONS_VN[ma["cls"]]
    db = VEHICLE_DIMENSIONS_VN[mb["cls"]]

    body_a = VehiclePhysicalBody(id_a, f"{ma['cls_label']} #{id_a}", ma["cls"], da["mass"], da["length"], da["width"], da["height"])
    body_b = VehiclePhysicalBody(id_b, f"{mb['cls_label']} #{id_b}", mb["cls"], db["mass"], db["length"], db["width"], db["height"])

    f_obj = PyTorchForensicResult(**b["forensics"])
    w_res = run_counterfactual_what_if(
        body_a, body_b, f_obj, ts, xy_a, psi_a, xy_b, psi_b,
        speed_limit_kmh=req.speed_limit_kmh, early_brake_s=req.early_brake_s,
    )
    b["what_if"] = w_res.to_dict()

    rep = build_forensic_report(
        stream_title=b["title"],
        location_name=b["location_name"],
        incidents=b["incidents"],
        forensics=b["forensics"],
        what_if=b["what_if"],
        body_a_name=body_a.name,
        body_b_name=body_b.name,
        body_a_mass=body_a.mass_kg,
        body_b_mass=body_b.mass_kg,
        enable_vlm=req.enable_vlm,
    )
    b["report_markdown"] = rep["markdown"]
    b["report_engine"] = rep["engine_used"]
    return {
        "what_if": b["what_if"],
        "report_markdown": b["report_markdown"],
        "report_engine": b["report_engine"],
    }


@app.post("/api/upload-mp4")
def upload_and_analyze_mp4(
    file: UploadFile = File(...),
    calibration_json: str | None = Form(default=None),
) -> Dict:
    upload_dir = DATA_DIR / "uploads"
    jobs_dir = DATA_DIR / "jobs"
    upload_dir.mkdir(parents=True, exist_ok=True)
    safe_name = Path(file.filename or "video.mp4").name
    raw_path = upload_dir / f"incoming_{uuid.uuid4().hex[:12]}_{safe_name}"
    with raw_path.open("wb") as out_f:
        shutil.copyfileobj(file.file, out_f)

    try:
        calibration_hint = _parse_calibration_hint(calibration_json)
    except HTTPException:
        raw_path.unlink(missing_ok=True)
        raise
    try:
        job = create_analysis_job(raw_path, jobs_dir)
    except VideoValidationError as exc:
        raw_path.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail={"state": "failed", "message": str(exc)}) from exc

    mark_job_state(job, jobs_dir, "processing")
    sid = job.stream_id
    try:
        meta = job.metadata or {}
        max_frames = resolve_upload_max_frames(int(meta.get("frame_count") or 0))
        bundle = process_real_mp4_with_yolo_boosttrack(
            video_path=raw_path,
            stream_id=sid,
            title_vi=f"Video Tải Lên • {file.filename}",
            output_dir=DATA_DIR / "streams",
            max_frames=max_frames,
            calibration_hint=calibration_hint,
            profiles_dir=DATA_DIR / "calibrations",
        )
        tracking = dict(bundle.get("tracking") or {})
        tracking["upload_max_frames"] = max_frames
        tracking["source_frame_count"] = int(meta.get("frame_count") or 0)
        if tracking["source_frame_count"] > max_frames:
            tracking["upload_truncated"] = True
            tracking["upload_truncate_note"] = (
                f"Chỉ xử lý {max_frames}/{tracking['source_frame_count']} khung "
                "(trần RAM upload); va chạm sau cửa sổ này có thể bị bỏ sót."
            )
        bundle["tracking"] = tracking
        bundle["original_video_url"] = _original_video_url(
            f"uploads/{raw_path.name}", sid, bundle["duration_s"], meta.get("codec"),
        )
        _publish_analyzed_stream(bundle)
    except Exception as exc:
        mark_job_state(job, jobs_dir, "failed", error={"message": str(exc)})
        raise HTTPException(status_code=500, detail={"job_id": job.job_id, "state": "failed", "message": str(exc)}) from exc

    mark_job_state(job, jobs_dir, "completed", result_stream_id=sid)
    return {"ok": True, "stream_id": sid, "job_id": job.job_id, "state": "completed"}


def _publish_analyzed_stream(bundle: dict) -> None:
    stream_id = bundle["stream_id"]
    if bundle.get("cold_path", {}).get("status") == "insufficient_evidence" and bundle.get("report_markdown"):
        bundle["report_engine"] = "Cold-path evidence gate"
    else:
        report = build_forensic_report(
            bundle["title"],
            bundle["location_name"],
            bundle["incidents"],
            bundle.get("forensics"),
            bundle.get("what_if"),
            **_report_bodies(bundle),
            enable_vlm=False,
        )
        bundle["report_markdown"] = report["markdown"]
        bundle["report_engine"] = report["engine_used"]
    export_stream_to_rrd(bundle, DATA_DIR / "rrd" / f"{stream_id}.rrd")
    bundle["rrd_url"] = f"/media/rrd/{stream_id}.rrd"
    evidence = dict(bundle.get("evidence_snapshots") or {})
    evidence.setdefault("overview", f"/media/streams/{stream_id}_thumb.jpg")
    bundle["evidence_snapshots"] = evidence
    atomic_write_json(OPERATIONAL_UPLOADS / f"{stream_id}.json", bundle)
    STREAMS_DB[stream_id] = bundle


def _parse_calibration_hint(payload: str | None) -> Dict | None:
    if not payload:
        return None
    try:
        hint = json.loads(payload)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=422, detail={"state": "failed", "message": "JSON hiệu chuẩn không hợp lệ."}) from exc
    if not isinstance(hint, dict):
        raise HTTPException(status_code=422, detail={"state": "failed", "message": "Gợi ý hiệu chuẩn phải là một đối tượng JSON."})
    if "ground_control_points" in hint:
        try:
            resolve_video_calibration(None, [], hint, "upload", "Video tải lên", *TRACKING_IMAGE_SIZE)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail={"state": "failed", "message": str(exc)}) from exc
    return hint


@app.get("/api/jobs/{job_id}")
def get_analysis_job(job_id: str) -> Dict:
    try:
        return load_analysis_job(job_id, DATA_DIR / "jobs").to_dict()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Không tìm thấy tiến trình phân tích.") from exc


@app.post("/api/streams/{stream_id}/push-rerun")
def push_stream_to_rerun_inspector(stream_id: str) -> Dict:
    if stream_id not in STREAMS_DB:
        raise HTTPException(status_code=404, detail="Không tìm thấy luồng.")
    b = STREAMS_DB[stream_id]
    rrd_path = DATA_DIR / "rrd" / f"{stream_id}.rrd"
    export_stream_to_rrd(b, rrd_path, push_grpc_url=RERUN_GRPC_URL)
    return {
        "ok": True,
        "rerun_web_url": "http://127.0.0.1:9090/?url=rerun%2Bhttp%3A%2F%2F127.0.0.1%3A9876%2Fproxy",
        "rrd_download_url": b["rrd_url"],
    }


@app.get("/api/benchmarks")
def get_benchmarks() -> Dict:
    return BENCHMARK_CACHE or run_comprehensive_ablation_benchmarks()


@app.get("/advisor")
def advisor_hub() -> FileResponse:
    """Tonight close-path hub: human blockers + print sheets + demo entry."""
    path = DATA_DIR / "runs" / "advisor_hub.html"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Không tìm thấy advisor hub.")
    return FileResponse(str(path), media_type="text/html; charset=utf-8")


@app.get("/advisor/sign-sheets")
def advisor_sign_sheets() -> FileResponse:
    """Printable GCP + Chapter 4 decision sheets for advisor (Ctrl+P)."""
    path = DATA_DIR / "runs" / "print_advisor_sign_sheets.html"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Không tìm thấy phiếu ký advisor.")
    return FileResponse(str(path), media_type="text/html; charset=utf-8")


@app.get("/advisor/rehearsal")
def advisor_rehearsal_page() -> FileResponse:
    path = DATA_DIR / "runs" / "advisor_rehearsal.html"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Không tìm thấy trang diễn tập.")
    return FileResponse(str(path), media_type="text/html; charset=utf-8")


@app.get("/advisor/scope")
def advisor_scope_page() -> FileResponse:
    """Human GCP + Chapter 4 Option A/B form — does not invent selections."""
    path = DATA_DIR / "runs" / "advisor_scope.html"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Không tìm thấy trang chốt phạm vi.")
    return FileResponse(str(path), media_type="text/html; charset=utf-8")


@app.post("/api/advisor/rehearsal")
def advisor_rehearsal_log(req: RehearsalLogRequest) -> Dict:
    """Record a human-confirmed timed rehearsal. Does not invent duration."""
    if not req.confirm:
        raise HTTPException(status_code=400, detail="confirm=true bắt buộc — không ghi log tự động.")
    try:
        seconds = duration_to_seconds(req.duration)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if seconds < 60:
        raise HTTPException(status_code=422, detail="Thời lượng đồng hồ phải ≥ 1 phút.")
    day = (req.date or date_cls.today().isoformat()).strip()
    log_path = DATA_DIR / "runs" / "HUMAN_REHEARSAL_LOG.md"
    try:
        row = write_rehearsal_row(
            log_path,
            date=day,
            duration=req.duration,
            script=req.script,
            slips=req.slips,
            next_fix=req.next_fix,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "ok": True,
        "row": row,
        "path": "data/runs/HUMAN_REHEARSAL_LOG.md",
        "note": "Rehearsal logged. GCP + Chapter 4 SIGNED files still required to close goal.",
    }


@app.post("/api/advisor/scope")
def advisor_scope_decision(req: ScopeDecisionRequest) -> Dict:
    """Record human-confirmed GCP + Ch.4 scope. Does not invent Option A/B."""
    if not req.confirm:
        raise HTTPException(
            status_code=400,
            detail="confirm=true bắt buộc — không ghi SIGNED tự động / agent tự điền.",
        )
    day = (req.date or date_cls.today().isoformat()).strip()
    runs_dir = DATA_DIR / "runs"
    try:
        paths = write_scope_decisions(
            runs_dir,
            gcp=req.gcp,
            ch4=req.ch4,
            author=req.author,
            advisor=req.advisor,
            date=day,
            ch4_extras=req.ch4_extras,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    apply_script = PROJECT_ROOT / "scripts" / "apply_signed_scope_gates.py"
    apply_status: Dict | None = None
    if apply_script.is_file():
        subprocess.run(
            [sys.executable, str(apply_script)],
            cwd=str(PROJECT_ROOT),
            check=False,
            capture_output=True,
            text=True,
        )
        status_path = runs_dir / "SIGNED_SCOPE_APPLY_STATUS.json"
        if status_path.is_file():
            try:
                apply_status = json.loads(status_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                apply_status = None

    return {
        "ok": True,
        "gcp_option": req.gcp.strip().upper(),
        "chapter4_option": req.ch4.strip().upper(),
        "paths": {
            "gcp": "data/runs/GCP_SCOPE_DECISION_SIGNED.md",
            "ch4": "data/runs/CHAPTER4_SCOPE_DECISION_SIGNED.md",
        },
        "written": {k: str(v) for k, v in paths.items()},
        "apply_status": apply_status,
        "note": "SIGNED written from human confirm. Timed rehearsal still required if pending.",
    }


@app.get("/api/goal-blockers")
def goal_blockers() -> Dict:
    """Live snapshot of human/scope blockers — re-runs apply script; never invents signatures."""
    apply_script = PROJECT_ROOT / "scripts" / "apply_signed_scope_gates.py"
    if apply_script.is_file():
        subprocess.run(
            [sys.executable, str(apply_script)],
            cwd=str(PROJECT_ROOT),
            check=False,
            capture_output=True,
            text=True,
        )
    status_path = DATA_DIR / "runs" / "SIGNED_SCOPE_APPLY_STATUS.json"
    if status_path.is_file():
        try:
            return json.loads(status_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    return {
        "still_blocking_goal_complete": [
            "missing_GCP_SCOPE_DECISION_SIGNED.md",
            "missing_CHAPTER4_SCOPE_DECISION_SIGNED.md",
            "human_timed_rehearsal_unlogged",
        ],
        "note": "Run python scripts/apply_signed_scope_gates.py after signed files exist.",
    }


# Mount tệp tĩnh Video & RRD
(DATA_DIR / "streams").mkdir(parents=True, exist_ok=True)
(DATA_DIR / "rrd").mkdir(parents=True, exist_ok=True)
app.mount("/media", StaticFiles(directory=str(DATA_DIR)), name="media")

if UI_DIST_DIR.exists():
    app.mount("/assets", StaticFiles(directory=str(UI_DIST_DIR / "assets")), name="assets")
    models_dir = UI_DIST_DIR / "models"
    if models_dir.exists():
        app.mount("/models", StaticFiles(directory=str(models_dir)), name="models")


event_store = OperationalEventStore(PROJECT_ROOT / ".operational" / "events.sqlite3")
event_router = APIRouter(prefix="/api/events", tags=["events"])


@event_router.get("")
def list_events() -> list[Event]:
    return event_store.list_events(STREAMS_DB)


@event_router.get("/{event_id}", response_model=Event)
def get_event(event_id: str) -> dict:
    try:
        return event_store.get_event(event_id, STREAMS_DB).model_dump()
    except EventNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@event_router.post("", status_code=201)
def create_event(request: CreateEventRequest) -> Event:
    try:
        return event_store.create_event(request, STREAMS_DB)
    except EventNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except InvalidEvent as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@event_router.post("/{event_id}/review")
def review_event(event_id: str, request: ReviewEventRequest) -> Event:
    try:
        return event_store.review_event(event_id, request, STREAMS_DB)
    except EventNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except InvalidEvent as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@event_router.post("/{event_id}/export")
def export_event(event_id: str) -> Response:
    event = get_event(event_id)
    try:
        archive = build_event_export(event, DATA_DIR)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Không tìm thấy video để xuất.") from exc
    except EventExportError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return Response(archive, media_type="application/zip", headers={
        "Content-Disposition": f'attachment; filename="{event["id"]}.zip"',
    })


app.include_router(event_router)


def _camera_clip_stream_id(camera_id: str, clip_id: str) -> str:
    return f"camera_{uuid.uuid5(uuid.NAMESPACE_URL, f'{camera_id}/{clip_id}').hex}"


def _get_analyzed_camera_clip(camera_id: str, clip_id: str) -> str | None:
    stream_id = _camera_clip_stream_id(camera_id, clip_id)
    bundle = STREAMS_DB.get(stream_id)
    return stream_id if bundle and _media_file_exists(bundle.get("video_url")) else None


def _analyze_camera_clip(camera: CameraConfig, clip_id: str, path: Path) -> str:
    if not camera_analysis_lock.acquire(blocking=False):
        raise HTTPException(409, "Đang phân tích một đoạn video. Thử lại sau khi xử lý xong.")
    try:
        existing = _get_analyzed_camera_clip(camera.id, clip_id)
        if existing:
            return existing
        stream_id = _camera_clip_stream_id(camera.id, clip_id)
        OPERATIONAL_UPLOADS.mkdir(parents=True, exist_ok=True)
        image_w, image_h = TRACKING_IMAGE_SIZE
        road_roi = [[x * image_w, y * image_h] for x, y in camera.roi]
        with TemporaryDirectory(dir=OPERATIONAL_UPLOADS) as temporary:
            input_file = Path(temporary) / "clip.mp4"
            shutil.copyfile(path, input_file)
            metadata = inspect_video(input_file)
            bundle = process_real_mp4_with_yolo_boosttrack(
                video_path=input_file,
                stream_id=stream_id,
                title_vi=f"{camera.name} · {clip_id}",
                output_dir=DATA_DIR / "streams",
                max_frames=resolve_upload_max_frames(metadata.frame_count),
                tracker_overrides={"road_roi": road_roi} if road_roi else None,
            )
        if camera.location:
            bundle["location_name"] = camera.location
        bundle["camera_id"] = camera.id
        bundle["original_video_url"] = f"/api/cameras/{camera.id}/clips/{quote(clip_id, safe='')}"
        if road_roi:
            bundle["perception_roi"] = {"image_size": TRACKING_IMAGE_SIZE, "road_roi": road_roi, "ignore_rois": []}
        _publish_analyzed_stream(bundle)
        return stream_id
    except FileNotFoundError as exc:
        if not path.is_file():
            raise HTTPException(404, "Đoạn video không còn trong bộ lưu.") from exc
        raise HTTPException(500, "Thiếu tệp cần thiết để phân tích đoạn video.") from exc
    except VideoValidationError as exc:
        raise HTTPException(422, str(exc)) from exc
    except (OSError, ValueError, RuntimeError) as exc:
        raise HTTPException(500, "Không phân tích được đoạn video.") from exc
    finally:
        camera_analysis_lock.release()


app.include_router(camera_router(lambda: camera_runtime, _get_analyzed_camera_clip, _analyze_camera_clip))


@app.get("/{full_path:path}")
def serve_spa(full_path: str):
    index_html = UI_DIST_DIR / "index.html"
    if index_html.exists():
        return FileResponse(str(index_html))
    return {"message": "V-ForensicTwin API running. Frontend dist not built yet."}
