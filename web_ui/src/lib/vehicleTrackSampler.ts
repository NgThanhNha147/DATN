import type { StreamDetail, VehicleFrameState } from '../types';
import { sampleTrackAtTime } from './trackSampler.ts';
import type { TrackSample, TrackSamplingOptions } from './trackSampler.ts';

export interface VehicleTrack {
  id: number;
  samples: TrackSample[];
  states: { t: number; state: VehicleFrameState }[];
}

export const MIN_3D_DETECTION_CONFIDENCE = 0.10;

export function buildVehicleTracks(
  timestamps: readonly number[],
  frames: readonly VehicleFrameState[][],
): VehicleTrack[] {
  const tracks = new Map<number, VehicleTrack>();
  frames.forEach((frame, frameIndex) => {
    const t = timestamps[frameIndex];
    if (!Number.isFinite(t)) return;
    frame.forEach((state) => {
      let track = tracks.get(state.id);
      if (!track) {
        track = { id: state.id, samples: [], states: [] };
        tracks.set(state.id, track);
      }
      track.samples.push({
        t,
        x: state.x,
        y: state.y,
        heading: state.heading,
        speedMps: state.speed_mps,
      });
      track.states.push({ t, state });
    });
  });
  return [...tracks.values()];
}

function nearestState(track: VehicleTrack, timeSec: number): VehicleFrameState {
  let low = 0;
  let high = track.states.length - 1;
  while (low < high) {
    const mid = Math.floor((low + high) / 2);
    if (track.states[mid].t < timeSec) low = mid + 1;
    else high = mid;
  }
  const after = track.states[low];
  const before = low > 0 ? track.states[low - 1] : after;
  return timeSec - before.t <= after.t - timeSec ? before.state : after.state;
}

export function sampleVehicleTracksAtTime(
  tracks: readonly VehicleTrack[],
  timeSec: number,
  options: TrackSamplingOptions = {},
): VehicleFrameState[] {
  return tracks.flatMap((track) => {
    const rendered = sampleTrackAtTime(track.samples, timeSec, options);
    if (!rendered.visible) return [];
    const state = nearestState(track, timeSec);
    if (state.roi_valid === false || state.track_quality === 'rejected') return [];
    if (state.detection_confidence != null && state.detection_confidence < MIN_3D_DETECTION_CONFIDENCE) return [];
    return [{
      ...state,
      x: rendered.x,
      y: rendered.y,
      heading: rendered.heading,
      speed_mps: rendered.speedMps,
      render_alpha: rendered.alpha,
    }];
  });
}

export function buildStreamVehicleTracks(stream: Pick<StreamDetail, 'timestamps' | 'frames'>): VehicleTrack[] {
  return buildVehicleTracks(stream.timestamps, stream.frames);
}

export function filterImpactRenderDuplicates(
  vehicles: readonly VehicleFrameState[],
  crashedPair: readonly number[] | null,
  impactWindowActive: boolean,
): VehicleFrameState[] {
  if (!impactWindowActive || !crashedPair?.length) return [...vehicles];
  const protectedIds = new Set(crashedPair);
  const crashActors = vehicles.filter((vehicle) => protectedIds.has(vehicle.id));
  if (!crashActors.length) return [...vehicles];
  return vehicles.filter((vehicle) => {
    if (protectedIds.has(vehicle.id)) return true;
    return crashActors.every((actor) => {
      const centerDistance = Math.hypot(vehicle.x - actor.x, vehicle.y - actor.y);
      const duplicateGate = Math.max(.75, Math.min(vehicle.width, actor.width) * .4);
      return centerDistance >= duplicateGate;
    });
  });
}
