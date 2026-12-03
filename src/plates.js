// 晨霧石渠：離線算好的底圖 + 即時水面
// - 街景是 Blender Cycles 的完整算圖（掃描材質、體積霧、景深），沿水路每隔一段存一張「站」
// - 每一站附一張距離圖：底圖在這裡攤成有深度的面，站與站之間有視差；水面存的是倒影的距離，倒影跟著岸上的東西走
// - 水面的漣漪是即時的：流動場固定 128×512 格（與畫面解析度無關），以固定步長推進，拿來扭動底圖裡的倒影
// - probe() 以 8×8 縮減讀回檢查水面是否連續（有限值、相鄰落差）
import { createRoomBays } from './room-bays.js';
import * as THREE from '../vendor/three.module.min.js';

const INK = '#0c0e16';
const SIM_W = 128, SIM_H = 512;
const DOMAIN = { x0: -2.5, z0: -23, w: 5, l: 28 }; // 模擬涵蓋的水域（世界座標）
const SIM_STEP = 1 / 50;
const CANAL_HALF = 2.5;
const NEAR_Q = 0.3, FAR = 260;

function mulberry(seed) {
  let a = seed >>> 0;
  return () => { a |= 0; a = (a + 0x6d2b79f5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}
const clamp01 = (x) => Math.min(1, Math.max(0, x));
const lerp = (a, b, t) => a + (b - a) * t;
const smooth = (t) => t * t * (3 - 2 * t);

// Distance to the actual submerged hull in the simulation's world-space grid.
// R fades over 1.2 m of water, GB give the outward direction and A marks solid cells.
function hullField(boat) {
  const pixels = new Uint8Array(SIM_W * SIM_H * 4);
  if (boat?.waterline?.length > 1) {
    const [bx, , bz] = boat.bow, [sx, , sz] = boat.stern;
    const span = Math.hypot(sx - bx, sz - bz);
    const ax = (sx - bx) / span, az = (sz - bz) / span;
    const world = ([z, radius], side) => [
      (bx + sx) / 2 + ax * z + az * radius * side,
      (bz + sz) / 2 + az * z - ax * radius * side,
    ];
    const points = boat.waterline.map(p => world(p, 1)).concat(
      boat.waterline.slice(1, -1).reverse().map(p => world(p, -1)));
    const reach = 1.2;
    const xs = points.map(p => p[0]), zs = points.map(p => p[1]);
    const minX = Math.min(...xs) - reach, maxX = Math.max(...xs) + reach;
    const minZ = Math.min(...zs) - reach, maxZ = Math.max(...zs) + reach;
    for (let row = 0; row < SIM_H; row++) {
      const z = DOMAIN.z0 + (row + 0.5) * DOMAIN.l / SIM_H;
      if (z < minZ || z > maxZ) continue;
      for (let col = 0; col < SIM_W; col++) {
        const x = DOMAIN.x0 + (col + 0.5) * DOMAIN.w / SIM_W;
        if (x < minX || x > maxX) continue;
        let inside = false, best = Infinity, nx = 0, nz = 0;
        for (let i = 0; i < points.length; i++) {
          const [x0, z0] = points[i], [x1, z1] = points[(i + 1) % points.length];
          const dx = x1 - x0, dz = z1 - z0;
          if ((z0 > z) !== (z1 > z) && x < x0 + dx * (z - z0) / dz) inside = !inside;
          const t = clamp01(((x - x0) * dx + (z - z0) * dz) / (dx * dx + dz * dz));
          const rx = x - x0 - t * dx, rz = z - z0 - t * dz, d2 = rx * rx + rz * rz;
          if (d2 < best) { best = d2; nx = rx; nz = rz; }
        }
        const distance = Math.sqrt(best), k = (row * SIM_W + col) * 4;
        if (distance >= reach) continue;
        const sign = (inside ? -1 : 1) / Math.max(distance, 1e-6);
        pixels[k] = Math.round(255 * (1 - distance / reach));
        pixels[k + 1] = Math.round(127.5 * (1 + nx * sign));
        pixels[k + 2] = Math.round(127.5 * (1 + nz * sign));
        pixels[k + 3] = inside ? 255 : 0;
      }
    }
  }
  // A post reflects incoming waves but adds no rolling-boat impulse (RGB).
  const dx = DOMAIN.w / SIM_W, dz = DOMAIN.l / SIM_H;
  for (const { x, z, radius } of boat?.mooringPosts || []) {
    const col = (x - DOMAIN.x0) / dx - 0.5, row = (z - DOMAIN.z0) / dz - 0.5;
    const lastRow = Math.min(SIM_H - 1, Math.floor(row + radius / dz));
    const lastCol = Math.min(SIM_W - 1, Math.floor(col + radius / dx));
    for (let j = Math.max(0, Math.ceil(row - radius / dz)); j <= lastRow; j++) {
      for (let i = Math.max(0, Math.ceil(col - radius / dx)); i <= lastCol; i++) {
        if (Math.hypot((i - col) * dx, (j - row) * dz) <= radius) pixels[(j * SIM_W + i) * 4 + 3] = 255;
      }
    }
  }
  const field = new THREE.DataTexture(pixels, SIM_W, SIM_H);
  field.minFilter = field.magFilter = THREE.LinearFilter;
  field.needsUpdate = true;
  return field;
}

const FS_TRI = /* glsl */`varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }`;

const SIM_FRAG = /* glsl */`
precision highp float;
uniform sampler2D tPrev, tHull; uniform vec2 uTexel, uWorld, uCrossHull; uniform float uTick; uniform vec4 uDrops[4];
varying vec2 vUv;
void main(){
  vec4 c = texture2D(tPrev, vUv);
  vec4 hull = texture2D(tHull, vUv);
  if (hull.a > 0.5) { gl_FragColor = vec4(0., 0., 1., 1.); return; }
  vec4 l = texture2D(tPrev, vUv - vec2(uTexel.x, 0.0));
  vec4 r = texture2D(tPrev, vUv + vec2(uTexel.x, 0.0));
  vec4 d = texture2D(tPrev, vUv - vec2(0.0, uTexel.y));
  vec4 u = texture2D(tPrev, vUv + vec2(0.0, uTexel.y));
  // Zero normal flow at wood. The opposite faces displace water out of phase as the boat rolls.
  float h = 0.5 * (mix(l.r,c.r,l.b) + mix(r.r,c.r,r.b) + mix(d.r,c.r,d.b) + mix(u.r,c.r,u.b)) - c.g;
  h *= 0.9925;
  vec2 normal = hull.gb * 2.0 - 1.0;
  float roll = sin(1.7 * uTick) + 0.28 * sin(2.53 * uTick + 0.63 * vUv.y * uWorld.y);
  h += 0.0011 * roll * dot(normal, uCrossHull) * smoothstep(0.88, 0.98, hull.r);
  // 兩端吸收，避免在模擬邊界反彈出接縫
  float edge = smoothstep(0.0, 0.07, vUv.y) * (1.0 - smoothstep(0.93, 1.0, vUv.y));
  h *= mix(0.86, 1.0, edge);
  for (int i = 0; i < 4; i++) {
    vec2 dd = (vUv - uDrops[i].xy) * uWorld;
    float rr = max(uDrops[i].z, 0.001);
    h += uDrops[i].w * exp(-dot(dd, dd) / (rr * rr));
  }
  gl_FragColor = vec4(clamp(h, -2.0, 2.0), c.r, 0.0, 1.0);
}`;

// 8×8 縮減：每格掃 16×64 個模擬格，回報最大高度、最大相鄰落差與非有限值
const PROBE_FRAG = /* glsl */`
precision highp float;
uniform sampler2D tSim; uniform vec2 uTexel;
varying vec2 vUv;
void main(){
  vec2 base = floor(vUv * 8.0) / 8.0;
  float mh = 0.0, ms = 0.0, bad = 0.0;
  for (int j = 0; j < 64; j++) {
    for (int i = 0; i < 16; i++) {
      vec2 p = base + (vec2(float(i), float(j)) + 0.5) * uTexel;
      float h = texture2D(tSim, p).r;
      float hx = texture2D(tSim, p + vec2(uTexel.x, 0.0)).r;
      float hy = texture2D(tSim, p + vec2(0.0, uTexel.y)).r;
      if (!(abs(h) < 1.9)) bad = 1.0;
      mh = max(mh, abs(h));
      ms = max(ms, max(abs(hx - h), abs(hy - h)));
    }
  }
  gl_FragColor = vec4(clamp(mh, 0.0, 1.0), clamp(ms * 2.0, 0.0, 1.0), bad, 1.0);
}`;

const GRAIN_GLSL = /* glsl */`
float h21(vec2 p){ vec3 q = fract(vec3(p.xyx) * 0.1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
vec3 finish(vec3 c, vec2 suv, float aspect, float seed){
  vec2 q = suv - vec2(0.5, 0.56); q.x *= clamp(aspect, 0.75, 1.3);
  c *= 1.0 - 0.3 * smoothstep(0.32, 1.0, length(q) * 1.35);
  float l = dot(c, vec3(0.299, 0.587, 0.114));
  float n = 0.6 * (h21(gl_FragCoord.xy + seed * vec2(37.0, 17.0)) + h21(gl_FragCoord.xy + vec2(71.0, 113.0) + seed * vec2(11.0, 53.0)) - 1.0) + 0.25 * (h21(floor(gl_FragCoord.xy * 0.5) + vec2(301.0, 77.0) + seed * vec2(5.0, 29.0)) - 0.5);
  return c + n * 0.011 * (0.3 + 0.7 * smoothstep(0.02, 0.25, l) * (1.0 - smoothstep(0.35, 0.85, l)));   // 細顆粒減半：平滑的暗水與夜空上，均勻的顆粒被看成雜點
}`;

// 即時打光：每一站除了合成好的底圖，另有四層「線性光量」——天光、日出的太陽、提燈、紙窗（同一次 Cycles 算圖的 light groups）。
// 這裡把四層各乘上權重相加，再過和離線端同一條底片曲線與調色，畫進一張貼圖；之後的水面、霧、光暈都拿這張當底圖。
// 權重一變（拖時間軸、捲動）才重畫，平常不花成本
const LIGHT_COLOR_GLSL = /* glsl */`
vec3 dec(vec3 v){ vec3 t = pow(v, vec3(2.2)); return t / max(1.0 - t, 0.004); }   // 離線端存的是 (x/(x+1))^(1/2.2)
vec3 grade(vec3 x){
  x = max(x - 0.005, 0.0) * 0.88;
  vec3 c = pow(clamp((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14), 0.0, 1.0), vec3(1.0 / 2.2));
  float l = dot(c, vec3(0.299, 0.587, 0.114));
  c = l * 0.08 + c * 0.92;
  return c * mix(vec3(0.88, 0.96, 1.1), vec3(1.04, 1.0, 0.94), smoothstep(0.06, 0.6, l));
}
`;

const RELIGHT_FRAG = /* glsl */`
precision highp float;
uniform sampler2D tSky, tSun, tLan, tWin; uniform vec3 uWSky, uWSun, uWLan, uWWin; uniform float uExpo;
uniform sampler2D tAtlas, tBeauty;
uniform vec2 uAtlasInset;
uniform bool uPreview, uIsolated; uniform float uNightSky;
varying vec2 vUv;
float h21(vec2 p){ vec3 q = fract(vec3(p.xyx) * 0.1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
${LIGHT_COLOR_GLSL}
void main(){
  vec3 sky, sun, lan, win;
  if (uPreview) {
    vec2 uv = clamp(vUv * 0.5, uAtlasInset, 0.5 - uAtlasInset);
    sky = dec(texture2D(tAtlas, uv + vec2(0.0, 0.5)).rgb);
    sun = dec(texture2D(tAtlas, uv + vec2(0.5, 0.5)).rgb);
    lan = dec(texture2D(tAtlas, uv).rgb);
    win = dec(texture2D(tAtlas, uv + vec2(0.5, 0.0)).rgb);
  } else {
    sky = dec(texture2D(tSky, vUv).rgb); sun = dec(texture2D(tSun, vUv).rgb);
    lan = dec(texture2D(tLan, vUv).rgb); win = dec(texture2D(tWin, vUv).rgb);
  }
  if (uNightSky > 0.001 && !uPreview) {
    // Deep night: the dimmed cloud layer is lifted hard by the exposure, so its 8-bit blotches show.
    // Average the open sky over a small ring and pull it towards an even dusk gradient; roofs and wires are left alone.
    float l0 = dot(sky, vec3(0.299, 0.587, 0.114)), open = smoothstep(0.075, 0.13, l0) * uNightSky;
    if (open > 0.0) {
      vec3 acc = sky; float wsum = 1.0;
      for (int i = 0; i < 12; i++) {
        float a = float(i) * 2.399963, r = 0.006 + 0.0035 * float(i);
        vec3 t = dec(texture2D(tSky, vUv + r * vec2(cos(a) * 0.62, sin(a))).rgb);
        float w = smoothstep(0.075, 0.13, dot(t, vec3(0.299, 0.587, 0.114)));
        acc += t * w; wsum += w;
      }
      vec3 soft = acc / wsum, even = vec3(0.176, 0.19, 0.215) * mix(1.08, 0.86, vUv.y);
      sky = mix(sky, mix(soft, even, 0.45), open);
    }
  }
  vec3 lamp = lan * uWLan + win * uWWin;
  float lampA = smoothstep(0.25, 1.2, dot(lamp, vec3(0.299, 0.587, 0.114)) * uExpo);
  vec3 c = grade((sky * uWSky + sun * uWSun + lamp) * uExpo);
  if (uPreview && !uIsolated) {
    // Keep fine roof and hull detail from the same camera while its four full maps stream.
    vec3 dawn = grade(sky + lan + win);
    vec3 detail = (texture2D(tBeauty, vUv).rgb + 0.04) / (dawn + 0.04);
    c *= clamp(detail, 0.25, 3.0);
  }
  c += (h21(gl_FragCoord.xy) - 0.5) / 255.0;   // 存回 8 位元前抖一下：暗部的漸層不會斷成一階一階
  gl_FragColor = vec4(clamp(c, 0.0, 1.0), lampA);
}`;
const LAYERS = ['sky', 'sun', 'lan', 'win'];
// 時段：0 深夜 → 0.35 破曉前（離線端合成好的那張就是這個時段）→ 1 日出。每一格：天光的量與色、太陽、提燈、紙窗、曝光
const FIRST_LIGHT = 0.56;
const TOD_KEYS = [
  { t: 0.0, sky: 0.13, tint: [0.75, 0.9, 1.25], sun: 0.0, lan: 1.0, win: 1.0, expo: 1.18 },
  { t: 0.35, sky: 1.0, tint: [1.0, 1.0, 1.0], sun: 0.0, lan: 1.0, win: 1.0, expo: 1.0 },
  { t: FIRST_LIGHT, sky: 1.78, tint: [1.08, 0.99, 0.94], sun: 0.0, lan: 0.87, win: 0.74, expo: 0.87 },
  { t: 0.7, sky: 2.0, tint: [1.11, 0.99, 0.91], sun: 0.9, lan: 0.75, win: 0.6, expo: 0.82 },
  // 日出端：R5 的太陽是順著河道的低角度斜光（角徑 3°），右岸欄杆和二樓有向光面；權重再高整張又會泛白
  { t: 1.0, sky: 2.1, tint: [1.14, 1.0, 0.9], sun: 1.6, lan: 0.6, win: 0.34, expo: 0.77 },
];
export const TOD_DEFAULT = 0.35;
const SHOW_PROW = true;    // 船頭貼圖現在有四層光（prowLight），會跟著時段一起重打光
function lightAt(t) {
  t = Math.min(1, Math.max(0, t));
  let a = TOD_KEYS[0], b = TOD_KEYS[1];
  for (let i = 1; i < TOD_KEYS.length; i++) { if (t <= TOD_KEYS[i].t || i === TOD_KEYS.length - 1) { a = TOD_KEYS[i - 1]; b = TOD_KEYS[i]; break; } }
  let k = Math.min(1, Math.max(0, (t - a.t) / (b.t - a.t))); k = k * k * (3 - 2 * k);
  const m = (x, y) => x + (y - x) * k;
  return { sky: m(a.sky, b.sky), tint: [0, 1, 2].map((i) => m(a.tint[i], b.tint[i])), sun: m(a.sun, b.sun), lan: m(a.lan, b.lan), win: m(a.win, b.win), expo: m(a.expo, b.expo) };
}

const PLATE_VERT = /* glsl */`
attribute float aSeam; varying float vSeam;
varying vec2 vUv; varying vec3 vWorld;
void main(){ vUv = uv; vWorld = position; vSeam = aSeam; gl_Position = projectionMatrix * viewMatrix * vec4(position, 1.0); }`;

const PLATE_FRAG = /* glsl */`
precision highp float;
uniform sampler2D tPlate; uniform sampler2D tMask; uniform sampler2D tEdge; uniform sampler2D tGlow; uniform sampler2D tSim;
uniform vec4 uDomain; uniform vec2 uSimTexel; uniform vec2 uPlateTan; uniform vec3 uRight; uniform vec3 uFwd;
uniform float uWaterMist, uPlateW; uniform float uTime, uAlpha, uFeather, uSimOn, uSeed, uAspect, uCalm, uLive, uDawn, uMist, uHalo, uRelit, uLamp, uView, uWire, uRain, uSplit; uniform vec2 uRes, uGrid; uniform vec3 uAmb;
uniform vec3 uPO, uPR, uPU, uPF;
uniform float uMipOffset; uniform bool uFillOnly, uIsolated;
uniform sampler2D tHull; uniform float uDetailedPlate; uniform vec3 uWx, uWy;   // 水面三項的強度：細碎波、貼岸接觸、暗水層次；uWy：細碎波遠處淡出、遠處倒影柔化、夜裡暗水的底光
uniform vec4 uPortLamps[3];
uniform vec2 uBoatCenter, uPortSide; uniform bool uHasPortLamps;
varying vec2 vUv; varying vec3 vWorld;
${GRAIN_GLSL}
// 沒有人碰的時候水也不是死的：幾組方向、波長都不同的細波，隨時間慢慢走
// q：這個距離上「一單位斜率 × 一單位波數」會讓倒影的位移在相鄰像素間差多少。掠角看遠處時 q 很大，
// 每一組波各自把振幅收到不會把倒影摺起來的程度（波越細收得越多）——遠處只剩緩緩的大起伏，近處才有細波
vec2 ambient(vec2 p, float t, float q){
  vec2 s = vec2(0.0);
  p += 0.35 * vec2(sin(p.y * 0.7 + t * 0.21), cos(p.x * 0.9 - t * 0.17));
  s += vec2( 0.62,  0.78) * cos(dot(p, vec2( 0.62,  0.78)) *  7.0 + t * 1.10) / (1.0 +  7.0 * q * 0.5);   // 最長的兩組波放寬：水平的倒影邊（橋面、遠處屋脊）要被它們搖成波浪線，不能是一條直線
  s += vec2(-0.86,  0.51) * cos(dot(p, vec2(-0.86,  0.51)) * 11.0 - t * 1.45) * 0.7 / (1.0 + 0.7 * 11.0 * q * 0.6);
  s += vec2( 0.26, -0.97) * cos(dot(p, vec2( 0.26, -0.97)) * 17.0 + t * 1.90) * 0.5 / (1.0 + 0.5 * 17.0 * q * 0.7);
  s += vec2( 0.97,  0.24) * cos(dot(p, vec2( 0.97,  0.24)) * 26.0 - t * 2.40) * 0.35 / (1.0 + 0.35 * 26.0 * q);
  s += vec2(-0.42, -0.91) * cos(dot(p, vec2(-0.42, -0.91)) * 41.0 + t * 3.10) * 0.22 / (1.0 + 0.22 * 41.0 * q);
  return s;
}
float vn(vec2 p){ vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f); return mix(mix(h21(i), h21(i + vec2(1.0, 0.0)), f.x), mix(h21(i + vec2(0.0, 1.0)), h21(i + vec2(1.0, 1.0)), f.x), f.y); }
// 雨滴打在水面：每一小格水面有自己的節奏，落點往外走一圈波，走遠就散掉。回傳的是水面的斜率
vec2 rainRings(vec2 p, float t){
  vec2 s = vec2(0.0);
  for (int k = 0; k < 3; k++) {
    float fk = float(k); vec2 q = p * (1.9 + 1.3 * fk) + fk * 17.3, id = floor(q), f = q - id;
    float h = h21(id + fk * 7.1), ph = fract(t * (0.5 + 0.4 * h) + h * 9.0);
    vec2 d = f - (0.3 + 0.4 * vec2(h21(id + 3.1), h21(id + 5.7))); float r = length(d), R = ph * mix(0.22, 0.44, h21(id + 11.3)), x = (r - R) / mix(0.018, 0.036, h);
    s += (d / max(r, 1e-3)) * exp(-x * x) * (1.0 - ph) * (1.0 - ph) * sin((r - R) * 105.0);
  }
  return s;
}
float fbm(vec2 p){ return 0.5 * vn(p) + 0.3 * vn(p * 2.07 + 3.1) + 0.2 * vn(p * 4.3 + 7.7); }
// Angular width of a finite lantern reflected by a distribution of water facets.
float lampFacet(vec3 point, vec3 eye, vec3 normal, vec4 lamp) {
  vec3 delta = lamp.xyz - point;
  float range = max(length(delta), 0.1);
  vec3 halfVector = normalize(delta / range + eye);
  float nh = clamp(dot(normal, halfVector), 0.0, 1.0);
  float spread = 0.095 + 0.70 * lamp.w / range;
  float a2 = spread * spread;
  float lobe = a2 / max(1.0 - nh * nh * (1.0 - a2), 0.0001);
  return step(0.001, lamp.w) * lobe * lobe / (1.0 + 0.15 * range * range);
}
vec3 warmW(vec3 c){ return c * smoothstep(0.05, 0.2, c.r - c.b) * smoothstep(0.13, 0.5, c.r); }
vec3 warmS(vec4 t){ return mix(warmW(t.rgb), t.rgb * t.a, uRelit); }   // 有分層打光時：alpha 就是燈光的佔比   // 水裡的燈影本來就比燈暗：門檻放低
vec3 withGrid(vec3 c) {
  if (uWire < 0.5) return c;
  vec2 g = vUv * uGrid / 4.0, d = abs(fract(g - 0.5) - 0.5) / fwidth(g);
  return mix(c, vec3(1.0, 0.78, 0.5), 0.5 * (1.0 - smoothstep(0.0, 1.2, min(d.x, d.y))));
}
uniform float uTrust; varying float vSeam;
float plateAlpha(vec2 uv) {
  float a = uAlpha;
  if (uFeather > 0.5) { vec2 e = min(uv, 1.0 - uv); a *= smoothstep(0.0, 0.035, min(e.x, e.y)); }
  // 兩站交疊時，疊上去的那一站：前後落差很大的地方（前景的輪廓）網格是連著的，換了視點就被拉成一條條長三角形。
  // 載入時就標好這些格點（vSeam：0 落差大 → 1 平順），交疊時那裡讓底下那一站透出來，不疊上拉紋與殘影；邊緣是內插的，沒有鋸齒
  if (uTrust > 0.5) a *= vSeam;
  return a;
}
void main(){
  // 底圖座標不用頂點內插的那一份：一個三角形的三個角如果一近一遠（前景的輪廓、倒影的輪廓都是），內插出來的座標在三角形裡是歪的，
  // 輪廓上就會出現一格一格的鋸齒。改成把這一點投回算圖那台相機去取——站在算圖位置看時，畫面和底圖逐點對齊
  vec3 pd = vWorld - uPO; vec2 pUv = clamp(0.5 + 0.5 * vec2(dot(pd, uPR), dot(pd, uPU)) / (max(dot(pd, uPF), 1e-4) * uPlateTan), 0.0, 1.0);
  if (uIsolated) {
    vec3 layer = textureLod(tPlate, pUv, 0.0).rgb;
    gl_FragColor = uFillOnly ? vec4(layer, 1.0) : vec4(withGrid(layer), plateAlpha(pUv));
    return;
  }
  if (uFillOnly) {
    gl_FragColor = vec4(finish(textureLod(tPlate, pUv, 0.0).rgb, gl_FragCoord.xy / uRes, uAspect, uSeed), 1.0);
    return;
  }
  vec2 uv = pUv; float glint = 0.0, soft = 0.0, ins = 0.0, wd = 0.0, ruf = 0.0, opn = 0.0, foot = 0.0, rring = 0.0; vec2 blurR = vec2(0.0); vec2 wp = vec2(0.0); float mistD = length(vWorld - cameraPosition); vec2 svx = vec2(0.0);
  float m = texture2D(tMask, uv).r;
  float hullFresnel = 0.0;
  if (m > 0.5) {
    // 這個像素看到的是倒影：視線穿過水面的那一點才是水。只用視線方向來算（不用倒影的距離），位移場才是連續的、不會沿著倒影的輪廓撕開
    vec3 dirv = normalize(vWorld - cameraPosition);
    float d1 = min(cameraPosition.y / max(-dirv.y, 0.004), 200.0);
    vec3 pw = cameraPosition + dirv * d1; mistD = d1;
    float stretch = 1.0 + 2.2 * (1.0 - abs(dirv.y));
    float foldK = 1.6 * stretch * d1 * d1 / max(cameraPosition.y, 0.3);     // 斜率 × 波數 → 相鄰像素的位移差
    foot = d1 * d1 / (max(cameraPosition.y, 0.3) * uRes.y * 0.5 / uPlateTan.y);   // 這個距離上，一個像素沿視線方向蓋住幾公尺的水面
    ruf = smoothstep(0.38, 0.72, fbm(vec2(pw.x * 0.5 + uTime * 0.013, pw.z * 0.15 - uTime * 0.028) + 3.7));   // 風吹到的地方起皺，旁邊還是平的
    vec2 slope = ambient(pw.xz, uTime, 0.0042 * foldK / 0.2) * 0.0042 * uCalm * mix(0.75, 1.5, ruf);
    // Wind travels along the canal. Keep the longer crests visible in the bright
    // reflected sky, and filter them out as they approach pixel size.
    float crestPhase = 13.0 * pw.z + 2.1 * pw.x - 2.3 * uTime
                     + 1.4 * sin(1.7 * pw.x + 0.38 * pw.z + 0.21 * uTime)
                     + 0.7 * sin(2.2 * pw.z - 0.8 * pw.x - 0.32 * uTime);
    float resolved = 1.0 - smoothstep(0.35, 2.4, 13.0 * foot);
    // 長波不是一整面等距的平行線：相位被慢慢的亂流推歪、一組一組地出現，另有一列斜向的短波交錯
    float gust = fbm(pw.xz * vec2(0.42, 0.17) + vec2(uTime * 0.017, -uTime * 0.021) + 9.1);
    crestPhase += 5.5 * (fbm(pw.xz * vec2(0.9, 0.33) + 4.4) - 0.5);
    float crestSlope = (cos(crestPhase) + 0.27 * cos(1.71 * crestPhase + pw.x)) * smoothstep(0.34, 0.66, gust)
                     + 0.55 * cos(8.3 * pw.z - 4.6 * pw.x - 1.7 * uTime + 3.0 * gust) * smoothstep(0.7, 0.4, gust);
    // A visible wavelength can still fold the reflection over itself at grazing angles.
    // Limit its projected slope, as for the ambient waves above.
    float crestAmplitude = 0.0018 / (1.0 + foldK * 13.0 * 0.0018 / 0.35);
    slope += vec2(0.16, 0.99) * crestSlope * crestAmplitude * resolved * mix(0.15, 1.0, ruf);
    {   // 細碎的小波：十公分上下、順著水路慢慢走。倒影的邊因此是碎的，不是一整塊平滑的亮面；小於一個像素就收掉
      float mk = (1.0 - smoothstep(0.2, 0.9, foot * 40.0)) * uWx.x * mix(1.0, exp(-d1 * 0.1), uWy.x);
      vec2 mp = pw.xz * vec2(31.0, 19.0) + vec2(uTime * 0.45, -uTime * 0.8);
      vec2 mic = vec2(vn(mp) - 0.5, vn(mp.yx + 7.3) - 0.5) + 0.55 * vec2(vn(mp * 2.3 + 3.1) - 0.5, vn(mp.yx * 2.3 + 11.7) - 0.5);
      slope += mic * 0.0034 * mk * mix(0.55, 1.25, ruf) / (1.0 + foldK * 0.012);
    }
    if (uSimOn > 0.5) {
      vec2 su = (pw.xz - uDomain.xy) / uDomain.zw;
      if (su.x > 0.0 && su.x < 1.0 && su.y > 0.0 && su.y < 1.0) {
        vec4 l = texture2D(tSim, su - vec2(uSimTexel.x, 0.0)), r = texture2D(tSim, su + vec2(uSimTexel.x, 0.0));
        vec4 d = texture2D(tSim, su - vec2(0.0, uSimTexel.y)), u = texture2D(tSim, su + vec2(0.0, uSimTexel.y));
        float h = texture2D(tSim, su).r;
        vec2 dh = vec2(mix(r.r,h,r.b) - mix(l.r,h,l.b), mix(u.r,h,u.b) - mix(d.r,h,d.b));
        vec2 ss = dh * 2.0;
        slope += ss / (1.0 + length(ss) * 14.0 * foldK / 0.3);
        // The shore of the hull changes the local wave normal. At a grazing
        // angle even a slight tilt changes how much reflected light reaches us.
        float proximity = texture2D(tHull, su).r;
        float resolvedHull = proximity * proximity * (1.0 - smoothstep(0.03, 0.14, foot));
        vec2 localSlope = clamp(dh / (2.0 * uDomain.zw * uSimTexel), vec2(-0.09), vec2(0.09));
        slope += localSlope * 0.10 * resolvedHull;
        float baseCos = clamp(-dirv.y, 0.0, 1.0);
        float tiltedCos = clamp(baseCos + dot(dirv.xz, localSlope), 0.0, 1.0);
        hullFresnel = resolvedHull * (pow(1.0 - tiltedCos, 5.0) - pow(1.0 - baseCos, 5.0));
      }
    }
    if (uRain > 0.01) { vec2 rr = rainRings(pw.xz, uTime) * (1.0 - smoothstep(0.03, 0.12, foot)) * smoothstep(1.2, 2.6, d1); rring = length(rr); slope += rr * 0.045 * uRain; }
    // 水面斜了 s，倒影的方向就轉 2s
    vec2 sv = vec2(dot(slope, uRight.xz), -dot(slope, normalize(uFwd.xz)));
    vec2 duv = 2.0 * sv * 0.8 / (2.0 * uPlateTan);
    duv.y *= stretch;                                 // 掠角看水：倒影被拉長
    // 越靠近水的邊緣（石岸、船身、橋墩）位移越小，到邊上剛好是零。tEdge 是載入時把遮罩糊開的一張小圖：
    // 位移場因此處處連續——不會把邊緣扯成鋸齒，也不會出現一階一階的色塊
    vec2 R = vec2(0.0075 / max(uPlateTan.x / uPlateTan.y, 0.3), 0.0075);
    float edge = texture2D(tEdge, uv).r;
    float inside = smoothstep(0.5, 0.96, edge), open = smoothstep(0.9, 1.0, edge);
    duv *= inside * mix(1.0, 0.38, uDetailedPlate);
    vec2 lim = R * vec2(1.0, 1.9) * (1.0 + 1.8 * open);
    duv = duv / (1.0 + abs(duv) / lim);              // 柔性的上限：大的位移被壓住，但沒有硬切的平台
    float m1 = texture2D(tMask, uv + duv).r;
    duv *= smoothstep(0.4, 0.9, m1);                 // 萬一還是取到水以外的東西：不動
    soft = length(duv / R);
    uv = clamp(uv + duv, vec2(0.002), vec2(0.998));
    glint = dot(sv, sv) * inside; svx = sv * inside; ins = inside; wd = d1; wp = pw.xz; opn = open; ruf *= inside;
    blurR = R * 0.22 * clamp(soft, 0.0, 1.0);
  }
  // 水面：算圖的解析度比螢幕高時，第 0 級取樣會把離線算圖殘留的細雜點原樣搬上來（再被下面的直向抹開拉成雨絲）。
  // 水面改用和螢幕相稱的縮圖層級，再多一點點，把雜點濾掉；倒影的大形與燈影不受影響
  float wLod = m > 0.5 ? max(log2(uPlateW / max(uRes.x, 1.0)), 0.0) + 0.45 : 0.0;
  vec3 c = textureLod(tPlate, uv, wLod).rgb;   // 第 0 級：分支裡的隱含微分不可靠，讓它自己挑縮圖層級會在水邊與深度落差處冒出一點一點的碎屑
  if (m > 0.5) {
    c = mix(c, textureLod(tPlate, uv, 1.7).rgb, uWy.y * smoothstep(5.0, 12.0, wd) * ins);   // 十公尺外的倒影：位移場一格一格的邊用較粗的取樣抹平
    // 水面上有無數看不見的細波，每一道都把倒影往上下推一點：合起來是「上下方向被抹開」，左右仍然銳利。
    // 樁、燈這些直的東西因此還是清楚的，橫的邊（橋面、屋脊、天光的輪廓）則化成一段柔和的過渡——
    // 不再是一條筆直的線，也蓋掉離線算圖在水波邊緣留下的一格一格。靠近岸邊、船身時抹的長度收到零，不會把岸上的顏色帶進水裡
    float dz = h21(gl_FragCoord.xy + 19.0) - 0.5;
    float L = (0.0016 + 0.0055 * clamp(soft, 0.0, 1.0) + 0.002 * exp(-wd * 0.12)) * ins * mix(0.45, 1.6, ruf) * (1.0 + 0.6 * uWx.x);
    L *= mix(1.0, 0.20, uDetailedPlate); // Keep the resolved Cycles ripples in the high-sample plates.
    vec3 acc = c; float ws = 1.0;
    for (int k = 1; k <= 4; k++) {
      float o = (float(k) - 0.5) * 0.25, w = exp(-2.2 * o * o);   // 固定的取樣位置：每個像素各自抖動會在暗水上織出一條條直向的細紋
      vec2 dx = vec2(blurR.x * 0.35 * (mod(float(k), 2.0) - 0.5), 0.0);
      acc += (textureLod(tPlate, uv + dx + vec2(0.0, o * L), wLod).rgb + textureLod(tPlate, uv - dx - vec2(0.0, o * L), wLod).rgb) * w; ws += 2.0 * w;
    }
    c = acc / ws;
    c *= 1.0 + 0.75 * hullFresnel;
    // 燈落在水裡不是一個點：被波面拉成一道朝著看的人伸過來的、斷斷續續的暖色光帶（往遠處取得長、往近處取得短）
    vec3 st = vec3(0.0); float jx = svx.x * 9.0;
    for (int k = 1; k <= 9; k++) {
      float o = (float(k) - 0.5 + dz) * 0.0135, w = 1.0 - float(k) / 10.0, j = jx * float(k) * 0.3;
      st += warmS(textureLod(tPlate, uv + vec2(j, o), 0.0)) * w;
      if (k <= 4) st += warmS(textureLod(tPlate, uv + vec2(-j, -o * 0.7), 0.0)) * w * 0.7;
    }
    // 細波把光帶切成一段一段：用水面上的位置（不是畫面座標）來切，鏡頭動的時候碎光留在水上
    float br = 0.5 + 0.5 * smoothstep(0.3, 0.7, vn(vec2(wp.x * 4.0 + uTime * 0.25, wp.y * 6.0 - uTime * 0.5)));
    // 更上面的燈與亮窗：在它們正下方的水面拖出一道長光。靠近水的那一段常被船身、石岸擋掉，算圖裡的倒影因此很暗——
    // 但波面每一道小斜面都有機會把燈光折過來，實際看到的是一條比鏡像長得多的碎光。tGlow 是載入時算好的小圖：很亮的暖色往下拖、越遠越淡
    vec3 lg = texture2D(tGlow, uv + vec2(jx * 0.7, 0.0)).rgb;
    float lb = smoothstep(0.3, 0.7, 0.6 * vn(vec2(wp.x * 2.6 + uTime * 0.2, wp.y * 4.5 - uTime * 0.5) + 2.7) + 0.4 * vn(vec2(wp.x * 6.0 - uTime * 0.15, wp.y * 11.0 + uTime * 0.6) + 8.1));     // 一段一段的橫向碎光
    float nearBoat = 0.0, lampReflection = 0.0;
    if (uRelit > 0.5 && uHasPortLamps) {
      vec2 relative = wp - uPortLamps[1].xz;
      nearBoat = 1.0 - smoothstep(2.5, 4.6, length(relative * vec2(1.0, 0.6)));
      if (nearBoat > 0.0) {
        vec2 p = wp + vec2(0.17 * wp.y, 0.115 * wp.x + 0.07 * sin(8.7 * wp.x + 0.67 * wp.y + 0.19 * uTime));
        float aa = 1.0 - smoothstep(0.25, 1.4, foot * 25.0);
        vec2 n = vec2(vn(p * vec2(15.1,19.7) + vec2(0.15,-0.49) * uTime + 1.76),
                      vn(p * vec2(12.4,24.5) + vec2(-0.13,-0.66) * uTime)) - 0.5;
        vec3 normal = normalize(vec3(n.x * 0.30 * aa, 1.0, n.y * 0.53 * aa));
        vec3 point = vec3(wp.x, 0.0, wp.y), eye = normalize(cameraPosition - point);
        for (int i = 0; i < 3; i++) lampReflection += lampFacet(point, eye, normal, uPortLamps[i]);
        float port = dot(wp - uBoatCenter, uPortSide);
        lampReflection *= smoothstep(0.47, 0.74, port) * nearBoat;
      }
    }
    st += lg * 1.5 * uLamp * mix(0.6, 0.25 + 0.75 * lb, exp(-wd * 0.2)) * (1.0 - 0.77 * nearBoat);
    st += vec3(1.0, 0.75, 0.53) * lampReflection * uLamp * 0.43;
    c += st * vec3(1.0, 0.8, 0.55) * 0.26 * mix(0.75, br, exp(-wd * 0.2)) * (0.8 + 0.2 * ins);
    // 暗的水面不是一塊黑：細波的斜面偶爾會把頭頂的天光反過來，是一道道很細很淡的橫紋，越遠越密、最後看不出來
    float d1n = vn(vec2(wp.x * 7.0 + uTime * 0.12, wp.y * 9.0 - uTime * 0.35)), d2n = vn(vec2(wp.x * 15.0 - uTime * 0.2, wp.y * 19.0 + uTime * 0.5) + 5.3);
    float dash = smoothstep(0.5, 0.9, d1n * 0.6 + d2n * 0.4) * exp(-wd * 0.22) * ins;
    float lum = dot(c, vec3(0.299, 0.587, 0.114));
    c += vec3(0.5, 0.54, 0.68) * uAmb * dash * 0.06 * (1.0 + 1.1 * uWx.z) * (1.0 - smoothstep(0.05, 0.4, lum));
    {   // 暗水的層次：大片的水面有的地方比較「開」、接到一點天光；貼近鏡頭往下看是深色帶綠的水，不是純黑
      float dark = 1.0 - smoothstep(0.03, 0.22, lum); vec3 ambW = max(uAmb, vec3(0.17, 0.2, 0.3) * uWy.z);   // 深夜天光幾乎是零：水面還是接得到一點雲底的微光，不會是一片死黑
      float sheen = smoothstep(0.42, 0.78, fbm(wp * vec2(0.8, 0.3) + uTime * vec2(0.012, -0.022) + 11.0));
      c += vec3(0.34, 0.39, 0.55) * ambW * 0.036 * sheen * dark * ins * uWx.z;
      c += vec3(0.007, 0.013, 0.012) * ambW * exp(-wd * 0.3) * dark * uWx.z;
      c += vec3(0.5, 0.54, 0.68) * (ambW - uAmb) * dash * 0.13 * dark;
    }
    {   // 貼著石岸、船身、木樁的那一圈水：倒映的是牆腳最濕最暗的一截，再加一道隨水拍上來又退下去的細亮線
      float e = texture2D(tEdge, pUv).r, band = 1.0 - smoothstep(0.5, 0.7, e), nearK = exp(-wd * 0.11);   // 遠處不畫：十幾公尺外只剩一條描邊似的線
      c *= 1.0 - 0.17 * band * nearK * uWx.y;
      float lap = 0.6 + 0.035 * sin(wp.y * 5.0 + wp.x * 3.0 + uTime * 1.1) + 0.02 * sin(wp.y * 13.0 - uTime * 1.9);
      float line = smoothstep(lap - 0.035, lap, e) * (1.0 - smoothstep(lap, lap + 0.035, e));
      c += vec3(0.45, 0.5, 0.62) * uAmb * 0.04 * line * (0.4 + 0.6 * vn(wp * vec2(9.0, 6.0) + uTime * 0.4)) * uWx.y * exp(-wd * 0.22) * (1.0 - smoothstep(0.25, 0.7, foot * 26.0));
    }
    c *= 1.0 + 0.06 * (d1n - 0.5) * exp(-wd * 0.22) * ins;          // 亮的倒影上也有同一組細波的明暗
    // 起皺的那幾片：一道道橫向的細紋，亮的倒影被切暗、暗的水面被天光點亮。細到小於一個像素就收掉（不然遠處會閃）
    float fineK = (1.0 - smoothstep(0.25, 0.7, foot * 26.0)) * ruf;
    fineK *= mix(1.0, 0.20, uDetailedPlate);
    vec2 wq = wp + vec2(0.0, 0.16 * sin(wp.x * 2.3 + uTime * 0.2) + 0.08 * sin(wp.x * 5.1 - uTime * 0.31 + wp.y * 0.7));   // 波峰不是筆直的橫線
    float sp = vn(vec2(wq.x * 5.0 + uTime * 0.3, wq.y * 26.0 - uTime * 0.9)) * 0.6 + vn(vec2(wq.x * 11.0 - uTime * 0.2, wq.y * 47.0 + uTime * 1.3) + 9.2) * 0.4;
    c *= 1.0 - 0.2 * fineK * smoothstep(0.35, 0.75, sp) * smoothstep(0.08, 0.35, lum);
    c += vec3(0.5, 0.54, 0.68) * uAmb * fineK * smoothstep(0.62, 0.9, sp) * 0.05 * (1.0 - smoothstep(0.1, 0.45, lum));
    // 雨：落點往外走的一圈圈波，坡面接到天光
    c += vec3(0.55, 0.6, 0.76) * uAmb * rring * 0.34 * uRain * ins;
    // Waterborne willow leaves are narrow at the tip and curve about their midrib.
    vec2 lq = vec2(wp.x, wp.y + uTime * 0.01) / 0.6, lc = floor(lq), lf = lq - lc;
    float lr = h21(lc + 13.7);
    if (lr < mix(0.3, 0.07, opn) && wd > 2.5 && wd < 26.0) {
      vec2 ctr = 0.2 + 0.6 * vec2(h21(lc + 1.3), h21(lc + 7.9));
      float ang = h21(lc + 4.4) * 6.2832, sz = mix(.035, .059, h21(lc + 9.1));
      vec2 q = (lf - ctr) * .6;
      q = vec2(cos(ang) * q.x - sin(ang) * q.y, sin(ang) * q.x + cos(ang) * q.y) / sz;
      float blade = max(0.0, 1.0 - q.x*q.x);
      float rib = q.y - .13 * blade * (2.0 * h21(lc + 2.6) - 1.0);
      float halfWidth = blade * (.27 - .06 * q.x);
      float aa = clamp(foot / sz, .055, 1.35);
      float edge = max(abs(q.x) - 1.0, abs(rib) - halfWidth);
      float cov = (1.0 - smoothstep(-aa, aa, edge)) * min(1.0, sz / max(foot, .0001));
      cov *= smoothstep(2.5, 4.0, wd) * (1.0 - smoothstep(18.0, 26.0, wd));
      vec3 leaf = mix(vec3(.40, .16, .065), vec3(.53, .37, .14), h21(lc + 21.0)) *
                  (uAmb * .16 + textureLod(tPlate, pUv, 5.0 + uMipOffset).rgb * .75);
      float vein = (1.0 - smoothstep(.018, .035 + aa, abs(rib))) * (1.0 - smoothstep(.06, .25, aa));
      leaf *= 1.0 + vein * .22 + .055 * clamp(rib / max(.05, halfWidth), -1.0, 1.0);
      c = mix(c, leaf, cov * .88 * ins);
    }
  }
  c += vec3(0.75, 0.8, 0.95) * uAmb * min(glint * 200.0, 0.03);     // 波峰帶一點天光
  // ---- 氛圍：燈在霧裡暈開、貼著水面的霧一團一團慢慢飄、越往前天越亮
  if (m < 0.5) c = mix(c, textureLod(tPlate, uv, 2.2).rgb, 0.8 * smoothstep(215.0, 250.0, mistD));   // 純天空的地方：離線算圖殘留的斑駁用較粗的縮圖層抹平，雲的大形還在
  vec4 G4 = textureLod(tPlate, pUv, 4.0 + uMipOffset), G6 = textureLod(tPlate, pUv, 6.0 + uMipOffset); vec3 g4 = G4.rgb, g6 = G6.rgb;
  float farK = 1.0 - exp(-mistD * 0.05);
  float halo = mix(max(g4.r - g4.b - 0.03, 0.0) * 0.55 + max(g6.r - g6.b - 0.02, 0.0) * 1.0, (G4.a * 0.55 + G6.a) * 0.3, uRelit);
  c += vec3(1.0, 0.72, 0.44) * halo * uHalo * (0.45 + 0.9 * farK) * (1.0 - smoothstep(0.55, 1.0, c.r)) * (1.0 + 0.07 * sin(uTime * 0.43));
  // Cycles already contains the distant haze. Integrate drifting mist along
  // the first metres of the sightline, independently of the far depth mesh.
  float fogSpan = 16.0 * (1.0 - exp(-mistD / 16.0));
  vec3 fogRay = normalize(vWorld - cameraPosition);
  float dens = 0.0;
  for (int k = 0; k < 2; k++) {
    vec3 samplePos = cameraPosition + fogRay * fogSpan * (0.25 + float(k) * 0.5);
    vec2 drift = samplePos.xz * vec2(0.36, 0.17) + uTime * vec2(0.016, -0.028);
    float plume = smoothstep(0.32, 0.77, fbm(drift));
    dens += plume * exp(-max(0.0, samplePos.y) * 1.35);
  }
  dens *= 0.011 * fogSpan * uMist * (1.0 - 0.25 * uDawn);
  // 水面的像素：算圖裡視線到水面那一段的霧已經在了，這裡只留一點會飄的。疊滿會把倒影（石拱、燈、屋簷）又蓋回一片灰
  dens *= 1.0 - uWaterMist * step(0.5, m);
  c = mix(c, mix(vec3(0.38, 0.39, 0.5) * uAmb, g6 * 1.45 + 0.03 * uAmb, 0.6), clamp(dens, 0.0, 0.55));
  c = mix(c, c * vec3(1.08, 1.02, 0.94) + vec3(0.014, 0.007, 0.0), uDawn * 0.7 * (1.0 - uRelit));   // 破曉：冷色慢慢讓出一點暖（有分層打光時由光本身來變，這裡不再疊）
  if (uLive > 0.5) {
    // 燭火：暖而亮的地方各自微微明滅（每一小塊畫面有自己的節奏）
    float warm = smoothstep(0.08, 0.3, c.r - c.b) * smoothstep(0.35, 0.8, c.r);
    // 用連續的雜訊來決定各處的明滅（不是一格一格各自的節奏）：亮的大面——燈籠、暖簾、紙窗——上面才不會浮出方格
    float fl = (vn(pUv * vec2(20.0, 13.0) + vec2(uTime * 1.3, -uTime * 0.9)) - 0.5) * 1.2 + (vn(pUv * vec2(11.0, 7.0) - vec2(uTime * 2.3, uTime * 1.9) + 4.0) - 0.5) * 0.8;
    c *= 1.0 + warm * 0.035 * fl;
  }
  if (uView > 0.5) {   // 拆解模式：把平常看不到的中間資料畫出來
    if (uView < 1.5) {        // 深度：每個像素離鏡頭多遠（底圖就是照這個攤成立體的面）
      float dn = 1.0 - exp(-length(vWorld - cameraPosition) * 0.07);
      c = mix(mix(vec3(1.0, 0.82, 0.5), vec3(0.85, 0.3, 0.35), smoothstep(0.0, 0.45, dn)), vec3(0.08, 0.1, 0.3), smoothstep(0.35, 1.0, dn)) * (0.75 + 0.25 * fract(dn * 24.0));
    } else if (uView < 2.5) { // 水面遮罩與「離岸多遠」：倒影的位移照它收斂到零
      float e = texture2D(tEdge, pUv).r;
      c = mix(c * 0.22, mix(vec3(0.95, 0.5, 0.2), vec3(0.15, 0.55, 0.9), smoothstep(0.5, 0.98, e)), step(0.5, m) * 0.85);
    } else if (uView > 3.5) { // 底圖原樣：離線算好的那張，什麼都不加（分割線左邊）
      if (gl_FragCoord.x < uSplit * uRes.x) c = textureLod(tPlate, pUv, 0.0).rgb;
    } else {                  // 漣漪模擬：128×512 的高度場，藍是凹、橘是凸
      c *= 0.2;
      if (m > 0.5) { vec2 su = (wp - uDomain.xy) / uDomain.zw; if (su.x > 0.0 && su.x < 1.0 && su.y > 0.0 && su.y < 1.0) { float hh = texture2D(tSim, su).r * 14.0; vec2 gq = abs(fract(su * vec2(16.0, 64.0)) - 0.5); c = vec3(0.1, 0.12, 0.16) + vec3(1.0, 0.55, 0.2) * max(hh, 0.0) + vec3(0.2, 0.55, 1.0) * max(-hh, 0.0) + 0.06 * step(0.47, max(gq.x, gq.y)); } }
    }
  }
  vec3 oc = finish(withGrid(c), gl_FragCoord.xy / uRes, uAspect, uSeed);
  if (uView > 3.5) oc = mix(oc, vec3(1.0, 0.82, 0.55), 1.0 - smoothstep(0.7, 1.7, abs(gl_FragCoord.x - uSplit * uRes.x)));
  gl_FragColor = vec4(oc, plateAlpha(pUv));
}`;

// 螢火蟲：只有把時間拉回深夜才看得到。是真的立體的點——和底圖攤出來的深度做遮擋（飛到船後面會被擋住），
// 水面下另有一份鏡像的點：水面那一塊網格放的本來就是「倒影裡的世界」，鏡像的點落在裡面，就是牠們的倒影
const FLY_VERT = /* glsl */`
attribute vec4 aSeed; attribute float aMir;
uniform float uTime, uScale;
varying float vB; varying float vMir; varying float vSoft;
void main(){
  float t = uTime * (0.22 + 0.2 * aSeed.w) + aSeed.z * 40.0;
  vec3 p = vec3(mix(-2.2, 2.2, aSeed.x), 0.4 + 1.5 * fract(aSeed.z * 7.3), mix(-21.0, 2.5, aSeed.y));
  p += vec3(sin(t * 0.7 + aSeed.z * 9.0) * 0.5 + sin(t * 0.31) * 0.3, sin(t * 0.53 + aSeed.x * 6.0) * 0.28, cos(t * 0.45 + aSeed.y * 5.0) * 0.6);
  p.x = clamp(p.x, -2.35, 2.35); p.y = max(p.y, 0.12) * aMir;
  vec4 mv = viewMatrix * vec4(p, 1.0);
  gl_Position = projectionMatrix * mv;
  float dist = max(-mv.z, 0.5);
  vMir = aMir > 0.0 ? 0.0 : 1.0;
  // 景深：鏡頭對在七八公尺外，近的和很遠的都散成一團比較淡的光
  float blur = clamp(abs(1.0 / dist - 1.0 / 7.5) * 3.0, 0.0, 1.0);
  vSoft = blur;
  float pulse = sin(uTime * (0.9 + aSeed.w) + aSeed.z * 31.0);
  vB = smoothstep(0.1, 1.0, pulse) * mix(0.45, 1.0, fract(aSeed.w * 13.7)) * (aMir > 0.0 ? 1.0 : 0.22) / (1.0 + 0.8 * blur);
  gl_PointSize = clamp(uScale * mix(0.03, 0.05, fract(aSeed.x * 17.3)) / dist, 2.0, 7.0) * (1.0 + 0.5 * blur) * (1.0 + 0.4 * vMir);
}`;
const FLY_FRAG = /* glsl */`
precision highp float;
uniform float uAlpha; varying float vB; varying float vMir; varying float vSoft;
void main(){
  vec2 pc = (gl_PointCoord - 0.5) * 2.0; pc.x *= 1.0 + 0.8 * vMir;
  float d = length(pc), sharp = mix(7.0, 2.2, vSoft);
  float g = (exp(-d * d * sharp) + 0.3 * exp(-d * d * 1.4)) * (1.0 - smoothstep(0.75, 1.0, d));
  gl_FragColor = vec4(mix(vec3(0.72, 0.86, 0.36), vec3(1.0, 0.96, 0.62), exp(-d * d * 9.0)) * g * vB * uAlpha, 1.0);
}`;

// 天燈：一盞一盞從兩岸和橋後升起來，慢慢往上、順風飄。和螢火蟲一樣是真的立體的點：
// 飛到屋頂後面會被擋住，水面下另有一份鏡像——那就是牠們在水裡的倒影
const LANTERN_MOTION = /* glsl */`
attribute vec4 aSeed;
attribute float aMir;
uniform float uTime, uScale;
varying float vFade, vFlick, vFog, vSeed, vMir;
vec3 lanternCenter() {
  float period = mix(70.0, 120.0, aSeed.w);
  float wave = floor(aSeed.z * 3.0) / 3.0 + 0.11 * fract(aSeed.z * 3.0) * fract(aSeed.z * 3.0);   // 三波，各自前密後疏
  float phase = fract(uTime / period + mix(aSeed.z, wave, 0.7));
  float rise = phase * period * mix(0.38, 0.59, fract(aSeed.w * 7.1));
  bool nearby = aSeed.w < 0.16;
  // Lanterns are let go from a few places (a bridge, a temple yard, a riverbank), not sown evenly over the town.
  float site = floor(aSeed.x * 4.0), sx = fract(aSeed.x * 4.0), sy = fract(aSeed.y * 5.3 + site * 0.37);
  vec2 yard = site < 0.5 ? vec2(-19.0, -118.0) : site < 1.5 ? vec2(7.0, -74.0) : site < 2.5 ? vec2(24.0, -101.0) : vec2(-8.0, -57.0);
  vec2 scatter = (vec2(sx, sy) - 0.5) * (site < 1.5 ? vec2(15.0, 24.0) : vec2(22.0, 17.0));
  // The closest ones come up from the lanes behind the first row of houses, so they clear the roofs already lit.
  vec3 origin = nearby ? vec3((aSeed.x < 0.08 ? -1.0 : 1.0) * mix(7.5, 13.0, fract(aSeed.x * 12.5)), 5.5, mix(-72.0, -38.0, aSeed.y))
                       : vec3(yard.x + scatter.x, 8.0, yard.y + scatter.y);
  vec3 drift = vec3(0.08 * rise + sin(uTime * 0.12 + aSeed.z * 30.0) * .32, rise, .045 * rise);
  vec3 p = origin + drift;
  p.y *= aMir;
  float distanceToCamera = length(cameraPosition - p);
  vFog = 1.0 - exp(-distanceToCamera * .010);
  vFade = smoothstep(0.0, .065, phase) * (1.0 - smoothstep(.80, 1., phase))
        * mix(.38, 1., fract(aSeed.y * 9.7 + aSeed.x * 3.1)) * exp(-distanceToCamera * .011);
  vSeed = aSeed.z; vMir = aMir;
  vFlick = 0.97 + .03 * sin(uTime * 4.3 + aSeed.x * 21.) * sin(uTime * 1.9 + aSeed.y * 13.);
  return p;
}
`;
const SKYL_VERT = LANTERN_MOTION + /* glsl */`
void main(){
  vec3 p = lanternCenter();
  // Centre scattering at the burner inside the lower paper throat.
  p.y -= .18 * aMir;
  vec4 mv = viewMatrix * vec4(p, 1.);
  gl_Position = projectionMatrix * mv;
  gl_PointSize = clamp(uScale * mix(2.0, 3.4, fract(aSeed.x * 5.3)) * (aMir < 0. ? 2.6 : 1.) / max(-mv.z, 1.), 2., 90.);   // 光暈不能畫大：大的光暈會被深度網格的鋸齒輪廓切出階梯
}`;
const SKYL_FRAG = /* glsl */`
precision highp float;
uniform float uAlpha, uTime;
varying float vFade, vFlick, vFog, vSeed, vMir;
void main(){
  vec2 q = gl_PointCoord * 2. - 1.;
  vec3 light;
  if (vMir < 0.) {
    // A distant airborne source reflects on small, differently tilted facets.
    q.x = q.x * 3.5 + .09 * sin(q.y * 12. + vSeed * 9. + .32 * uTime);
    float veil = exp(-q.x*q.x*12. - q.y*q.y*3.);
    float crests = .5 + .5*sin(q.y*39. + 2.4*sin(q.y*13.+vSeed*7.+uTime*.34) + vSeed*12.);
    light = vec3(.93,.50,.19) * veil * (.08 + .84 * pow(crests,3.));
  } else {
    float rr = dot(q,q);
    vec3 warmAir = vec3(.93,.39,.095) * exp(-rr*5.0) * (.34 + .22 * vFog);   // 遠的那些多一點霧裡的暖暈（仍在原來的大小之內）
    vec3 innerGlow = vec3(1.0,.66,.30) * exp(-rr*23.) * .56;
    vec3 flame = vec3(1.0,.91,.66) * exp(-rr*190.) * .80 * (1. - .55 * vFog);
    light = (warmAir + innerGlow + flame) * (1.-smoothstep(.72,1.,rr));
  }
  gl_FragColor = vec4(light*vFade*vFlick*uAlpha,1.);
}`;
const PAPER_VERT = LANTERN_MOTION + /* glsl */`
attribute float aPanel;
varying vec3 vLocal;
varying float vPanel, vSide, vFold;
void main(){
  vec3 center = lanternCenter();
  float theta = uv.x * 6.2831853;
  float yaw = aSeed.y * 6.2831853 + .08 * sin(.27 * uTime + aSeed.x * 9.);
  float tilt = .13 * sin(uTime * .33 + aSeed.x * 11.) + .09 * (aSeed.x - .5);
  vec3 q = position;
  q.y *= mix(.79, 1.02, aSeed.x);
  q.xz *= mix(.94,1.20,aSeed.y);
  float phase = theta + aSeed.z * 5.;
  q.xz *= 1. + .035 * sin(3. * phase + 2. * q.y) + .027 * cos(4. * phase - q.y);
  vLocal = position; vPanel = aPanel;
  vSide = cos(theta + yaw + .45);
  vFold = uv.x * 8. + aSeed.x;
  q.xz = mat2(cos(yaw), sin(yaw), -sin(yaw), cos(yaw)) * q.xz;
  q.xy = mat2(cos(tilt), sin(tilt), -sin(tilt), cos(tilt)) * q.xy;
  q.y *= aMir;
  if (aMir < 0.) q.x += .025 * sin(q.y * 75. + uTime * 2. + aSeed.y * 18.);
  gl_Position = projectionMatrix * viewMatrix * vec4(center + q, 1.);
}`;
const PAPER_FRAG = /* glsl */`
precision highp float;
uniform float uAlpha;
varying vec3 vLocal;
varying float vPanel, vSide, vFold, vFade, vFlick, vFog, vSeed, vMir;
void main(){
  if (vMir < 0.) discard;
  float h = clamp((vLocal.y + .32) / .71, 0., 1.);
  // Rice paper transmits most strongly near the burner. A small off-centre source
  // preserves the shadowed shoulder and the crease on each hand-folded panel.
  float radial = length(vLocal.xz - vec2(.033,-.020));
  float dh = vLocal.y + .22;
  float hot = .068 / (.030 + radial*radial + dh*dh*1.53);
  float seam = 1. - smoothstep(.022,.11,abs(fract(vFold)-.5));
  float fold = sin(6.2831853*vFold + 1.3*h);
  float fibers = .030*sin(vLocal.x*51.+vLocal.y*22.+vSeed*19.)
               + .018*sin(vLocal.z*59.-vLocal.y*47.);
  vec3 shade = mix(vec3(.40,.145,.075),vec3(.64,.27,.11),vSeed);
  vec3 light = shade + vec3(1.0,.86,.55)*hot*vFlick;
  light *= (.79+.21*vSide+fibers+.044*fold)*(1.-.17*seam);
  vec3 color = vPanel>1.5 ? vec3(1.4,1.19,.74)*vFlick :
               vPanel>.5 ? vec3(.32,.15,.062) : light;
  color = mix(color,vec3(.50,.36,.27),min(vFog*.62,.8));   // 遠的那些被霧吃掉輪廓，只剩一團暖光
  float alpha = clamp(1.52*vFade*uAlpha,0.,.94);
  gl_FragColor = vec4(color,alpha);
}`;

// 雨：空中的雨絲是畫面上的三層細線（近的長而亮、遠的短而密）；真正的重點在水面——每一滴都丟進漣漪模擬，倒影被打碎
const RAIN_FRAG = /* glsl */`
precision highp float;
uniform float uTime, uRain, uAspect; uniform vec2 uRes; uniform vec3 uAmb;
float h11(float p){ p = fract(p * 0.1031); p *= p + 33.33; p *= p + p; return fract(p); }
void main(){
  vec2 uv = gl_FragCoord.xy / uRes; uv.x *= uAspect; float acc = 0.0;
  for (int i = 0; i < 3; i++) {
    float fi = float(i) * 0.5, sc = mix(34.0, 120.0, fi);
    float qx = (uv.x + uv.y * 0.07) * sc, col = floor(qx), fx = fract(qx);
    float y = uv.y * mix(1.3, 3.4, fi) + uTime * mix(2.7, 1.5, fi) * (0.8 + 0.4 * h11(col + fi * 17.0)) + h11(col * 1.7 + fi * 5.0) * 10.0;
    float seg = fract(y), on = step(h11(col * 3.1 + floor(y) * 7.7 + fi * 3.0), 0.26 * uRain), len = mix(0.42, 0.2, fi);
    acc += on * smoothstep(0.0, 0.06, seg) * (1.0 - smoothstep(len * 0.6, len, seg)) * (1.0 - smoothstep(0.0, 0.5, abs(fx - 0.5) * mix(10.0, 4.5, fi))) * mix(0.55, 0.2, fi);
  }
  gl_FragColor = vec4((vec3(0.62, 0.68, 0.82) * uAmb + vec3(0.1, 0.07, 0.04)) * acc * 0.3, 1.0);
}`;

const LAMPGLOW_FRAG = /* glsl */`
precision highp float;
uniform vec2 uCenter, uRes; uniform float uRadius, uGain, uTime, uStreak;
void main(){
  vec2 p = (gl_FragCoord.xy / uRes * 2.0 - 1.0 - uCenter) * vec2(uRes.x / uRes.y, 1.0) / uRadius;
  float d = length(p), halo = exp(-d * d * 0.55) * 0.16 + exp(-d * d * 0.09) * 0.045;
  // 水裡的倒影：燈正下方一道被水波切碎的暖光
  float below = -p.y - 1.4, wob = sin(below * 5.5 + uTime * 1.7) * 0.22 + sin(below * 13.0 - uTime * 2.6) * 0.1;
  float streak = step(0.0, below) * exp(-pow((p.x + wob) / 0.7, 2.0)) * exp(-below * 0.55) * (0.55 + 0.45 * sin(below * 21.0 + uTime * 3.1)) * 0.2 * uStreak;
  gl_FragColor = vec4(vec3(1.0, 0.62, 0.3) * (halo + streak) * uGain, 1.0);
}`;
// 自己那艘船（R7）：每一站另外算一張「船層」——同一台相機、只有船入鏡（連同燈芯的泛光）。那盞燈照在水上與霧裡的光留在各站的提燈層裡。
// 船跟著鏡頭走，所以這一層放在船的座標裡：網格用船層自己的距離圖，畫的時候整片跟著船的位置與方向搬到現在這一格。
// 兩站之間交疊時，兩張船層落在同一個地方（同一艘船、同一個相對視點），不會出現兩艘船；船頭是真的透視，不是拉伸的貼圖。
const BOAT_VERT = /* glsl */`
varying vec3 vSt, vW; uniform float uDrop;
void main(){
  vSt = position; vec4 w = modelMatrix * vec4(position, 1.0); vW = w.xyz;
  gl_Position = projectionMatrix * viewMatrix * w; gl_Position.y += uDrop * gl_Position.w;
}`;
const BOAT_FRAG = /* glsl */`
precision highp float;
uniform sampler2D tBoat, tMask; uniform vec4 uBox; uniform vec2 uPlateTan, uInset, uRes, uLayout, uCSky, uCSun, uCLan, uCWin, uCGlow;
uniform vec3 uPO, uPR, uPU, uPF;
uniform vec3 uWSky, uWSun, uWLan, uWWin; uniform float uExpo, uOpacity, uAddW, uTime, uCalm, uSeed, uAspect, uBase, uGlowK;
varying vec3 vSt, vW;
${GRAIN_GLSL}
${LIGHT_COLOR_GLSL}
float bn(vec2 p){ vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f); return mix(mix(h21(i), h21(i + vec2(1.0, 0.0)), f.x), mix(h21(i + vec2(0.0, 1.0)), h21(i + vec2(1.0, 1.0)), f.x), f.y); }
vec4 tileAt(vec2 t, vec2 cell){ t = clamp(t, uInset, 1.0 - uInset); return texture2D(tBoat, vec2((cell.x + t.x) / uLayout.x, 1.0 - (cell.y + t.y) / uLayout.y)); }
vec3 lift(vec3 x){ return max(grade(vec3(uBase) + x) - grade(vec3(uBase)), 0.0); }   // 加在已經調好色的畫面上：取曲線在這個亮度附近的增量
void main(){
  vec3 pd = vSt - uPO;
  vec2 p = 0.5 + 0.5 * vec2(dot(pd, uPR), dot(pd, uPU)) / (max(dot(pd, uPF), 1e-4) * uPlateTan);
  vec2 t = vec2((p.x - uBox.x) / (uBox.z - uBox.x), ((1.0 - p.y) - uBox.y) / (uBox.w - uBox.y));
  if (t.x < 0.0 || t.x > 1.0 || t.y < 0.0 || t.y > 1.0) discard;
  vec4 sky = tileAt(t, uCSky);
  float a = sky.a;
  vec3 boat = dec(sky.rgb) * uWSky + dec(tileAt(t, uCSun).rgb) * uWSun + dec(tileAt(t, uCLan).rgb) * uWLan + dec(tileAt(t, uCWin).rgb) * uWWin;
  vec3 cb = finish(grade(boat * uExpo), gl_FragCoord.xy / uRes, uAspect, uSeed);
  vec3 light = dec(tileAt(t, uCGlow).rgb) * uGlowK;       // 燈芯的泛光：離線算的光暈只留一成，竹骨與墨紋才不會被一團橘光蓋掉
  vec3 add = lift(light * uWLan.x * uExpo);
  vec2 v = gl_FragCoord.xy / uRes - vec2(0.5, 0.56); v.x *= clamp(uAspect, 0.75, 1.3);
  add *= 1.0 - 0.3 * smoothstep(0.32, 1.0, length(v) * 1.35);
  // Inside the boat silhouette the underlying linear radiance is known. A bright
  // paper shade has less headroom for bloom than the surrounding dark water.
  vec3 litSurface = finish(grade((boat + light * uWLan.x) * uExpo), gl_FragCoord.xy / uRes, uAspect, uSeed);
  add = mix(add, max(litSurface - cb, vec3(0.0)), a * 0.78);
  gl_FragColor = vec4(cb * a * uOpacity + add * uAddW, a * uOpacity);
}`;
const SPRITE_VERT = /* glsl */`uniform vec4 uRect; varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(mix(uRect.xy, uRect.zw, uv), 0.0, 1.0); }`;
const SPRITE_FRAG = /* glsl */`
precision highp float;
uniform sampler2D tMap; uniform float uSeed, uAspect, uTone; uniform vec2 uRes, uBlur;
uniform bool uLayered; uniform vec2 uAtlasInset, uLightTile, uLanternOffset;
uniform vec3 uProwRows;
uniform vec3 uWSky, uWSun, uWLan, uWWin; uniform float uExpo;
varying vec2 vUv;
${GRAIN_GLSL}
${LIGHT_COLOR_GLSL}
vec4 foregroundLight(vec2 uv, float row) {
  uv.y += row;
  vec2 across = vec2(uLightTile.x, 0.0);
  vec4 sky = texture2D(tMap, uv);
  vec3 sun = dec(texture2D(tMap, uv + across).rgb);
  vec3 lan = dec(texture2D(tMap, uv + uLanternOffset).rgb);
  vec3 win = dec(texture2D(tMap, uv + uLanternOffset + across).rgb);
  return vec4(dec(sky.rgb) * uWSky + sun * uWSun + lan * uWLan + win * uWWin, sky.a);
}
void main(){
  if (uLayered) {
    vec2 uv = clamp(vUv * uLightTile, uAtlasInset, uLightTile - uAtlasInset);
    vec4 light = foregroundLight(uv, uProwRows.x);
    if (uProwRows.z > 0.0) light = mix(light, foregroundLight(uv, uProwRows.y), uProwRows.z);
    gl_FragColor = vec4(finish(grade(light.rgb * uExpo), gl_FragCoord.xy / uRes, uAspect, uSeed), light.a);
    return;
  }
  vec4 s = vec4(0.0); float wsum = 0.0;
  for (int i = 0; i < 13; i++) {
    float a = float(i) * 2.399963, r = sqrt((float(i) + 0.5) / 13.0);
    vec4 t = texture2D(tMap, clamp(vUv + uBlur * r * vec2(cos(a), sin(a)), vec2(0.002), vec2(0.998)));
    s += vec4(t.rgb * t.a, t.a); wsum += 1.0;
  }
  s /= wsum; vec3 c = s.rgb / max(s.a, 1e-3) * uTone * vec3(0.92, 0.97, 1.06);
  // 朝上的邊接得到天光：沿輪廓的上緣補一道很窄的冷色亮邊，船頭才讀得出是木頭的形狀，不是一塊黑色剪影
  float up1 = texture2D(tMap, clamp(vUv + vec2(0.0, uBlur.y * 1.6), vec2(0.002), vec2(0.998))).a, up2 = texture2D(tMap, clamp(vUv + vec2(uBlur.x * 0.9, uBlur.y * 1.2), vec2(0.002), vec2(0.998))).a;
  float rim = clamp(s.a - 0.5 * (up1 + up2), 0.0, 1.0);
  c += vec3(0.34, 0.37, 0.5) * rim * 0.55 + vec3(0.5, 0.36, 0.2) * rim * 0.12;
  gl_FragColor = vec4(finish(c, gl_FragCoord.xy / uRes, uAspect, uSeed), s.a * smoothstep(0.0, 0.03, vUv.y + 1.0));
}`;

/* ---------- 主體 ---------- */
export function createCanal(canvas, { reducedMotion = false, onReady = () => {}, onFail = () => {} } = {}) {
  let renderer;
  let contextLost = false;
  try {
    renderer = new THREE.WebGLRenderer({ canvas, antialias: false, alpha: false, powerPreference: 'high-performance' });
  } catch (err) {
    return null;
  }
  const touchScreen = matchMedia('(pointer: coarse)');
  const pinned = window.CANAL_QUALITY === 'high';
  const mobileBudget = () => touchScreen.matches && !pinned;
  const ink = new THREE.Color(INK);
  renderer.setClearColor(ink, 1);
  renderer.toneMapping = THREE.NoToneMapping;
  renderer.autoClear = false; renderer.info.autoReset = false;
  const rand = mulberry(20261126);
  const camera = new THREE.PerspectiveCamera(38, 1.6, 0.1, 600);
  const camPos = new THREE.Vector3(-0.95, 1.12, 5.3), camTgt = new THREE.Vector3(0.75, 1.0, -5.7);
  let camFov = 35;
  const bowW = new THREE.Vector3(0.372, 0, -5.764), sternW = new THREE.Vector3(1.628, 0, -0.636);   // 屋形船的首尾（底圖的說明檔裡有就以它為準）
  const asset = (f) => new URL('../assets/plates/' + f, import.meta.url).href;
  function stationImage(owner, station, suffix) {
    if (!station.useMaster && station.name === 'hero' && suffix === '.jpg') {
      const poster = document.querySelector('.canal-poster img')?.currentSrc;
      if (poster === asset(owner.dev + '-hero.webp')) return poster;
      return asset(owner.dev + '-hero.jpg');
    }
    const folder = station.bundle ? station.bundle + '/' : '';
    const full = folder && station.useMaster && suffix !== '-d.png' ? 'full/' : '';
    return asset(folder + full + owner.dev + '-' + station.name + suffix);
  }

  /* 漣漪模擬（固定解析度，與畫面無關） */
  const ext = renderer.extensions;
  const simOK = renderer.capabilities.isWebGL2 && (ext.has('EXT_color_buffer_float') || ext.has('EXT_color_buffer_half_float'));
  const rtOpts = { type: THREE.HalfFloatType, format: THREE.RGBAFormat, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter, depthBuffer: false, stencilBuffer: false };
  let simA = new THREE.WebGLRenderTarget(SIM_W, SIM_H, rtOpts), simB = new THREE.WebGLRenderTarget(SIM_W, SIM_H, rtOpts);
  const probeRT = new THREE.WebGLRenderTarget(8, 8, { depthBuffer: false, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter });
  const probeBuf = new Uint8Array(8 * 8 * 4);
  const fsCam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
  const fsGeo = new THREE.PlaneGeometry(2, 2);
  const drops = [new THREE.Vector4(), new THREE.Vector4(), new THREE.Vector4(), new THREE.Vector4()];
  const hullMap = { value: hullField(null) };
  let hullKey = '';
  const simMat = new THREE.ShaderMaterial({
    vertexShader: FS_TRI, fragmentShader: SIM_FRAG, depthTest: false, depthWrite: false,
    uniforms: { tPrev: { value: null }, tHull: hullMap, uCrossHull: { value: new THREE.Vector2(1, 0) }, uTick: { value: 0 }, uTexel: { value: new THREE.Vector2(1 / SIM_W, 1 / SIM_H) }, uWorld: { value: new THREE.Vector2(DOMAIN.w, DOMAIN.l) }, uDrops: { value: drops } },
  });
  const probeMat = new THREE.ShaderMaterial({
    vertexShader: FS_TRI, fragmentShader: PROBE_FRAG, depthTest: false, depthWrite: false,
    uniforms: { tSim: { value: null }, uTexel: { value: new THREE.Vector2(1 / SIM_W, 1 / SIM_H) } },
  });
  const fsMesh = new THREE.Mesh(fsGeo, simMat); fsMesh.frustumCulled = false;
  const fsScene = new THREE.Scene(); fsScene.add(fsMesh);
  const dropQueue = [];
  const stats = { frames: 0, simSteps: 0, resets: 0, probes: 0, lastProbe: null, simOK, plates: 0, relitStations: 0, relights: 0 };

  function clearSim() {
    if (contextLost) return;
    simMat.uniforms.uTick.value = 0;
    renderer.setClearColor(0x000000, 0);
    for (const rt of [simA, simB]) { renderer.setRenderTarget(rt); renderer.clear(); }
    renderer.setRenderTarget(null);
    renderer.setClearColor(ink, 1);
  }
  function queueDrop(x, z, radius, strength) {
    const u = (x - DOMAIN.x0) / DOMAIN.w, v = (z - DOMAIN.z0) / DOMAIN.l;
    if (u < 0 || u > 1 || v < 0.02 || v > 0.98) return;
    if (dropQueue.length < 16) dropQueue.push([u, v, radius, strength]);
  }
  function stepSim() {
    for (let i = 0; i < 4; i++) {
      const d = dropQueue.shift();
      if (d) drops[i].set(d[0], d[1], d[2], d[3]); else drops[i].set(0, 0, 1, 0);
    }
    fsMesh.material = simMat;
    simMat.uniforms.uTick.value += SIM_STEP;
    simMat.uniforms.tPrev.value = simA.texture;
    renderer.setRenderTarget(simB); renderer.render(fsScene, fsCam);
    const t = simA; simA = simB; simB = t;
    renderer.setRenderTarget(null);
    stats.simSteps++;
  }
  // 表面連續性檢查：非有限值或相鄰格落差過大即視為斷裂，清空重來
  function drawProbe() {
    fsMesh.material = probeMat;
    probeMat.uniforms.tSim.value = simA.texture;
    renderer.setRenderTarget(probeRT); renderer.render(fsScene, fsCam);
    renderer.setRenderTarget(null);
  }
  function checkProbe(pixels) {
    let mh = 0, ms = 0, bad = 0;
    for (let i = 0; i < 64; i++) { mh = Math.max(mh, pixels[i * 4]); ms = Math.max(ms, pixels[i * 4 + 1]); bad = Math.max(bad, pixels[i * 4 + 2]); }
    const res = { sim: true, maxHeight: +(mh / 255).toFixed(3), maxStep: +(ms / 255 / 2).toFixed(4), finite: bad === 0 };
    res.ok = res.finite && res.maxStep < 0.2 && res.maxHeight < 0.95;
    stats.probes++; stats.lastProbe = res;
    if (!res.ok) { clearSim(); stats.resets++; }
    return res;
  }

  function probe() {
    if (!simOK) return { ok: true, sim: false };
    drawProbe();
    renderer.readRenderTargetPixels(probeRT, 0, 0, 8, 8, probeBuf);
    return checkProbe(probeBuf);
  }
  const healthPixels = new Uint8Array(probeBuf.length);
  let healthPending = false, contextGeneration = 0;
  function monitorWater() {
    if (healthPending) return;
    const generation = contextGeneration;
    healthPending = true;
    drawProbe();
    renderer.readRenderTargetPixelsAsync(probeRT, 0, 0, 8, 8, healthPixels)
      .then(() => { if (!contextLost && generation === contextGeneration) checkProbe(healthPixels); })
      .catch(() => { /* Retry at the next scheduled check after driver recovery. */ })
      .finally(() => { healthPending = false; });
  }

  /* 底圖：每一站一張圖、一張距離圖、一張水面遮罩 */
  const shared = {
    uFillOnly: { value: false }, uIsolated: { value: false }, tHull: hullMap,
    uPortLamps: { value: Array.from({ length: 3 }, () => new THREE.Vector4(0, 0, 0, 0)) },
    uBoatCenter: { value: new THREE.Vector2() }, uPortSide: { value: new THREE.Vector2() }, uHasPortLamps: { value: false },
    tSim: { value: null }, uDomain: { value: new THREE.Vector4(DOMAIN.x0, DOMAIN.z0, DOMAIN.w, DOMAIN.l) }, uSimTexel: { value: new THREE.Vector2(1 / SIM_W, 1 / SIM_H) },
    uTime: { value: 0 }, uSimOn: { value: simOK ? 1 : 0 }, uSeed: { value: 0 }, uAspect: { value: 1.6 }, uRes: { value: new THREE.Vector2(1, 1) }, uCalm: { value: 1 }, uLive: { value: 1 }, uDawn: { value: 0 }, uMist: { value: 0.62 }, uWaterMist: { value: 0.6 }, uBoatGlow: { value: 0.1 }, uHalo: { value: 0.5 }, uLamp: { value: 1 }, uView: { value: 0 }, uWire: { value: 0 }, uWx: { value: new THREE.Vector3(1, 1, 1) }, uWy: { value: new THREE.Vector3(1, 1, 1) }, uRain: { value: 0 }, uSplit: { value: 0.5 }, uAmb: { value: new THREE.Vector3(1, 1, 1) },
    uRight: { value: new THREE.Vector3(1, 0, 0) }, uFwd: { value: new THREE.Vector3(0, 0, -1) },
    uBoatBase: { value: 0.05 },
  };
  const rainMat = new THREE.ShaderMaterial({ vertexShader: FS_TRI, fragmentShader: RAIN_FRAG, transparent: true, depthTest: false, depthWrite: false, blending: THREE.AdditiveBlending, uniforms: { uTime: shared.uTime, uRain: { value: 0 }, uAspect: shared.uAspect, uRes: shared.uRes, uAmb: shared.uAmb } });
  const rain = { k: 0, on: false, acc: 0 };
  /* 螢火蟲 */
  const FLY_N = 44, flyGeo = new THREE.BufferGeometry();
  { const sd = new Float32Array(FLY_N * 8), mr = new Float32Array(FLY_N * 2), fr = mulberry(77);
    for (let i = 0; i < FLY_N; i++) { const v = [fr(), fr(), fr(), fr()]; for (let k = 0; k < 2; k++) { sd.set(v, (i * 2 + k) * 4); mr[i * 2 + k] = k ? -1 : 1; } }
    flyGeo.setAttribute('position', new THREE.BufferAttribute(new Float32Array(FLY_N * 6), 3)); flyGeo.setAttribute('aSeed', new THREE.BufferAttribute(sd, 4)); flyGeo.setAttribute('aMir', new THREE.BufferAttribute(mr, 1)); }
  const flyMat = new THREE.ShaderMaterial({ vertexShader: FLY_VERT, fragmentShader: FLY_FRAG, transparent: true, depthTest: true, depthWrite: false, blending: THREE.AdditiveBlending, uniforms: { uTime: { value: 0 }, uScale: { value: 1 }, uAlpha: { value: 0 } } });
  const flies = new THREE.Points(flyGeo, flyMat); flies.frustumCulled = false;
  const flyScene = new THREE.Scene(); flyScene.add(flies);
  const SKYL_N = 64, skylGeo = new THREE.BufferGeometry();
  { const sd = new Float32Array(SKYL_N * 8), mr = new Float32Array(SKYL_N * 2), fr = mulberry(1203);
    for (let i = 0; i < SKYL_N; i++) { const v = [fr(), fr(), fr(), fr()]; for (let k = 0; k < 2; k++) { sd.set(v, (i * 2 + k) * 4); mr[i * 2 + k] = k ? -1 : 1; } }
    skylGeo.setAttribute('position', new THREE.BufferAttribute(new Float32Array(SKYL_N * 6), 3)); skylGeo.setAttribute('aSeed', new THREE.BufferAttribute(sd, 4)); skylGeo.setAttribute('aMir', new THREE.BufferAttribute(mr, 1)); }
  const skylMat = new THREE.ShaderMaterial({ vertexShader: SKYL_VERT, fragmentShader: SKYL_FRAG, transparent: true, depthTest: true, depthWrite: false, blending: THREE.AdditiveBlending, uniforms: { uTime: { value: 0 }, uScale: { value: 1 }, uAlpha: { value: 0 }, uCamY: { value: 1 } } });
  const skyl = new THREE.Points(skylGeo, skylMat); skyl.frustumCulled = false;
  const skylScene = new THREE.Scene(); skylScene.add(skyl);
  {
    const paperGeo = new THREE.InstancedBufferGeometry();
    // Rings describe the open mouth, folded paper shell, closed top and small fuel cell.
    const verts = [], tex = [], surface = [], indices = [];
    function shellRing(y0, r0, y1, r1, part) {
      const first = verts.length / 3, sides = 14;
      for (let i = 0; i <= sides; i++) {
        const phi = i / sides * Math.PI * 2, c = Math.cos(phi), z = Math.sin(phi);
        for (const [y, r] of [[y0,r0],[y1,r1]]) {
          verts.push(c*r, y, z*r); tex.push(i/sides, y + .32); surface.push(part);
        }
        if (i < sides) {
          const j = first + 2*i;
          indices.push(j, j+1, j+3, j, j+3, j+2);
        }
      }
    }
    shellRing(-.325,.125,-.31,.137,1);
    shellRing(-.31,.137,-.19,.197,0);
    shellRing(-.19,.197,.17,.224,0);
    shellRing(.17,.224,.325,.184,0);
    shellRing(.325,.184,.39,.09,0);
    shellRing(.39,.09,.398,0,0);
    shellRing(-.35,.035,-.27,.048,2);
    shellRing(-.27,.048,-.17,0,2);
    paperGeo.setIndex(indices);
    paperGeo.setAttribute('position',new THREE.Float32BufferAttribute(verts,3));
    paperGeo.setAttribute('uv',new THREE.Float32BufferAttribute(tex,2));
    paperGeo.setAttribute('aPanel',new THREE.Float32BufferAttribute(surface,1));
    paperGeo.setAttribute('aSeed',new THREE.InstancedBufferAttribute(skylGeo.getAttribute('aSeed').array,4));
    paperGeo.setAttribute('aMir',new THREE.InstancedBufferAttribute(skylGeo.getAttribute('aMir').array,1));
    paperGeo.instanceCount = SKYL_N * 2;
    const paperMat = new THREE.ShaderMaterial({vertexShader:PAPER_VERT,fragmentShader:PAPER_FRAG,
      uniforms:skylMat.uniforms,transparent:true,depthTest:true,depthWrite:false,side:THREE.DoubleSide});
    paperMat.forceSinglePass = true;
    const paper = new THREE.Mesh(paperGeo,paperMat);
    paper.frustumCulled = false;
    paper.renderOrder = 1;
    skylScene.add(paper);
  }

  const lanterns = { k: 0, on: false, t0: 0 };
  const lampGlowMat = new THREE.ShaderMaterial({ vertexShader: FS_TRI, fragmentShader: LAMPGLOW_FRAG, transparent: true, depthTest: false, depthWrite: false, blending: THREE.AdditiveBlending, uniforms: { uCenter: { value: new THREE.Vector2() }, uRes: shared.uRes, uRadius: { value: 0.1 }, uGain: { value: 0 }, uStreak: { value: 1 }, uTime: shared.uTime } });
  const PROW_LAMP_UV = { desk: [0.128, 0.371, 0.165], m390: [0.222, 0.344, 0.16] };   // 提燈在船頭貼圖裡的位置（u、v 從左上起算）與半高
  const flySize = new THREE.Vector2();
  let set = null;          // { dev, p, meta, stations: [...沿水路排好], extra: {...}, prow }
  let ready = false;
  const scenes = [new THREE.Scene(), new THREE.Scene()];   // 後面那一站鋪底、前面那一站疊上去
  const spriteScene = new THREE.Scene();
  const up = new THREE.Vector3(0, 1, 0);

  function loadImage(url, avifUrl) {
    return new Promise((resolve, reject) => {
      const image = new Image();
      image.decoding = 'async';
      if (avifUrl) {
        const picture = document.createElement('picture');
        const source = document.createElement('source');
        source.type = 'image/avif';
        source.srcset = avifUrl;
        picture.append(source, image);
      }
      image.onload = () => resolve(image);
      image.onerror = () => {
        if (avifUrl && image.currentSrc === avifUrl) resolve(loadImage(url));
        else reject(new Error('image ' + url));
      };
      image.src = url;
    });
  }
  function constrainedConnection() {
    const connection = navigator.connection;
    if (connection?.saveData || ['slow-2g', '2g', '3g'].includes(connection?.effectiveType)) return true;
    // A slow poster transfer is also observable in browsers without Network Information.
    const poster = document.querySelector('.canal-poster img')?.currentSrc;
    const entries = poster && performance.getEntriesByName(poster, 'resource');
    const entry = entries && entries[entries.length - 1];
    if (!entry?.transferSize || !entry.responseStart) return false;
    const milliseconds = entry.responseEnd - entry.responseStart;
    return milliseconds > 250 && entry.encodedBodySize * 8 < 4000 * milliseconds;
  }
  async function loadPixels(url) {   // 距離圖要的是原始位元組：不做色彩轉換
    const response = await fetch(url);
    if (!response.ok) throw new Error(`Depth map unavailable (HTTP ${response.status})`);
    const blob = await response.blob();
    const bmp = await createImageBitmap(blob, { colorSpaceConversion: 'none', premultiplyAlpha: 'none' });
    const cv = document.createElement('canvas'); cv.width = bmp.width; cv.height = bmp.height;
    const cx = cv.getContext('2d', { willReadFrequently: true }); cx.drawImage(bmp, 0, 0);
    bmp.close();
    return cx.getImageData(0, 0, cv.width, cv.height);
  }
  function tex(img, linear = true, mips = false) {   // mips：底圖要有逐級縮小的版本，光暈與霧色取的是很糊的那幾級
    const t = new THREE.Texture(img); t.colorSpace = THREE.NoColorSpace; t.generateMipmaps = mips;
    t.minFilter = mips ? THREE.LinearMipmapLinearFilter : linear ? THREE.LinearFilter : THREE.NearestFilter; t.magFilter = linear ? THREE.LinearFilter : THREE.NearestFilter; t.wrapS = t.wrapT = THREE.ClampToEdgeWrapping; t.needsUpdate = true; return t;
  }
  // Handing several screen-sized images to the GPU in the very frame that first shows them is the stutter
  // felt while scrolling. Once the scene is running, new images go up one per frame, ahead of use.
  const uploads = [];
  const nextTick = (fn) => (document.hidden ? setTimeout(fn, 16) : requestAnimationFrame(() => fn()));
  let uploadsPaused=false;
  function pumpUploads() {
    if(boarding || roomBays.active){uploadsPaused=true;return;}
    const job = uploads.shift();
    if (job) { if (!contextLost) renderer.initTexture(job.texture); job.done(job.texture); }
    if (uploads.length) nextTick(pumpUploads);
  }
  function warm(texture,priority=false) {
    if (!ready || !moving) return Promise.resolve(texture);   // 第一張畫面與靜止模式：不必等
    return new Promise(done=>{
      const job={texture,done,priority};
      if(priority)uploads.unshift(job);else uploads.push(job);
      if(uploads.length===1&&!uploadsPaused)nextTick(pumpUploads);
    });
  }
  function auxiliarySize(image) {
    // Edge softness and lamp streaks describe the scene, independent of the master plate resolution.
    const scale = Math.min(0.25, 468 / Math.max(image.width, image.height));
    return [Math.max(64, Math.round(image.width * scale)), Math.max(64, Math.round(image.height * scale))];
  }
  function edgeTex(msk) {   // 水面遮罩縮小後糊開（三次方框模糊 ≈ 高斯）：水域內部是 1、邊上是 0.5、往外是 0
    const [w, h] = auxiliarySize(msk);
    const cv = document.createElement('canvas'); cv.width = w; cv.height = h;
    const cx = cv.getContext('2d', { willReadFrequently: true }); cx.drawImage(msk, 0, 0, w, h);
    const src = cx.getImageData(0, 0, w, h).data; let a = new Float32Array(w * h), b = new Float32Array(w * h);
    for (let i = 0; i < w * h; i++) a[i] = src[i * 4] / 255;
    const r = 3, n = 2 * r + 1;
    for (let pass = 0; pass < 3; pass++) {
      for (let y = 0; y < h; y++) { let acc = 0; const o = y * w; for (let k = -r; k <= r; k++) acc += a[o + Math.min(w - 1, Math.max(0, k))]; for (let x = 0; x < w; x++) { b[o + x] = acc / n; acc += a[o + Math.min(w - 1, x + r + 1)] - a[o + Math.max(0, x - r)]; } }
      for (let x = 0; x < w; x++) { let acc = 0; for (let k = -r; k <= r; k++) acc += b[Math.min(h - 1, Math.max(0, k)) * w + x]; for (let y = 0; y < h; y++) { a[y * w + x] = acc / n; acc += b[Math.min(h - 1, y + r + 1) * w + x] - b[Math.max(0, y - r) * w + x]; } }
    }
    const out = new Uint8Array(w * h * 4);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { const v = Math.round(a[(h - 1 - y) * w + x] * 255), k = (y * w + x) * 4; out[k] = out[k + 1] = out[k + 2] = v; out[k + 3] = 255; }
    const t = new THREE.DataTexture(out, w, h, THREE.RGBAFormat); t.colorSpace = THREE.NoColorSpace; t.minFilter = t.magFilter = THREE.LinearFilter; t.wrapS = t.wrapT = THREE.ClampToEdgeWrapping; t.needsUpdate = true; return t;
  }
  function glowTex(img) {   // 很亮的暖色（燈、亮著的紙窗）往畫面下方拖成一道，越遠越淡：水面拿它當燈影的長光
    const [w, h] = auxiliarySize(img);
    const cv = document.createElement('canvas'); cv.width = w; cv.height = h;
    const cx = cv.getContext('2d', { willReadFrequently: true }); cx.drawImage(img, 0, 0, w, h);
    const src = cx.getImageData(0, 0, w, h).data;
    const decay = Math.exp(-1 / (h * 0.3));
    const weights = Array.from({ length: 9 }, (_, i) => Math.exp(-((i - 4) ** 2) / 6.5));
    const weightSum = weights.reduce((sum, weight) => sum + weight, 0);
    const neighbors = new Int32Array(w * weights.length);
    for (let x = 0; x < w; x++) {
      for (let tap = 0; tap < weights.length; tap++) {
        neighbors[x * weights.length + tap] = 3 * Math.max(0, Math.min(w - 1, x + tap - 4));
      }
    }
    // Each row only depends on the light immediately above it. A column that
    // has never seen a warm highlight cannot contribute to the horizontal blur.
    const trail = new Float32Array(w * 3);
    const litColumn = new Uint8Array(w);
    const blurColumn = new Uint8Array(w);
    const out = new Uint8Array(w * h * 4);
    const smooth = (lo, hi, value) => {
      const t = Math.min(1, Math.max(0, (value - lo) / (hi - lo)));
      return t * t * (3 - 2 * t);
    };
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        const pixel = (y * w + x) * 4;
        const red = src[pixel] / 255, blue = src[pixel + 2] / 255;
        const energy = smooth(0.62, 0.8, red) * smooth(0.1, 0.3, red - blue);
        if (!litColumn[x]) {
          if (!energy) continue;
          litColumn[x] = 1;
          blurColumn.fill(1, Math.max(0, x - 4), Math.min(w, x + 5));
        }
        const at = 3 * x;
        trail[at] = Math.max(red * energy, trail[at] * decay);
        trail[at + 1] = Math.max(src[pixel + 1] / 255 * energy, trail[at + 1] * decay);
        trail[at + 2] = Math.max(blue * energy, trail[at + 2] * decay);
      }
      for (let x = 0; x < w; x++) {
        const pixel = ((h - 1 - y) * w + x) * 4;
        out[pixel + 3] = 255;
        if (!blurColumn[x]) continue;
        let red = 0, green = 0, blue = 0;
        for (let tap = 0; tap < weights.length; tap++) {
          const at = neighbors[x * weights.length + tap], weight = weights[tap];
          red += trail[at] * weight;
          green += trail[at + 1] * weight;
          blue += trail[at + 2] * weight;
        }
        out[pixel] = Math.round(255 * red / weightSum);
        out[pixel + 1] = Math.round(255 * green / weightSum);
        out[pixel + 2] = Math.round(255 * blue / weightSum);
      }
    }
    const t = new THREE.DataTexture(out, w, h, THREE.RGBAFormat); t.colorSpace = THREE.NoColorSpace; t.minFilter = t.magFilter = THREE.LinearFilter; t.wrapS = t.wrapT = THREE.ClampToEdgeWrapping; t.needsUpdate = true; return t;
  }
  function plateBasis(st) {   // 算圖那台相機的位置與三個軸：片段著色器用它把每一點投回底圖
    const o = new THREE.Vector3(...st.pos), f = new THREE.Vector3(...st.tgt).sub(o).normalize();
    const r = new THREE.Vector3().crossVectors(f, up).normalize(), u = new THREE.Vector3().crossVectors(r, f);
    return { uPO: { value: o }, uPR: { value: r }, uPU: { value: u }, uPF: { value: f } };
  }
  // The smoothed water depth uses a box window with shortened ends. Moving the
  // window by one cell changes only its first and last sample.
  function sumDepthAxis(values, mask, sums, counts, width, height, radius, vertical) {
    const length = vertical ? height : width;
    const lines = vertical ? width : height;
    const stride = vertical ? width : 1;
    for (let line = 0; line < lines; line++) {
      const start = vertical ? line : line * width;
      let sum = 0, count = 0;
      for (let i = 0; i <= Math.min(radius, length - 1); i++) {
        const at = start + i * stride;
        sum += values[at];
        count += mask[at];
      }
      for (let i = 0; i < length; i++) {
        const at = start + i * stride;
        sums[at] = sum;
        counts[at] = count;
        if (i >= radius) {
          const left = at - radius * stride;
          sum -= values[left];
          count -= mask[left];
        }
        if (i + radius + 1 < length) {
          const right = at + (radius + 1) * stride;
          sum += values[right];
          count += mask[right];
        }
      }
    }
  }
  function fitTexture(img) {   // 超過這台裝置 WebGL 最大貼圖邊長的圖：先在畫布上縮到放得下（不然整張會是黑的）
    const max = renderer.capabilities.maxTextureSize, w = img.naturalWidth || img.width, h = img.naturalHeight || img.height;
    if (Math.max(w, h) <= max) return img;
    const k = max / Math.max(w, h), cv = document.createElement('canvas'); cv.width = Math.floor(w * k); cv.height = Math.floor(h * k);
    cv.getContext('2d').drawImage(img, 0, 0, cv.width, cv.height); stats.downsized = (stats.downsized || 0) + 1; return cv;
  }
  function buildBoatGeometry(st, px) {   // 船層的網格：距離圖在算圖端已經補滿，沒有前後落差，直接攤開
    const [GW, GH] = st.bp.grid || st.grid, nx = GW + 1, ny = GH + 1, d = px.data;
    const pos = new Float32Array(nx * ny * 3), uv = new Float32Array(nx * ny * 2);
    const o = new THREE.Vector3(...st.pos), f = new THREE.Vector3(...st.tgt).sub(o).normalize();
    const r = new THREE.Vector3().crossVectors(f, up).normalize(), u = new THREE.Vector3().crossVectors(r, f);
    const th = st.tan, tw = th * st.aspect, v = new THREE.Vector3();
    for (let j = 0; j < ny; j++) {
      const b = (1 - 2 * j / GH) * th;
      for (let i = 0; i < nx; i++) {
        const k = j * nx + i, q = ((d[k * 4] << 8) | d[k * 4 + 1]) / 65535, dist = NEAR_Q / Math.max(q, NEAR_Q / FAR);
        v.copy(f).addScaledVector(r, (2 * i / GW - 1) * tw).addScaledVector(u, b).normalize().multiplyScalar(dist).add(o);
        pos[k * 3] = v.x; pos[k * 3 + 1] = v.y; pos[k * 3 + 2] = v.z; uv[k * 2] = i / GW; uv[k * 2 + 1] = 1 - j / GH;
      }
    }
    const idx = new Uint32Array(GW * GH * 6); let n = 0;
    for (let j = 0; j < GH; j++) for (let i = 0; i < GW; i++) { const a = j * nx + i, b2 = a + 1, c = a + nx, e = c + 1; idx[n++] = a; idx[n++] = c; idx[n++] = b2; idx[n++] = b2; idx[n++] = c; idx[n++] = e; }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setAttribute('uv', new THREE.BufferAttribute(uv, 2)); g.setIndex(new THREE.BufferAttribute(idx, 1));
    return g;
  }
  function buildGeometry(st, px, msk) {
    const [GW, GH] = st.grid, nx = GW + 1, ny = GH + 1, d = px.data;
    const pos = new Float32Array(nx * ny * 3), uv = new Float32Array(nx * ny * 2);
    const o = new THREE.Vector3(...st.pos), f = new THREE.Vector3(...st.tgt).sub(o).normalize();
    const r = new THREE.Vector3().crossVectors(f, up).normalize(), u = new THREE.Vector3().crossVectors(r, f);
    const th = st.tan, tw = th * st.aspect, v = new THREE.Vector3();
    // 距離圖先取鄰近的最小值：前景的輪廓往外多帶一格背景。站與站之間拉開的縫於是落在背景裡，不會把屋簷、柳條的邊撕成鋸齒
    const D0 = new Float32Array(nx * ny), D1 = new Float32Array(nx * ny);
    for (let k = 0; k < nx * ny; k++) { const q = ((d[k * 4] << 8) | d[k * 4 + 1]) / 65535; D0[k] = NEAR_Q / Math.max(q, NEAR_Q / FAR); }
    for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
      let m = 1e9;
      for (let dj = -1; dj <= 1; dj++) for (let di = -1; di <= 1; di++) { const jj = Math.min(ny - 1, Math.max(0, j + dj)), ii = Math.min(nx - 1, Math.max(0, i + di)); m = Math.min(m, D0[jj * nx + ii]); }
      D1[j * nx + i] = m;
    }
    // 水面的格點存的是「倒影有多遠」，倒影的輪廓上一格近一格遠。站與站之間移動時，每一格各自位移，水裡就出現一階一階的色塊。
    // 所以水面這一塊改用糊開的距離（只在水域內取平均、用對數距離）：移動時倒影是連續地滑過去，視差差一點看不出來，階梯看得出來
    if (msk) {
      const cv = document.createElement('canvas'); cv.width = nx; cv.height = ny;
      const cx = cv.getContext('2d', { willReadFrequently: true }); cx.drawImage(msk, 0, 0, nx, ny);
      const md = cx.getImageData(0, 0, nx, ny).data, W = new Float32Array(nx * ny);
      let A = new Float32Array(nx * ny), B = new Float32Array(nx * ny), WA = new Float32Array(nx * ny), WB = new Float32Array(nx * ny);
      for (let k = 0; k < nx * ny; k++) { W[k] = md[k * 4] > 127 ? 1 : 0; A[k] = W[k] * Math.log(D0[k]); WA[k] = W[k]; }
      const R = 6;
      for (let pass = 0; pass < 2; pass++) {
        sumDepthAxis(A, WA, B, WB, nx, ny, R, false);
        sumDepthAxis(B, WB, A, WA, nx, ny, R, true);
        for (let k = 0; k < nx * ny; k++) { if (WA[k] > 0) { A[k] = A[k] / WA[k] * W[k]; } WA[k] = W[k]; }
      }
      for (let k = 0; k < nx * ny; k++) if (W[k] > 0) D1[k] = Math.exp(A[k]);
      // 水域裡的小東西（落葉、細樁的倒影缺口）只佔一兩格：跟著周圍的水走，不然移動時會被拉成一根針
      for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
        const k = j * nx + i; if (W[k] > 0) continue;
        let a = 0, w = 0, n = 0;
        for (let dj = -2; dj <= 2; dj++) for (let di = -2; di <= 2; di++) { const jj = j + dj, ii = i + di; if (jj < 0 || jj >= ny || ii < 0 || ii >= nx) continue; n++; if (W[jj * nx + ii] > 0) { w++; a += A[jj * nx + ii]; } }
        if (w >= 0.72 * n) D1[k] = Math.exp(a / w);
      }
    }
    for (let j = 0; j < ny; j++) {
      const b = (1 - 2 * j / GH) * th;
      for (let i = 0; i < nx; i++) {
        const a = (2 * i / GW - 1) * tw, k = j * nx + i;
        const dist = D1[k];
        v.copy(f).addScaledVector(r, a).addScaledVector(u, b).normalize().multiplyScalar(dist).add(o);
        pos[k * 3] = v.x; pos[k * 3 + 1] = v.y; pos[k * 3 + 2] = v.z;
        uv[k * 2] = i / GW; uv[k * 2 + 1] = 1 - j / GH;
      }
    }
    const idx = new Uint32Array(GW * GH * 6);
    let n = 0;
    for (let j = 0; j < GH; j++) for (let i = 0; i < GW; i++) {
      const a = j * nx + i, b2 = a + 1, c = a + nx, e = c + 1;
      idx[n++] = a; idx[n++] = c; idx[n++] = b2; idx[n++] = b2; idx[n++] = c; idx[n++] = e;
    }
    // 每個格點和四鄰在網格上的距離差多少（取對數）：差得多的就是前景輪廓，換視點時會被拉開
    const seam = new Float32Array(nx * ny), L = new Float32Array(nx * ny);
    for (let k = 0; k < nx * ny; k++) L[k] = Math.log(Math.max(D1[k], 0.05));
    for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
      const k = j * nx + i; let r = 0;
      if (i > 0) r = Math.max(r, Math.abs(L[k] - L[k - 1])); if (i < GW) r = Math.max(r, Math.abs(L[k] - L[k + 1]));
      if (j > 0) r = Math.max(r, Math.abs(L[k] - L[k - nx])); if (j < GH) r = Math.max(r, Math.abs(L[k] - L[k + nx]));
      const x = Math.min(1, Math.max(0, (r - 0.16) / 0.3)); seam[k] = 1 - x * x * (3 - 2 * x);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setAttribute('uv', new THREE.BufferAttribute(uv, 2)); g.setAttribute('aSeam', new THREE.BufferAttribute(seam, 1)); g.setIndex(new THREE.BufferAttribute(idx, 1));
    return g;
  }
  async function loadDecodedImage(url, avifUrl) {
    const image = await loadImage(url, avifUrl);
    if (image.decode) {
      // Ask the browser to decode while the other camera inputs are still arriving.
      try { await image.decode(); } catch { /* onload already supplied a usable image */ }
    }
    return image;
  }
  async function loadStation(st, owner = set) {
    if (st.mesh || st.loading) return st.loading;
    // Choose once for this visit so the photograph, mask and light layers stay
    // at the same resolution if the visitor changes networks during download.
    st.useMaster = shouldUseMaster(owner, st);
    if (st.lightPreview && !lowMem && !noRelight) {
      const preview = loadImage(asset(st.lightPreview));
      st.previewRequest = preview;
      preview.then((img) => {
        if (owner.disposed || st.previewRequest !== preview) return;
        st.previewImage = img;
        if (owner === set && st.mesh && !moving && ready) render();
      }).catch(() => {}); // The independent full images can still supply all four lights.
    }
    st.loading = (async () => {
      // The opening shares its preloaded poster. Preserve that decode and first-paint path.
      const loadPhoto = st.name === 'hero' ? loadImage : loadDecodedImage;
      const boatFiles = st.bp ? Promise.all([loadDecodedImage(asset(st.bp.atlas)), loadPixels(asset(st.bp.depth))]).catch((error) => { console.warn(error); return null; }) : null;
      const [img, msk, px, boatInputs] = await Promise.all([loadPhoto(stationImage(owner, st, '.jpg')), loadPhoto(stationImage(owner, st, '-m.png')), loadPixels(stationImage(owner, st, '-d.png')), boatFiles]);
      if (owner.disposed || st.active === false) return;
      const made = [], stage = async (t) => { made.push(t); await warm(t); return t; };
      const tPlate = await stage(tex(img, true, true)), tMask = await stage(tex(msk)), tEdge = await stage(edgeTex(msk)), tGlow = await stage(glowTex(img));
      const geometry = buildGeometry(st, px, msk);
      if (ready && moving) await new Promise(nextTick);
      if (owner.disposed || st.active === false) { for (const t of made) t.dispose(); geometry.dispose(); return; }
      const mat = new THREE.ShaderMaterial({
        vertexShader: PLATE_VERT, fragmentShader: PLATE_FRAG, side: THREE.DoubleSide, transparent: true, depthTest: true, depthWrite: true,
        uniforms: { ...shared, tPlate: { value: tPlate }, tMask: { value: tMask }, tEdge: { value: tEdge }, tGlow: { value: tGlow }, uPlateTan: { value: new THREE.Vector2(st.tan * st.aspect, st.tan) }, ...plateBasis(st), uAlpha: { value: 1 }, uFeather: { value: 0 }, uTrust: { value: 0 }, uRelit: { value: 0 }, uGrid: { value: new THREE.Vector2(st.grid[0], st.grid[1]) } },
      });
      if (st.portLamps) {
        // Each side of a dissolve must reflect the lamps present in its own photograph.
        mat.uniforms.uPortLamps = { value: Array.from({ length: 3 }, (_, i) =>
          new THREE.Vector4().fromArray(st.portLamps[i] || [0, 0, 0, 0])) };
        mat.uniforms.uHasPortLamps = { value: st.portLamps.length === 3 };
      }
      mat.uniforms.uMipOffset = { value: Math.log2(img.naturalWidth / (owner.dev === 'desk' ? 1728 : 864)) };
      mat.uniforms.uPlateW = { value: img.naturalWidth };
      mat.uniforms.uDetailedPlate = { value: st.spp >= 512 || st.screenOnly ? 1 : 0 };
      st.plateTex = mat.uniforms.tPlate.value;
      const mesh = new THREE.Mesh(geometry, mat); mesh.frustumCulled = false;
      if (boatInputs && !owner.disposed) {
        const [bImg0, bPx] = boatInputs, bImg = fitTexture(bImg0), tBoat = await stage(tex(bImg));
        const layout = st.bp.layout || [3, 2], cells = st.bp.cells || { sky: [0, 0], sun: [1, 0], lan: [2, 0], win: [0, 1], glow: [2, 1] };   // 舊的試片是三欄兩列
        const bm = new THREE.ShaderMaterial({ vertexShader: BOAT_VERT, fragmentShader: BOAT_FRAG, transparent: true, depthTest: false, depthWrite: false,
          blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor, blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneMinusSrcAlphaFactor,
          uniforms: { tBoat: { value: tBoat }, tMask: { value: tMask }, uBox: { value: new THREE.Vector4(...st.bp.box) }, uPlateTan: { value: new THREE.Vector2(st.tan * st.aspect, st.tan) },
            uInset: { value: new THREE.Vector2(1.5 * layout[0] / bImg.width, 1.5 * layout[1] / bImg.height) }, uLayout: { value: new THREE.Vector2(...layout) },
            uCSky: { value: new THREE.Vector2(...cells.sky) }, uCSun: { value: new THREE.Vector2(...cells.sun) }, uCLan: { value: new THREE.Vector2(...cells.lan) }, uCWin: { value: new THREE.Vector2(...cells.win) }, uCGlow: { value: new THREE.Vector2(...cells.glow) }, ...plateBasis(st), uOpacity: { value: 1 }, uAddW: { value: 1 }, uGlowK: shared.uBoatGlow, uDrop: { value: 0 },
            uWSky: relightMat.uniforms.uWSky, uWSun: relightMat.uniforms.uWSun, uWLan: relightMat.uniforms.uWLan, uWWin: relightMat.uniforms.uWWin, uExpo: relightMat.uniforms.uExpo,
            uTime: shared.uTime, uCalm: shared.uCalm, uSeed: shared.uSeed, uAspect: shared.uAspect, uRes: shared.uRes, uBase: shared.uBoatBase } });
        st.boat = new THREE.Mesh(buildBoatGeometry(st, bPx), bm); st.boat.frustumCulled = false; st.boat.matrixAutoUpdate = false;
        st.boatInv = boatPose(st.p3, st.t3, new THREE.Matrix4(), owner.meta).invert();
      }
      st.mesh = mesh; stats.plates++;
    })().finally(() => { st.loading = null; });
    return st.loading;
  }
  function releaseStation(st) {
    st.previewRequest = st.previewImage = null;
    clearTimeout(st.sideRetry);
    st.sideRetry = null;
    if (!st.mesh) { st.wantLayers = false; return; }
    dropLayers(st);
    const { geometry, material } = st.mesh;
    for (const map of ['tMask', 'tEdge', 'tGlow']) material.uniforms[map].value.dispose();
    st.plateTex.dispose();
    geometry.dispose();
    material.dispose();
    if (st.boat) { st.boat.material.uniforms.tBoat.value.dispose(); st.boat.geometry.dispose(); st.boat.material.dispose(); st.boat = null; }
    st.mesh.removeFromParent();
    st.mesh = st.plateTex = null;
    stats.plates--;
  }

  function requestStation(st) {
    if (!st || st.active === false || st.mesh || st.loading || performance.now() < (st.retryAt || 0)) return;
    const owner = set;
    if (st.between && (lowMem || constrainedConnection())) {
      removeMidpoint(owner, st);
      return;
    }
    loadStation(st).then(() => {
      if (!moving && ready && st.mesh) render();
    }).catch((error) => {
      if (owner.disposed || st.active === false) return;
      if (st.between) {
        removeMidpoint(owner, st);
        console.warn(error);
        return;
      }
      st.retryAt = performance.now() + 10000;
      if (st.sideOf) {
        st.sideRetry = setTimeout(() => {
          st.sideRetry = null;
          if (owner === set && st.active) { st.retryAt = 0; requestStation(st); }
        }, 10000);
      }
      console.warn(error);
    });
  }

  function removeMidpoint(owner, st) {
    st.active = false;
    releaseStation(st);
    owner.stations = owner.stations.filter(station => station !== st);
    if (owner === set && !moving && ready) { snapCamera(); render(); }
  }

  function segmentIndex(stations, z) {
    let k = 0;
    while (k < stations.length - 2 && stations[k + 1].pos[2] > z) k++;
    return k;
  }

  function streamRoute() {
    if (!set || dbgCam) return;
    const stations = set.stations;
    const here = segmentIndex(stations, camPos.z);
    const dest = segmentIndex(stations, wantPos.z);
    // Let the first visible camera finish its lighting before downloading scenery
    // farther down the canal. A scroll or anchor jump immediately opens the route.
    const hero = stations[0];
    const atOpening = here === 0 && dest === 0 && Math.abs(wantPos.z - hero.pos[2]) < 0.015;
    if (hero.mesh && hero.hasLayers && !hero.layerTex && renderer.capabilities.isWebGL2 && !lowMem && !noRelight &&
        atOpening) return;
    const next = stations[here + (dest < here ? -1 : 2)];
    const needed = [stations[here], stations[here + 1]];
    if (mobileBudget() && next && !atOpening) needed.push(next);
    needed.push(stations[dest], stations[dest + 1]);
    // Once the first optional view is primed, defer a second one until the visitor moves.
    if (next && !needed.includes(next) && !(atOpening && next.between)) needed.push(next);
    let slots = 2 - stations.filter(st => st.loading).length;
    for (const st of needed) {
      if (slots > 0 && !st.loading && !st.mesh) {
        requestStation(st);
        if (st.loading) slots--;
      }
    }
    const fallback = nearestStation(camPos);
    for (const st of stations) {
      if (st !== fallback && st.mesh && !needed.includes(st)) releaseStation(st);
    }
  }

  /* 分層打光 */
  const relightMat = new THREE.ShaderMaterial({
    vertexShader: FS_TRI, fragmentShader: RELIGHT_FRAG, depthTest: false, depthWrite: false,
    uniforms: { tSky: { value: null }, tSun: { value: null }, tLan: { value: null }, tWin: { value: null }, tAtlas: { value: null }, tBeauty: { value: null }, uAtlasInset: { value: new THREE.Vector2() }, uPreview: { value: false }, uIsolated: { value: false }, uWSky: { value: new THREE.Vector3() }, uWSun: { value: new THREE.Vector3() }, uWLan: { value: new THREE.Vector3() }, uWWin: { value: new THREE.Vector3() }, uExpo: { value: 1 }, uNightSky: { value: 0 } },
  });
  const lowMem = (navigator.deviceMemory || 8) <= 2; let noRelight = false;
  const light = { tod: TOD_DEFAULT, want: TOD_DEFAULT, manual: null, solo: null, key: '', on: false };
  function relightTarget(st) {
    if (st.lit) return;
    const img = st.plateTex.image;
    // Composite lighting at the resolution the touch display can actually present.
    const scale = mobileBudget() ? Math.min(1, Math.max(canvas.width / img.naturalWidth, canvas.height / img.naturalHeight) * 1.08) : 1;
    st.lit = new THREE.WebGLRenderTarget(Math.max(1, Math.ceil(img.naturalWidth * scale)), Math.max(1, Math.ceil(img.naturalHeight * scale)), { depthBuffer: false, stencilBuffer: false, generateMipmaps: true, minFilter: THREE.LinearMipmapLinearFilter, magFilter: THREE.LinearFilter });
    st.lit.texture.colorSpace = THREE.NoColorSpace;
    st.litKey = ''; stats.relitStations++;
  }
  const noSun = new THREE.DataTexture(new Uint8Array([0, 0, 0, 255]), 1, 1); noSun.colorSpace = THREE.NoColorSpace; noSun.needsUpdate = true;
  let sunWarm = false;
  const sunWanted = () => sunWarm || light.solo === 'sun' || Math.max(light.tod, light.want) > FIRST_LIGHT;
  function loadSun(st) {
    if (!st.layerTex || st.hasSun || st.sunLoading || performance.now() < (st.sunRetryAt || 0)) return;
    const token = loadToken, layers = st.layerTex;
    st.sunLoading = loadDecodedImage(stationImage(set, st, '-sun.jpg')).then(async (im) => {
      const sun = await warm(tex(im));
      st.sunLoading = null;
      if (token !== loadToken || st.layerTex !== layers) { sun.dispose(); return; }
      layers[1] = sun; st.hasSun = true; st.sunAt = moving ? performance.now() : 0; st.litKey = '';
      if (!moving && ready) render();
    }).catch(() => { st.sunLoading = null; st.sunRetryAt = performance.now() + 4000; setTimeout(() => { if (!moving && ready) render(); }, 4050); });
  }
  function loadLayers(st) {
    if (!st.hasLayers || st.layerTex) return;
    if (st.previewImage && !st.previewTex) {
      st.previewTex = tex(st.previewImage);
      relightTarget(st);
    }
    if (st.layersLoading || st.layerRetry) return;
    const token = loadToken;
    const compact = !st.useMaster && st.compactLights === 'avif-v1' && constrainedConnection();
    const layerImage = (group) => {
      const original = stationImage(set, st, '-' + group + '.jpg');
      if (group === 'sky' && st.waterSky && !st.useMaster && !compact) {
        return loadDecodedImage(asset(st.waterSky)).catch(() => loadDecodedImage(original));
      }
      return loadDecodedImage(original, compact ? stationImage(set, st, '-' + group + '-v1.avif') : undefined);
    };
    // The direct-sun layer has zero weight until first light is past, which the scroll-driven clock never
    // reaches. It is fetched when the visitor opens the time control (or a view that shows it); until then
    // a black texel stands in — the same zero contribution, one image fewer per camera.
    const withSun = sunWanted();
    st.layersLoading = Promise.all(LAYERS.map(group => group === 'sun' && !withSun ? null : layerImage(group))).then(async (imgs) => {
      const live = () => token === loadToken && st.mesh && st.wantLayers;
      const made = live() ? imgs.map((im) => im ? tex(im) : noSun) : [];
      for (const t of made) if (t !== noSun && live()) await warm(t);
      st.layersLoading = null;
      if (!live()) { for (const t of made) if (t !== noSun) t.dispose(); return; }
      st.layerTex = made;
      st.hasSun = withSun; st.sunAt = 0;
      relightTarget(st);
      st.previewTex?.dispose(); st.previewTex = null;
      st.litKey = ''; st.layerFailures = 0;
      if (!moving && ready) render();
    }).catch(() => {
      st.layersLoading = null;
      if (token !== loadToken || !st.mesh || !st.wantLayers) return;
      st.layerFailures = Math.min((st.layerFailures || 0) + 1, 5);
      st.layerRetry = setTimeout(() => {
        st.layerRetry = null;
        if (token === loadToken && st.mesh && st.wantLayers) loadLayers(st);
      }, 1000 * 2 ** st.layerFailures);
    });
  }
  function dropLayers(st) {
    st.wantLayers = false;
    clearTimeout(st.layerRetry); st.layerRetry = null;
    if (!st.lit) return;
    st.previewTex?.dispose(); st.previewTex = null;
    for (const t of st.layerTex || []) if (t !== noSun) t.dispose();
    st.lit.dispose(); st.lit = null; st.layerTex = null; st.hasSun = false; stats.relitStations--;
    if (st.mesh) { st.mesh.material.uniforms.tPlate.value = st.plateTex; st.mesh.material.uniforms.uRelit.value = 0; }
  }
  function relight(st) {
    if (!st.lit || st.litKey === light.key) return;
    const u = relightMat.uniforms;
    u.uPreview.value = !st.layerTex;
    u.uIsolated.value = !!light.solo;
    u.tAtlas.value = st.previewTex; u.tBeauty.value = st.plateTex;
    if (st.layerTex) {
      [u.tSky.value, u.tSun.value, u.tLan.value, u.tWin.value] = st.layerTex;
    } else {
      u.uAtlasInset.value.set(0.5 / st.previewImage.width, 0.5 / st.previewImage.height);
      u.tSky.value = u.tSun.value = u.tLan.value = u.tWin.value = null;
    }
    // A sun layer that arrives after the others eases in over half a second.
    const sunW = u.uWSun.value.x, sunK = !st.layerTex || st.hasSun ? (st.sunAt ? clamp01((performance.now() - st.sunAt) / 550) : 1) : 0;
    if (sunK >= 1) st.sunAt = 0;
    u.uWSun.value.setScalar(sunW * sunK * sunK * (3 - 2 * sunK));
    fsMesh.material = relightMat;
    renderer.setRenderTarget(st.lit); renderer.render(fsScene, fsCam); renderer.setRenderTarget(null);
    u.uWSun.value.setScalar(sunW);
    st.litKey = sunK < 1 && st.hasSun ? '' : light.key; stats.relights++;
    st.mesh.material.uniforms.tPlate.value = st.lit.texture; st.mesh.material.uniforms.uRelit.value = 1;
  }
  function updateLight(dt) {
    light.on = !!(set && set.meta.layers) && renderer.capabilities.isWebGL2 && !lowMem && !noRelight;
    light.want = light.manual != null ? light.manual : light.on ? autoTod() : TOD_DEFAULT;
    if (light.manual != null || dt <= 0) light.tod = light.want;
    else light.tod = lerp(light.tod, light.want, 1 - Math.exp(-dt * 2.6));
    if (Math.abs(light.tod - light.want) < 0.0015) light.tod = light.want;
    const L = lightAt(light.on ? light.tod : TOD_DEFAULT), u = relightMat.uniforms, s = light.solo;
    const on = (g) => (s && s !== g ? 0 : 1), ex = s ? 1 : L.expo;
    if (s) u.uWSky.value.setScalar(on('sky'));
    else u.uWSky.value.set(...L.tint).multiplyScalar(L.sky);
    u.uWSun.value.setScalar((s === 'sun' ? 1 : L.sun) * on('sun'));
    u.uWLan.value.setScalar((s === 'lan' ? 1 : L.lan) * on('lan')); u.uWWin.value.setScalar((s === 'win' ? 1 : L.win) * on('win')); u.uExpo.value = ex; u.uNightSky.value = light.on && !s ? clamp01((0.3 - light.tod) / 0.22) : 0;
    light.key = [u.uWSky.value.x, u.uWSky.value.y, u.uWSky.value.z, u.uWSun.value.x, u.uWLan.value.x, u.uWWin.value.x, ex, u.uNightSky.value].map((v) => v.toFixed(3)).join();
    // 霧、水面上的天光、船頭：跟著環境光的量與色走（深夜的霧不該自己發亮）
    const amb = Math.min(L.sky * L.expo + 0.25 * L.sun * L.expo, 2.2);
    shared.uAmb.value.set(L.tint[0], L.tint[1], L.tint[2]).multiplyScalar(0.12 + 0.88 * amb);
    shared.uLamp.value = L.lan * L.expo;
    shared.uBoatBase.value = 0.012 + 0.05 * L.sky * L.expo;   // 畫面大約的亮度：燈光加上去時取曲線在這附近的斜率
    spriteMat.uniforms.uTone.value = 0.8 * (0.45 + 0.55 * Math.min(amb, 1.7));
  }

  const spriteMat = new THREE.ShaderMaterial({
    vertexShader: SPRITE_VERT, fragmentShader: SPRITE_FRAG, transparent: true, depthTest: false, depthWrite: false,
    uniforms: {
      tMap: { value: null }, uRect: { value: new THREE.Vector4() }, uLayered: { value: false },
      uLightTile: { value: new THREE.Vector2(.5, .5) }, uLanternOffset: { value: new THREE.Vector2(0, -.5) },
      uProwRows: { value: new THREE.Vector3(.5, .5, 0) },
      uAtlasInset: { value: new THREE.Vector2() }, uSeed: shared.uSeed, uAspect: shared.uAspect, uRes: shared.uRes,
      uTone: { value: 0.8 }, uBlur: { value: new THREE.Vector2(0.007, 0.0095) },
      uWSky: relightMat.uniforms.uWSky, uWSun: relightMat.uniforms.uWSun,
      uWLan: relightMat.uniforms.uWLan, uWWin: relightMat.uniforms.uWWin, uExpo: relightMat.uniforms.uExpo,
    },
  });
  const sprite = new THREE.Mesh(new THREE.PlaneGeometry(1, 1).translate(0.5, 0.5, 0), spriteMat); sprite.frustumCulled = false; sprite.visible = false; spriteScene.add(sprite);
  // 貼圖的 v 朝上、底圖座標的 y 朝下：平面的 uv(0,0) 對左下角
  // Match the actual drawn pixels, including the 8% camera overscan. Keep this
  // choice stable when the frame-time governor temporarily lowers canvas DPR.
  function needsMaster(dev) {
    const [w, h] = dev === 'desk' ? [1728, 1080] : [864, 1872];
    const scale = 1.08 * Math.min(mobileBudget() ? 1.25 : 2, window.devicePixelRatio || 1);
    return 2 * Math.max(w, h) <= renderer.capabilities.maxTextureSize &&
      (canvas.clientWidth * scale > w || canvas.clientHeight * scale > h);
  }
  function shouldUseMaster(owner, station) {
    return owner.large && !station.screenOnly && !lowMem && !constrainedConnection();
  }
  let loadToken = 0, requestedDev, requestedLarge;
  async function loadSet(dev) {
    requestedDev = dev;
    const large = requestedLarge = needsMaster(dev);
    const token = ++loadToken;
    const response = await fetch(asset(`plates-${dev}.json`));
    if (!response.ok) throw new Error(`Camera index unavailable (HTTP ${response.status})`);
    const meta = await response.json();
    if (token !== loadToken) return;
    const midpoints = lowMem || constrainedConnection() ? [] : Object.entries(meta.midpoints || {}).filter(([name, s]) =>
      !meta.stations[name] && s.parentSceneRevision && s.between?.length === 2 &&
      s.between.every(parent => meta.stations[parent]?.sceneRevision === s.parentSceneRevision));
    const all = [...Object.entries(meta.stations), ...midpoints].map(([name, s]) => ({ name, ...s,
      hasLayers: !!meta.layers && (s.between?.length === 2 || !meta.layerStations || meta.layerStations.includes(name)),
      p3: new THREE.Vector3(...s.pos), t3: new THREE.Vector3(...s.tgt) }));
    const next = { dev, large, p: dev === 'desk' ? 0 : 1, meta, stations: all.filter((s) => s.path).sort((a, b) => b.pos[2] - a.pos[2]), extra: all.filter((s) => !s.path), rightViews: [], prow: meta.prow ? { ...meta.prow, name: 'prow' } : null };
    next.boatLead = next.stations.find((s) => s.bp) || null;   // 第一個有船層的站：進場時船頭從畫面下緣升上來，用的是它
    try {
      await loadStation(next.stations[0], next);
    } catch (error) {
      next.disposed = true;
      releaseStation(next.stations[0]);
      throw error;
    }
    if (token !== loadToken) { releaseStation(next.stations[0]); return; }
    if (set) {
      set.disposed = true;
      clearTimeout(set.rightIndexRetry);
      clearTimeout(set.prowRetry);
      for (const st of [...set.stations, ...set.extra, ...set.rightViews]) releaseStation(st);
    }
    set = next;
    if (meta.boat) { bowW.fromArray(meta.boat.bow); sternW.fromArray(meta.boat.stern); }
    const portLamps = meta.boat?.portLamps || [];
    for (let i = 0; i < shared.uPortLamps.value.length; i++) {
      shared.uPortLamps.value[i].fromArray(portLamps[i] || [0, 0, 0, 0]);
    }
    shared.uHasPortLamps.value = portLamps.length === 3;
    shared.uBoatCenter.value.set((bowW.x + sternW.x) / 2, (bowW.z + sternW.z) / 2);
    shared.uPortSide.value.set(bowW.z - sternW.z, sternW.x - bowW.x).normalize();
    const boat = meta.boat;
    const nextHullKey = boat?.waterline ? JSON.stringify([boat.bow, boat.stern, boat.waterline, boat.mooringPosts]) : '';
    if (hullKey !== nextHullKey) {
      hullMap.value.dispose();
      hullMap.value = hullField(meta.boat);
      simMat.uniforms.uCrossHull.value.set(sternW.z - bowW.z, bowW.x - sternW.x).normalize();
      hullKey = nextHullKey;
      clearSim();
    }
    sprite.visible = false;
    spriteMat.uniforms.tMap.value?.dispose();
    spriteMat.uniforms.tMap.value = null;
    spriteMat.uniforms.uLayered.value = false;
  }
  function requestProw(owner) {
    if (!owner.prow || owner.prowLoading || performance.now() < (owner.prowRetryAt || 0)) return;
    const layers = light.on && (owner.prowFailures || 0) < 3 ? owner.meta.prowLight : null;
    if (sprite.visible && (!layers || spriteMat.uniforms.uLayered.value)) return;
    owner.prowLoading = (async () => {
      const travel = layers?.travel;
      const useTravel = travel && !owner.travelFailed && !lowMem && !constrainedConnection() &&
        Math.max(travel.width, travel.height) <= renderer.capabilities.maxTextureSize;
      let sample = layers, calibrated = null;
      if (useTravel) {
        calibrated = await loadImage(asset(travel.atlas)).catch(() => null);
        if (owner !== set || owner.disposed) return;
        if (calibrated && calibrated.width === travel.width && calibrated.height === travel.height) sample = travel;
        else { owner.travelFailed = true; calibrated = null; }
      }
      if (layers && !calibrated) calibrated = await loadImage(asset(layers.atlas)).catch(() => null);
      if (owner !== set || owner.disposed) return;
      if (layers && !calibrated) {
        owner.prowFailures = (owner.prowFailures || 0) + 1;
        const delay = 4000 * owner.prowFailures;
        owner.prowRetryAt = performance.now() + delay;
        if (owner.prowFailures < 3) owner.prowRetry = setTimeout(() => {
          if (owner === set && prog.a > 0.02 && !document.hidden) requestProw(owner);
        }, delay + 25);
        if (sprite.visible) return;
      }
      owner.prow.useMaster = shouldUseMaster(owner, owner.prow);
      const image = calibrated || await loadImage(stationImage(owner, owner.prow, '.png'));
      if (owner !== set || owner.disposed) return;
      const uniforms = spriteMat.uniforms;
      uniforms.tMap.value?.dispose();
      uniforms.tMap.value = tex(image);
      uniforms.uLayered.value = !!calibrated;
      uniforms.uAtlasInset.value.set(0.5 / image.width, 0.5 / image.height);
      owner.prowCamera = calibrated ? sample : owner.prow;
      owner.prowSamples = calibrated && sample === travel ? travel.positions : null;
      owner.prowInterval = null;
      const count = owner.prowSamples?.length;
      uniforms.uLightTile.value.set(count ? .25 : .5, count ? 1 / count : .5);
      uniforms.uLanternOffset.value.set(count ? .5 : 0, count ? 0 : -.5);
      uniforms.uProwRows.value.set(.5, .5, 0);
      sprite.visible = true;
      if (!moving && ready) render();
    })().catch(() => { owner.prowRetryAt = performance.now() + 10000; })
      .finally(() => { owner.prowLoading = null; });
  }
  const pickDev = () => ((canvas.clientWidth || 1) / (canvas.clientHeight || 1) > 0.8 ? 'desk' : 'm390');
  let layoutRequest = 0;
  function showLayout() {
    ready = true;
    resize();
    start();
    onReady();
  }
  async function loadLayout() {
    const request = ++layoutRequest;
    window.removeEventListener('online', loadLayout);
    let failure;
    for (const delay of [0, 800, 2400]) {
      if (delay) await new Promise(resolve => setTimeout(resolve, delay));
      if (request !== layoutRequest) return;
      try {
        await loadSet(pickDev());
        failure = null;
        break;
      } catch (error) {
        failure = error;
      }
    }
    if (request !== layoutRequest) return;
    if (failure) {
      console.warn(failure);
      if (!set) onFail();
      window.addEventListener('online', loadLayout, { once: true });
      return;
    }
    if (contextLost) return;
    if (ready) {
      snapCamera();
      if (!moving) render();
    } else {
      showLayout();
    }
  }
  loadLayout();

  /* 鏡頭 */
  let prog = { a: 0, b: 0, c: 0 }, covered = false, lastProgAt = -10, progKey = '';
  const wantPos = new THREE.Vector3(), wantTgt = new THREE.Vector3();
  let parallax = 0, focusD = 9, dbgCam = null, prowA = 0;
  const finePointer = matchMedia('(pointer: fine)').matches;
  function autoTod() {   // 沒有手動調的時候：頁首是破曉前，沿水路往前天色一點一點開
    const a = smooth(clamp01(prog.a)), b = clamp01(prog.b), c = smooth(clamp01(prog.c));
    return TOD_DEFAULT + (FIRST_LIGHT - TOD_DEFAULT) * (0.75 * smooth(b) + 0.25 * c) * a;
  }
  function computePose() {   // 與算底圖時用的是同一組公式（blender/render_plates.py 的 pose()）
    const p = set ? set.p : 0;
    const a = smooth(clamp01(prog.a)), b = clamp01(prog.b), c = smooth(clamp01(prog.c));
    shared.uDawn.value = clamp01(0.75 * b + 0.25 * c) * a;
    const x0 = lerp(-0.95, 0.15, p), y0 = lerp(1.12, 1.35, p), z0 = lerp(5.3, 5.2, p);
    const z = z0 - (z0 - 1.2) * a - 9.5 * b - (4.5 + 5.5 * p) * c;
    const cx = lerp(lerp(x0, -1.35, a), -0.55, c);
    wantPos.set(cx, lerp(y0, 1.05, a) + 0.2 * c, z);
    const tx0 = lerp(0.75, 1.05, p), ty0 = lerp(1.0, 1.05, p);
    wantTgt.set(lerp(tx0, cx + 0.85 - 0.35 * c, a), lerp(ty0, 1.15 + 0.04 * p, a) + 0.3 * c * (1 - 0.9 * p), z - lerp(11, 14, a));
    focusD = lerp(lerp(9.0, 8.4, p), lerp(8.0, 12.0, smooth(clamp01(b * 2.2))) + 2.0 * c, a);
    prowA = smooth(clamp01(prog.a * 1.3 - 0.15));
    return lerp(lerp(35, 51, p), lerp(40, 46, p), a);
  }
  // 停下來的時候，船會再滑一小段、停在最近的一站：靜止的畫面永遠是一張完整的算圖，不是兩張之間的內插
  function nearestStation(pos) {
    let best = null, bd = 1e9;
    for (const s of set.stations) { if (!s.mesh) continue; const d = s.p3.distanceTo(pos); if (d < bd) { bd = d; best = s; } }
    return best;
  }
  const eye = new THREE.Vector3(), lookAt = new THREE.Vector3(), fwd = new THREE.Vector3();
  const prowLamp = new THREE.Vector3();
  // 自己那艘船的位置與方向：船身原點在鏡頭右前方固定的位置（世界座標的偏移），船頭方向是鏡頭方向的七成（與算圖端同一條算式）
  function boatPose(pos, tgt, out, meta = set?.meta) {
    const off = meta?.boatSeat || [0.38, -0.015, -1.1], yaw0 = Math.atan2(tgt.x - pos.x, pos.z - tgt.z);
    return out.makeRotationY(-yaw0 * (meta?.boatYaw ?? 0.7)).setPosition(pos.x + off[0], off[1], pos.z + off[2]);
  }
  const boatScene = new THREE.Scene(), boatNow = new THREE.Matrix4(), boatBob = new THREE.Matrix4();
  function drawBoat(st, opacity, addW) {
    const mesh = st.boat, u = mesh.material.uniforms;
    mesh.matrix.multiplyMatrices(boatNow, st.boatInv); mesh.matrixWorld.copy(mesh.matrix);
    u.uOpacity.value = opacity; u.uAddW.value = addW; u.uDrop.value = -(1 - prowShow) * 1.5;
    boatScene.add(mesh); renderer.render(boatScene, camera); boatScene.remove(mesh);
  }
  let roll = 0, viewTan = 0.3, holdingRight = false, rightEngaged = false;
  const peek = { x: 0, k: 0, on: false, px: null, shiftMeters: null, inspecting: false };
  function applyCamera() {
    eye.copy(camPos); lookAt.copy(camTgt); roll = 0;
    if (moving && !dbgCam) { // 船身的微晃：只轉不移——純轉動不產生視差，停在站上的畫面仍是原封不動的算圖
      roll = Math.sin(time * 0.31 + 1.3) * 0.0035;
      lookAt.x += Math.sin(time * 0.17) * 0.1 + Math.sin(time * 0.41 + 2.0) * 0.03;
      lookAt.y += Math.sin(time * 0.9) * 0.018 + Math.sin(time * 0.37) * 0.014;
    }
    let fov = camFov, plateAspect = set ? set.stations[0].aspect : 1.6, ov = 1.08;
    if (dbgCam) { eye.fromArray(dbgCam.p); lookAt.fromArray(dbgCam.t); fov = dbgCam.f; }
    else if (peek.shiftMeters !== null && !holdingRight) {
      fwd.copy(lookAt).sub(eye).normalize().cross(up).normalize();
      eye.addScaledVector(fwd, peek.shiftMeters);
    } else if (peek.shiftMeters === null && peek.k > 0.001) { eye.addScaledVector(shared.uRight.value, peek.x * peek.k); }
    // 底圖比畫面多算了一圈；畫面比底圖還寬的時候，把視角收窄到蓋得滿
    const th = Math.tan(fov * Math.PI / 360), margin = dbgCam ? 0 : 0.014;
    viewTan = Math.min(th, (th * ov * plateAspect - margin) / camera.aspect, th * ov - margin * 0.5);
    if (!dbgCam) viewTan *= peek.inspecting ? 0.97 : 0.99; // Allow for the lateral shift and boat roll.
    camera.up.set(Math.sin(roll), Math.cos(roll), 0);
    camera.position.copy(eye); camera.fov = Math.atan(viewTan) * 360 / Math.PI; camera.lookAt(lookAt);
    camera.updateProjectionMatrix(); camera.updateMatrixWorld();
    fwd.copy(lookAt).sub(eye).normalize();
    shared.uFwd.value.copy(fwd); shared.uRight.value.crossVectors(fwd, up).normalize();
  }

  function layers() {   // 回傳 [鋪底的站, 疊上去的站, 疊的比例]
    if (dbgCam) {
      let best = null, bd = 1e9;
      for (const s of [...set.extra, ...set.stations]) { const d = s.p3.distanceTo(eye) + s.t3.distanceTo(lookAt) * 0.2; if (d < bd) { bd = d; best = s; } }
      if (best && !best.mesh) { requestStation(best); return [nearestStation(eye), null, 0]; }
      return [best, null, 0];
    }
    const S = set.stations, z = camPos.z;
    const k = segmentIndex(S, z);
    const A = S[k], B = S[k + 1];
    if (!B) return [A, null, 0];
    // 兩張底圖只在路程中間那一段疊化（30%–70%）：頭尾各自靠重新投影撐著。整段都疊的話，近處的東西兩張對不準，
    // 捲動時船和樁會一直是雙重的影子；縮短之後大部分時間畫面上只有一張圖
    const t = clamp01((A.pos[2] - z) / Math.max(A.pos[2] - B.pos[2], 1e-3)), w = smooth(clamp01((t - 0.3) / 0.4));
    if (A.mesh && B.mesh) return [A, B, w, t];
    const n = nearestStation(camPos); return [n, null, 0];
  }

  function loadRightIndex(owner) {
    if (owner.rightIndex || performance.now() < (owner.retryRightAt || 0)) return;
    owner.rightIndex = fetch(asset('right-' + owner.dev + '.json')).then(async (response) => {
      if (!response.ok) throw new Error('Comparison camera index unavailable');
      const catalog = await response.json();
      if (owner.disposed) return;
      for (const station of owner.stations) {
        const record = catalog[station.name]?.[station.sceneRevision];
        if (!record) continue;
        station.right = { portLamps: station.portLamps, ...record, hasLayers: true, active: false };
        owner.rightViews.push(station.right);
      }
      owner.rightIndexReady = true;
      if (owner === set && !moving && ready) render();
    }).catch(() => {
      owner.rightIndex = null;
      owner.retryRightAt = performance.now() + 5000;
      if (!owner.disposed) owner.rightIndexRetry = setTimeout(() => {
        if (owner === set && peek.shiftMeters === 0.12) { owner.retryRightAt = 0; render(); }
      }, 5000);
    });
  }

  function prepareRightViews(a, b, weight) {
    // Keep the original mesh in diagnostic modes so its displacement remains inspectable.
    const enabled = !dbgCam && peek.shiftMeters === 0.12 && !api.wire && shared.uView.value === 0;
    if (enabled) loadRightIndex(set);
    // Wait at center on the first press. Once the eye has moved, keep it there
    // throughout travel; the center mesh can reproject while a partner streams.
    let pending = !set.rightIndexReady && !set.retryRightAt;
    const dz = wantPos.z - camPos.z;
    const upcoming = enabled && rightEngaged && moving && Math.abs(dz) > 0.03 &&
      !lowMem && !constrainedConnection() ? (dz < 0 ? b?.right : a?.right) : null;
    for (const side of set.rightViews) {
      const visible = enabled && ((side === a?.right && weight < 0.999) || (side === b?.right && weight > 0.001));
      const active = visible || side === upcoming;
      if (!active && side.active) { releaseStation(side); side.retryAt = 0; }
      side.active = active;
      if (active) {
        requestStation(side);
        if (visible && !side.retryAt && !side.layerFailures && (!side.mesh || (light.on && !side.layerTex))) pending = true;
      }
    }
    holdingRight = enabled && !rightEngaged && pending;
    if (peek.shiftMeters === 0.12 && !dbgCam && !holdingRight) rightEngaged = true;
  }
  function cameraSource(st) {
    const side = st?.right;
    return !holdingRight && side?.active && side.mesh && (!light.on || side.layerTex) ? side : st;
  }

  const unwarmedRooms=new Set();
  let landingFrame=null,boarding=false,captured=false,inRoomSection=false,captureTime=-Infinity,captureScroll=0;
  function prepareCapture(){
    if(landingFrame && landingFrame.width===canvas.width && landingFrame.height===canvas.height)return;
    landingFrame?.dispose();captureTime=-Infinity;
    landingFrame=new THREE.WebGLRenderTarget(canvas.width,canvas.height,{depthBuffer:false});
    renderer.initRenderTarget(landingFrame);
    renderer.setRenderTarget(null);
  }
  const roomBays=createRoomBays(texture=>{
    if(texture&&!contextLost&&!roomBays.active&&!boarding)warm(texture,true);
    if(ready&&!moving)render();
  },mobileBudget());
  function render() {
    if (!ready || !set) return;
    if (roomBays.active) { roomBays.drawRoom(renderer, camera.aspect); return; }
    // Paint over the 2px warm-up draw in the same frame. A tap always
    // takes precedence over preparing another room further along the canal.
    if(!boarding && !uploads[0]?.priority && unwarmedRooms.size && landingFrame){
      const room=unwarmedRooms.values().next().value;
      unwarmedRooms.delete(room);
      roomBays.warm(renderer,room,landingFrame);
    }
    if (!set.boatLead && (prog.a > 0.02 || (!set.meta.prowLight && set.stations[0].layerTex))) requestProw(set);
    renderer.info.reset();
    const route = dbgCam ? null : layers();
    prepareRightViews(...(route || [null, null, 0]));
    applyCamera();
    const size = renderer.getDrawingBufferSize(new THREE.Vector2());
    shared.uRes.value.copy(size); shared.uAspect.value = camera.aspect; shared.uSeed.value = moving ? (stats.frames % 61) / 61 : 0.37;
    shared.tSim.value = simA.texture; shared.uLive.value = moving ? 1 : 0;
    const [A0, B0, routeWeight, routeLeg = 0] = route || layers();
    if (light.on) {
      const S = set.stations, ia = S.indexOf(A0), near = new Set([A0, B0, ia >= 0 && !set.p ? S[ia + 2] : null]);   // 多備一站（下一張）；直式那組在手機上跑，記憶體留給畫面，只留眼前兩站
      for (const s of set.rightViews) if (s.active) near.add(s);
      const wantSun = sunWanted();
      for (const s of [...S, ...set.extra, ...set.rightViews]) {
        if (s === A0 || s === B0 || s.active) {
          s.wantLayers = true;
          if (s.mesh) { loadLayers(s); if (wantSun) loadSun(s); }
        } else if (near.has(s)) {
          s.wantLayers = true;
          if (s.mesh && !api.busy) { loadLayers(s); if (wantSun) loadSun(s); }
        } else if (s.lit || s.wantLayers) dropLayers(s);
      }
      // Keep the next camera ready, but only follow the changing time of day
      // on the two views actually used by the transition.
      for (const s of near) if (s?.lit && s !== A0 && s !== B0 && s.litKey === '') relight(s);
    } else if (set) for (const s of [...set.stations, ...set.extra, ...set.rightViews]) if (s.lit || s.wantLayers) dropLayers(s);
    let A = cameraSource(A0), B = cameraSource(B0), w0 = routeWeight, t = routeLeg;
    if (light.on) {
      if (A?.lit) relight(A);
      if (B?.lit) relight(B);
    }
    // Keep the selected light visible while the neighbouring station streams.
    // A composite from the pending station would reintroduce all four sources.
    shared.uIsolated.value = !!(light.solo && light.on && (A?.lit || B?.lit));
    if (shared.uIsolated.value && B && (!A.lit || !B.lit)) {
      A = A.lit ? A : B;
      B = null;
      w0 = t = 0;
    }
    const w = api.solo === 1 ? 0 : api.solo === 2 ? (B ? 1 : 0) : w0, atB = t > 0.996;
    renderer.setRenderTarget(null); renderer.clear();
    for (const sc of scenes) sc.clear();
    // When changing viewpoints, a foreground edge can uncover pixels beyond
    // the first plate. Seed them with the second camera's reprojected image
    // before the two shaded meshes blend. Stationary views need no extra draw.
    if (A && B && t > 0.001 && t < 0.999 && !api.solo) {
      shared.uFillOnly.value = true;
      scenes[1].add(B.mesh);
      renderer.render(scenes[1], camera);
      shared.uFillOnly.value = false;
      renderer.clearDepth();
    }
    const dominant = B && w > 0.5 ? B : A;
    light.available = light.on && !!dominant?.hasLayers;
    light.resolution = light.on && dominant?.lit ? (dominant.layerTex ? 'full' : 'preview') : null;
    api.station = A?.sideOf || A?.name || null; api.nextStation = B?.sideOf || B?.name || null; api.displayStation = dominant?.sideOf || dominant?.name || null; api.rightCamera = !!dominant?.sideOf; api.blend = +w.toFixed(3); api.leg = +t.toFixed(3);
    api.rightMixed = !!(B && w > 0.001 && w < 0.999 && !!A?.sideOf !== !!B.sideOf);
    const crossing = !!(A && B && t > 0.001 && t < 0.999 && !api.solo) && api.trust !== false;
    if (A && A.mesh && (w < 0.999 || !atB) && api.solo !== 2) { A.mesh.material.uniforms.uAlpha.value = 1; A.mesh.material.uniforms.uFeather.value = 0; A.mesh.material.uniforms.uTrust.value = 0; scenes[0].add(A.mesh); renderer.render(scenes[0], camera); }
    if (B && B.mesh && w > 0.001) {
      renderer.clearDepth();
      B.mesh.material.uniforms.uAlpha.value = w; B.mesh.material.uniforms.uFeather.value = atB ? 0 : 1; B.mesh.material.uniforms.uTrust.value = crossing ? 1 : 0; scenes[1].add(B.mesh); renderer.render(scenes[1], camera);
    }
    if (!dbgCam && shared.uView.value < .5 && !light.solo) {
      roomBays.drawStreet(renderer, camera, .32 + .42 * clamp01(light.tod + .25));
    }
    const skA = lanterns.k * (light.on ? clamp01((0.3 - light.tod) / 0.15) : 1);   // 天亮了就看不到了
    if (skA > 0.01 && !dbgCam && shared.uView.value < 0.5 && !light.solo) { skylMat.uniforms.uAlpha.value = skA; skylMat.uniforms.uScale.value = renderer.getDrawingBufferSize(flySize).y / (2 * viewTan); skylMat.uniforms.uTime.value = (moving ? time : 40) - lanterns.t0 + 40; renderer.render(skylScene, camera); }
    api.boatDrawn = null;
    if (set.boatLead && SHOW_PROW && api.prowVisible !== false && !dbgCam && prowShow > 0.01 && shared.uView.value < 0.5 && peek.k < 0.02 && !shared.uIsolated.value) {
      const lead = set.boatLead;
      if (!lead.boat) requestStation(lead);
      const pa = A?.boat ? A : lead.boat ? lead : null, pb = B && w > 0.001 ? (B.boat ? B : lead.boat ? lead : null) : null;
      boatPose(camPos, camTgt, boatNow);
      if (moving) {   // 船在水上：上下幾毫米、左右晃不到半度
        boatNow.multiply(boatBob.makeTranslation(0, Math.sin(time * 0.9) * 0.006, 0));
        boatNow.multiply(boatBob.makeRotationZ(Math.sin(time * 0.61 + 1.3) * 0.004));
      }
      if (pa && pb && pa !== pb) { drawBoat(pa, 1, 1 - w); drawBoat(pb, w, w); api.boatDrawn = [pa.name, pb.name, +w.toFixed(3)]; }
      else if (pa || pb) { drawBoat(pa || pb, 1, 1); api.boatDrawn = [(pa || pb).name]; }
    }
    if (!set.boatLead && SHOW_PROW && api.prowVisible !== false && sprite.visible && (!shared.uIsolated.value || spriteMat.uniforms.uLayered.value) && set.prowCamera && !dbgCam && prowShow > 0.01 && shared.uView.value < 0.5 && peek.k < 0.02) {   // 鏡頭自己的船頭：一張去背的算圖，釘在畫面下緣
      const pr = set.prowCamera, b = pr.box, sx = pr.tan * pr.aspect / (viewTan * camera.aspect), sy = pr.tan / viewTan;
      const yaw = Math.atan2(lookAt.x - eye.x, eye.z - lookAt.z), yaw0 = Math.atan2(camTgt.x - camPos.x, camPos.z - camTgt.z);
      const afloat = !!pr.afloat;   // 船頭貼圖和各站底圖裡（鏡頭看不到的）那艘船在同一個位置：不能再另外挪，不然燈和它照在水上的光對不起來
      const low = afloat ? 0 : set.p ? 0.13 : 0.05;   // 壓低一點：只露出艏尖，直式畫面尤其不能佔掉正中央
      const dx0 = -(yaw - yaw0) * 0.3 / (viewTan * camera.aspect), dx = dx0 + (afloat ? 0 : set.p ? 0.16 : 0), dy = -(1 - prowShow) * 1.5 - low + (moving ? Math.sin(time * 0.9) * 0.004 : 0);
      spriteMat.uniforms.uRect.value.set((b[0] * 2 - 1) * sx + dx, (1 - b[3] * 2) * sy + dy, (b[2] * 2 - 1) * sx + dx, (1 - b[1] * 2) * sy + dy);
      if (afloat && pr.lampLocal && pr.lamp) {
        // 把這一層釘在提燈真正的投影上：船跟著鏡頭走（和各站底圖裡那艘看不見的船同一條算式），
        // 燈的世界座標用現在這台相機投到畫面，貼圖裡的燈就落在那一點。高度、俯仰、視角、畫面比例怎麼變，燈和水裡的倒影都對得上。
        const off = pr.boatOffset, L = pr.lampLocal, yb = -yaw0 * 0.7, c = Math.cos(yb), s = Math.sin(yb), ly = -L[2];
        prowLamp.set(camPos.x + off[0] + L[0] * c - ly * s, off[1] + L[1], camPos.z + off[2] - (L[0] * s + ly * c)).project(camera);
        const R = spriteMat.uniforms.uRect.value, w0 = R.z - R.x, h0 = R.w - R.y;
        const x0 = prowLamp.x - pr.lamp[0] * w0, y1 = prowLamp.y + pr.lamp[1] * h0 + dy;
        R.set(x0, y1 - h0, x0 + w0, y1);
        api.prowLampNdc = [+prowLamp.x.toFixed(4), +prowLamp.y.toFixed(4)];
      }
      const poses = set.prowSamples;
      if (poses) {
        let i = 0;
        while (i < poses.length - 2 && camPos.z < poses[i + 1]) i++;
        const weight = clamp01((poses[i] - camPos.z) / (poses[i] - poses[i + 1]));
        const row = (poses.length - i - 1) / poses.length, next = row - 1 / poses.length;
        spriteMat.uniforms.uProwRows.value.set(weight >= 1 ? next : row, next, weight >= 1 ? 0 : weight);
        set.prowInterval = i + weight;
      }
      renderer.render(spriteScene, fsCam);
      const lampUv = pr.lamp || PROW_LAMP_UV[set.dev], R = spriteMat.uniforms.uRect.value;
      lampGlowMat.uniforms.uStreak.value = afloat ? 0 : 1;   // 底圖裡已經有真的倒影時，不再疊假的那一道
      if (lampUv && light.on) {
        const lw = lightAt(light.tod);
        lampGlowMat.uniforms.uCenter.value.set(R.x + lampUv[0] * (R.z - R.x), R.w - lampUv[1] * (R.w - R.y));
        lampGlowMat.uniforms.uRadius.value = lampUv[2] * (R.w - R.y);
        lampGlowMat.uniforms.uGain.value = prowShow * lw.lan * lw.expo * clamp01(1.25 - lw.sky * 0.35);
        fsMesh.material = lampGlowMat; renderer.render(fsScene, fsCam);
      }
    }
    const flyA = (light.on && !light.solo ? clamp01((0.2 - light.tod) / 0.14) : 0) * (1 - clamp01(rain.k * 3));   // 螢火蟲只在深夜；下雨時躲起來
    if (flyA > 0.01 && !dbgCam && shared.uView.value < 0.5) { flyMat.uniforms.uAlpha.value = flyA; flyMat.uniforms.uScale.value = renderer.getDrawingBufferSize(flySize).y / (2 * viewTan); flyMat.uniforms.uTime.value = time; renderer.render(flyScene, camera); }
    api.flies = +flyA.toFixed(2);

    if (rain.k > 0.01 && !dbgCam && shared.uView.value < 0.5) { rainMat.uniforms.uRain.value = rain.k; fsMesh.material = rainMat; renderer.render(fsScene, fsCam); }
    // Copy a recent canal frame on the GPU while the card is visible. The
    // interaction can then freeze the boat without a synchronous canal render.
    if((boarding&&!captured)||(landingFrame&&inRoomSection&&(Math.abs(scrollY-captureScroll)>16||performance.now()-captureTime>180))){
      renderer.copyFramebufferToTexture(landingFrame.texture);
      captured=true;captureTime=performance.now();captureScroll=scrollY;
    }
    stats.frames++;
  }

  /* 更新：全部以 dt 推進 */
  let time = 0, simAcc = 0, nextDrip = 0.6, nextBob = 0, nextWake = 0, probeAt = 2, moving = !reducedMotion, prowShow = 0;
  function advanceCamera(k, dt) {
    const route = set.stations, dest = segmentIndex(route, wantPos.z);
    const a = route[dest], b = route[dest + 1];
    const stop = a.p3.distanceToSquared(wantPos) < b.p3.distanceToSquared(wantPos) ? a : b;
    // An anchor jump may skip most of the canal. Keep displaying a complete
    // view until its destination is ready instead of stretching a distant mesh.
    if (!mobileBudget() && Math.abs(wantPos.z - camPos.z) > 4.5) {
      if (!stop.mesh) return;
      camPos.copy(stop.p3); camTgt.copy(stop.t3); camFov = stop.fov;
      return true;
    }
    const resting = time - lastProgAt > 0.22 && !api.noSnap;
    const targetZ = resting ? stop.pos[2] : wantPos.z;
    const step = (targetZ - camPos.z) * k;
    // A fast touch fling still travels through the intervening cameras.
    const z = camPos.z + (mobileBudget() ? Math.max(-5 * dt, Math.min(5 * dt, step)) : step);
    const i = segmentIndex(route, z), from = route[i], to = route[i + 1];
    if (!from.mesh || !to.mesh) return;
    const t = clamp01((from.pos[2] - z) / (from.pos[2] - to.pos[2]));
    camPos.lerpVectors(from.p3, to.p3, t);
    camTgt.lerpVectors(from.t3, to.t3, t);
    camFov = lerp(from.fov, to.fov, t);
  }
  function update(dt) {
    time += dt; shared.uTime.value = time;
    computePose();
    streamRoute();
    updateLight(dt);
    peek.k = lerp(peek.k, peek.on ? 1 : 0, 1 - Math.exp(-dt * 4));
    if (peek.on) {
      const tx = (peek.px ?? Math.sin(time * 0.55)) * 0.12;
      peek.x = lerp(peek.x, tx, 1 - Math.exp(-dt * 5));
    }
    const key = `${prog.a.toFixed(4)},${prog.b.toFixed(4)},${prog.c.toFixed(4)}`;
    if (key !== progKey) { progKey = key; lastProgAt = time; }
    const k = 1 - Math.exp(-dt * 3.0);
    const zBefore = camPos.z;
    const cut = advanceCamera(k, dt);
    prowShow = lerp(prowShow, prowA, k);
    rain.k = lerp(rain.k, rain.on ? 1 : 0, 1 - Math.exp(-dt * 0.9)); if (!rain.on && rain.k < 0.004) rain.k = 0;
    lanterns.k = lerp(lanterns.k, lanterns.on ? 1 : 0, 1 - Math.exp(-dt * 0.5)); if (!lanterns.on && lanterns.k < 0.004) lanterns.k = 0;
    shared.uMist.value = 0.62 + 0.22 * rain.k; shared.uRain.value = rain.k;
    const speed = cut ? 0 : Math.abs(camPos.z - zBefore) / Math.max(dt, 1e-3); api.speed = speed;
    if (simOK) {
      if (speed > 0.15 && time > nextWake) { // 捲動 = 船在走：兩側推出水紋
        nextWake = time + 0.25;
        const sd = rand() < 0.5 ? -1 : 1;
        queueDrop(camPos.x + sd * 0.35, camPos.z - 1.6, 0.22, 0.02);
      }
      if (time > nextDrip) { // 簷滴
        nextDrip = time + 0.5 + rand() * 1.5;
        const sd = rand() < 0.5 ? -1 : 1;
        const dz = camPos.z - 2 - rand() * 13;
        queueDrop(sd * (CANAL_HALF - 0.25 - rand() * 0.5), dz, 0.15 + rand() * 0.06, 0.014 + rand() * 0.012);
        if (api.onDrip) api.onDrip(sd, Math.abs(dz - camPos.z));
      }
      if (!hullKey && time > nextBob) { // 舊素材沒有船殼水線時沿用首尾兩點的近似
        nextBob = time + 1.7 + rand() * 0.8;
        const e = rand() < 0.5 ? bowW : sternW;
        queueDrop(e.x + (rand() - 0.5) * 0.5, e.z + (rand() - 0.5) * 0.4, 0.26, 0.014);
      }
      if (rain.k > 0.02) {   // 雨：每秒一百多滴丟進同一個漣漪模擬
        rain.acc += dt * 130 * rain.k;
        while (rain.acc >= 1 && dropQueue.length < 16) { rain.acc -= 1; queueDrop((rand() - 0.5) * 4.7, camPos.z + 1 - rand() * rand() * 22, 0.06 + rand() * 0.06, 0.016 + rand() * 0.02); }
        if (rain.acc > 8) rain.acc = 0;
      }
      simAcc += dt;
      let n = 0;
      while (simAcc >= SIM_STEP && n < 4) { stepSim(); simAcc -= SIM_STEP; n++; }
      if (simAcc > SIM_STEP) simAcc = 0; // 掉幀時丟棄積欠，不追趕
      if (time > probeAt) { probeAt = time + 2; monitorWater(); }
    }
  }
  function snapCamera() {
    camFov = computePose(); camPos.copy(wantPos); camTgt.copy(wantTgt); prowShow = prowA; updateLight(0);
    if (set) { const s = nearestStation(wantPos); if (s) { camPos.copy(s.p3); camTgt.copy(s.t3); camFov = s.fov; } }
  }
  function settleStill() { // 減少動態：預先推進出一張靜止但有微波的畫面
    time = 7.3; shared.uTime.value = time;
    if (simOK) {
      clearSim();
      const sr = mulberry(7);
      for (let i = 0; i < 70; i++) {
        if (i % 9 === 0) queueDrop((sr() - 0.5) * 4.2, 3 - sr() * 12, 0.18, 0.02);
        if (!hullKey && i === 20) { queueDrop(bowW.x, bowW.z, 0.26, 0.016); queueDrop(sternW.x, sternW.z, 0.26, 0.016); }
        stepSim();
      }
      probe();
    }
    snapCamera();
  }

  /* 尺寸 */
  // 畫質調節：連續量到每幀超過 24 毫秒，就把畫布的像素倍率降一級（2 → 1.75 → … → 0.75）。只降不升，避免來回跳
  let prCap = 2; const gov = { dts: new Float32Array(45), n: 0, slow: 0 }, quality = { level: 0, pr: 1 };
  function govern(dt) {
    if (pinned || time < 3) return;
    gov.dts[gov.n++] = dt; if (gov.n < 45) return;
    const mid = Array.from(gov.dts).sort((x, y) => x - y)[22]; gov.n = 0;   // 中位數：載入新一站時那一兩格的停頓不算進來
    if (mid <= 0.024) { gov.slow = 0; return; }
    // 稍慢：連續兩次才降一級。明顯跟不上（不到每秒三十格）：馬上照差距一次降到位，不讓人卡十幾秒才順
    if (++gov.slow >= (mid > 0.034 ? 1 : 2) && prCap > 0.75) {
      const now = Math.min(prCap, window.devicePixelRatio || 1, mobileBudget() ? 1.25 : 2), fit = now * Math.sqrt(0.019 / mid);
      prCap = Math.max(0.75, Math.min(now - 0.25, Math.max(now - 0.75, fit)));
      quality.level++; gov.slow = 0; resize();
    }
  }
  function resize() {
    if (contextLost) return;
    const w = canvas.clientWidth || 1, h = canvas.clientHeight || 1;
    const pr = Math.min(window.devicePixelRatio || 1, prCap, mobileBudget() ? 1.25 : 2) * (quality.boost || 1); quality.pr = +pr.toFixed(2);
    const renderPr=(inRoomSection||roomBays.active)&&mobileBudget()?Math.min(pr,.85):pr;
    if(Math.abs(renderer.getPixelRatio()-renderPr)>.001)renderer.setPixelRatio(renderPr);
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    const dev = pickDev();
    if (set && (dev !== requestedDev || needsMaster(dev) !== requestedLarge)) loadLayout();
    if (!moving) { snapCamera(); if (ready) render(); } else if (stats.frames === 0) snapCamera();
  }
  new ResizeObserver(resize).observe(canvas);

  /* 迴圈 */
  let raf = 0, last = 0;
  const intervals = new Float32Array(120);
  let measureFrames = false, sampleCount = 0, sampleIndex = 0, lastSample = 0;
  function resetFrameTimes() { sampleCount = sampleIndex = lastSample = 0; }
  document.addEventListener('visibilitychange', resetFrameTimes);
  function frame(now) {
    raf = requestAnimationFrame(frame);
    const dt = Math.min((now - last) / 1000, 0.1); last = now;
    if (document.hidden || dt <= 0) return;
    if (roomBays.active) { render(); return; }
    if(boarding){
      if(!captured)render();
      return;
    }
    if (covered) return;
    update(dt); render(); govern(dt);
    if (measureFrames) {
      if (lastSample) {
        intervals[sampleIndex] = now - lastSample;
        sampleIndex = (sampleIndex + 1) % intervals.length;
        sampleCount = Math.min(sampleCount + 1, intervals.length);
      }
      lastSample = now;
    }
  }
  function start() {
    cancelAnimationFrame(raf);
    resetFrameTimes();
    if (!ready) return;
    if (moving) { render(); last = performance.now(); raf = requestAnimationFrame(frame); }
    else { settleStill(); render(); }
  }

  clearSim();
  resize();

  canvas.addEventListener('webglcontextlost', (e) => {
    e.preventDefault();
    contextLost = true;
    contextGeneration++;
    ready = false;
    cancelAnimationFrame(raf);
    resetFrameTimes();
    canvas.classList.remove('ready');
  });
  canvas.addEventListener('webglcontextrestored', () => {
    contextLost = false;
    clearSim();
    if (!set) return;
    for (const st of [...set.stations, ...set.extra, ...set.rightViews]) st.litKey = '';
    showLayout();
  });

  /* 指標 → 水面 */
  const ndc = new THREE.Vector3(), dir = new THREE.Vector3();
  let lastPX = -1, lastPY = -1;
  function pointer(cx, cy, strength = 0.03) {
    if (finePointer) parallax = clamp01(cx / Math.max(innerWidth, 1)) * 2 - 1;
    if (!moving || !simOK || covered || !ready) return;
    if (Math.hypot(cx - lastPX, cy - lastPY) < 14) return;
    lastPX = cx; lastPY = cy;
    const r = canvas.getBoundingClientRect();
    ndc.set(((cx - r.left) / r.width) * 2 - 1, -((cy - r.top) / r.height) * 2 + 1, 0.5).unproject(camera);
    dir.copy(ndc).sub(camera.position).normalize();
    if (dir.y > -0.02) return;
    const t = -camera.position.y / dir.y;
    queueDrop(camera.position.x + dir.x * t, camera.position.z + dir.z * t, 0.13, strength);
    probeAt = Math.min(probeAt, time + 0.35); // 操作後盡快再檢查一次
  }

  const api = {
    prepareRoom(name) {
      if(contextLost||roomBays.active||boarding)return;
      prepareCapture();
      const room=roomBays.prepare(name);
      if(room && !room.warmed && !contextLost && !roomBays.active){
        room.warmed=true;
        renderer.compileAsync(room.interior.scene,camera).then(()=>{
          if(!contextLost){
            unwarmedRooms.add(room);
            if(!moving&&!boarding&&!roomBays.active)render();
          }
        }).catch(()=>{room.warmed=false;});
      }
    },
    setRoomSectionVisible(visible){
      if(visible===inRoomSection)return;
      inRoomSection=visible;
      if(mobileBudget())resize();
      if(visible)prepareCapture();else captureTime=-Infinity;
    },
    beginBoarding(){
      prepareCapture();
      boarding=true;captured=performance.now()-captureTime<400 && Math.abs(scrollY-captureScroll)<24;
      if(!moving&&!captured)render();
    },
    enterRoom(name, video) {
      if(!captured)render();
      roomBays.enter(name,video,landingFrame);
      boarding=false;
      const ratio=mobileBudget()?Math.min(quality.pr,.85):quality.pr;
      if(Math.abs(renderer.getPixelRatio()-ratio)>.01)renderer.setPixelRatio(ratio);
      if(!moving)render();
    },
    turnToCanal(){return roomBays.turnToCanal();},
    walkRoom(f,s){const exit=roomBays.walk(f,s);if(!moving) render();return exit;},
    departRoom(cb){roomBays.depart(cb);if(!moving)render();},
    aimRoom(x,y) { roomBays.aim(x,y); if (!moving) render(); },
    leaveRoom() {
      boarding=false;captured=false;roomBays.leave();
      if(uploadsPaused){uploadsPaused=false;if(uploads.length)nextTick(pumpUploads);}
      const ratio=inRoomSection&&mobileBudget()?Math.min(quality.pr,.85):quality.pr;
      if(Math.abs(renderer.getPixelRatio()-ratio)>.01)renderer.setPixelRatio(ratio);
      render();
    },
    pointer, speed: 0, onDrip: null, station: null, blend: 0, leg: 0, noSnap: false,
    setProgress(p) { prog = p; },
    setCovered(v) { if (v !== covered) resetFrameTimes(); covered = v; },
    setReducedMotion(v) { moving = !v; start(); },
    trackFrameTimes(on) { measureFrames = on; resetFrameTimes(); },
    get frameTimes() {
      if (sampleCount < 20) return null;
      const sorted = intervals.slice(0, sampleCount).sort();
      const total = sorted.reduce((sum, ms) => sum + ms, 0);
      return { count: sampleCount, fps: 1000 * sampleCount / total, p95: sorted[Math.ceil(sampleCount * .95) - 1] };
    },
    probe, stats, quality, _shared: shared, _tod: TOD_KEYS, busy: false,
    set noRelight(v) { noRelight = !!v; }, get noRelight() { return noRelight; },
    // 時段：0 深夜、0.35 破曉前、1 日出；傳 null 回到「跟著捲動走」
    warmSun() { sunWarm = true; if (!moving && ready) render(); },   // 時段控制一打開就先把日光層抓回來
    setTod(v) { light.manual = v == null ? null : clamp01(+v); if (!moving && ready) { updateLight(0); render(); requestAnimationFrame(() => { if (!moving) render(); }); } },
    get light() { return { tod: +light.tod.toFixed(3), want: +light.want.toFixed(3), manual: light.manual, on: !!light.resolution, available: !!light.available, resolution: light.resolution || null, solo: light.solo, relit: stats.relitStations || 0, sunPending: !!set && sunWanted() && [...set.stations, ...set.extra, ...set.rightViews].some((st) => st.layersLoading || st.sunLoading || st.sunAt || (st.layerTex && !st.hasSun)) }; },
    // 拆解模式：view = 0 成品、1 深度、2 水面遮罩、3 漣漪模擬；solo = 只看其中一層光；wire = 疊上深度網格的線框
    stress(k = 1) { k = Math.max(0.5, Math.min(4, +k || 1)); if (k !== 1 && (quality.boost || 1) === 1) gov.keep = [prCap, quality.level]; if (k === 1 && gov.keep) { [prCap, quality.level] = gov.keep; gov.keep = null; } quality.boost = k; gov.slow = 0; gov.acc = gov.n = 0; resize(); return quality.pr; },   // 量測用：把畫布每邊像素放大 k 倍，看還剩多少餘裕
    setLanterns(v) { lanterns.on = !!v; if (!moving) { lanterns.k = lanterns.on ? 1 : 0; if (ready) render(); } }, get lanterns() { return +lanterns.k.toFixed(2); },
    setRain(v) { rain.on = !!v && moving; }, get rain() { return +rain.k.toFixed(2); }, flies: 0,
    setView({ view = 0, solo = null, wire = false, peek: pk = false, px = null, shiftMeters = null, inspecting = false, split = null } = {}) {
      shared.uView.value = view; if (split != null) shared.uSplit.value = Math.min(1, Math.max(0, split)); light.solo = LAYERS.includes(solo) ? solo : null;
      api.wire = !!wire; shared.uWire.value = wire ? 1 : 0;
      peek.shiftMeters = shiftMeters;
      if (shiftMeters !== 0.12) rightEngaged = false;
      peek.inspecting = inspecting;
      peek.on = shiftMeters === null && !!pk && moving;
      peek.px = px;
      if (!moving && ready) { updateLight(0); render(); }
    },
    wire: false,
    tune(k, v) { const u = shared[k]; if (!u) return; if (u.value?.fromArray) u.value.fromArray(v); else u.value = v; if (!moving && ready) render(); },   // 量測用：直接改水面與霧的共用參數
    get gpu() { const gl = renderer.getContext(), e = gl.getExtension('WEBGL_debug_renderer_info'); return e ? gl.getParameter(e.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER); },
    get renderInfo() { const i = renderer.info; return { calls: i.render.calls, triangles: i.render.triangles, textures: i.memory.textures, geometries: i.memory.geometries }; },
    debugCam: (p, t, f = 40, focus = 0) => { dbgCam = p ? { p, t, f, focus } : null; if (!moving && ready) render(); },
    info: () => ({ maxTexture: renderer.capabilities.maxTextureSize, downsized: stats.downsized || 0, sim: [SIM_W, SIM_H], drawing: renderer.getDrawingBufferSize(new THREE.Vector2()).toArray(), pr: api.quality.pr, quality: api.quality.level, time, moving, set: set ? set.dev : null, plates: stats.plates, station: api.station, nextStation: api.nextStation, displayStation: api.displayStation, rightCamera: api.rightCamera, rightMixed: api.rightMixed, rightPending: holdingRight, prowSample: sprite.visible ? set?.prowInterval ?? null : null, prowLighting: !sprite.visible ? null : spriteMat.uniforms.uLayered.value ? 'layered' : 'static', blend: api.blend, leg: api.leg }),
  };
  return api;
}
