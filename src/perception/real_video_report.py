"""Repeatable reports for external practice videos that are actually in the repository.

The report records the device PyTorch selects. It does not fill in a GTX 1650
measurement when that card is not present. Scene labels below are visual
classifications of the downloaded clips; they are not Vietnamese field CCTV and
do not invent congestion or cut-in when the footage does not show those events.
"""

from __future__ import annotations

from pathlib import Path
import hashlib
import json

from src.perception.device_probe import probe_device
from src.perception.video_tracker import process_real_mp4_with_yolo_boosttrack


PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = PROJECT_ROOT / "data" / "raw_videos"
RUN_DIR = PROJECT_ROOT / "data" / "runs"
REPORT_PATH = RUN_DIR / "real_traffic_cctv_report.json"
INVENTORY_PATH = RUN_DIR / "real_video_inventory.json"

VIDEO_SPECS = [
    {
        "key": "parking_lot_cctv",
        "relative_path": "data/raw_videos/real_traffic_cctv.mp4",
        "title_vi": "Video mẫu ngoài — bãi đỗ / lối đi, không phải nút giao Việt Nam",
        "scene_class": "parking_lot_overhead",
        "intended_gate_role": "baseline_perception_smoke",
        "license_note": "Intel IoT DevKit sample / OpenCV vtest fallback; see DATA_MANIFEST.",
        "is_congestion_queue": False,
        "is_cut_in": False,
    },
    {
        "key": "parking_lot_mixed_agents",
        "relative_path": "data/raw_videos/person_bicycle_car_detection.mp4",
        "title_vi": "Video mẫu ngoài — người, xe đạp, ô tô trên bãi đỗ",
        "scene_class": "parking_lot_mixed_agents",
        "intended_gate_role": "second_external_practice",
        "license_note": "Intel IoT DevKit person-bicycle-car-detection.mp4, CC BY 4.0.",
        "is_congestion_queue": False,
        "is_cut_in": False,
    },
    {
        "key": "motorway_multi_vehicle",
        "relative_path": "data/raw_videos/motorway_a40_bridge.mp4",
        "title_vi": "Video mẫu ngoài — cao tốc nhiều xe nhìn từ cầu",
        "scene_class": "motorway_bridge_overview",
        "intended_gate_role": "dense_multi_vehicle_practice",
        "license_note": "CC BY 3.0 Motorway A40 excerpt via trafficlens NOTICE; not urban signal-queue congestion.",
        "is_congestion_queue": False,
        "is_cut_in": False,
    },
    {
        "key": "urban_signal_intersection_day_a",
        "relative_path": "data/raw_videos/zenodo_traffic_video3.mp4",
        "title_vi": "Video mẫu ngoài — nút giao có đèn đỏ ban ngày (Zenodo video3)",
        "scene_class": "urban_signalized_intersection",
        "intended_gate_role": "signal_queue_congestion_practice",
        "license_note": "CC BY 4.0 Zenodo Dataset for Traffic Evaluation; see ZENODO_TRAFFIC_NOTICE.md.",
        "is_congestion_queue": True,
        "is_cut_in": False,
    },
    {
        "key": "urban_signal_intersection_day_b",
        "relative_path": "data/raw_videos/zenodo_traffic_video6.mp4",
        "title_vi": "Video mẫu ngoài — nút giao có đèn đỏ và mật độ cao (Zenodo video6)",
        "scene_class": "urban_signalized_intersection_dense",
        "intended_gate_role": "signal_queue_congestion_practice",
        "license_note": "CC BY 4.0 Zenodo Dataset for Traffic Evaluation; see ZENODO_TRAFFIC_NOTICE.md.",
        "is_congestion_queue": True,
        "is_cut_in": False,
    },
    {
        "key": "urban_signal_intersection_night_rlr",
        "relative_path": "data/raw_videos/zenodo_rlr_occasions.mp4",
        "title_vi": "Video mẫu ngoài — nút giao đêm, hàng xe trước đèn đỏ (Zenodo rlr)",
        "scene_class": "urban_signalized_intersection_night",
        "intended_gate_role": "signal_queue_congestion_practice",
        "license_note": "CC BY 4.0 Zenodo Dataset for Traffic Evaluation; see ZENODO_TRAFFIC_NOTICE.md.",
        "is_congestion_queue": True,
        "is_cut_in": False,
    },
    {
        "key": "mixed_traffic_near_collision_cutin",
        "relative_path": "data/raw_videos/motor_near_collision_01_034.mp4",
        "title_vi": "Video mẫu ngoài — dòng hỗn hợp, gần va / cắt mặt (MOTOR 01_034)",
        "scene_class": "dashcam_mixed_traffic_near_collision",
        "intended_gate_role": "cut_in_practice",
        "license_note": "CC BY-NC 4.0 MOTOR dataset; Event=near collision; see MOTOR_NOTICE.md.",
        "is_congestion_queue": False,
        "is_cut_in": True,
    },
    {
        "key": "mixed_traffic_weaving_cutin",
        "relative_path": "data/raw_videos/motor_weaving_01_027.mp4",
        "title_vi": "Video mẫu ngoài — len lỏi cắt làn trong dòng đông (MOTOR 01_027)",
        "scene_class": "dashcam_mixed_traffic_weaving",
        "intended_gate_role": "cut_in_practice",
        "license_note": "CC BY-NC 4.0 MOTOR dataset; Event=weaving through traffic; see MOTOR_NOTICE.md.",
        "is_congestion_queue": False,
        "is_cut_in": True,
        "is_real_collision": False,
    },
    {
        "key": "urban_signal_intersection_day_a_manual_lane_prior",
        "relative_path": "data/raw_videos/zenodo_traffic_video3.mp4",
        "title_vi": "Zenodo video3 + hiệu chuẩn thủ công giả định làn 3.5 m",
        "scene_class": "urban_signalized_intersection",
        "intended_gate_role": "signal_queue_congestion_practice_with_manual_prior",
        "license_note": "CC BY 4.0 Zenodo; manual lane-width prior 3.5 m is an assumption, not surveyed.",
        "is_congestion_queue": True,
        "is_cut_in": False,
        "is_real_collision": False,
        "calibration_hint": {
            "ground_references": [
                {"a": [250, 375], "b": [360, 375], "distance_m": 3.5},
                {"a": [370, 375], "b": [480, 375], "distance_m": 3.5},
                {"a": [490, 375], "b": [600, 375], "distance_m": 3.5},
            ],
            "assumption": (
                "Each ground_references segment spans one approach lane. "
                "distance_m=3.5 is a standard lane-width prior, not a surveyed length on site."
            ),
        },
    },
    {
        "key": "cbp_rainbow_bridge_crash",
        "relative_path": "data/raw_videos/cbp_rainbow_bridge_crash.webm",
        "title_vi": "Clip va chạm thật — camera CBP Rainbow Bridge (cắt ngắn)",
        "scene_class": "security_camera_vehicle_crash",
        "intended_gate_role": "real_collision_cold_path_practice",
        "license_note": "U.S. CBP work; public domain; see COLLISION_CLIPS_NOTICE.md.",
        "is_congestion_queue": False,
        "is_cut_in": False,
        "is_real_collision": True,
    },
    {
        "key": "a1_royal_mail_tanker_crash",
        "relative_path": "data/raw_videos/a1_royal_mail_tanker_crash.ogv",
        "title_vi": "Clip va chạm thật — A1 Royal Mail (ghép hậu quả, không phải chuỗi va chạm liên tục)",
        "scene_class": "dashcam_vehicle_crash_aftermath_collage",
        "intended_gate_role": "real_collision_aftermath_only",
        "license_note": "CC BY 3.0 via Wikimedia Commons; see COLLISION_CLIPS_NOTICE.md.",
        "is_congestion_queue": False,
        "is_cut_in": False,
        "is_real_collision": True,
        "collision_sequence": "aftermath_collage",
    },
    {
        "key": "hughes_park_rear_end",
        "relative_path": "data/raw_videos/hughes_park_rear_end.webm",
        "title_vi": "Clip va chạm thật — tiến tới hiện trường Hughes Park (hậu quả/cứu hộ)",
        "scene_class": "dashcam_rear_end_aftermath",
        "intended_gate_role": "real_collision_aftermath_only",
        "license_note": "Wikimedia Commons CCTV/dashcam PD claim; see COLLISION_CLIPS_NOTICE.md.",
        "is_congestion_queue": False,
        "is_cut_in": False,
        "is_real_collision": True,
        "collision_sequence": "aftermath_response",
    },
    {
        "key": "rear_end_hood_blown",
        "relative_path": "data/raw_videos/rear_end_hood_blown.webm",
        "title_vi": "Clip va chạm thật — dashcam ego đâm đuôi, nắp capo bật (có chuỗi trước/sau)",
        "scene_class": "dashcam_ego_rear_end_impact",
        "intended_gate_role": "real_collision_cold_path_practice",
        "license_note": "Wikimedia Commons PD/CCTV claim; see COLLISION_CLIPS_NOTICE.md.",
        "is_congestion_queue": False,
        "is_cut_in": False,
        "is_real_collision": True,
        "collision_sequence": "ego_impact_continuous",
        "calibration_hint": {
            "ground_references": [
                {"a": [300, 420], "b": [480, 420], "distance_m": 3.5},
                {"a": [480, 420], "b": [660, 420], "distance_m": 3.5},
                {"a": [340, 380], "b": [500, 380], "distance_m": 3.5},
            ],
            "assumption": (
                "Highway lane-width prior 3.5 m on dashed/solid lane markings near the ego "
                "approach; not a surveyed control length. Ego vehicle is the camera, so "
                "dual-track cold-path may still fail even if metric unlocks."
            ),
        },
    },
    {
        "key": "highway_400sb_crash",
        "relative_path": "data/raw_videos/highway_400sb_crash.webm",
        "title_vi": "Clip va chạm thật — cao tốc 400 SB tuyết, nhiều xe/tải (Garmin dashcam)",
        "scene_class": "dashcam_highway_multi_vehicle_crash",
        "intended_gate_role": "real_collision_cold_path_practice",
        "license_note": "Commons PD/CCTV claim (source Reddit dashcam); see COLLISION_CLIPS_NOTICE.md.",
        "is_congestion_queue": False,
        "is_cut_in": False,
        "is_real_collision": True,
        "collision_sequence": "multi_vehicle_visible_ahead",
        "calibration_hint": {
            "ground_references": [
                {"a": [280, 430], "b": [460, 430], "distance_m": 3.5},
                {"a": [460, 430], "b": [640, 430], "distance_m": 3.5},
                {"a": [320, 390], "b": [480, 390], "distance_m": 3.5},
            ],
            "assumption": (
                "Highway 400 lane-width prior 3.5 m on snow tire-track / lane spacing; "
                "not surveyed. Multi-vehicle pile-up may yield third-party track pairs."
            ),
        },
    },
    {
        "key": "cadp_mndot_08ppp_crash",
        "relative_path": "data/raw_videos/cadp_full_08PPPXtzN4A.mp4",
        "title_vi": "Clip va chạm thật CADP — camera MnDOT cao tốc tuyết (góc cố định)",
        "scene_class": "fixed_cctv_highway_multi_vehicle_crash",
        "intended_gate_role": "real_collision_cold_path_practice",
        "license_note": "CADP research release (non-commercial); MnDOT traffic camera source; see COLLISION_CLIPS_NOTICE.md.",
        "is_congestion_queue": False,
        "is_cut_in": False,
        "is_real_collision": True,
        "collision_sequence": "fixed_camera_multi_vehicle_winter",
        "calibration_hint": {
            "ground_references": [
                {"a": [340, 360], "b": [470, 360], "distance_m": 3.5},
                {"a": [470, 360], "b": [600, 360], "distance_m": 3.5},
                {"a": [380, 420], "b": [520, 420], "distance_m": 3.5},
            ],
            "assumption": (
                "Assumed 3.5 m lane width on the curved MnDOT roadway under the overpass; "
                "not a surveyed control length. CADP clip id 08PPPXtzN4A."
            ),
        },
    },
    {
        "key": "cadp_sector5_GpvLzopst8",
        "relative_path": "data/raw_videos/cadp_ytproxy_GpvLzopst8.mp4",
        "title_vi": "Clip va chạm thật CADP — CCTV giao lộ Sector 5 (xe máy ngã)",
        "scene_class": "fixed_cctv_urban_intersection_crash",
        "intended_gate_role": "real_collision_cold_path_practice",
        "license_note": "CADP research release (non-commercial); YouTube CCTV source mirrored in CADP Drive; see COLLISION_CLIPS_NOTICE.md.",
        "is_congestion_queue": False,
        "is_cut_in": False,
        "is_real_collision": True,
        "collision_sequence": "fixed_camera_two_wheeler_fall",
        "calibration_hint": {
            "ground_references": [
                {"a": [220, 300], "b": [340, 300], "distance_m": 3.5},
                {"a": [340, 300], "b": [460, 300], "distance_m": 3.5},
                {"a": [260, 380], "b": [400, 380], "distance_m": 3.5},
            ],
            "assumption": (
                "Assumed 3.5 m carriageway strip prior on the Sector 5 intersection approach; "
                "not surveyed. Dense mixed traffic may keep dual tracks short."
            ),
        },
    },
    {
        "key": "cadp_vivu_Ac4k5qc_tbone",
        "relative_path": "data/raw_videos/cadp_full_Ac4k5qc-fr0.mp4",
        "title_vi": "Clip va chạm thật CADP — CCTV CAM01 T-bone đêm (Vivu)",
        "scene_class": "fixed_cctv_intersection_tbone_crash",
        "intended_gate_role": "real_collision_cold_path_practice",
        "license_note": "CADP research release (non-commercial); fixed CCTV CAM01; see COLLISION_CLIPS_NOTICE.md.",
        "is_congestion_queue": False,
        "is_cut_in": False,
        "is_real_collision": True,
        "collision_sequence": "fixed_camera_tbone_night",
        "tracker_overrides": {
            # CAM01 has strong glare and a static right-edge background patch.
            # Keep a conservative baseline until night-CCTV labels are available.
            "tracker": "bytetrack",
            "yolo_conf": 0.10,
            "det_thresh": 0.10,
            "max_age": 24,
            "min_hits": 3,
            "border_margin": 12,
            "duplicate_iou": 0.80,
            "road_roi": [[0, 210], [380, 170], [960, 175], [960, 540], [0, 540]],
            "ignore_rois": [[[875, 0], [960, 0], [960, 215], [875, 215]]],
            "publish_kinematics": False,
            "forensics_disabled_reasons": [
                "VIVU chua co ground-truth bounding box va track ID de danh gia detector/tracker.",
                "Lan chay cu chon sai moc va cham 53,63 giay va cap track 67/68 co stale track o mep anh.",
            ],
        },
        "calibration_hint": {
            "ground_references": [
                {"a": [420, 360], "b": [560, 360], "distance_m": 3.5},
                {"a": [560, 360], "b": [700, 360], "distance_m": 3.5},
                {"a": [380, 440], "b": [540, 440], "distance_m": 3.5},
            ],
            "assumption": (
                "Assumed 3.5 m lane/carriageway width on CAM01 asphalt markings; not surveyed. "
                "Night glare and post-impact debris/smoke may break dual tracks. "
                "Lower YOLO/BoostTrack thresholds and longer max_age are an explicit night-glare override."
            ),
        },
    },
    {
        "key": "cadp_pacheco_axVjc_crash",
        "relative_path": "data/raw_videos/cadp_clip_axVjc_pacheco_crash.mp4",
        "title_vi": "Clip va chạm thật CADP — CCTV F1 Libert Pacheco (cắt cửa sổ tai nạn)",
        "scene_class": "fixed_cctv_urban_multi_vehicle_crash",
        "intended_gate_role": "real_collision_cold_path_practice",
        "license_note": "CADP research release (non-commercial); extracted from axVjcB30c48 accident window; see CADP_NOTICE.md.",
        "is_congestion_queue": False,
        "is_cut_in": False,
        "is_real_collision": True,
        "collision_sequence": "fixed_camera_urban_multi_vehicle",
        "tracker_overrides": {
            "yolo_conf": 0.12,
            "det_thresh": 0.15,
        },
        "calibration_hint": {
            "ground_references": [
                {"a": [300, 360], "b": [420, 360], "distance_m": 3.5},
                {"a": [420, 360], "b": [540, 360], "distance_m": 3.5},
                {"a": [340, 430], "b": [480, 430], "distance_m": 3.5},
            ],
            "assumption": (
                "Assumed 3.5 m lane width on F1 Libert Pacheco dashed markings; not surveyed. "
                "Clip trimmed from CADP full video around annotated accident window. "
                "Lower detector thresholds help low-res CCTV; measured run still only NEAR_MISS."
            ),
        },
    },
    {
        "key": "cadp_ptz423_p8e_spinout",
        "relative_path": "data/raw_videos/cadp_clip_p8e_ptz423_crash.mp4",
        "title_vi": "CADP PTZ423 cao tốc — lượt quay đầu",
        "scene_class": "fixed_cctv_highway_spinout_collision",
        "intended_gate_role": "real_collision_cold_path_practice",
        "license_note": "CADP research release (non-commercial); YouTube/CADP id p8eC0tzGJYQ; extract 8–35 s; see CADP_NOTICE.md.",
        "is_congestion_queue": False,
        "is_cut_in": False,
        "is_real_collision": True,
        "collision_sequence": "fixed_camera_highway_spinout_v2v",
        # The extract dissolves into a slow-motion replay near frame 284.
        "analysis_max_frames": 279,
        "tracker_overrides": {
            "yolo_conf": 0.15,
            "det_thresh": 0.18,
            "forensics_disabled_reasons": [
                "Lượt quay đầu của PTZ423 chưa có mốc tiếp xúc và cặp xe đã duyệt. Mốc 20,19 giây ở lần chạy cũ nằm trong đoạn phát lại chậm.",
            ],
        },
        "calibration_hint": {
            "ground_references": [
                {"a": [280, 400], "b": [400, 400], "distance_m": 3.5},
                {"a": [400, 400], "b": [520, 400], "distance_m": 3.5},
                {"a": [320, 340], "b": [430, 340], "distance_m": 3.5},
            ],
            "assumption": (
                "Assumed 3.5 m lane width on PTZ423 highway lane markings near the gore; "
                "not surveyed. Extract covers blue-car spin into red hatchback."
            ),
        },
    },
    {
        "key": "cadp_lannon_9kj6_pileup",
        "relative_path": "data/raw_videos/cadp_clip_9kj6_lannon_pileup.mp4",
        "title_vi": "Clip va chạm thật CADP — US 41/45 Lannon Rd tuyết, cụm xe (góc cố định)",
        "scene_class": "fixed_cctv_highway_winter_pileup",
        "intended_gate_role": "real_collision_cold_path_practice",
        "license_note": "CADP research release (non-commercial); YouTube/CADP id 9kj6f2iSkrI; extract 5–75 s; see CADP_NOTICE.md.",
        "is_congestion_queue": True,
        "is_cut_in": False,
        "is_real_collision": True,
        "collision_sequence": "fixed_camera_winter_multi_vehicle_cluster",
        "tracker_overrides": {
            "yolo_conf": 0.08,
            "det_thresh": 0.12,
        },
        "calibration_hint": {
            "ground_references": [
                {"a": [140, 290], "b": [200, 290], "distance_m": 3.5},
                {"a": [200, 290], "b": [260, 290], "distance_m": 3.5},
                {"a": [260, 290], "b": [320, 290], "distance_m": 3.5},
            ],
            "assumption": (
                "Assumed 3.5 m lane width on US 41/45 snow tire tracks near Lannon Rd "
                "(three equal-length segments at one image row); not surveyed. "
                "B/W winter CCTV needs lower detector thresholds."
            ),
        },
    },
    {
        "key": "cadp_leip_overturn",
        "relative_path": "data/raw_videos/cadp_clip_l_eiP_overturn.mp4",
        "title_vi": "Clip va chạm thật CADP — cao tốc CCTV, xe lật/ùn tắc (cắt cửa sổ)",
        "scene_class": "fixed_cctv_highway_overturn_congestion",
        "intended_gate_role": "real_collision_cold_path_practice",
        "license_note": "CADP research release (non-commercial); YouTube/CADP id l_eiP8sk_KQ; extract 310–430 s; see CADP_NOTICE.md.",
        "is_congestion_queue": True,
        "is_cut_in": False,
        "is_real_collision": True,
        "collision_sequence": "fixed_camera_highway_overturn_or_blockage",
        "tracker_overrides": {
            "yolo_conf": 0.12,
            "det_thresh": 0.15,
            "publish_kinematics": False,
            "forensics_disabled_reasons": [
                "Mốc 50,24 giây nằm trong cảnh hậu sự cố. Xe tải đã lật khi camera chuyển và zoom tới hiện trường.",
            ],
        },
        "calibration_hint": {
            "ground_references": [
                {"a": [150, 300], "b": [220, 300], "distance_m": 3.5},
                {"a": [220, 300], "b": [290, 300], "distance_m": 3.5},
                {"a": [290, 300], "b": [360, 300], "distance_m": 3.5},
            ],
            "assumption": (
                "Assumed 3.5 m lane width using three equal-length segments at one image row "
                "on the near carriageway; not surveyed. Extract 310–430 s around overturn/blockage."
            ),
        },
    },
    {
        "key": "cadp_n3wfin_lannon_pileup",
        "relative_path": "data/raw_videos/cadp_clip_n3Wfin_lannon_pileup.mp4",
        "title_vi": "Clip va chạm thật CADP — US-41/45 Lannon Rd tuyết, cụm xe/tải (góc cố định)",
        "scene_class": "fixed_cctv_highway_winter_multi_vehicle_crash",
        "intended_gate_role": "real_collision_cold_path_practice",
        "license_note": "CADP research release (non-commercial); YouTube/CADP id n3WfinDhYtk; extract 55–130 s; see CADP_NOTICE.md.",
        "is_congestion_queue": True,
        "is_cut_in": False,
        "is_real_collision": True,
        "collision_sequence": "fixed_camera_winter_pileup_v2v",
        "tracker_overrides": {
            "yolo_conf": 0.08,
            "det_thresh": 0.12,
            "max_age": 90,
            "min_hits": 2,
        },
        "calibration_hint": {
            "ground_references": [
                {"a": [180, 300], "b": [250, 300], "distance_m": 3.5},
                {"a": [250, 300], "b": [320, 300], "distance_m": 3.5},
                {"a": [320, 300], "b": [390, 300], "distance_m": 3.5},
            ],
            "assumption": (
                "Assumed 3.5 m lane width on US-41/45 snow tire tracks (equal-length row); "
                "not surveyed. Dense winter pile-up may still break dual tracks."
            ),
        },
    },
    {
        "key": "cadp_aroma_xWQg_ptz22",
        "relative_path": "data/raw_videos/cadp_clip_xWQg_aroma_ptz22.mp4",
        "title_vi": "Clip va chạm thật CADP — Aroma red light PTZ-22 giao lộ mưa",
        "scene_class": "fixed_cctv_urban_intersection_rain",
        "intended_gate_role": "real_collision_cold_path_practice",
        "license_note": "CADP research release (non-commercial); YouTube/CADP id xWQgF70Imy4; see CADP_NOTICE.md.",
        "is_congestion_queue": False,
        "is_cut_in": False,
        "is_real_collision": True,
        "collision_sequence": "fixed_camera_urban_intersection_mixed",
        "tracker_overrides": {
            "yolo_conf": 0.12,
            "det_thresh": 0.15,
        },
        "calibration_hint": {
            "ground_references": [
                {"a": [120, 280], "b": [180, 280], "distance_m": 3.5},
                {"a": [180, 280], "b": [240, 280], "distance_m": 3.5},
                {"a": [240, 280], "b": [300, 280], "distance_m": 3.5},
            ],
            "assumption": (
                "Assumed 3.5 m lane/crosswalk strip prior on Aroma PTZ-22 wet pavement; "
                "not surveyed. Rain and UI chrome may hurt detection."
            ),
        },
    },
    {
        "key": "cadp_nq_i35_pileup",
        "relative_path": "data/raw_videos/cadp_clip_NQnq_i35_pileup.mp4",
        "title_vi": "Clip va chạm thật CADP — I-35 Lincoln Way tuyết, nhiều xe (góc cố định)",
        "scene_class": "fixed_cctv_highway_winter_pileup",
        "intended_gate_role": "real_collision_cold_path_practice",
        "license_note": "CADP research release (non-commercial); YouTube/CADP id NQnqQ4Txe0s; extract 90–210 s; see CADP_NOTICE.md.",
        "is_congestion_queue": True,
        "is_cut_in": False,
        "is_real_collision": True,
        "collision_sequence": "fixed_camera_winter_multi_vehicle_pileup",
        "tracker_overrides": {
            "yolo_conf": 0.08,
            "det_thresh": 0.12,
            "max_age": 90,
            "min_hits": 2,
            "publish_kinematics": False,
            "forensics_disabled_reasons": [
                "Quanh mốc 53,9 giây, đồng hồ camera tiến 50 giây trong 10 giây phát. Chưa xác nhận được va chạm mới và thời gian phát không dùng để tính vận tốc thực.",
            ],
        },
        "calibration_hint": {
            "ground_references": [
                {"a": [180, 300], "b": [250, 300], "distance_m": 3.5},
                {"a": [250, 300], "b": [320, 300], "distance_m": 3.5},
                {"a": [320, 300], "b": [390, 300], "distance_m": 3.5},
            ],
            "assumption": (
                "Assumed 3.5 m lane width on I-35 snow tire tracks (equal-length row); "
                "not surveyed. Whiteout pile-up may leave only aftermath tracks."
            ),
        },
    },
]


