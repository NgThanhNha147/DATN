import assert from 'node:assert/strict';
import test from 'node:test';
import { buildVehicleTracks, filterImpactRenderDuplicates, sampleVehicleTracksAtTime } from './vehicleTrackSampler.ts';

const vehicle = (id, x, heading = 0) => ({
  id,
  cls: 'car',
  cls_label: 'Car',
  length: 4.5,
  width: 1.8,
  height: 1.5,
  x,
  y: 2,
  lon: 0,
  lat: 0,
  heading,
  speed_mps: x,
  accel_mps2: 0,
  fsm_state: 'SAFE',
});

test('buildVehicleTracks groups observations by vehicle id', () => {
  const tracks = buildVehicleTracks([0, 0.1], [[vehicle(1, 0)], [vehicle(1, 1), vehicle(2, 5)]]);
  assert.equal(tracks.length, 2);
  assert.equal(tracks.find((track) => track.id === 1)?.samples.length, 2);
  assert.equal(tracks.find((track) => track.id === 2)?.samples.length, 1);
});

test('viewer sampling uses interpolation instead of a raw fallback frame', () => {
  const tracks = buildVehicleTracks([0, 0.1], [[vehicle(1, 0)], [vehicle(1, 10)]]);
  const [sample] = sampleVehicleTracksAtTime(tracks, 0.05, { maxGapSec: 0.2, fadeDurationSec: 0 });
  assert.equal(sample.x, 5);
  assert.equal(sample.speed_mps, 5);
});

test('viewer sampling hides a vehicle inside a long tracking gap', () => {
  const tracks = buildVehicleTracks([0, 1], [[vehicle(1, 0)], [vehicle(1, 10)]]);
  assert.deepEqual(sampleVehicleTracksAtTime(tracks, 0.5, { maxGapSec: 0.35 }), []);
  assert.equal(sampleVehicleTracksAtTime(tracks, 0, { maxGapSec: 0.35 }).length, 1);
  assert.equal(sampleVehicleTracksAtTime(tracks, 1, { maxGapSec: 0.35 }).length, 1);
});

test('viewer sampling hides vehicles outside their own lifetime', () => {
  const tracks = buildVehicleTracks([0, 0.5, 1], [[], [vehicle(7, 4)], []]);
  assert.deepEqual(sampleVehicleTracksAtTime(tracks, 0.4), []);
  assert.equal(sampleVehicleTracksAtTime(tracks, 0.5).length, 1);
  assert.deepEqual(sampleVehicleTracksAtTime(tracks, 0.6), []);
});

test('impact rendering keeps the crash pair and suppresses only near-identical background centers', () => {
  const crashA = vehicle(67, 10);
  const crashB = { ...vehicle(68, 12), y: 4 };
  const duplicate = { ...vehicle(10, 12.05), y: 4.04, cls: 'bus' };
  const nearbyButDistinct = { ...vehicle(11, 14), y: 4 };
  const filtered = filterImpactRenderDuplicates(
    [crashA, crashB, duplicate, nearbyButDistinct],
    [67, 68],
    true,
  );
  assert.deepEqual(filtered.map((item) => item.id), [67, 68, 11]);
  assert.equal(filterImpactRenderDuplicates([crashA, duplicate], [67, 68], false).length, 2);
});
