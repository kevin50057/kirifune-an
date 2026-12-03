import { createCanal } from './plates.js';

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];

/* ---------- 主景 ---------- */
const mqReduce = matchMedia('(prefers-reduced-motion: reduce)');
let canvas = $('#canal');

function waitForGraphics(surface, gl, delay) {
  return new Promise(resolve => {
    let timer;
    const allowRestore = event => event.preventDefault();
    function resume() {
      clearTimeout(timer);
      surface.removeEventListener('webglcontextlost', allowRestore);
      surface.removeEventListener('webglcontextrestored', resume);
      resolve();
    }
    // Three.js removes its own listeners if its constructor cannot finish.
    surface.addEventListener('webglcontextlost', allowRestore);
    surface.addEventListener('webglcontextrestored', resume);
    if (!gl.isContextLost()) resume();
    else if (delay !== undefined) timer = setTimeout(resume, delay);
  });
}

async function startCanal() {
  const retryDelays = [700, 2200];
  for (let attempt = 0; ; attempt++) {
    const scene = createCanal(canvas, {
      reducedMotion: mqReduce.matches,
      onReady() {
        document.documentElement.classList.remove('no-gl');
        canvas.classList.add('ready');
        $('#dock').hidden = false;
      },
      onFail: () => document.documentElement.classList.add('no-gl'),
    });
    if (scene) return scene;
    document.documentElement.classList.add('no-gl');
    const gl = canvas.getContext('webgl2');
    if (!gl?.isContextLost()) return null;
    // A context can disappear while Three.js is querying its capabilities.
    // After two timed retries, wait for the driver to signal restoration.
    await waitForGraphics(canvas, gl, retryDelays[attempt]);
    const fresh = canvas.cloneNode(false);
    canvas.replaceWith(fresh);
    canvas = fresh;
  }
}