def compact_run_report(bundle: dict) -> dict:
    incidents = bundle.get("incidents") or []
    incident_types: dict[str, int] = {}
    for incident in incidents:
        kind = str(incident.get("incident_type") or "unknown")
        incident_types[kind] = incident_types.get(kind, 0) + 1
    cold_path = dict(bundle.get("cold_path") or {})
    forensics = bundle.get("forensics") or cold_path.get("forensics") or {}
    what_if = bundle.get("what_if") or cold_path.get("what_if") or {}
    evidence = bundle.get("evidence_snapshots") or cold_path.get("evidence_snapshots") or {}
    return {
        "stream_id": bundle.get("stream_id"),
        "fps": bundle.get("fps"),
        "duration_s": bundle.get("duration_s"),
        "calibration": bundle.get("calibration"),
        "tracking": bundle.get("tracking"),
        "incident_count": len(incidents),
        "incident_types": incident_types,
        "cold_path_status": cold_path.get("status"),
        "cold_path_reasons": cold_path.get("reasons"),
        "cold_path_confidence": cold_path.get("confidence"),
        "cold_path_confidence_components": cold_path.get("confidence_components"),
        "cold_path_pair": cold_path.get("pair") or bundle.get("crashed_pair"),
        "cold_path_impact_frame_idx": cold_path.get("impact_frame_idx") or bundle.get("impact_frame_idx"),
        "cold_path_limitations": cold_path.get("limitations"),
        "evidence_snapshots": evidence,
        "forensics_summary": {
            "impact_time_s": forensics.get("impact_time_s"),
            "pre_speed_a_kmh": forensics.get("pre_speed_a_kmh"),
            "pre_speed_b_kmh": forensics.get("pre_speed_b_kmh"),
            "delta_v_a_kmh": forensics.get("delta_v_a_kmh"),
            "delta_v_b_kmh": forensics.get("delta_v_b_kmh"),
            "trajectory_rmse_m": forensics.get("trajectory_rmse_m"),
        }
        if forensics
        else None,
        "what_if_summary": {
            "collision_avoided": what_if.get("collision_avoided"),
            "speed_limit_kmh": what_if.get("speed_limit_kmh"),
            "early_brake_s": what_if.get("early_brake_s"),
            "severity_reduction_pct": what_if.get("severity_reduction_pct"),
            "min_clearance_m": what_if.get("min_clearance_m"),
        }
        if what_if
        else None,
        "samurai": cold_path.get("samurai"),
    }


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def _device_fields() -> dict:
    # Shared with `python -m src.perception.device_probe` — no invented GTX 1650 numbers.
    return probe_device()


