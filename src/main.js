import { createCanal } from './plates.js';

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];

/* ---------- 可替換內容 ---------- */
const SITE = window.SITE || {};
const slot = (name, value) => {
  if (!value || !String(value).trim()) return;
  for (const el of $$(`[data-slot="${name}"]`)) { el.textContent = value; el.removeAttribute('data-short'); }
};
slot('brand', SITE.brand); slot('headline', SITE.headline); slot('cta', SITE.cta);
if (SITE.brand && SITE.brand.trim()) {
  document.title = `${SITE.brand}｜京都石渠畔的旅館`;
  for (const el of $$('[data-sample-only]')) el.remove(); // 示例的羅馬字副標不套到別的品牌上
}
// 窄螢幕頂欄用短標籤（僅在使用示例文案時）
const pill = $('.pill');
const pillFull = pill.textContent;
const mqNarrow = matchMedia('(max-width: 760px)');
const syncPill = () => { if (pill.dataset.short) pill.textContent = mqNarrow.matches ? pill.dataset.short : pillFull; };
mqNarrow.addEventListener('change', syncPill); syncPill();

/* ---------- 主景 ---------- */
const mqReduce = matchMedia('(prefers-reduced-motion: reduce)');
const canvas = $('#canal');
const canal = createCanal(canvas, {
  reducedMotion: mqReduce.matches,
  onReady: () => canvas.classList.add('ready'),
  onFail: () => document.documentElement.classList.add('no-gl'),
});
if (!canal) document.documentElement.classList.add('no-gl');
window.__canal = canal;

const bar = $('#bar'), journey = $('#journey'), stay = $('#stay'), access = $('#access'), reserve = $('#reserve');
let ticking = false;
function onScroll() {
  ticking = false;
  const vh = window.innerHeight, y = window.scrollY;
  bar.classList.toggle('solid', y > 40);
  if (!canal) return;
  const rr = journey.getBoundingClientRect(), sr = stay.getBoundingClientRect(), ar = access.getBoundingClientRect(), vr = reserve.getBoundingClientRect();   // 水路這一段：緣起→客房→晨舟→料理
  canal.setProgress({
    a: y / (vh * 0.9),
    b: (vh - rr.top) / (rr.height + vh),
    c: (vh - vr.top) / vh,
  });
  canal.setCovered(sr.top <= 0 && ar.bottom >= vh); // 亮底章節（住宿說明、交通）蓋滿畫面時停止繪製
}
const requestScroll = () => { if (!ticking) { ticking = true; requestAnimationFrame(onScroll); } };
addEventListener('scroll', requestScroll, { passive: true });
addEventListener('resize', requestScroll);
onScroll();

if (canal) {
  addEventListener('pointermove', (e) => canal.pointer(e.clientX, e.clientY, e.pointerType === 'touch' ? 0.04 : 0.028), { passive: true });
  addEventListener('pointerdown', (e) => canal.pointer(e.clientX + 20, e.clientY + 20, 0.06), { passive: true });
  mqReduce.addEventListener('change', (e) => { canal.setReducedMotion(e.matches); onScroll(); });
}