const canal = await startCanal();
window.__canal = canal;
if (canal && typeof HTMLDialogElement !== 'undefined') {
  const visit = $('#room-visit');
  let lastPoint=null,opener=null,entryY=0;
  const nearby=new Set(),prepared=new Set();
  let warmPending=false;
  function scheduleWarm(){
    if(warmPending||opener||!nearby.size)return;
    warmPending=true;
    const run=()=>{
      warmPending=false;
      if(opener||!nearby.size)return;
      const center=innerHeight/2;
      let next=null,best=Infinity;
      for(const item of nearby){
        const rect=item.getBoundingClientRect();
        const distance=Math.abs(rect.top+rect.height/2-center);
        if(distance<best){next=item;best=distance;}
      }
      nearby.delete(next);prepared.add(next);nearRooms.unobserve(next);
      canal.prepareRoom(next.dataset.roomScene);
      if(nearby.size)setTimeout(scheduleWarm,120);
    };
    if(window.requestIdleCallback)requestIdleCallback(run,{timeout:500});
    else setTimeout(run,32);
  }
  const nearRooms=new IntersectionObserver(entries=>{
    for(const entry of entries){
      if(entry.isIntersecting&&!prepared.has(entry.target))nearby.add(entry.target);
      else nearby.delete(entry.target);
    }
    scheduleWarm();
  },{rootMargin:'32% 0px'});
  const roomSection=new IntersectionObserver(([entry])=>canal.setRoomSectionVisible(entry.isIntersecting));
  roomSection.observe($('#rooms'));
  for (const element of document.querySelectorAll('[data-room-scene]')) {
    nearRooms.observe(element);
    const button=document.createElement('button');
    button.type='button'; button.className='visit-room';
    button.textContent='靠岸入房'; button.setAttribute('aria-label','靠岸進入'+element.dataset.roomTitle);
    button.setAttribute('aria-haspopup','dialog');
    if(matchMedia('(pointer:coarse)').matches){
      const hint=document.createElement('small');hint.className='room-touch-hint';hint.textContent='拖曳環顧，按住箭頭走動';
      button.append(hint);
    }
    element.after(button);
    let touchOrigin=null;
    button.addEventListener('pointerdown',()=>{touchOrigin=scrollY;button.focus({preventScroll:true});});
    button.addEventListener('pointercancel',()=>{touchOrigin=null;});
    button.addEventListener('click', () => {
      if(opener)return;
      opener=button;entryY=touchOrigin??scrollY;touchOrigin=null;
      canal.beginBoarding();
      $('#visit-name').textContent=element.dataset.roomTitle;
      lastPoint=null;
      visit.dataset.room=element.dataset.roomScene;
      visit.classList.toggle('arrived',mqReduce.matches);
      visit.classList.toggle('repeat-visit',hasArrived);
      visit.showModal();
      document.body.classList.add('boarding','visiting-room');
      document.dispatchEvent(new Event('roomvisit'));
      canal.enterRoom(visit.dataset.room,visit.dataset.animate==='true');
    });
  }
  visit.addEventListener('wheel',e=>e.preventDefault(),{passive:false});
  const aim=(dx,dy)=>{
    canal.aimRoom(-dx,dy);
  };
  visit.addEventListener('pointerdown', e=>{
    if(e.target.closest('button') || lastPoint) return;
    lastPoint=[e.clientX,e.clientY,e.pointerId];visit.setPointerCapture(e.pointerId);
  });
  visit.addEventListener('pointermove',e=>{
    if (!lastPoint || lastPoint[2]!==e.pointerId) return;
    aim((lastPoint[0]-e.clientX)/155,(e.clientY-lastPoint[1])/180);
    lastPoint=[e.clientX,e.clientY,e.pointerId];
  });
  const endLook=e=>{
    if(lastPoint?.[2]!==e.pointerId)return;
    lastPoint=null;
    if(visit.hasPointerCapture(e.pointerId))visit.releasePointerCapture(e.pointerId);
  };
  for(const type of ['pointerup','pointercancel','lostpointercapture'])visit.addEventListener(type,endLook);
  canvas.addEventListener('webglcontextlost',()=>{if(visit.open)closeVisit();});
  let hasArrived=false;
  const keys=new Set();
  let walking=0,previous=0;
  function stop(){keys.clear();cancelAnimationFrame(walking);walking=0;}
  let leaving=false;
  function depart(){if(leaving)return;leaving=true;hasArrived ||= visit.classList.contains('arrived');visit.classList.remove('arrived');stop();canal.departRoom(()=>canal.turnToCanal().then(closeVisit));}
  function move(length){
    const f=Number(keys.has('w'))-Number(keys.has('s')),s=Number(keys.has('d'))-Number(keys.has('a'));
    const norm=Math.hypot(f,s)||1;
    if(canal.walkRoom(f*length/norm,s*length/norm))depart();
  }
  function advance(now){
    walking=0;if(!keys.size||!visit.open||document.hidden)return;
    move(Math.min(.05,(now-previous)/1000)*1.55);previous=now;
    if(keys.size)walking=requestAnimationFrame(advance);
  }
  function press(key){keys.add(key);if(!walking){previous=performance.now();move(.055);walking=requestAnimationFrame(advance);}}
  const backButton=visit.querySelector('form button');
  let backTouch=null;
  backButton.addEventListener('touchstart',e=>{
    const t=e.changedTouches[0];backTouch=[t.identifier,t.clientX,t.clientY];
  },{passive:true});
  backButton.addEventListener('touchcancel',()=>{backTouch=null;});
  backButton.addEventListener('touchend',e=>{
    const t=e.changedTouches[0];
    if(backTouch && t.identifier===backTouch[0] && Math.hypot(t.clientX-backTouch[1],t.clientY-backTouch[2])<12){
      e.preventDefault();depart();
    }
    backTouch=null;
  },{passive:false});
  visit.querySelector('form').addEventListener('submit',e=>{e.preventDefault();depart();});
  visit.addEventListener('cancel',e=>{e.preventDefault();depart();});
  window.addEventListener('blur',stop);document.addEventListener('visibilitychange',stop);
  for(const btn of visit.querySelectorAll('[data-walk]')){
    btn.addEventListener('pointerdown',e=>{btn.setPointerCapture(e.pointerId);press(btn.dataset.walk);});
    btn.addEventListener('lostpointercapture',()=>keys.delete(btn.dataset.walk));
    btn.addEventListener('click',e=>{if(e.detail===0){keys.add(btn.dataset.walk);move(.22);keys.delete(btn.dataset.walk);}});
  }
  visit.addEventListener('keyup',e=>keys.delete(e.key.toLowerCase()));
  visit.addEventListener('keydown', e=>{
    const key=e.key.toLowerCase();
    if(['pageup','pagedown','home','end'].includes(key)||(key===' '&&!e.target.closest('button'))){
      e.preventDefault();return;
    }
    if(['w','a','s','d'].includes(key)){e.preventDefault();if(!e.repeat)press(key);return;}
    const step={ArrowLeft:[-.2,0],ArrowRight:[.2,0],ArrowUp:[0,.2],ArrowDown:[0,-.2]}[e.key];
    if(step){e.preventDefault();aim(...step);}
  });
  function closeVisit(){
    if(!visit.open)return;
    visit.close();
    restoreCard();
  }
  function restoreCard(){
    if(!opener||visit.open)return;
    stop();leaving=false;canal.leaveRoom();document.body.classList.remove('visiting-room');
    document.body.classList.add('back-at-berth');
    opener?.focus({preventScroll:true});
    window.scrollTo({top:entryY,behavior:'instant'});
    opener=null;scheduleWarm();
    requestAnimationFrame(()=>{if(opener)return;document.body.classList.remove('boarding');
      setTimeout(()=>document.body.classList.remove('back-at-berth'),180);});
    document.dispatchEvent(new Event('roomvisit'));
  }
  visit.addEventListener('close',restoreCard);
}

