// Loaded only by the local device-check server on an explicitly requested test navigation.
(() => {
  const sourceHash = document.currentScript.dataset.htmlSha256;
  const request = new URLSearchParams(location.search);
  const device = request.get('device');
  const kind = ['phone', 'tablet', 'desktop', 'emulator'].includes(device) ? device : 'unspecified';
  const totalLaps = request.get('laps') === '20' ? 20 : 3;
  const rightView = request.get('camera') === 'right';
  const result = {
    version: 2, htmlSha256: sourceHash, serverSceneSha256: document.currentScript.dataset.sceneSha256 || null,
    started: new Date().toISOString(),
    deviceSelfReported: kind, plannedLaps: totalLaps, camera: rightView ? 'right' : 'center', userAgent: navigator.userAgent,
    viewport: [innerWidth, innerHeight, devicePixelRatio],
    reducedMotion: matchMedia('(prefers-reduced-motion: reduce)').matches,
    posterReadyMs: null, fullLightReadyMs: null, laps: [], errors: [],
  };
  const stop = new AbortController();
  const panel = document.createElement('aside');
  panel.style.cssText = 'position:fixed;z-index:2147483647;top:4.5rem;left:.7rem;max-width:calc(100vw - 1.4rem);padding:.45rem .7rem;border-radius:8px;background:#19181bf5;color:#fff;font:14px/1.5 system-ui;contain:content';
  panel.setAttribute('aria-label', '裝置測量');
  const status = document.createElement('span');
  status.setAttribute('role', 'status');
  const button = document.createElement('button');
  button.style.cssText = 'color:#ffbf80;background:transparent;min-height:44px;margin-left:.6rem;border:0;text-decoration:underline;font:inherit';
  panel.append(status, button);
  document.body.append(panel);
  button.type = 'button';
  button.textContent = '停止';
  button.onclick = () => stop.abort('手動停止');
  const hidden = () => { if (document.hidden) stop.abort('分頁離開前景'); };
  const rotated = () => stop.abort('螢幕方向改變');
  const lost = () => stop.abort('圖形裝置中斷');
  document.addEventListener('visibilitychange', hidden);
  window.addEventListener('orientationchange', rotated);
  document.addEventListener('webglcontextlost', lost, true);
  const onError = event => { if (event.message) result.errors.push(event.message); };
  window.addEventListener('error', onError);
  const observed = [];
  let observer;
  if (window.PerformanceObserver?.supportedEntryTypes?.includes('largest-contentful-paint')) {
    observer = new PerformanceObserver(list => {
      for (const e of list.getEntries()) observed.push({ms: e.startTime, element: e.element?.tagName || null});
    });
    observer.observe({type: 'largest-contentful-paint', buffered: true});
  }
  const round = value => Math.round(value * 10) / 10;
  function drive(advance, limitMs) {
    return new Promise((resolve, reject) => {
      let raf = 0;
      const finish = error => {
        clearTimeout(timer);
        cancelAnimationFrame(raf);
        stop.signal.removeEventListener('abort', aborted);
        if (error) reject(error); else resolve();
      };
      const aborted = () => finish(new Error(stop.signal.reason || '測量已中斷'));
      const timer = setTimeout(() => finish(new Error('等待場景逾時')), limitMs);
      function step(t) {
        try {
          if (advance(t)) finish();
          else raf = requestAnimationFrame(step);
        } catch (error) { finish(error); }
      }
      stop.signal.addEventListener('abort', aborted, {once: true});
      if (stop.signal.aborted) aborted();
      else raf = requestAnimationFrame(step);
    });
  }
  function snapshot() {
    const i = window.__canal.info(), r = window.__canal.renderInfo;
    return {station: i.displayStation, frames: window.__canal.stats.frames,
      textures: r.textures, geometries: r.geometries, pixelRatio: i.pr, quality: i.quality,
      drawingBuffer: i.drawing, viewport: [innerWidth, innerHeight], light: window.__canal.light.resolution};
  }
  async function lap() {
    const intervals = [], samples = [], route = [], rightStations = new Set();
    let mixedSamples = 0;
    const height = document.documentElement.scrollHeight - innerHeight;
    const startFrames = window.__canal.stats.frames;
    let start, previous, nextSample = 0;
    await drive(t => {
      if (start === undefined) start = t;
      if (previous !== undefined) intervals.push(t - previous);
      previous = t;
      const u = Math.min(1, (t - start) / 36000);
      scrollTo({top: height * (.5 - .5 * Math.cos(u * Math.PI * 2)), behavior: 'instant'});
      const info = window.__canal.info();
      if (info.displayStation && route.at(-1) !== info.displayStation) route.push(info.displayStation);
      if (info.rightCamera && info.displayStation) rightStations.add(info.displayStation);
      if (info.rightMixed) mixedSamples++;
      if (t >= nextSample) {
        samples.push({ms: round(t - start), station: info.displayStation, quality: info.quality,
          pixelRatio: info.pr, frames: window.__canal.stats.frames});
        nextSample = t + 500;
      }
      return u === 1;
    }, 46000);
    const drawn = window.__canal.stats.frames - startFrames;
    const ordered = [...intervals].sort((a, b) => a - b);
    const percentile = p => round(ordered[Math.round((ordered.length - 1) * p)]);
    await drive(() => scrollY < 2 && window.__canal.info().displayStation === 'hero' &&
      window.__canal.light.resolution === 'full', 30000);
    const settled = performance.now();
    await drive(t => t - settled >= 1500, 5000);
    return {durationMs: round(previous - start), drawnFrames: drawn, rightStations: [...rightStations],
      mixedSamples, p50Ms: percentile(.50), p95Ms: percentile(.95),
      p99Ms: percentile(.99), over50Ms: intervals.filter(v => v > 50).length, visited: route,
      intervalsMs: intervals.map(round), samples, settled: snapshot()};
  }
  function download() {
    const blob = new Blob([JSON.stringify(result, null, 2)], {type: 'application/json'});
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url; link.download = 'kirifune-device-' + result.started.replace(/[:.]/g, '-') + '.json';
    document.body.append(link); link.click(); link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  }
  async function run() {
    status.textContent = '等待首幕與完整光層';
    try {
      hidden();
      await drive(() => {
        const poster = document.querySelector('.canal-poster img');
        if (result.posterReadyMs === null && poster?.complete && poster.naturalWidth)
          result.posterReadyMs = round(performance.now());
        return window.__canal?.info().displayStation === 'hero' && window.__canal.light.resolution === 'full';
      }, 75000);
      result.fullLightReadyMs = round(performance.now());
      result.gpu = window.__canal.gpu;
      result.initial = snapshot();
      if (rightView) {
        document.getElementById('lab-btn').click();
        document.getElementById('lab-shift').click();
        status.textContent = '等待首幕右側機位';
        await drive(() => window.__canal.info().rightCamera && window.__canal.light.resolution === 'full', 30000);
      }
      for (let i = 1; i <= totalLaps; i++) {
        status.textContent = '運河往返 ' + i + ' / ' + totalLaps;
        result.laps.push(await lap());
      }
      const dev = window.__canal.info().set;
      const response = await fetch('assets/plates/plates-' + dev + '.json', {signal: stop.signal});
      if (!response.ok) throw new Error('讀取機位清單失敗');
      const catalog = await response.json();
      result.cameras = Object.fromEntries(Object.entries({...catalog.stations, ...catalog.midpoints})
        .filter(([, c]) => c.path).map(([id, c]) => [id, c.bundle]));
      const required = Object.keys(catalog.stations).filter(id => catalog.stations[id].path);
      for (const v of result.laps) {
        v.missed = required.filter(id => !v.visited.includes(id));
        if (rightView) v.missedRight = required.filter(id => !v.rightStations.includes(id));
      }
      if (result.laps.some(v => v.missed.length || v.missedRight?.length || v.drawnFrames < 2))
        throw new Error('部分正式機位未顯示');
      result.status = 'complete';
      const last = result.laps.at(-1);
      status.textContent = totalLaps + ' 趟完成 · 最後一趟 P95 ' + last.p95Ms + ' ms';
    } catch (error) {
      result.status = 'incomplete'; result.reason = String(stop.signal.reason || error.message || error);
      status.textContent = '測量未完成 · ' + result.reason;
    } finally {
      observer?.disconnect();
      document.removeEventListener('visibilitychange', hidden);
      window.removeEventListener('orientationchange', rotated);
      document.removeEventListener('webglcontextlost', lost, true);
      window.removeEventListener('error', onError);
      result.observedLcp = observed;
      const nav = performance.getEntriesByType('navigation')[0];
      result.navigation = nav && {responseEndMs: round(nav.responseEnd), domReadyMs: round(nav.domContentLoadedEventEnd), transferBytes: nav.transferSize};
      result.heroTransfers = performance.getEntriesByType('resource').filter(e => /-(?:hero)\.(webp|jpg)(?:$|\?)/.test(e.name))
        .map(e => ({file: new URL(e.name).pathname.split('/').pop(), endMs: round(e.responseEnd), bytes: e.transferSize}));
      result.finished = new Date().toISOString();
      window.__kirifuneDeviceReport = result;
      button.textContent = '儲存 JSON'; button.onclick = download;
    }
  }
  run();
})();
