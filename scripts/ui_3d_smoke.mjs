import { spawn } from 'node:child_process';
import { mkdir, writeFile } from 'node:fs/promises';
import path from 'node:path';

const projectRoot = path.resolve(import.meta.dirname, '..');
const outputDir = path.join(projectRoot, 'data', 'runs', 'viewer_3d_smoke');
const edgePath = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const debugPort = 9333;
const baseUrl = 'http://127.0.0.1:8080';
const profileDir = path.join(outputDir, '_edge_profile');
const longRun = process.argv.includes('--long');
const streamArg = process.argv.find((arg) => arg.startsWith('--stream='));
const measuredStream = streamArg?.slice('--stream='.length) || 'demo_cadp_ptz423';
const animationDurationMs = longRun ? 300000 : 6000;

await mkdir(outputDir, { recursive: true });

const edge = spawn(
  edgePath,
  [
    '--headless=new',
    `--remote-debugging-port=${debugPort}`,
    `--user-data-dir=${profileDir}`,
    '--no-first-run',
    '--no-default-browser-check',
    '--disable-background-networking',
    '--disable-component-update',
    '--js-flags=--expose-gc',
    '--hide-scrollbars',
    'about:blank',
  ],
  { stdio: 'ignore', windowsHide: true },
);

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function waitForJson(url, timeoutMs = 15000) {
  const started = Date.now();
  while (Date.now() - started < timeoutMs) {
    try {
      const response = await fetch(url);
      if (response.ok) return await response.json();
    } catch {
      // Edge may still be starting.
    }
    await sleep(200);
  }
  throw new Error(`Timed out waiting for ${url}`);
}

function connectCdp(webSocketDebuggerUrl) {
  const socket = new WebSocket(webSocketDebuggerUrl);
  let nextId = 1;
  const pending = new Map();
  const events = [];

  const ready = new Promise((resolve, reject) => {
    socket.addEventListener('open', resolve, { once: true });
    socket.addEventListener('error', reject, { once: true });
  });

  socket.addEventListener('message', (event) => {
    const message = JSON.parse(event.data);
    if (!message.id) {
      if (/exception|console|entryAdded|loadingFailed/i.test(message.method || '')) {
        events.push(message);
      }
      return;
    }
    if (!pending.has(message.id)) return;
    const { resolve, reject } = pending.get(message.id);
    pending.delete(message.id);
    if (message.error) reject(new Error(JSON.stringify(message.error)));
    else resolve(message.result);
  });

  return {
    ready,
    events,
    async send(method, params = {}) {
      await ready;
      const id = nextId++;
      return new Promise((resolve, reject) => {
        pending.set(id, { resolve, reject });
        socket.send(JSON.stringify({ id, method, params }));
      });
    },
    close() {
      socket.close();
    },
  };
}

async function evaluate(cdp, expression, awaitPromise = false) {
  const result = await cdp.send('Runtime.evaluate', {
    expression,
    awaitPromise,
    returnByValue: true,
    userGesture: true,
  });
  if (result.exceptionDetails) {
    throw new Error(result.exceptionDetails.text || 'Runtime evaluation failed');
  }
  return result.result.value;
}

async function waitForViewer(cdp, timeoutMs = 20000, allowBlockedViewer = false) {
  const started = Date.now();
  let lastState = null;
  while (Date.now() - started < timeoutMs) {
    const state = await evaluate(
      cdp,
      `({
        ready: Boolean(document.querySelector('.vf-forensic-stage canvas')),
        text: document.body.innerText.slice(0, 500),
        href: location.href
      })`,
    );
    lastState = state;
    if (state.ready || (allowBlockedViewer && /Chưa đủ bằng chứng|ChÆ°a Ä‘á»§ báº±ng chá»©ng/.test(state.text))) return state;
    await sleep(250);
  }
  throw new Error(
    `Forensic viewer canvas did not appear: ${JSON.stringify({ state: lastState, events: cdp.events.slice(-10) })}`,
  );
}

async function waitForSelector(cdp, selector, timeoutMs = 20000) {
  const started = Date.now();
  while (Date.now() - started < timeoutMs) {
    const found = await evaluate(cdp, `Boolean(document.querySelector(${JSON.stringify(selector)}))`);
    if (found) return true;
    await sleep(250);
  }
  throw new Error(`Timed out waiting for selector ${selector}`);
}

async function capture(cdp, name) {
  const shot = await cdp.send('Page.captureScreenshot', {
    format: 'png',
    captureBeyondViewport: false,
  });
  await writeFile(path.join(outputDir, name), Buffer.from(shot.data, 'base64'));
}