/* ---------- 聲音：全部以 WebAudio 合成，預設關閉，按下才建立 AudioContext ---------- */
const sndBtn = $('#sound');
let actx = null, master = null, rush = null, rainG = null, rainWant = false, sndOn = false, bellArmed = true;
window.__rainSound = (on) => { rainWant = on; if (actx && rainG) rainG.gain.setTargetAtTime(on ? 0.32 : 0, actx.currentTime, 0.9); };
function buildAudio() {
  actx = new (window.AudioContext || window.webkitAudioContext)();
  master = actx.createGain(); master.gain.value = 0; master.connect(actx.destination);
  const len = actx.sampleRate * 4, buf = actx.createBuffer(1, len, actx.sampleRate), d = buf.getChannelData(0);
  let b0 = 0, b1 = 0, b2 = 0;
  for (let i = 0; i < len; i++) { const w = Math.random() * 2 - 1; b0 = 0.99765 * b0 + w * 0.099046; b1 = 0.963 * b1 + w * 0.2965164; b2 = 0.57 * b2 + w * 1.0526913; d[i] = (b0 + b1 + b2 + w * 0.1848) * 0.18; }
  const noise = () => { const s = actx.createBufferSource(); s.buffer = buf; s.loop = true; s.loopStart = Math.random(); s.start(); return s; };
  const filt = (type, f, q) => { const n = actx.createBiquadFilter(); n.type = type; n.frequency.value = f; n.Q.value = q; return n; };
  // 拍岸的水聲：帶通雜訊 + 很慢的起伏
  const lap = actx.createGain(); lap.gain.value = 0.2;
  const lfo = actx.createOscillator(); lfo.frequency.value = 0.21; const lg = actx.createGain(); lg.gain.value = 0.11; lfo.connect(lg); lg.connect(lap.gain); lfo.start();
  noise().connect(filt('bandpass', 640, 0.8)).connect(lap).connect(master);
  const lfo2 = actx.createOscillator(); lfo2.frequency.value = 0.37; const lap2 = actx.createGain(); lap2.gain.value = 0.06; const lg2 = actx.createGain(); lg2.gain.value = 0.05; lfo2.connect(lg2); lg2.connect(lap2.gain); lfo2.start();
  noise().connect(filt('bandpass', 1900, 1.2)).connect(lap2).connect(master);
  // 清晨的底噪
  const air = actx.createGain(); air.gain.value = 0.22; noise().connect(filt('lowpass', 170, 0.5)).connect(air).connect(master);
  // 船行時船頭推水
  rush = actx.createGain(); rush.gain.value = 0; noise().connect(filt('bandpass', 1300, 0.5)).connect(rush).connect(master);
  // 雨：高頻的沙沙聲，加一層打在水面上的中頻
  rainG = actx.createGain(); rainG.gain.value = 0; noise().connect(filt('highpass', 2600, 0.4)).connect(rainG); const rg2 = actx.createGain(); rg2.gain.value = 0.5; noise().connect(filt('bandpass', 900, 0.6)).connect(rg2).connect(rainG); rainG.connect(master);
}
function drip(side, dist) { // 簷滴：和畫面上那一圈漣漪同時、同一側
  const t = actx.currentTime, o = actx.createOscillator(), g = actx.createGain();
  const pan = actx.createStereoPanner ? actx.createStereoPanner() : null;
  const f = 1100 + Math.random() * 700;
  o.frequency.setValueAtTime(f, t); o.frequency.exponentialRampToValueAtTime(f * 0.55, t + 0.09);
  g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(0.1 / (1 + dist * 0.3), t + 0.006); g.gain.exponentialRampToValueAtTime(0.0001, t + 0.22);
  o.connect(g); if (pan) { pan.pan.value = side * 0.6; g.connect(pan); pan.connect(master); } else g.connect(master);
  o.start(t); o.stop(t + 0.25);
}
function bird() { // 破曉的鳥：兩三個短促下滑的音，很遠、很輕
  const t0 = actx.currentTime, pan = actx.createStereoPanner ? actx.createStereoPanner() : null, out = actx.createGain(); out.gain.value = 0.035 + Math.random() * 0.03;
  if (pan) { pan.pan.value = Math.random() * 1.6 - 0.8; out.connect(pan); pan.connect(master); } else out.connect(master);
  const base = 2600 + Math.random() * 1500, n = 2 + Math.floor(Math.random() * 3);
  for (let i = 0; i < n; i++) {
    const t = t0 + i * (0.11 + Math.random() * 0.05), o = actx.createOscillator(), g = actx.createGain();
    o.type = 'sine'; o.frequency.setValueAtTime(base * (1 + 0.12 * Math.random()), t); o.frequency.exponentialRampToValueAtTime(base * 0.72, t + 0.07);
    g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(1, t + 0.012); g.gain.exponentialRampToValueAtTime(0.0001, t + 0.09);
    o.connect(g); g.connect(out); o.start(t); o.stop(t + 0.11);
  }
}
function knock() { // 船身輕輕碰到繫船樁：一聲悶悶的木頭響
  const t = actx.currentTime, o = actx.createOscillator(), g = actx.createGain();
  o.type = 'triangle'; o.frequency.setValueAtTime(150 + Math.random() * 40, t); o.frequency.exponentialRampToValueAtTime(82, t + 0.12);
  g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(0.11, t + 0.008); g.gain.exponentialRampToValueAtTime(0.0001, t + 0.3);
  o.connect(g); g.connect(master); o.start(t); o.stop(t + 0.32);
}
function bell() { // 遠處的鐘：到預約章節時敲一下
  const t = actx.currentTime;
  for (const [f, a, dec] of [[98, 0.22, 7], [196.4, 0.12, 5.5], [293, 0.07, 4], [392.8, 0.05, 3], [541, 0.03, 2.2]]) {
    const o = actx.createOscillator(), g = actx.createGain();
    o.frequency.value = f; g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(a, t + 0.02); g.gain.exponentialRampToValueAtTime(0.0001, t + dec);
    o.connect(g); g.connect(master); o.start(t); o.stop(t + dec + 0.1);
  }
}
function setSound(on) {
  if (on && !actx) { try { buildAudio(); } catch (err) { sndBtn.hidden = true; return; } }
  if (!actx) return;
  sndOn = on;
  if (on) { actx.resume(); window.__rainSound(rainWant); }
  master.gain.cancelScheduledValues(actx.currentTime); master.gain.setTargetAtTime(on ? 0.9 : 0, actx.currentTime, 0.4);
  sndBtn.setAttribute('aria-pressed', String(on));
  sndBtn.setAttribute('aria-label', on ? '環境聲：開啟中，按下關閉' : '環境聲：關閉中，按下開啟');
}
if (canal) {
  sndBtn.addEventListener('click', () => setSound(!sndOn));
  canal.onDrip = (side, dist) => { if (sndOn && actx.state === 'running') drip(side, dist); };
  let nextBird = 3, nextKnock = 9, clock = 0;
  setInterval(() => {
    if (!sndOn) return;
    rush.gain.setTargetAtTime(Math.min(canal.speed * 0.07, 0.22), actx.currentTime, 0.35);
    clock += 0.25;
    if (actx.state === 'running' && !document.hidden) {
      if (clock > nextBird) { bird(); nextBird = clock + 3.5 + Math.random() * 9; }
      if (clock > nextKnock) { knock(); nextKnock = clock + 11 + Math.random() * 16; }
    }
    const c = (window.innerHeight - reserve.getBoundingClientRect().top) / window.innerHeight;
    if (c > 0.45 && bellArmed) { bellArmed = false; bell(); } else if (c < 0.05) bellArmed = true;
  }, 250);
  document.addEventListener('visibilitychange', () => { if (actx && sndOn) (document.hidden ? actx.suspend() : actx.resume()); });
} else sndBtn.hidden = true;

