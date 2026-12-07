"""
Máy Chủ Ứng Dụng Trung Tâm (FastAPI Backend — Cổng 8080):
- Phục vụ trực tiếp Giao diện Hợp nhất React (Ant Design + MapLibre/deck.gl + R3F + ECharts).
- Cung cấp API luồng Camera, tải lên Video .MP4 mới chạy YOLO11 + BoostTrack trên GTX 1650,
  chạy lại mô phỏng Phản thực tế What-If trong < 0.15s, xuất báo cáo 3 lớp & mở Rerun Deep Inspector.
"""

from __future__ import annotations

import json
from pathlib import Path
import uuid
import shutil
import time
from typing import Dict
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
import numpy as np
from pydantic import BaseModel

from src.calibration.hybrid_calibrator import VEHICLE_DIMENSIONS_VN
from src.core.vram_guard import VRAMGuard
from src.crash_forensics.differentiable_solver import (
    PyTorchForensicResult,
    VehiclePhysicalBody,
    run_counterfactual_what_if,
)
from src.evaluation.benchmark_suite import run_comprehensive_ablation_benchmarks
from src.perception.video_intake import (
    VideoValidationError,
    create_analysis_job,
    load_analysis_job,
    mark_job_state,
)
from src.perception.video_tracker import process_real_mp4_with_yolo_boosttrack
from src.perception.vn_streams_generator import build_all_initial_streams
from src.reporting.forensic_reporter import build_forensic_report
from src.visualization.rerun_exporter import export_stream_to_rrd

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = PROJECT_ROOT / "data"
UI_DIST_DIR = PROJECT_ROOT / "web_ui" / "dist"
RERUN_GRPC_URL = "rerun+http://127.0.0.1:9876/proxy"

app = FastAPI(title="V-ForensicTwin API — DATN2026_ThanhNha", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

STREAMS_DB: Dict[str, Dict] = {}
BENCHMARK_CACHE: Dict | None = None


class WhatIfRequest(BaseModel):
    speed_limit_kmh: float = 50.0
    early_brake_s: float = 0.50
    enable_vlm: bool = True


@app.on_event("startup")
def _startup_init() -> None:
    global STREAMS_DB, BENCHMARK_CACHE
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "streams").mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "rrd").mkdir(parents=True, exist_ok=True)
    STREAMS_DB = build_all_initial_streams(DATA_DIR)
    bench_file = DATA_DIR / "benchmark_results.json"
    if bench_file.exists():
        BENCHMARK_CACHE = json.loads(bench_file.read_text(encoding="utf-8"))
    else:
        BENCHMARK_CACHE = run_comprehensive_ablation_benchmarks()
        bench_file.write_text(json.dumps(BENCHMARK_CACHE, ensure_ascii=False, indent=2), encoding="utf-8")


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
            }
        )
    return out


@app.get("/api/streams/{stream_id}")
def get_stream_detail(stream_id: str) -> Dict:
    if stream_id not in STREAMS_DB:
        raise HTTPException(status_code=404, detail="Không tìm thấy luồng giám sát.")
    return STREAMS_DB[stream_id]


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
        bundle = process_real_mp4_with_yolo_boosttrack(
            video_path=raw_path,
            stream_id=sid,
            title_vi=f"Video Tải Lên • {file.filename}",
            output_dir=DATA_DIR / "streams",
            max_frames=180,
            calibration_hint=calibration_hint,
            profiles_dir=DATA_DIR / "calibrations",
        )
        if bundle.get("cold_path", {}).get("status") == "insufficient_evidence" and bundle.get("report_markdown"):
            bundle["report_engine"] = "Cold-path evidence gate"
        else:
            rep = build_forensic_report(
                bundle["title"],
                bundle["location_name"],
                bundle["incidents"],
                bundle.get("forensics"),
                bundle.get("what_if"),
                enable_vlm=True,
            )
            bundle["report_markdown"] = rep["markdown"]
            bundle["report_engine"] = rep["engine_used"]
        rrd_file = DATA_DIR / "rrd" / f"{sid}.rrd"
        export_stream_to_rrd(bundle, rrd_file)
        bundle["rrd_url"] = f"/media/rrd/{sid}.rrd"
        evidence = dict(bundle.get("evidence_snapshots") or {})
        evidence.setdefault("overview", f"/media/streams/{sid}_thumb.jpg")
        bundle["evidence_snapshots"] = evidence
        STREAMS_DB[sid] = bundle
    except Exception as exc:
        mark_job_state(job, jobs_dir, "failed", error={"message": str(exc)})
        raise HTTPException(status_code=500, detail={"job_id": job.job_id, "state": "failed", "message": str(exc)}) from exc

    mark_job_state(job, jobs_dir, "completed", result_stream_id=sid)
    return {"ok": True, "stream_id": sid, "job_id": job.job_id, "state": "completed"}


def _parse_calibration_hint(payload: str | None) -> Dict | None:
    if not payload:
        return None
    try:
        hint = json.loads(payload)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=422, detail={"state": "failed", "message": "JSON hiệu chuẩn không hợp lệ."}) from exc
    if not isinstance(hint, dict):
        raise HTTPException(status_code=422, detail={"state": "failed", "message": "Gợi ý hiệu chuẩn phải là một đối tượng JSON."})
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


# Mount tệp tĩnh Video & RRD
(DATA_DIR / "streams").mkdir(parents=True, exist_ok=True)
(DATA_DIR / "rrd").mkdir(parents=True, exist_ok=True)
app.mount("/media", StaticFiles(directory=str(DATA_DIR)), name="media")

if UI_DIST_DIR.exists():
    app.mount("/assets", StaticFiles(directory=str(UI_DIST_DIR / "assets")), name="assets")


@app.get("/{full_path:path}")
def serve_spa(full_path: str):
    index_html = UI_DIST_DIR / "index.html"
    if index_html.exists():
        return FileResponse(str(index_html))
    return {"message": "V-ForensicTwin API running. Frontend dist not built yet."}
