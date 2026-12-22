import assert from 'node:assert/strict';
import test from 'node:test';
import { lerpAngle, sampleTrackAtTime } from './trackSampler.ts';

const track = [
  { t: 1, x: 0, y: 2, heading: Math.PI - 0.1, speedMps: 4 },
  { t: 2, x: 10, y: 6, heading: -Math.PI + 0.1, speedMps: 8 },
];

test('lerpAngle crosses the -pi/pi boundary by the shortest route', () => {
  const midpoint = lerpAngle(Math.PI - 0.1, -Math.PI + 0.1, 0.5);
  assert.ok(Math.abs(Math.abs(midpoint) - Math.PI) < 1e-10);
});

test('sampleTrackAtTime interpolates position, heading and display speed', () => {
  const sample = sampleTrackAtTime(track, 1.5, { maxGapSec: 2, fadeDurationSec: 0 });
  assert.equal(sample.visible, true);
  assert.equal(sample.x, 5);
  assert.equal(sample.y, 4);
  assert.equal(sample.speedMps, 6);
  assert.ok(Math.abs(Math.abs(sample.heading) - Math.PI) < 1e-10);
});

test('sampleTrackAtTime does not bridge a long tracking gap', () => {
  assert.equal(sampleTrackAtTime(track, 1.5, { maxGapSec: 0.25 }).visible, false);
});

test('sampleTrackAtTime hides samples outside track lifetime', () => {
  assert.equal(sampleTrackAtTime(track, 0.99).visible, false);
  assert.equal(sampleTrackAtTime(track, 2.01).visible, false);
  assert.equal(sampleTrackAtTime(track, 1, { fadeDurationSec: 0 }).visible, true);
  assert.equal(sampleTrackAtTime(track, 2, { fadeDurationSec: 0 }).visible, true);
});