def run_one_video(spec: dict, repeats: int = 2, max_frames: int = 400) -> dict:
    source = PROJECT_ROOT / Path(spec["relative_path"])
    if not source.exists():
        raise FileNotFoundError(f"Missing real video: {source}")
    max_frames = min(max_frames, spec.get("analysis_max_frames", max_frames))
    runs = []
    for index in range(repeats):
        bundle = process_real_mp4_with_yolo_boosttrack(
            source,
            stream_id=f"{spec['key']}_r{index + 1}",
            title_vi=spec["title_vi"],
            output_dir=RUN_DIR,
            max_frames=max_frames,
            calibration_hint=spec.get("calibration_hint"),
            tracker_overrides=spec.get("tracker_overrides"),
        )
        report = compact_run_report(bundle)
        report["repeat_index"] = index + 1
        runs.append(report)
    return {
        **spec,
        "source": spec["relative_path"].replace("\\", "/"),
        "bytes": source.stat().st_size,
        "sha256": _sha256(source),
        "repeats": repeats,
        "max_frames": max_frames,
        **_device_fields(),
        "runs": runs,
    }


def build_inventory(documents: list[dict]) -> dict:
    return {
        "generated_by": "python -m src.perception.real_video_report",
        **_device_fields(),
        "phase_c_notes": [
            "These are external practice clips, not Vietnamese intersection CCTV.",
            "Zenodo day/night signalized clips are used as signal-queue congestion practice.",
            "MOTOR near-collision and weaving clips are used as cut-in / cut-across practice (CC BY-NC).",
            "Zenodo video3 can unlock metric DRPF with an assumed 3.5 m lane-width prior; that prior is not a surveyed control length.",
            "Real collision clips include aftermath-only footage (A1 collage, Hughes response, LV scene stills), ego rear-end (hood blown), dashcam pile-up (400 SB), and CADP fixed CCTV (Ac4k T-bone, Sector5, MnDOT). ConfVE Dreamview UI clips are rejected.",
            "CADP clips are research/non-commercial; temporal labels live under data/labels/cadp/. See data/raw_videos/CADP_NOTICE.md.",
            "Manual step-through: data/runs/MANUAL_COLLISION_STEPTHROUGH.md.",
            "GTX 1650 numbers are only allowed when that GPU is measured.",
        ],
        "missing_for_phase_c_exit": _missing_phase_c_items(documents),
        "missing_for_phase_d_exit": _missing_phase_d_items(documents),
        "videos": documents,
    }