async function navigate(cdp, url, { allowBlockedViewer = false } = {}) {
  await cdp.send('Page.navigate', { url });
  await sleep(1000);
  return waitForViewer(cdp, 20000, allowBlockedViewer);
}

async function navigateToSelector(cdp, url, selector) {
  await cdp.send('Page.navigate', { url });
  await sleep(1000);
  await waitForSelector(cdp, selector);
}

async function clickButton(cdp, pattern) {
  return evaluate(
    cdp,
    `(() => {
      const matcher = new RegExp(${JSON.stringify(pattern)}, 'i');
      const button = [...document.querySelectorAll('button')].find((item) => matcher.test(item.innerText));
      if (button) button.click();
      return Boolean(button);
    })()`,
  );
}

async function measureAnimation(cdp, durationMs = 6000) {
  return evaluate(
    cdp,
    `new Promise((resolve) => {
      const samples = [];
      const heapSamples = [];
      const started = performance.now();
      let previous = started;
      let nextHeapSample = started;
      function frame(now) {
        if (previous !== started) samples.push(now - previous);
        if (now >= nextHeapSample && performance.memory) {
          heapSamples.push({
            elapsed_ms: now - started,
            used_js_heap_mb: performance.memory.usedJSHeapSize / (1024 * 1024),
          });
          nextHeapSample = now + 30000;
        }
        previous = now;
        if (now - started >= ${durationMs}) {
          const sorted = [...samples].sort((a, b) => a - b);
          const p95 = sorted[Math.min(sorted.length - 1, Math.floor(sorted.length * 0.95))] || 0;
          const elapsed = now - started;
          resolve({
            duration_ms: elapsed,
            frame_count: samples.length,
            fps: samples.length * 1000 / elapsed,
            average_frame_ms: samples.reduce((a, b) => a + b, 0) / Math.max(samples.length, 1),
            p95_frame_ms: p95,
            max_frame_ms: Math.max(0, ...samples),
            heap_samples: heapSamples,
          });
          return;
        }
        requestAnimationFrame(frame);
      }
      requestAnimationFrame(frame);
    })`,
    true,
  );
}

