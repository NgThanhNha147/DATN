export interface StreamSummary {
  stream_id: string;
  title: string;
  thumbnail_url?: string | null;
  video_available?: boolean;
  is_forensic_demo?: boolean;
  forensics_available?: boolean;
  forensic_impact_time_s?: number | null;
  forensic_pair?: [number, number] | null;
  location_name: string;
  duration_s: number;
  fps: number;
  has_collision: boolean;
  near_miss_count: number;
  incident_count: number;
  origin_lat: number;
  origin_lon: number;
}

export interface VehicleFrameState {
  id: number;
  cls: 'motorcycle' | 'car' | 'suv' | 'truck' | 'bus';
  cls_label: string;
  length: number;
  width: number;
  height: number;
  x: number;
  y: number;
  lon: number;
  lat: number;
  heading: number;
  speed_mps: number | null;
  naive_speed_mps?: number | null;
  accel_mps2: number | null;
  position_std_m?: number | null;
  detection_confidence?: number | null;
  border_touch?: boolean;
  roi_valid?: boolean;
  derivative_valid?: boolean;
  render_alpha?: number;
  yaw_rate?: number;
  fsm_state: 'SAFE' | 'DENSE_QUEUE' | 'NEAR_MISS' | 'COLLISION' | 'POST_CRASH';
  bbox?: [number, number, number, number];
  track_quality?: 'continuous' | 'gapped' | string;
}

export type SceneProfileType = 'intersection' | 'highway' | 'generic_forensic';

export interface SceneProfile {
  type: SceneProfileType;
  lane_count?: number;
  lane_width_m?: number;
  has_intersection?: boolean;
  has_crosswalk?: boolean;
  has_traffic_signals?: boolean;
  has_median?: boolean;
  scale_source?: 'surveyed_gcp' | 'manual_ground_reference' | 'assumed_lane_prior' | 'unresolved' | string;
}

export interface IncidentRecord {
  incident_id: string;
  incident_type: 'NEAR_MISS' | 'COLLISION';
  timestamp_s: number;
  start_time_s: number;
  end_time_s: number;
  vehicle_ids: [number, number];
  vehicle_labels: [string, string];
  peak_drpf: number;
  min_mttc_s: number | null;
  emergency_index: number;
  location_xy_m: [number, number];
  summary_vi: string;
}

export interface ForensicsData {
  impact_time_s: number;
  impact_point_xy: [number, number];
  pre_speed_a_kmh: number;
  pre_speed_b_kmh: number;
  post_speed_a_kmh: number;
  post_speed_b_kmh: number;
  delta_v_a_kmh: number;
  delta_v_b_kmh: number;
  pdof_a_deg: number;
  pdof_b_deg: number;
  impulse_kns: [number, number];
  restitution_e: number;
  tire_friction_mu: number;
  crush_energy_kj: number;
  trajectory_rmse_m: number;
  skid_marks_a: [number, number][][];
  skid_marks_b: [number, number][][];
}

export interface GhostFrame {
  t: number;
  x: number;
  y: number;
  heading: number;
  speed_kmh: number;
  braking: boolean;
}

export interface WhatIfData {
  speed_limit_kmh: number;
  early_brake_s: number;
  collision_avoided: boolean;
  min_clearance_m: number;
  safe_stop_point_xy: [number, number];
  residual_delta_v_a_kmh: number;
  severity_reduction_pct: number;
  ghost_frames_a: GhostFrame[];
}

export interface StreamDetail {
  original_video_url?: string | null;
  perception_roi?: {
    image_size: [number, number];
    road_roi: [number, number][];
    ignore_rois: [number, number][][];
  };
  stream_id: string;
  title: string;
  location_name: string;
  origin_lat: number;
  origin_lon: number;
  fps: number;
  duration_s: number;
  video_url: string;
  scene_profile?: SceneProfile;
  evidence_snapshots?: Record<string, string>;
  manual_reference?: {
    kind: 'human_review_only' | string;
    start_s: number;
    end_s: number;
    publish_as_ai_result: boolean;
  };
  calibration: {
    mode: string;
    cam_pos_enu_m: [number, number, number];
    look_at_enu_m: [number, number, number];
    fx: number;
    fy?: number;
    confidence?: number;
    metric_reliable?: boolean;
    camera_pose_reliable?: boolean;
    warnings?: string[];
  };
  crashed_pair: [number, number] | null;
  impact_frame_idx: number | null;
  timestamps: number[];
  frames: VehicleFrameState[][];
  timeline_drpf: number[];
  timeline_mttc: (number | null)[];
  incidents: IncidentRecord[];
  forensics: ForensicsData | null;
  what_if: WhatIfData | null;
  cold_path?: {
    status: 'accepted' | 'insufficient_evidence' | 'no_collision' | string;
    confidence?: number;
    reasons?: string[];
    samurai?: string;
    limitations?: string[];
  };
  report_markdown: string;
  report_engine: string;
  rrd_url: string;
}

export interface BenchmarkData {
  night_cctv_tracking?: {
    status: string;
    source: string;
    coverage?: {
      required_frames?: number;
      frames_ready_for_scoring?: number;
      gt_vehicle_boxes_in_ready_frames?: number;
    };
    metrics?: {
      idf1_iou_0_5?: number | null;
      hota?: number | null;
      mota_iou_0_5?: number | null;
      id_switches_iou_0_5?: number | null;
      fragmentations_iou_0_5?: number | null;
    } | null;
  };
  event_benchmark?: {
    status: string;
    source: string;
    coverage?: {
      total_samples?: number;
      eligible_samples?: number;
      excluded_samples?: number;
    };
    metrics?: {
      event_precision?: number | null;
      event_recall?: number | null;
      correct_crash_pair_accuracy?: number | null;
    } | null;
  };
  parallax_ablation: {
    naive_center_mae_m: number;
    parallax_free_mae_m: number;
    error_reduction_pct: number;
    dataset_id?: string;
  };
  smoother_ablation: {
    standard_kalman_dv_error_pct: number;
    piecewise_rts_dv_error_pct: number;
  };
  conflict_detection_benchmark: {
    linear_1d_ttc_f1: number;
    linear_1d_ttc_false_alarm_queue_pct: number;
    asymmetric_drpf_fsm_f1: number;
    asymmetric_drpf_false_alarm_queue_pct: number;
    mean_time_to_accident_mtta_s: number | null;
    dataset_id?: string;
    independence?: string;
  };
  pytorch_forensic_solver: {
    num_trials: number;
    pre_impact_speed_rmse_kmh: number;
    pre_impact_speed_mape_pct: number;
    post_impact_traj_ade_m: number;
    dataset_id?: string;
    independence?: string;
  };
}