def _missing_phase_c_items(documents: list[dict]) -> list[str]:
    missing = ["gtx_1650_fps_vram"]
    metric_on_target = False
    for item in documents:
        if not (item.get("is_congestion_queue") or item.get("is_cut_in")):
            continue
        for run in item.get("runs") or []:
            if (run.get("calibration") or {}).get("metric_reliable"):
                metric_on_target = True
                break
    if not metric_on_target:
        missing.append("metric_reliable_drpf_on_congestion_or_cutin")
    return missing


def _missing_phase_d_items(documents: list[dict]) -> list[str]:
    collision_clips = [item for item in documents if item.get("is_real_collision")]
    missing: list[str] = []
    if len(collision_clips) < 3:
        missing.append("three_real_collision_clips")
    cold_ok = False
    collision_incident_seen = False
    for item in collision_clips:
        for run in item.get("runs") or []:
            if run.get("cold_path_status") == "accepted":
                cold_ok = True
            types = run.get("incident_types") or {}
            if int(types.get("COLLISION") or 0) > 0:
                collision_incident_seen = True
    if not cold_ok:
        missing.append("cold_path_accepted_on_real_collision")
    if not collision_incident_seen:
        missing.append("drpf_collision_on_real_clip")
    stepthrough = PROJECT_ROOT / "data" / "runs" / "MANUAL_COLLISION_STEPTHROUGH.md"
    if not stepthrough.is_file() or stepthrough.stat().st_size < 200:
        missing.append("manual_step_through_review")
    return missing