async function runSmoke() {
  const targets = await waitForJson(`http://127.0.0.1:${debugPort}/json/list`);
  const pageTarget = targets.find((target) => target.type === 'page');
  if (!pageTarget) throw new Error('No Edge page target found');
  const cdp = connectCdp(pageTarget.webSocketDebuggerUrl);
  await cdp.ready;
  await Promise.all([
    cdp.send('Page.enable'),
    cdp.send('Runtime.enable'),
    cdp.send('Log.enable'),
    cdp.send('Network.enable'),
    cdp.send('HeapProfiler.enable'),
    cdp.send('Performance.enable'),
  ]);

  const viewports = [
    { width: 1366, height: 768, suffix: '1366x768' },
    { width: 1920, height: 1080, suffix: '1920x1080' },
  ];
  const streamUrl = `${baseUrl}/?stream=${encodeURIComponent(measuredStream)}&tab=phap-y`;
  const bundle = await waitForJson(`${baseUrl}/api/streams/${encodeURIComponent(measuredStream)}`);
  if (bundle.cold_path?.status === 'insufficient_evidence') {
    const viewer = await navigate(cdp, streamUrl, { allowBlockedViewer: true });
    if (viewer.ready || bundle.forensics || bundle.what_if) {
      throw new Error('The evidence gate exposed the crash viewer or a crash result.');
    }
    await navigateToSelector(cdp, streamUrl.replace('tab=phap-y', 'tab=giam-sat'), '.vf-monitoring video');
    const monitoring = await evaluate(cdp, `new Promise((resolve, reject) => {
      const video = document.querySelector('.vf-monitoring video');
      const timeout = setTimeout(() => reject(new Error('Video metadata unavailable')), 8000);
      const readMetadata = () => {
        clearTimeout(timeout);
        resolve({
          duration_s: video.duration,
          video_width: video.videoWidth,
          map_canvas: Boolean(document.querySelector('.vf-monitoring canvas'))
        });
      };
      if (video.readyState >= 1) readMetadata();
      else video.addEventListener('loadedmetadata', readMetadata, { once: true });
    })`, true);
    if (!monitoring.video_width || monitoring.map_canvas || Math.abs(monitoring.duration_s - bundle.duration_s) > 0.2) {
      throw new Error(`Monitoring gate failed: ${JSON.stringify(monitoring)}`);
    }
    const report = {
      mode: 'publication_gate_only',
      stream: measuredStream,
      cold_path_status: bundle.cold_path.status,
      forensic_canvas_ready: viewer.ready,
      monitoring,
      animation: null,
    };
    const serialized = `${JSON.stringify(report, null, 2)}\n`;
    await writeFile(path.join(outputDir, `${measuredStream}_publication_gate_smoke.json`), serialized, 'utf8');
    process.stdout.write(serialized);
    cdp.close();
    return;
  }
  const screenshots = [];
  const layoutChecks = [];
  const blockedStreams = [];
  for (const viewport of viewports) {
    await cdp.send('Emulation.setDeviceMetricsOverride', {
      width: viewport.width,
      height: viewport.height,
      deviceScaleFactor: 1,
      mobile: false,
    });
    await navigate(cdp, streamUrl);
    await sleep(1500);
    await clickButton(cdp, 'Trước va chạm|TrÆ°á»›c va cháº¡m');
    await sleep(500);
    const preName = `${measuredStream}_pre_${viewport.suffix}.png`;
    await capture(cdp, preName);
    screenshots.push(preName);
    await clickButton(cdp, 'Điểm va chạm|Äiá»ƒm va cháº¡m');
    await sleep(500);
    const layoutCheck = await evaluate(
      cdp,
      `(() => {
        const rect = (selector) => {
          const element = document.querySelector(selector);
          if (!element) return null;
          const value = element.getBoundingClientRect();
          return { left: value.left, top: value.top, right: value.right, bottom: value.bottom };
        };
        const overlaps = (a, b) => Boolean(a && b && a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top);
        const honesty = rect('.vf-viewer-honesty');
        const jump = rect('.vf-forensic-jump-controls');
        const camera = rect('.vf-camera-preset');
        const impact = rect('.vf-impact-label');
        return {
          honesty_jump_overlap: overlaps(honesty, jump),
          camera_impact_overlap: overlaps(camera, impact),
        };
      })()`,
    );
    layoutChecks.push({ viewport: viewport.suffix, ...layoutCheck });
    if (layoutCheck.honesty_jump_overlap || layoutCheck.camera_impact_overlap) {
      throw new Error(`Viewer overlay collision at ${viewport.suffix}: ${JSON.stringify(layoutCheck)}`);
    }
    const impactName = `${measuredStream}_impact_${viewport.suffix}.png`;
    await capture(cdp, impactName);
    screenshots.push(impactName);
  }

  if (measuredStream === 'demo_cadp_ptz423') {
    const vivuState = await navigate(cdp, `${baseUrl}/?stream=demo_cadp_vivu_tbone&tab=phap-y`, { allowBlockedViewer: true });
    if (vivuState.ready) {
      await clickButton(cdp, 'Điểm va chạm|Äiá»ƒm va cháº¡m');
      await sleep(800);
      await capture(cdp, 'demo_cadp_vivu_tbone_impact_1920x1080.png');
      screenshots.push('demo_cadp_vivu_tbone_impact_1920x1080.png');
    } else {
      blockedStreams.push({ stream_id: 'demo_cadp_vivu_tbone', canvas_ready: false, reason: 'cold_path_insufficient_evidence' });
    }
    await navigate(cdp, streamUrl);
  }

  await cdp.send('Emulation.setDeviceMetricsOverride', {
    width: 1366,
    height: 768,
    deviceScaleFactor: 1,
    mobile: false,
  });
  await navigateToSelector(
    cdp,
    `${baseUrl}/?stream=${encodeURIComponent(measuredStream)}&tab=giam-sat`,
    '.vf-monitoring video',
  );
  await sleep(800);
  const monitoringRuntime = await evaluate(
    cdp,
    `(() => {
      const resources = performance.getEntriesByType('resource').map((entry) => entry.name);
      const forbiddenTokens = ['maplibre', 'deck.gl', 'mapbox', 'openstreetmap', '/tiles/'];
      const forbidden = resources.filter((url) => forbiddenTokens.some((token) => url.toLowerCase().includes(token)));
      return {
        video_count: document.querySelectorAll('.vf-monitoring video').length,
        canvas_count: document.querySelectorAll('.vf-monitoring canvas').length,
        event_cards: document.querySelectorAll('.vf-event-card').length,
        horizontal_overflow: document.documentElement.scrollWidth > document.documentElement.clientWidth,
        forbidden_map_resources: forbidden,
      };
    })()`,
  );
  if (monitoringRuntime.video_count !== 1 || monitoringRuntime.canvas_count !== 0 || monitoringRuntime.forbidden_map_resources.length) {
    throw new Error(`Monitoring GIS-removal gate failed: ${JSON.stringify(monitoringRuntime)}`);
  }
  await capture(cdp, `${measuredStream}_monitoring_1366x768.png`);
  screenshots.push(`${measuredStream}_monitoring_1366x768.png`);
  await navigate(cdp, streamUrl);

  const buttonTexts = await evaluate(
    cdp,
    `[...document.querySelectorAll('button')].map((button) => button.innerText.trim()).filter(Boolean)`,
  );
  await evaluate(
    cdp,
    `(() => {
      const button = document.querySelectorAll('.vf-playback button')[1];
      if (button) button.click();
      return Boolean(button);
    })()`,
  );
  await sleep(450);
  const cameraBefore = await evaluate(
    cdp,
    `(() => ({
      position: document.querySelector('.vf-viewer-root')?.dataset.cameraPosition ?? '',
      playback_time_s: Number.parseFloat(document.querySelector('.vf-playback-time')?.textContent ?? '0'),
      canvas: (() => {
        const value = document.querySelector('.vf-forensic-stage canvas')?.getBoundingClientRect();
        return value ? { left: value.left, top: value.top, width: value.width, height: value.height } : null;
      })(),
    }))()`,
  );
  if (!cameraBefore.canvas || !cameraBefore.position) {
    throw new Error(`Camera telemetry unavailable: ${JSON.stringify(cameraBefore)}`);
  }
  const dragStart = {
    x: cameraBefore.canvas.left + cameraBefore.canvas.width * .68,
    y: cameraBefore.canvas.top + cameraBefore.canvas.height * .52,
  };
  await cdp.send('Input.dispatchMouseEvent', { type: 'mousePressed', ...dragStart, button: 'left', buttons: 1, clickCount: 1 });
  await cdp.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: dragStart.x + 90, y: dragStart.y - 35, button: 'left', buttons: 1 });
  await cdp.send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: dragStart.x + 90, y: dragStart.y - 35, button: 'left', buttons: 0, clickCount: 1 });
  await sleep(450);
  const cameraAfter = await evaluate(
    cdp,
    `(() => ({
      position: document.querySelector('.vf-viewer-root')?.dataset.cameraPosition ?? '',
      playback_time_s: Number.parseFloat(document.querySelector('.vf-playback-time')?.textContent ?? '0'),
    }))()`,
  );
  const beforePosition = cameraBefore.position.split(',').map(Number);
  const afterPosition = cameraAfter.position.split(',').map(Number);
  const cameraMovement = Math.hypot(...afterPosition.map((value, index) => value - beforePosition[index]));
  const cameraInteraction = {
    playback_time_before_s: cameraBefore.playback_time_s,
    playback_time_after_s: cameraAfter.playback_time_s,
    camera_movement_m: cameraMovement,
    responsive_while_playing: cameraAfter.playback_time_s > cameraBefore.playback_time_s && cameraMovement > .05,
  };
  if (!cameraInteraction.responsive_while_playing) {
    throw new Error(`Free camera did not respond while playback advanced: ${JSON.stringify(cameraInteraction)}`);
  }
  await evaluate(
    cdp,
    `(() => {
      document.querySelector('.vf-forensic-jump-controls button')?.click();
      const select = document.querySelector('.vf-camera-preset select');
      if (select) {
        select.value = 'driver_a';
        select.dispatchEvent(new Event('change', { bubbles: true }));
      }
      return Boolean(select);
    })()`,
  );
  await sleep(200);
  await evaluate(
    cdp,
    `(() => {
      const button = document.querySelectorAll('.vf-playback button')[1];
      if (button) button.click();
      return Boolean(button);
    })()`,
  );
  const driverCamera = await evaluate(
    cdp,
    `new Promise((resolve) => {
      const samples = [];
      const playbackStart = Number.parseFloat(document.querySelector('.vf-playback-time')?.textContent ?? '0');
      const started = performance.now();
      function frame(now) {
        const raw = document.querySelector('.vf-viewer-root')?.dataset.cameraPosition ?? '';
        const position = raw.split(',').map(Number);
        if (position.length === 3 && position.every(Number.isFinite)) samples.push(position);
        if (now - started < 1600) {
          requestAnimationFrame(frame);
          return;
        }
        const steps = samples.slice(1).map((position, index) => Math.hypot(
          position[0] - samples[index][0],
          position[1] - samples[index][1],
          position[2] - samples[index][2],
        ));
        const sorted = [...steps].sort((a, b) => a - b);
        resolve({
          sample_count: samples.length,
          playback_start_s: playbackStart,
          playback_end_s: Number.parseFloat(document.querySelector('.vf-playback-time')?.textContent ?? '0'),
          total_camera_movement: samples.length > 1 ? Math.hypot(
            samples.at(-1)[0] - samples[0][0],
            samples.at(-1)[1] - samples[0][1],
            samples.at(-1)[2] - samples[0][2],
          ) : 0,
          p95_step: sorted[Math.min(sorted.length - 1, Math.floor(sorted.length * .95))] ?? 0,
          max_step: Math.max(0, ...steps),
        });
      }
      requestAnimationFrame(frame);
    })`,
    true,
  );
  driverCamera.damped_and_playing = driverCamera.sample_count >= 30
    && driverCamera.playback_end_s > driverCamera.playback_start_s
    && driverCamera.total_camera_movement > .05
    && driverCamera.max_step < 12;
  if (!driverCamera.damped_and_playing) {
    throw new Error(`Driver camera damping gate failed: ${JSON.stringify(driverCamera)}`);
  }
  await cdp.send('HeapProfiler.collectGarbage');
  const beforeAnimationMetrics = await cdp.send('Performance.getMetrics');
  const beforeMetrics = Object.fromEntries(
    beforeAnimationMetrics.metrics.map((metric) => [metric.name, metric.value]),
  );
  const animation = await measureAnimation(cdp, animationDurationMs);
  await cdp.send('HeapProfiler.collectGarbage');
  const afterAnimationMetrics = await cdp.send('Performance.getMetrics');
  const afterAnimation = Object.fromEntries(
    afterAnimationMetrics.metrics.map((metric) => [metric.name, metric.value]),
  );

  const switches = [];
  const switchUrls = [
    `${baseUrl}/?stream=demo_cadp_ptz423&tab=phap-y`,
    `${baseUrl}/?stream=demo_cadp_vivu_tbone&tab=phap-y`,
  ];
  for (let index = 0; index < 10; index += 1) {
    const url = switchUrls[index % switchUrls.length];
    const state = await navigate(cdp, url, { allowBlockedViewer: url.includes('demo_cadp_vivu_tbone') });
    switches.push({ index: index + 1, url: state.href, canvas_ready: state.ready });
  }

  await cdp.send('HeapProfiler.collectGarbage');
  const performanceMetrics = await cdp.send('Performance.getMetrics');
  const metrics = Object.fromEntries(
    performanceMetrics.metrics.map((metric) => [metric.name, metric.value]),
  );
  const pageState = await evaluate(
    cdp,
    `({
      canvas_count: document.querySelectorAll('canvas').length,
      horizontal_overflow: document.documentElement.scrollWidth > document.documentElement.clientWidth,
      title: document.title,
      url: location.href
    })`,
  );

  const report = {
    generated_at: new Date().toISOString(),
    browser: 'Microsoft Edge headless via CDP',
    mode: longRun ? 'five_minute_soak' : 'smoke',
    stream: measuredStream,
    screenshots,
    layout_checks: layoutChecks,
    camera_interaction: cameraInteraction,
    driver_camera: driverCamera,
    visible_button_texts: buttonTexts,
    animation,
    stream_switches: switches,
    blocked_streams: blockedStreams,
    monitoring_runtime: monitoringRuntime,
    page_state: pageState,
    js_heap_before_mb: beforeMetrics.JSHeapUsedSize / (1024 * 1024),
    js_heap_after_animation_mb: afterAnimation.JSHeapUsedSize / (1024 * 1024),
    js_heap_animation_delta_mb:
      (afterAnimation.JSHeapUsedSize - beforeMetrics.JSHeapUsedSize) / (1024 * 1024),
    js_heap_used_mb: metrics.JSHeapUsedSize / (1024 * 1024),
    js_heap_delta_mb:
      (metrics.JSHeapUsedSize - beforeMetrics.JSHeapUsedSize) / (1024 * 1024),
    js_heap_total_mb: metrics.JSHeapTotalSize / (1024 * 1024),
    dom_nodes: metrics.Nodes,
    layout_count: metrics.LayoutCount,
    recalc_style_count: metrics.RecalcStyleCount,
  };
  await writeFile(
    path.join(outputDir, `${measuredStream}_${longRun ? 'viewer_3d_soak_5min' : 'viewer_3d_smoke'}.json`),
    `${JSON.stringify(report, null, 2)}\n`,
    'utf8',
  );
  process.stdout.write(`${JSON.stringify(report, null, 2)}\n`);
  cdp.close();
}

try {
  await runSmoke();
} finally {
  edge.kill();
}