const dock = $('#dock'), lab = $('#lab'), todBox = $('#tod');
const dockAnchor = dock.nextElementSibling, reserveTools = $('#reserve-tools');
function placeDock(inReserve) {
  const parent = inReserve ? reserveTools : dockAnchor.parentElement;
  if (dock.parentElement === parent) return;
  const next = inReserve ? null : dockAnchor;
  if (typeof parent.moveBefore === 'function') parent.moveBefore(dock, next);
  else {
    const focus = dock.contains(document.activeElement) ? document.activeElement : null;
    parent.insertBefore(dock, next);
    focus?.focus({ preventScroll: true });
  }
}
const journey = $('#journey'), stay = $('#stay'), access = $('#access'), reserve = $('#reserve');
let ticking = false;
function onScroll() {
  ticking = false;
  const vh = window.innerHeight, y = window.scrollY;
  if (!canal) return;
  const rr = journey.getBoundingClientRect(), sr = stay.getBoundingClientRect(), ar = access.getBoundingClientRect(), vr = reserve.getBoundingClientRect();   // 水路這一段：緣起→客房→晨舟→料理
  canal.setProgress({
    a: y / (vh * 0.9),
    b: (vh - rr.top) / (rr.height + vh),
    c: (vh - vr.top) / vh,
  });
  // Keep a panel opened over the canal within reach as the form enters the screen.
  // Reparenting its focused button into the form can scroll past the current camera.
  const readingOnCanal = dock.parentElement !== reserveTools && (!lab.hidden || !todBox.hidden);
  // The empty slot has display:none. Its preceding note remains measurable on both sides of the move.
  const inlineControlsInReach = vr.top < vh && reserveTools.previousElementSibling.getBoundingClientRect().bottom <= vh - 60;
  placeDock(inlineControlsInReach && !readingOnCanal);
  const covered = photoDialog?.open || (sr.top <= 0 && ar.bottom >= vh && lab.hidden && todBox.hidden);
  canal.setCovered(covered);
  dock.inert = covered;
  // 手機上，客房卡片捲到右下角按鈕的位置時先把按鈕收起來：不壓住卡片上的價格與按鈕
  const roomsEl = document.querySelector('#rooms'), ro = roomsEl ? roomsEl.getBoundingClientRect() : null;
  const overCards = innerWidth <= 760 && ro && ro.top < vh - 150 && ro.bottom > vh - 30 && lab.hidden && todBox.hidden && dock.parentElement !== reserveTools;
  dock.classList.toggle('away', covered || !!overCards);
  dock.classList.toggle('compact', scrollY > vh * 0.6 && lab.hidden && todBox.hidden && dock.parentElement !== reserveTools);   // 離開首幕後縮成圓鈕，不壓住卡片上的字
}
const photoDialog = $('#boat-photos');
const requestScroll = () => { if (!ticking) { ticking = true; requestAnimationFrame(onScroll); } };
const panelLayout = new MutationObserver(requestScroll);
for (const panel of [lab, todBox]) panelLayout.observe(panel, { attributes: true, attributeFilter: ['hidden'] });
if (photoDialog) new MutationObserver(requestScroll).observe(photoDialog, { attributes: true, attributeFilter: ['open'] });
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
let actx = null, master = null, rush = null, sndOn = false, bellArmed = true;
let soundSleepTimer;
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
  clearTimeout(soundSleepTimer);
  sndOn = on;
  const now = actx.currentTime, gain = master.gain;
  if (gain.cancelAndHoldAtTime) gain.cancelAndHoldAtTime(now);
  else {
    const level = gain.value;
    gain.cancelScheduledValues(now);
    gain.setValueAtTime(level, now);
  }
  if (on) {
    if (actx.state !== 'running') gain.setValueAtTime(0, now);
    actx.resume();
    gain.setTargetAtTime(0.9, now, 0.4);
  } else {
    gain.linearRampToValueAtTime(0, now + 0.35);
    soundSleepTimer = setTimeout(() => { if (!sndOn) actx.suspend(); }, 400);
  }
  sndBtn.setAttribute('aria-pressed', String(on));
  sndBtn.setAttribute('aria-label', on ? '環境聲：開啟中，按下關閉' : '環境聲：關閉中，按下開啟');
}
if (canal) {
  sndBtn.addEventListener('click', () => setSound(!sndOn));
  sndBtn.disabled = false;
  canal.onDrip = (side, dist) => { if (sndOn && actx.state === 'running') drip(side, dist); };
  let nextBird = 3, nextKnock = 9, clock = 0;
  setInterval(() => {
    if (!sndOn || document.hidden || actx.state !== 'running') return;
    rush.gain.setTargetAtTime(Math.min(canal.speed * 0.07, 0.22), actx.currentTime, 0.35);
    clock += 0.25;
    if (clock > nextBird) { bird(); nextBird = clock + 3.5 + Math.random() * 9; }
    if (clock > nextKnock) { knock(); nextKnock = clock + 11 + Math.random() * 16; }
    const c = (window.innerHeight - reserve.getBoundingClientRect().top) / window.innerHeight;
    if (c > 0.45 && bellArmed) { bellArmed = false; bell(); } else if (c < 0.05) bellArmed = true;
  }, 250);
  document.addEventListener('visibilitychange', () => {
    if (!actx) return;
    if (document.hidden) actx.suspend();
    else if (sndOn) actx.resume();
  });
} else sndBtn.hidden = true;

