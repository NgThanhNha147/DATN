export interface TrackSample {
  t: number;
  x: number;
  y: number;
  heading: number;
  speedMps?: number | null;
}

export interface RenderSample {
  visible: boolean;
  x: number;
  y: number;
  heading: number;
  speedMps: number | null;
  alpha: number;
}

export interface TrackSamplingOptions {
  maxGapSec?: number;
  fadeDurationSec?: number;
}

const HIDDEN_SAMPLE: RenderSample = {
  visible: false,
  x: 0,
  y: 0,
  heading: 0,
  speedMps: null,
  alpha: 0,
};

export function lerpAngle(a: number, b: number, alpha: number): number {
  const delta = Math.atan2(Math.sin(b - a), Math.cos(b - a));
  return a + delta * alpha;
}

export function sampleTrackAtTime(
  track: readonly TrackSample[],
  timeSec: number,
  options: TrackSamplingOptions = {},
): RenderSample {
  if (track.length === 0 || !Number.isFinite(timeSec)) return HIDDEN_SAMPLE;

  const first = track[0];
  const last = track[track.length - 1];
  if (timeSec < first.t || timeSec > last.t) return HIDDEN_SAMPLE;

  let low = 0;
  let high = track.length - 1;
  while (low < high) {
    const mid = Math.floor((low + high) / 2);
    if (track[mid].t < timeSec) low = mid + 1;
    else high = mid;
  }

  const after = track[low];
  const before = low > 0 ? track[low - 1] : after;
  const gapSec = after.t - before.t;
  const maxGapSec = options.maxGapSec ?? 0.5;
  if (gapSec > maxGapSec && timeSec > before.t && timeSec < after.t) return HIDDEN_SAMPLE;

  const mix = gapSec > 0 ? (timeSec - before.t) / gapSec : 0;
  const beforeSpeed = before.speedMps ?? null;
  const afterSpeed = after.speedMps ?? null;
  const speedMps = beforeSpeed !== null && afterSpeed !== null
    ? beforeSpeed + (afterSpeed - beforeSpeed) * mix
    : beforeSpeed ?? afterSpeed;
  const fadeDurationSec = Math.max(0, options.fadeDurationSec ?? 0.15);
  const edgeDistance = Math.min(timeSec - first.t, last.t - timeSec);
  const alpha = fadeDurationSec > 0 ? Math.min(1, Math.max(0, edgeDistance / fadeDurationSec)) : 1;

  return {
    visible: true,
    x: before.x + (after.x - before.x) * mix,
    y: before.y + (after.y - before.y) * mix,
    heading: lerpAngle(before.heading, after.heading, mix),
    speedMps,
    alpha: track.length === 1 ? 1 : alpha,
  };
}