/* ---------- 光線與拆解 ---------- */
const dock = $('#dock');
if (canal && dock) {
  dock.hidden = false;
  const todBox = $('#tod'), todBtn = $('#tod-btn'), todRange = $('#tod-range'), todAuto = $('#tod-auto'), todClock = $('#tod-clock');
  const lab = $('#lab'), labBtn = $('#lab-btn'), labNote = $('#lab-note'), labWire = $('#lab-wire');
  // 時段對到鐘點：03:40 深夜 → 06:40 日出（六點十分解纜）
  const clock = (t) => { const m = Math.round(220 + t * 180); return `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`; };
  const phase = (t) => (t < 0.18 ? '深夜' : t < 0.5 ? '破曉前' : t < 0.82 ? '天色漸開' : '日出');
  let auto = true;
  const showTod = (t) => { todClock.textContent = clock(t); todRange.setAttribute('aria-valuetext', `${clock(t)}，${phase(t)}`); };
  const setAuto = (on) => { auto = on; todAuto.setAttribute('aria-pressed', String(on)); if (on) canal.setTod(null); };
  todRange.addEventListener('input', () => { setAuto(false); const t = todRange.value / 100; canal.setTod(t); showTod(t); });
  todAuto.addEventListener('click', () => { setAuto(!auto); if (!auto) canal.setTod(todRange.value / 100); });
  const open = (btn, box, on) => { box.hidden = !on; btn.setAttribute('aria-expanded', String(on)); if (box === todBox) dock.classList.toggle('tod-open', on); };
  let hinted = false, dockY = 0, dockDown = true; const tip = $('#dock-tip');
  todBtn.hidden = true;
  todBtn.addEventListener('click', () => { todBtn.classList.remove('hint'); tip.hidden = true; open(todBtn, todBox, todBox.hidden); if (!todBox.hidden) todRange.focus({ preventScroll: true }); });

  // 下雨：每秒一百多滴落進漣漪模擬；減少動態時畫面是靜止的，這顆鈕不出現
  const rainBtn = $('#rain-btn'); let raining = false;
  rainBtn.hidden = mqReduce.matches;
  mqReduce.addEventListener('change', (e) => { rainBtn.hidden = e.matches; if (e.matches) setRain(false); });
  function setRain(on) { raining = on; canal.setRain(on); rainBtn.setAttribute('aria-pressed', String(on)); rainBtn.setAttribute('aria-label', on ? '下雨：下雨中，按下停止' : '下雨：關閉中，按下開始下雨'); if (window.__rainSound) window.__rainSound(on); }
  rainBtn.addEventListener('click', () => setRain(!raining));

  const NOTES = {
    v0: '街景是 Blender Cycles 離線算好的底圖；水的波動、霧、光暈、燭火的明滅在瀏覽器裡即時算。',
    v4: '線的左邊是離線算好的那一張：沒有水波、沒有飄動的霧、沒有光暈和顆粒。右邊是成品。' + (matchMedia('(pointer: coarse)').matches ? '手指左右滑，拖那條線。' : '左右移動指標，拖那條線。'),
    v1: '每一張底圖附一張距離圖。瀏覽器把底圖照距離攤成立體的面，鏡頭一側移，前後的東西就錯開——' + (matchMedia('(pointer: coarse)').matches ? '用手指在畫面上左右滑試試。' : '左右移動指標試試。'),
    v2: '藍色是水面。倒影的扭動越靠近石岸與船身越小（橘色），到邊上剛好是零，岸上的顏色不會被扯進水裡。',
    v3: '128×512 格的高度場，每秒推進 50 步。滑過水面、簷滴、船身起伏都會在這裡落下一圈波。',
    sky: '只留天光：實拍的陰天全景，加一道破曉前的冷色光。',
    sun: '只留日出：太陽順著水路照過來，霧被照成一片逆光的金色，水面上是它的倒影。',
    lan: '只留提燈：每一盞的亮度、色溫都不同，約三成沒點。',
    win: '只留紙窗：屋裡透出來的光。四層是同一次算圖分出來的，相加就是成品，權重可以即時調。',
  };
  // 顯示卡名稱只留型號：去掉 ANGLE 的外殼、裝置代碼、Direct3D 版本那一串
  const gpuName = (g) => { let s = String(g || '—'); const m = /ANGLE \((?:[^,]+,\s*)?([^,]+)/.exec(s); if (m) s = m[1]; return s.replace(/\s*\(0x[0-9A-Fa-f]+\)?/g, '').replace(/\s+Direct3D.*$/i, '').replace(/\s*\(LLVM[^)]*\)*/g, '').replace(/\(([^()]*)$/, '$1').replace(/\s+/g, ' ').trim() || '—'; };
  const view = { view: 0, solo: null, wire: false, peek: false, px: null, split: 0.5 };
  const splitEl = $('#split');   // peek：鏡頭側移，看得出底圖是立體的
  const applyView = () => {
    view.peek = view.view === 1 || view.wire;
    canal.setView(view);
    splitEl.hidden = view.view !== 4; splitEl.style.setProperty('--split', view.split);
    for (const b of $$('[data-view]', lab)) b.setAttribute('aria-checked', String(+b.dataset.view === view.view));
    for (const b of $$('[data-solo]', lab)) b.setAttribute('aria-checked', String((b.dataset.solo || null) === view.solo));
    labNote.textContent = view.solo ? NOTES[view.solo] : NOTES['v' + view.view];
  };
  for (const b of $$('[data-view]', lab)) b.addEventListener('click', () => { view.view = +b.dataset.view; if (view.view) view.solo = null; applyView(); });
  for (const b of $$('[data-solo]', lab)) b.addEventListener('click', () => { view.solo = b.dataset.solo || null; if (view.solo) view.view = 0; applyView(); });
  labWire.addEventListener('change', () => { view.wire = labWire.checked; applyView(); });

  // 即時數據：只在面板開著的時候量
  const hud = { fps: $('#hud-fps'), ms: $('#hud-ms'), res: $('#hud-res'), draw: $('#hud-draw'), st: $('#hud-st'), tod: $('#hud-tod'), gpu: $('#hud-gpu') };
  let hudRaf = 0, hudLast = 0, hudAcc = 0, hudN = 0, hudMax = 0, hudShown = 0;
  function hudTick(now) {
    hudRaf = requestAnimationFrame(hudTick);
    const dt = now - hudLast; hudLast = now;
    if (dt > 0 && dt < 3000) { hudAcc += dt; hudN++; hudMax = Math.max(hudMax, dt); }
    if (now - hudShown < 500 || !hudN) return;
    const i = canal.info(), r = canal.renderInfo, L = canal.light, still = !i.moving;
    hud.fps.textContent = still ? '靜止' : `${Math.round(1000 * hudN / hudAcc)} fps`;
    hud.ms.textContent = still ? '—' : `${(hudAcc / hudN).toFixed(1)} ms`; hud.ms.title = `這半秒裡最慢的一幀 ${hudMax.toFixed(0)} ms`;
    hud.res.textContent = `${i.drawing[0]}×${i.drawing[1]}${i.quality ? ` 降${i.quality}級` : ''}`; hud.res.title = `像素倍率 ${i.pr}${i.quality ? `（已自動降 ${i.quality} 級）` : ''}`;
    hud.draw.textContent = `${r.calls} 次 · ${(r.triangles / 1000).toFixed(0)}k △`;
    hud.st.textContent = i.station ? `${i.set}-${i.station}${i.blend > 0.01 && i.blend < 0.99 ? ` 疊 ${Math.round(i.blend * 100)}%` : ''}` : '—';
    hud.tod.textContent = L.on ? `${clock(L.tod)} ${phase(L.tod)}` : '固定';
    hudAcc = hudN = hudMax = 0; hudShown = now;
  }
  // 加壓：畫布像素放大兩倍邊長，量這張顯示卡的餘裕；關掉面板就還原
  const stressBtn = $('#hud-stress'); let stressed = false;
  const setStress = (on) => { stressed = on; canal.stress(on ? 2 : 1); stressBtn.setAttribute('aria-pressed', String(on)); stressBtn.textContent = on ? '加壓中 ×2（再按還原）' : '畫布加壓 ×2'; };
  stressBtn.addEventListener('click', () => setStress(!stressed));
  const labMin = $('#lab-min');
  const setMin = (on) => { lab.classList.toggle('min', on); labMin.setAttribute('aria-expanded', String(!on)); labMin.setAttribute('aria-label', on ? '展開說明與即時數據' : '收合說明與即時數據'); };
  labMin.addEventListener('click', () => setMin(!lab.classList.contains('min')));
  const setLab = (on) => {
    if (on) setMin(mqNarrow.matches);
    open(labBtn, lab, on); document.documentElement.classList.toggle('lab-on', on);
    cancelAnimationFrame(hudRaf);
    if (on) { hud.gpu.textContent = gpuName(canal.gpu); hud.gpu.title = canal.gpu || ''; applyView(); hudLast = performance.now(); hudRaf = requestAnimationFrame(hudTick); }
    else { if (stressed) setStress(false); view.view = 0; view.solo = null; view.wire = false; view.peek = false; view.px = null; view.split = 0.5; labWire.checked = false; canal.setView(view); splitEl.hidden = true; }   // 關掉面板＝回到成品
  };
  labBtn.addEventListener('click', () => setLab(lab.hidden));
  // 深度／網格檢視時，指標左右移＝鏡頭側移；沒在動就自己慢慢擺
  let peekIdle = 0;
  addEventListener('pointermove', (e) => { if (view.view === 4 && !lab.hidden && !dock.contains(e.target)) { view.split = Math.min(0.96, Math.max(0.04, e.clientX / Math.max(innerWidth, 1))); canal.setView(view); splitEl.style.setProperty('--split', view.split); return; } if (!view.peek || lab.contains(e.target)) return; view.px = (e.clientX / Math.max(innerWidth, 1)) * 2 - 1; canal.setView(view); clearTimeout(peekIdle); peekIdle = setTimeout(() => { view.px = null; if (view.peek) canal.setView(view); }, 2500); }, { passive: true });
  addEventListener('keydown', (e) => { if (e.key !== 'Escape') return; if (!lab.hidden) { setLab(false); labBtn.focus(); } else if (!todBox.hidden) { open(todBtn, todBox, false); todBtn.focus(); } });
  // 自動模式下滑桿跟著實際的時段走；亮底章節蓋滿畫面時整組收起來
  setInterval(() => {
    const L = canal.light;
    for (const b of $$('[data-solo]', lab)) b.disabled = !L.on && !!b.dataset.solo;
    if (todBtn.hidden && L.on && !hinted) { hinted = true; todBtn.classList.add('hint'); tip.hidden = mqNarrow.matches; dock.classList.add('intro'); setTimeout(() => { tip.hidden = true; dock.classList.remove('intro'); }, 12000); }   // 手機上不跳提示條（會蓋到主要按鈕），改成三顆鈕先帶著字出現
    todBtn.hidden = !L.on; if (!L.on && !todBox.hidden) open(todBtn, todBox, false);
    if (auto && L.on) { todRange.value = Math.round(L.tod * 100); showTod(L.tod); }
    const sr = stay.getBoundingClientRect(), ar = access.getBoundingClientRect();
    // 亮底章節蓋滿畫面、或預約表單進到畫面裡的時候收起來（不能擋到送出鈕）；離開首幕之後只留圖示
    const overForm = reserve.getBoundingClientRect().top < window.innerHeight * 0.6;
    // 手機：離開首幕之後，往下捲時整組收起來（不壓在卡片上），往上捲一點就回來
    const y = window.scrollY, down = y > dockY + 2; if (Math.abs(y - dockY) > 2) { dockDown = down; dockY = y; }
    const tucked = mqNarrow.matches && y > window.innerHeight * 0.6 && dockDown;
    dock.classList.toggle('away', ((sr.top <= 0 && ar.bottom >= window.innerHeight) || overForm || tucked) && lab.hidden && todBox.hidden);
    dock.classList.toggle('compact', window.scrollY > window.innerHeight * 0.45);
  }, 200);
  showTod(0.35);
}

/* ---------- 進場 ---------- */
// 章節標題一行一行浮上來；同一排的卡片依序進場
for (const h of $$('.section-head h2, .reserve h2, .boat-card h2')) {
  h.innerHTML = h.innerHTML.split(/<br\s*\/?>/i).map((t, i) => `<span class="ln" style="--i:${i}">${t.trim()}</span>`).join(''); h.classList.add('lines');
}
for (const el of $$('.reveal')) el.style.setProperty('--i', [...el.parentElement.children].filter((c) => c.classList.contains('reveal')).indexOf(el));
if ('IntersectionObserver' in window && !mqReduce.matches) {
  const io = new IntersectionObserver((es) => { for (const e of es) if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); } }, { rootMargin: '0px 0px -8% 0px' });
  $$('.reveal, .lines').forEach((el) => io.observe(el));
} else $$('.reveal, .lines').forEach((el) => el.classList.add('in'));