/* ---------- 光線與拆解 ---------- */
if (canal && dock) {
  const sceneToggle = dock.querySelector('.scene-toggle');
  function showSceneTools(open) {
    if (!open) {
      if (!lab.hidden) setLab(false);
      if (!todBox.hidden) closeTimeControl();
    }
    sceneToggle.setAttribute('aria-expanded', String(open));
    dock.classList.toggle('scene-open', open);
  }
  const closeTimeControl = () => open(todBtn, todBox, false);
  sceneToggle.addEventListener('click', () => showSceneTools(!dock.classList.contains('scene-open')));
  dock.addEventListener('keydown', event => {
    if (event.key === 'Escape' && dock.classList.contains('scene-open') && lab.hidden && todBox.hidden) {
      showSceneTools(false);
      sceneToggle.focus();
    }
  });
  document.addEventListener('pointerdown', event => {
    if (!dock.contains(event.target) && dock.classList.contains('scene-open')) showSceneTools(false);
  });

  const todBtn = $('#tod-btn'), todRange = $('#tod-range'), todAuto = $('#tod-auto'), todClock = $('#tod-clock');
  const labBtn = $('#lab-btn'), labNote = $('#lab-note'), labWire = $('#lab-wire');
  // 時段對到鐘點：03:40 深夜 → 06:40 日出（六點十分解纜）
  const clock = (t) => { const m = Math.round(220 + t * 180); return `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`; };
  const phase = (t) => (t < 0.18 ? '深夜' : t < 0.5 ? '破曉前' : t < 0.82 ? '天色漸開' : '日出');
  let auto = true;
  const showTod = (t) => {
    const time = clock(t), label = `${time}，${phase(t)}`;
    if (todClock.textContent !== time) todClock.textContent = time;
    if (todRange.getAttribute('aria-valuetext') !== label) todRange.setAttribute('aria-valuetext', label);
  };
  const setAuto = (on) => { auto = on; todAuto.setAttribute('aria-pressed', String(on)); if (on) canal.setTod(null); };
  todRange.addEventListener('input', () => { setAuto(false); const t = todRange.value / 100; canal.setTod(t); showTod(t); });
  todAuto.addEventListener('click', () => { setAuto(!auto); if (!auto) canal.setTod(todRange.value / 100); });
  const open = (btn, box, on) => {
    box.hidden = !on;
    btn.setAttribute('aria-expanded', String(on));
    document.documentElement.classList.toggle('light-on', !todBox.hidden);
    requestScroll();
  };
  todBtn.addEventListener('click', () => { canal.warmSun?.(); if (!lab.hidden) setLab(false); open(todBtn, todBox, todBox.hidden); if (!todBox.hidden) todRange.focus({ preventScroll: true }); });

  const NOTES = {
    v0: '街景是 Blender Cycles 離線算好的底圖；水的波動、霧、光暈、燭火的明滅在瀏覽器裡即時算。',
    v1: '每一張底圖附一張距離圖。瀏覽器把底圖照距離攤成立體的面，鏡頭一側移，前後的東西就錯開——左右移動指標試試。',
    v2: '藍色是水面。倒影的扭動越靠近石岸與船身越小（橘色），到邊上剛好是零，岸上的顏色不會被扯進水裡。',
    v4: '分割線左邊是離線算好的那張底圖，右邊是瀏覽器加上水波、霧與打光之後的成品。左右移動指標可以拖動分割線。',
    v3: '128×512 格的高度場，每秒推進 50 步。滑過水面可以造波。簷滴和船身起伏也會帶動水面，波遇到繫船樁會反射。',
    sky: '只留天光：實拍的陰天全景，加一道破曉前的冷色光。',
    sun: '只留日出：很低的太陽從水路遠端照過來，先亮的是右岸的二樓和屋頂。',
    lan: '只留提燈：每一盞的亮度、色溫都不同，約三成沒點。',
    win: '只留紙窗：屋裡透出來的光。四層是同一次算圖分出來的，相加就是成品，權重可以即時調。',
  };
  const shift = $('#lab-shift');
  const view = { view: 0, solo: null, wire: false, peek: false, px: null, shiftMeters: null, split: 0.5 };
  const splitEl = $('#split');
  // 放天燈：把時間拉回深夜，天燈一盞盞升起來，螢火蟲也出來
  const skyBtn = $('#sky-btn'); let skyOn = false;
  function setSky(on) {
    skyOn = on; canal.setLanterns(on); skyBtn.setAttribute('aria-pressed', String(on));
    skyBtn.setAttribute('aria-label', on ? '天燈：已放起，按下收起並回到清晨' : '放天燈：回到深夜，看天燈升空');
    skyBtn.querySelector('span').textContent = on ? '回到清晨' : '放天燈';
    if (on) { setAuto(false); canal.setTod(0.07); todRange.value = 7; showTod(0.07); } else setAuto(true);
  }
  skyBtn.addEventListener('click', () => setSky(!skyOn));
  const stressBtn = $('#hud-stress'); let stressed = false;
  const setStress = (on) => { stressed = on; canal.stress(on ? 2 : 1); stressBtn.setAttribute('aria-pressed', String(on)); stressBtn.textContent = on ? '加壓中 ×2（再按還原）' : '畫布加壓 ×2'; };
  stressBtn.addEventListener('click', () => setStress(!stressed));
  const applyView = () => {
    view.peek = view.view === 1 || view.wire;
    canal.setView({ ...view, inspecting: true });
    splitEl.hidden = view.view !== 4; splitEl.style.setProperty('--split', view.split);
    for (const b of $$('[data-view]', lab)) b.setAttribute('aria-checked', String(+b.dataset.view === view.view));
    for (const b of $$('[data-solo]', lab)) b.setAttribute('aria-checked', String((b.dataset.solo || null) === view.solo));
    for (const b of $$('[role="radio"]', lab)) b.tabIndex = b.getAttribute('aria-checked') === 'true' ? 0 : -1;
    labNote.textContent = view.solo ? NOTES[view.solo] : NOTES['v' + view.view];
  };
  for (const group of $$('[role="radiogroup"]', lab)) {
    group.addEventListener('keydown', (e) => {
      const buttons = $$('[role="radio"]:not(:disabled)', group);
      const index = buttons.indexOf(e.target);
      if (index < 0) return;
      let next;
      if (e.key === 'ArrowRight' || e.key === 'ArrowDown') next = (index + 1) % buttons.length;
      else if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') next = (index + buttons.length - 1) % buttons.length;
      else if (e.key === 'Home') next = 0;
      else if (e.key === 'End') next = buttons.length - 1;
      else return;
      e.preventDefault();
      buttons[next].focus();
      buttons[next].click();
    });
  }
  for (const b of $$('[data-view]', lab)) b.addEventListener('click', () => { view.view = +b.dataset.view; if (view.view) view.solo = null; applyView(); });
  for (const b of $$('[data-solo]', lab)) b.addEventListener('click', () => { view.solo = b.dataset.solo || null; if (view.solo) view.view = 0; applyView(); });
  labWire.addEventListener('change', () => { view.wire = labWire.checked; applyView(); });
  shift.addEventListener('click', () => {
    const right = !view.shiftMeters;
    view.shiftMeters = right ? 0.12 : 0;
    shift.setAttribute('aria-pressed', String(right));
    shift.textContent = right ? '回到原機位' : '鏡頭右移 12 cm';
    applyView();
  });

  // 即時數據：只在面板開著的時候量
  const hud = { fps: $('#hud-fps'), ms: $('#hud-ms'), res: $('#hud-res'), draw: $('#hud-draw'), st: $('#hud-st'), tod: $('#hud-tod'), gpu: $('#hud-gpu') };
  const hudBox = $('#hud');
  let hudShown = -Infinity;
  function updateReadout(element, value, title) {
    if (element.textContent !== value) element.textContent = value;
    if (title !== undefined && element.title !== title) element.title = title;
  }
  function refreshHud(now) {
    if (lab.hidden || (hudBox.hidden && !view.shiftMeters) || now - hudShown < 500) return;
    hudShown = now;
    const i = canal.info();
    if (view.shiftMeters) {
      const label = i.rightPending ? '載入中 · 取消' : '回到原機位';
      if (shift.textContent !== label) shift.textContent = label;
    }
    if (hudBox.hidden) return;
    const timing = canal.frameTimes, r = canal.renderInfo, L = canal.light;
    updateReadout(hud.fps, !i.moving ? '靜止' : timing ? `${Math.round(timing.fps)} fps` : '—');
    updateReadout(hud.ms, timing ? `${timing.p95.toFixed(1)} ms` : '—',
      timing ? `最近 ${timing.count} 個畫格間隔的第 95 百分位數` : '連續顯示 20 幀後開始讀值');
    updateReadout(hud.res, `${i.drawing[0]}×${i.drawing[1]}`, `像素倍率 ${i.pr}${i.quality ? `（已自動降 ${i.quality} 級）` : ''}`);
    updateReadout(hud.draw, `${r.calls} 次 · ${(r.triangles / 1000).toFixed(0)}k △`);
    const between = i.nextStation && i.blend > 0.01 && i.blend < 0.99;
    let station = between ? `${i.set}-${i.station} → ${i.nextStation} · ${Math.round(i.blend * 100)}%` : i.displayStation ? `${i.set}-${i.displayStation}` : '—';
    if (i.rightMixed) station += ' · 右機位與深度投影';
    else if (i.rightCamera) station += ' · 右機位';
    updateReadout(hud.st, station);
    if (view.shiftMeters && view.view === 0 && !view.solo && !view.wire) {
      const note = i.rightPending
        ? '正在載入右機位，畫面暫時停在原機位。'
        : i.rightMixed
        ? '攝影機向右移了 12 公分。這段過渡同時使用右機位算圖與原機位的深度投影。'
        : i.rightCamera
        ? '攝影機向右移了 12 公分。這個角度也有獨立算圖，能看見原機位被遮住的景物。'
        : '攝影機向右移了 12 公分。此刻的畫面由原機位的深度網格投影。';
      if (labNote.textContent !== note) labNote.textContent = note;
    }
    const group = lab.querySelector('[data-solo][aria-checked="true"]');
    const lightLabel = L.solo && L.on && group ? group.textContent + (L.resolution === 'preview' ? ' · 預覽' : ' · 單光層')
      : L.on ? `${clock(L.tod)} ${phase(L.tod)}` : '固定';
    updateReadout(hud.tod, lightLabel);
  }
  const setLab = (on) => {
    open(labBtn, lab, on); document.documentElement.classList.toggle('lab-on', on);
    canal.trackFrameTimes(on && !hudBox.hidden);
    if (on) { hud.gpu.textContent = canal.gpu || '—'; hud.gpu.title = hud.gpu.textContent; open(todBtn, todBox, false); applyView();
      lab.querySelector('[data-view][aria-checked="true"]').focus({ preventScroll: true });
      hudShown = -Infinity; refreshHud(performance.now()); }
    else {
      if (stressed) setStress(false);
      Object.assign(view, { view: 0, solo: null, wire: false, peek: false, px: null, shiftMeters: null, split: 0.5 }); splitEl.hidden = true;
      labWire.checked = false;
      shift.setAttribute('aria-pressed', 'false');
      shift.textContent = '鏡頭右移 12 cm';
      canal.setView(view);
    }
  };
  const detailsBtn = $('#lab-details');
  function setDetails(expand) {
    labNote.hidden = !expand;
    hudBox.hidden = !expand;
    canal.trackFrameTimes(expand && !lab.hidden);
    detailsBtn.setAttribute('aria-expanded', String(expand));
    detailsBtn.textContent = expand ? '收合解說' : '展開解說';
    if (expand) { hudShown = -Infinity; refreshHud(performance.now()); }
  }
  setDetails(!matchMedia('(max-width: 760px) and (orientation: portrait)').matches);
  detailsBtn.addEventListener('click', () => setDetails(labNote.hidden));
  labBtn.addEventListener('click', () => setLab(lab.hidden));
  canvas.addEventListener('webglcontextlost', () => {
    if (!lab.hidden) setLab(false);
    open(todBtn, todBox, false);
    dock.hidden = true;
  });
  // 深度／網格檢視時，指標左右移＝鏡頭側移；沒在動就自己慢慢擺
  let peekIdle = 0;
  addEventListener('pointermove', (e) => {
    if (view.view === 4 && !lab.hidden && !dock.contains(e.target)) { view.split = Math.min(0.96, Math.max(0.04, e.clientX / Math.max(innerWidth, 1))); canal.setView({ ...view, inspecting: true }); splitEl.style.setProperty('--split', view.split); return; }
    if (!view.peek || view.shiftMeters !== null || lab.contains(e.target)) return;
    view.px = (e.clientX / Math.max(innerWidth, 1)) * 2 - 1;
    canal.setView({ ...view, inspecting: true });
    clearTimeout(peekIdle);
    peekIdle = setTimeout(() => {
      view.px = null;
      if (view.peek && view.shiftMeters === null) canal.setView({ ...view, inspecting: true });
    }, 2500);
  }, { passive: true });
  addEventListener('keydown', (e) => { if (e.key !== 'Escape') return; if (!lab.hidden) { setLab(false); labBtn.focus(); } else if (!todBox.hidden) { open(todBtn, todBox, false); todBtn.focus(); } });
  // 自動模式下滑桿跟著實際的時段走；亮底章節蓋滿畫面時整組收起來
  const soloButtons = $$('[data-solo]', lab);
  setInterval(() => {
    const L = canal.light;
    for (const b of soloButtons) {
      const disabled = !L.on && !!b.dataset.solo;
      if (b.disabled !== disabled) b.disabled = disabled;
    }
    if (view.solo && !lab.hidden) {
      const note = L.on ? NOTES[view.solo] : L.available ? '光層載入中，目前顯示街景。' : '這個鏡位只有合成街景。';
      if (labNote.textContent !== note) labNote.textContent = note;
    }
    if (todBtn.hidden !== !L.available) todBtn.hidden = !L.available;
    if (!L.available && !todBox.hidden) open(todBtn, todBox, false);
    if (auto && L.on) {
      const value = Math.round(L.tod * 100);
      if (todRange.valueAsNumber !== value) todRange.value = value;
      showTod(L.tod);
    }
    refreshHud(performance.now());
  }, 200);
  showTod(0.35);
}