def run_real_video_report(repeats: int = 2, max_frames: int = 400, only_keys: list[str] | None = None) -> dict:
    if repeats < 1:
        raise ValueError("repeats must be at least 1")
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    selected = [spec for spec in VIDEO_SPECS if only_keys is None or spec["key"] in only_keys]
    documents = [run_one_video(spec, repeats=repeats, max_frames=max_frames) for spec in selected]

    # Partial runs merge into any inventory already on disk so subset flags do not erase siblings.
    by_key = {}
    if INVENTORY_PATH.exists():
        try:
            previous = json.loads(INVENTORY_PATH.read_text(encoding="utf-8"))
            for item in previous.get("videos") or []:
                by_key[item["key"]] = item
        except Exception:
            pass
    for item in documents:
        by_key[item["key"]] = item
    if "parking_lot_cctv" not in by_key and REPORT_PATH.exists():
        try:
            legacy_report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
            spec = next(item for item in VIDEO_SPECS if item["key"] == "parking_lot_cctv")
            source = PROJECT_ROOT / Path(spec["relative_path"])
            by_key["parking_lot_cctv"] = {
                **spec,
                "source": spec["relative_path"].replace("\\", "/"),
                "bytes": source.stat().st_size if source.exists() else None,
                "sha256": _sha256(source) if source.exists() else None,
                "repeats": legacy_report.get("repeats"),
                "max_frames": legacy_report.get("max_frames"),
                "torch": legacy_report.get("torch"),
                "cuda_available": legacy_report.get("cuda_available"),
                "gpu_name": legacy_report.get("gpu_name"),
                "gtx_1650_measured": legacy_report.get("gtx_1650_measured"),
                "runs": legacy_report.get("runs") or [],
            }
        except Exception:
            pass
    ordered = [by_key[spec["key"]] for spec in VIDEO_SPECS if spec["key"] in by_key]
    inventory = build_inventory(ordered)
    INVENTORY_PATH.write_text(json.dumps(inventory, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    primary = by_key.get("parking_lot_cctv")
    if primary is not None and primary.get("runs"):
        legacy = {
            "source": primary["source"],
            "repeats": primary["repeats"],
            "max_frames": primary["max_frames"],
            "torch": primary["torch"],
            "cuda_available": primary["cuda_available"],
            "gpu_name": primary["gpu_name"],
            "gtx_1650_measured": primary["gtx_1650_measured"],
            "limits": [
                "External sample without ground truth.",
                "FPS and VRAM are measurements of this machine, not a substitute for a missing GTX 1650.",
                "See data/runs/real_video_inventory.json for the full practice-video set.",
            ],
            "runs": primary["runs"],
        }
        REPORT_PATH.write_text(json.dumps(legacy, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return inventory


if __name__ == "__main__":
    import sys

    keys = None
    if "--cutin-only" in sys.argv:
        keys = [
            "mixed_traffic_near_collision_cutin",
            "mixed_traffic_weaving_cutin",
        ]
    elif "--signal-queue-only" in sys.argv:
        keys = [
            "urban_signal_intersection_day_a",
            "urban_signal_intersection_day_b",
            "urban_signal_intersection_night_rlr",
        ]
    elif "--new-only" in sys.argv:
        keys = ["parking_lot_mixed_agents", "motorway_multi_vehicle"]
    elif "--collision-only" in sys.argv:
        keys = [
            "cbp_rainbow_bridge_crash",
            "a1_royal_mail_tanker_crash",
            "hughes_park_rear_end",
            "rear_end_hood_blown",
        ]
    elif "--hood-only" in sys.argv:
        keys = ["rear_end_hood_blown"]
    elif "--400sb-only" in sys.argv:
        keys = ["highway_400sb_crash"]
    elif "--cadp-only" in sys.argv:
        keys = [
            "cadp_mndot_08ppp_crash",
            "cadp_sector5_GpvLzopst8",
            "cadp_vivu_Ac4k5qc_tbone",
            "cadp_pacheco_axVjc_crash",
            "cadp_ptz423_p8e_spinout",
            "cadp_lannon_9kj6_pileup",
            "cadp_leip_overturn",
            "cadp_n3wfin_lannon_pileup",
            "cadp_aroma_xWQg_ptz22",
            "cadp_nq_i35_pileup",
        ]
    elif "--cadp-new-only" in sys.argv:
        keys = [
            "cadp_n3wfin_lannon_pileup",
            "cadp_aroma_xWQg_ptz22",
            "cadp_nq_i35_pileup",
        ]
    elif "--manual-prior-only" in sys.argv:
        keys = ["urban_signal_intersection_day_a_manual_lane_prior"]
    written = run_real_video_report(only_keys=keys)
    print(f"Wrote {INVENTORY_PATH}")
    print(
        json.dumps(
            {
                "cuda_available": written["cuda_available"],
                "gpu_name": written["gpu_name"],
                "gtx_1650_measured": written["gtx_1650_measured"],
                "missing_for_phase_c_exit": written["missing_for_phase_c_exit"],
                "videos": [
                    {
                        "key": item["key"],
                        "scene_class": item["scene_class"],
                        "is_congestion_queue": item["is_congestion_queue"],
                        "is_cut_in": item["is_cut_in"],
                        "runs": [
                            {
                                "repeat_index": run["repeat_index"],
                                "device": run["tracking"]["device"],
                                "fps": run["tracking"]["fps"],
                                "vram_allocated_mb": run["tracking"]["vram_allocated_mb"],
                                "metric_reliable": run["calibration"]["metric_reliable"],
                                "track_count": run["tracking"]["track_count"],
                                "incident_count": run["incident_count"],
                                "cold_path_status": run["cold_path_status"],
                            }
                            for run in item["runs"]
                        ],
                    }
                    for item in written["videos"]
                ],
            },
            indent=2,
        )
    )