/* ---------- 預約 ---------- */
const ROOMS = {
  funami: { name: '舟見 Funami', price: 52000, max: 2 },
  hokage: { name: '灯影 Hokage', price: 44000, max: 2 },
  ishine: { name: '石音 Ishine', price: 38000, max: 2 },
  asamoya: { name: '朝靄 Asamoya', price: 68000, max: 4 },
};
const EXTRA = 14000;
const form = $('#form'), done = $('#done'), total = $('#total');
const f = { room: $('#f-room'), date: $('#f-date'), nights: $('#f-nights'), guests: $('#f-guests'), name: $('#f-name'), mail: $('#f-mail'), note: $('#f-note') };
const yen = (n) => '¥' + n.toLocaleString('en-US');
const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;

const today = new Date();
const dflt = new Date(today); dflt.setDate(dflt.getDate() + 14);
f.date.min = iso(today); f.date.value = iso(dflt);

function quote() {
  const r = ROOMS[f.room.value], nights = +f.nights.value, guests = +f.guests.value;
  return { r, nights, guests, sum: (r.price + Math.max(0, guests - 2) * EXTRA) * nights };
}
function setErr(input, id, msg) {
  $('#' + id).textContent = msg || '';
  if (msg) input.setAttribute('aria-invalid', 'true'); else input.removeAttribute('aria-invalid');
  return !msg;
}
function checkGuests() {
  const { r, guests } = quote();
  return setErr(f.guests, 'e-guests', guests > r.max ? `「${r.name}」至多 ${r.max} 位；3 位以上請選「朝靄」。` : '');
}
function renderTotal() {
  const { r, nights, guests, sum } = quote();
  total.innerHTML = '';
  total.append(`${r.name} · ${nights} 晚 · ${guests} 位（含早晚餐）`);
  const b = document.createElement('b'); b.textContent = yen(sum); total.append(b);
}
for (const el of [f.room, f.nights, f.guests]) el.addEventListener('change', () => { checkGuests(); renderTotal(); });
renderTotal();

// 客房卡片的入口：帶著房型落到表單
for (const a of $$('[data-room]')) a.addEventListener('click', () => {
  f.room.value = a.dataset.room;
  if (!done.hidden) showForm();
  checkGuests(); renderTotal();
});

function validate() {
  const okDate = setErr(f.date, 'e-date', !f.date.value ? '請選擇入住日。' : f.date.value < f.date.min ? '入住日不能早於今天。' : '');
  const okGuests = checkGuests();
  const okName = setErr(f.name, 'e-name', f.name.value.trim() ? '' : '請填寫姓名。');
  const okMail = setErr(f.mail, 'e-mail', !f.mail.value.trim() ? '請填寫 Email。' : /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(f.mail.value.trim()) ? '' : 'Email 格式看起來不對，例如 name@example.com。');
  const first = [[okDate, f.date], [okGuests, f.guests], [okName, f.name], [okMail, f.mail]].find(([ok]) => !ok);
  if (first) first[1].focus();
  return !first;
}
for (const [el, id] of [[f.date, 'e-date'], [f.name, 'e-name'], [f.mail, 'e-mail']]) el.addEventListener('input', () => { if (el.hasAttribute('aria-invalid')) setErr(el, id, ''); });

form.addEventListener('submit', (e) => {
  e.preventDefault();
  if (!validate()) return;
  const { r, nights, guests, sum } = quote();
  const out = new Date(f.date.value + 'T00:00'); out.setDate(out.getDate() + nights);
  const rows = [
    ['編號', 'KF-' + Math.random().toString(36).slice(2, 6).toUpperCase()],
    ['房型', r.name],
    ['日期', `${f.date.value} → ${iso(out)}（${nights} 晚）`],
    ['人數', `${guests} 位`],
    ['姓名', f.name.value.trim()],
    ['Email', f.mail.value.trim()],
    ['合計', yen(sum) + '（含早晚餐）'],
  ];
  if (f.note.value.trim()) rows.push(['備註', f.note.value.trim()]);
  const dl = $('#done-list'); dl.innerHTML = '';
  for (const [k, v] of rows) {
    const d = document.createElement('div'), dt = document.createElement('dt'), dd = document.createElement('dd');
    dt.textContent = k; dd.textContent = v; d.append(dt, dd); dl.append(d);
  }
  form.hidden = true; done.hidden = false; done.focus({ preventScroll: true });
  done.scrollIntoView({ block: 'nearest', behavior: mqReduce.matches ? 'auto' : 'smooth' });
});
function showForm() { done.hidden = true; form.hidden = false; }
$('#edit').addEventListener('click', () => { showForm(); f.room.focus(); });
