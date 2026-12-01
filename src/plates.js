// 晨霧石渠：離線算好的底圖 + 即時水面
// - 街景是 Blender Cycles 的完整算圖（掃描材質、體積霧、景深），沿水路每隔一段存一張「站」
// - 每一站附一張距離圖：底圖在這裡攤成有深度的面，站與站之間有視差；水面存的是倒影的距離，倒影跟著岸上的東西走
// - 水面的漣漪是即時的：流動場固定 128×512 格（與畫面解析度無關），以固定步長推進，拿來扭動底圖裡的倒影
// - probe() 以 8×8 縮減讀回檢查水面是否連續（有限值、相鄰落差）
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

const FS_TRI = /* glsl */`varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }`;

const SIM_FRAG = /* glsl */`
precision highp float;
uniform sampler2D tPrev; uniform vec2 uTexel; uniform vec2 uWorld; uniform vec4 uDrops[4];
varying vec2 vUv;
void main(){
  vec4 c = texture2D(tPrev, vUv);
  float l = texture2D(tPrev, vUv - vec2(uTexel.x, 0.0)).r;
  float r = texture2D(tPrev, vUv + vec2(uTexel.x, 0.0)).r;
  float d = texture2D(tPrev, vUv - vec2(0.0, uTexel.y)).r;
  float u = texture2D(tPrev, vUv + vec2(0.0, uTexel.y)).r;
  float h = (l + r + d + u) * 0.5 - c.g;
  h *= 0.9925;
  // 兩端吸收，避免在模擬邊界反彈出接縫
  float edge = smoothstep(0.0, 0.07, vUv.y) * smoothstep(1.0, 0.93, vUv.y);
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
  float n = 0.9 * (h21(gl_FragCoord.xy + seed * vec2(37.0, 17.0)) + h21(gl_FragCoord.xy + vec2(71.0, 113.0) + seed * vec2(11.0, 53.0)) - 1.0);
  return c + n * 0.016 * (0.3 + 0.7 * smoothstep(0.02, 0.25, l) * smoothstep(0.85, 0.35, l));
}`;

// 即時打光：每一站除了合成好的底圖，另有四層「線性光量」——天光、日出的太陽、提燈、紙窗（同一次 Cycles 算圖的 light groups）。
// 這裡把四層各乘上權重相加，再過和離線端同一條底片曲線與調色，畫進一張貼圖；之後的水面、霧、光暈都拿這張當底圖。
// 權重一變（拖時間軸、捲動）才重畫，平常不花成本
const RELIGHT_FRAG = /* glsl */`
precision highp float;
uniform sampler2D tSky, tSun, tLan, tWin; uniform vec3 uWSky, uWSun, uWLan, uWWin; uniform float uExpo;
varying vec2 vUv;
float h21(vec2 p){ vec3 q = fract(vec3(p.xyx) * 0.1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
vec3 dec(vec3 v){ vec3 t = pow(v, vec3(2.2)); return t / max(1.0 - t, 0.004); }   // 離線端存的是 (x/(x+1))^(1/2.2)
void main(){
  vec3 lamp = dec(texture2D(tLan, vUv).rgb) * uWLan + dec(texture2D(tWin, vUv).rgb) * uWWin;
  vec3 sunC = dec(texture2D(tSun, vUv).rgb) * uWSun; sunC /= 1.0 + 0.3 * dot(sunC, vec3(0.299, 0.587, 0.114));   // 太陽直射的那幾塊不要整片過曝：亮部往回收一點
  vec3 x = dec(texture2D(tSky, vUv).rgb) * uWSky + sunC + lamp;
  float lampA = smoothstep(0.25, 1.2, dot(lamp, vec3(0.299, 0.587, 0.114)) * uExpo);
  x = max(x * uExpo - 0.005, 0.0) * 0.88;
  vec3 c = pow(clamp((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14), 0.0, 1.0), vec3(1.0 / 2.2));
  float l = dot(c, vec3(0.299, 0.587, 0.114));
  c = l * 0.08 + c * 0.92;
  c *= mix(vec3(0.88, 0.96, 1.1), vec3(1.04, 1.0, 0.94), smoothstep(0.06, 0.6, l));
  c += (h21(gl_FragCoord.xy) - 0.5) / 255.0;   // 存回 8 位元前抖一下：暗部的漸層不會斷成一階一階
  gl_FragColor = vec4(clamp(c, 0.0, 1.0), lampA);
}`;
const LAYERS = ['sky', 'sun', 'lan', 'win'];
// 時段：0 深夜 → 0.35 破曉前（離線端合成好的那張就是這個時段）→ 1 日出。每一格：天光的量與色、太陽、提燈、紙窗、曝光
const TOD_KEYS = [
  { t: 0.0, sky: 0.1, tint: [0.75, 0.9, 1.25], sun: 0.0, lan: 1.05, win: 1.0, expo: 1.15 },
  { t: 0.35, sky: 1.0, tint: [1.0, 1.0, 1.0], sun: 0.0, lan: 1.0, win: 1.0, expo: 1.0 },
  { t: 0.56, sky: 1.78, tint: [1.08, 0.99, 0.94], sun: 0.0, lan: 0.87, win: 0.74, expo: 0.87 },   // 隨捲動天亮只走到這裡：天色開了，但太陽還沒出來（水面上不會有一顆沒來由的亮點）
  { t: 0.7, sky: 2.2, tint: [1.12, 0.98, 0.9], sun: 0.45, lan: 0.8, win: 0.6, expo: 0.8 },
  { t: 1.0, sky: 2.9, tint: [1.3, 1.0, 0.8], sun: 1.3, lan: 0.3, win: 0.2, expo: 0.74 },
];
export const TOD_DEFAULT = 0.35;
const SHOW_BOW = false;   // 鏡頭自己的船頭：兩輪評審都說它像一塊抹糊的污漬。先收起來，算圖和程式都留著
function lightAt(t) {
  t = Math.min(1, Math.max(0, t));
  let a = TOD_KEYS[0], b = TOD_KEYS[1];
  for (let i = 1; i < TOD_KEYS.length; i++) { if (t <= TOD_KEYS[i].t || i === TOD_KEYS.length - 1) { a = TOD_KEYS[i - 1]; b = TOD_KEYS[i]; break; } }
  let k = Math.min(1, Math.max(0, (t - a.t) / (b.t - a.t))); k = k * k * (3 - 2 * k);
  const m = (x, y) => x + (y - x) * k;
  return { sky: m(a.sky, b.sky), tint: [0, 1, 2].map((i) => m(a.tint[i], b.tint[i])), sun: m(a.sun, b.sun), lan: m(a.lan, b.lan), win: m(a.win, b.win), expo: m(a.expo, b.expo) };
}

const PLATE_VERT = /* glsl */`
uniform sampler2D tPlate; uniform vec2 uSkyUv[6]; uniform float uSkyN, uRelit;
varying vec2 vUv; varying vec3 vWorld; varying vec4 vSky;
void main(){
  vUv = uv; vWorld = position;
  // 這張底圖上看得到的天有多亮（取最亮的一處；看不到天的近景站是 -1）。整張圖共用一個值，在頂點這邊算就好
  vec4 sr = vec4(0.0, 0.0, 0.0, -1.0);
  for (int k = 0; k < 6; k++) { if (float(k) < uSkyN) { vec4 sk = textureLod(tPlate, uSkyUv[k], 4.0); float l = dot(sk.rgb, vec3(0.299, 0.587, 0.114)) * (1.0 - 0.8 * sk.a * uRelit); if (l > sr.a) sr = vec4(sk.rgb, l); } }
  vSky = sr;
  gl_Position = projectionMatrix * viewMatrix * vec4(position, 1.0);
}`;

const PLATE_FRAG = /* glsl */`
precision highp float;
uniform sampler2D tPlate; uniform sampler2D tMask; uniform sampler2D tEdge; uniform sampler2D tGlow; uniform sampler2D tSim; uniform sampler2D tDepth;
uniform vec4 uDomain; uniform vec2 uSimTexel; uniform vec2 uPlateTan; uniform vec3 uRight; uniform vec3 uFwd;
uniform float uTime, uAlpha, uFeather, uSimOn, uSeed, uAspect, uCalm, uLive, uDawn, uMist, uHalo, uRelit, uLamp, uView, uWire, uRain, uVT, uSplit, uSun; uniform vec2 uRes, uGrid; uniform vec3 uAmb;
uniform vec3 uPO, uPR, uPU, uPF;
varying vec2 vUv; varying vec3 vWorld; varying vec4 vSky;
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
float fbm(vec2 p){ return 0.5 * vn(p) + 0.3 * vn(p * 2.07 + 3.1) + 0.2 * vn(p * 4.3 + 7.7); }
vec3 warmOf(vec3 c){ return c * smoothstep(0.08, 0.28, c.r - c.b) * smoothstep(0.3, 0.75, c.r); }
vec3 warmW(vec3 c){ return c * smoothstep(0.05, 0.2, c.r - c.b) * smoothstep(0.13, 0.5, c.r); }
vec3 fogCol(vec3 local){
  vec3 mc = mix(vec3(0.38, 0.39, 0.5) * uAmb, local, 0.6);
  // 霧是被天光照亮的，不會比天還亮；燈旁邊的霧例外（它是被燈照亮的，偏暖）
  // 深夜不適用：那時候霧是被燈照亮的，天是全場最暗的東西
  if (vSky.a > 0.0) { float ml = dot(mc, vec3(0.299, 0.587, 0.114)), dayK = smoothstep(0.25, 0.6, dot(uAmb, vec3(0.3333))); mc *= mix(1.0, mix(min(1.0, 0.85 * max(vSky.a, 0.12) / max(ml, 1e-3)), 1.0, smoothstep(0.03, 0.12, mc.r - mc.b)), dayK); }
  return mc;
}
vec3 warmS(vec4 t){ return mix(warmW(t.rgb), t.rgb * t.a, uRelit); }   // 有分層打光時：alpha 就是燈光的佔比   // 水裡的燈影本來就比燈暗：門檻放低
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
void main(){
  // 底圖座標不用頂點內插的那一份：一個三角形的三個角如果一近一遠（前景的輪廓、倒影的輪廓都是），內插出來的座標在三角形裡是歪的，
  // 輪廓上就會出現一格一格的鋸齒。改成把這一點投回算圖那台相機去取——站在算圖位置看時，畫面和底圖逐點對齊
  vec3 pd = vWorld - uPO; vec2 pUv = clamp(0.5 + 0.5 * vec2(dot(pd, uPR), dot(pd, uPU)) / (max(dot(pd, uPF), 1e-4) * uPlateTan), 0.0, 1.0);
  float tear = 0.0;
  { float ldq = log(max(length(pd), 0.05)); vec2 gc = vUv * uGrid;
    float jump = fwidth(ldq) / max(max(fwidth(gc.x), fwidth(gc.y)), 1e-5);                                   // 這一格網格的距離跳了多少（對數）
    float J = abs(dFdx(pUv.x) * dFdy(pUv.y) - dFdx(pUv.y) * dFdy(pUv.x)) * uPlateTan.x * uPlateTan.y, J0 = uVT * uVT / (uRes.y * uRes.y);
    tear = smoothstep(0.22, 0.55, jump) * smoothstep(2.2, 5.0, J0 / max(J, 1e-12)); }                        // 而且底圖在畫面上被放大了好幾倍：就是那片橡皮
  vec2 uv = pUv; float glint = 0.0, soft = 0.0, ins = 0.0, wd = 0.0, ruf = 0.0, opn = 0.0, foot = 0.0, ring = 0.0, rring = 0.0; vec2 blurR = vec2(0.0); vec2 wp = vec2(0.0); vec2 svx = vec2(0.0);
  // 霧要知道每個像素有多遠。不能直接拿網格頂點的位置：網格只有 240 格寬，輪廓邊上還往外多帶了一格，遠處會變成一塊一塊、一階一階的霧。
  // 另外存一張糊過的距離小圖（水面那一塊存的是水面本身的距離），逐像素線性取樣，沿著算圖相機的視線推回去
  float sd = exp(texture2D(tDepth, (pUv * uGrid + 0.5) / (uGrid + 1.0)).r);
  vec3 mistP = uPO + normalize(uPF + uPR * ((pUv.x * 2.0 - 1.0) * uPlateTan.x) + uPU * ((pUv.y * 2.0 - 1.0) * uPlateTan.y)) * sd; float mistD = length(mistP - cameraPosition);
  float m = texture2D(tMask, uv).r;
  if (m > 0.5) {
    // 這個像素看到的是倒影：視線穿過水面的那一點才是水。只用視線方向來算（不用倒影的距離），位移場才是連續的、不會沿著倒影的輪廓撕開
    vec3 dirv = normalize(vWorld - cameraPosition);
    float d1 = min(cameraPosition.y / max(-dirv.y, 0.004), 200.0);
    vec3 pw = cameraPosition + dirv * d1; mistP = pw; mistD = d1;
    float stretch = 1.0 + 2.2 * (1.0 - abs(dirv.y));
    float foldK = 1.6 * stretch * d1 * d1 / max(cameraPosition.y, 0.3);     // 斜率 × 波數 → 相鄰像素的位移差
    foot = d1 * d1 / (max(cameraPosition.y, 0.3) * uRes.y * 0.5 / uPlateTan.y);   // 這個距離上，一個像素沿視線方向蓋住幾公尺的水面
    ruf = smoothstep(0.38, 0.72, fbm(vec2(pw.x * 0.5 + uTime * 0.013, pw.z * 0.15 - uTime * 0.028) + 3.7));   // 風吹到的地方起皺，旁邊還是平的
    vec2 slope = ambient(pw.xz, uTime, 0.0042 * foldK / 0.2) * 0.0042 * uCalm * mix(0.45, 1.7, ruf);
    if (uSimOn > 0.5) {
      vec2 su = (pw.xz - uDomain.xy) / uDomain.zw;
      if (su.x > 0.0 && su.x < 1.0 && su.y > 0.0 && su.y < 1.0) {
        float hl = texture2D(tSim, su - vec2(uSimTexel.x, 0.0)).r, hr = texture2D(tSim, su + vec2(uSimTexel.x, 0.0)).r;
        float hd = texture2D(tSim, su - vec2(0.0, uSimTexel.y)).r, hu = texture2D(tSim, su + vec2(0.0, uSimTexel.y)).r;
        vec2 ss = vec2(hr - hl, hu - hd) * 2.0; ring = length(ss);
        slope += ss / (1.0 + length(ss) * 14.0 * foldK / 0.3);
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
    duv *= inside;
    vec2 lim = R * vec2(1.0, 1.9) * (1.0 + 1.8 * open);
    duv = duv / (1.0 + abs(duv) / lim);              // 柔性的上限：大的位移被壓住，但沒有硬切的平台
    float m1 = texture2D(tMask, uv + duv).r;
    duv *= smoothstep(0.4, 0.9, m1);                 // 萬一還是取到水以外的東西：不動
    soft = length(duv / R);
    uv = clamp(uv + duv, vec2(0.002), vec2(0.998));
    glint = dot(sv, sv) * inside; svx = sv * inside; ins = inside; wd = d1; wp = pw.xz; opn = open; ruf *= inside;
    blurR = R * 0.22 * clamp(soft, 0.0, 1.0);
  }
  vec4 C0 = textureLod(tPlate, uv, 0.0); vec3 c = C0.rgb;
  // 每一盞燈亮度不會一模一樣：燈紙本身（幾乎全是燈光、而且亮）各自差個一成多
  c *= 1.0 + uRelit * smoothstep(0.55, 0.9, C0.a) * smoothstep(0.4, 0.8, dot(c, vec3(0.299, 0.587, 0.114))) * 0.34 * (vn(uv * vec2(31.0, 19.0) + 3.3) - 0.5);
  // 第 0 級：分支裡的隱含微分不可靠，讓它自己挑縮圖層級會在水邊與深度落差處冒出一點一點的碎屑
  if (m > 0.5) {
    // 水面上有無數看不見的細波，每一道都把倒影往上下推一點：合起來是「上下方向被抹開」，左右仍然銳利。
    // 樁、燈這些直的東西因此還是清楚的，橫的邊（橋面、屋脊、天光的輪廓）則化成一段柔和的過渡——
    // 不再是一條筆直的線，也蓋掉離線算圖在水波邊緣留下的一格一格。靠近岸邊、船身時抹的長度收到零，不會把岸上的顏色帶進水裡
    float dz = h21(gl_FragCoord.xy + 19.0) - 0.5;
    float L = (0.0035 + 0.0085 * clamp(soft, 0.0, 1.0) + 0.004 * exp(-wd * 0.12)) * ins * mix(0.4, 2.1, ruf) + 0.009 * smoothstep(14.0, 32.0, wd);
    vec3 acc = c; float ws = 1.0;
    for (int k = 1; k <= 4; k++) {
      float o = (float(k) - 0.5 + dz) * 0.25, w = exp(-2.2 * o * o);
      vec2 dx = vec2(blurR.x * 0.35 * (mod(float(k), 2.0) - 0.5), 0.0);
      acc += (textureLod(tPlate, uv + dx + vec2(0.0, o * L), 0.0).rgb + textureLod(tPlate, uv - dx - vec2(0.0, o * L), 0.0).rgb) * w; ws += 2.0 * w;
    }
    c = acc / ws;
    c = mix(c, textureLod(tPlate, uv, 2.0).rgb, 0.7 * smoothstep(8.0, 20.0, wd) * (1.0 - smoothstep(22.0, 30.0, wd)) * ins);   // 遠處的倒影隔著霧和無數細波：輪廓是化開的
    // 倒影不會比它映出來的那片天還亮（水的反射率不到一）：拿這張底圖上看得到的天當基準，超過的往回壓。燈的倒影不算在內
    if (vSky.a > 0.0) {
      float fr = 1.0 - min(cameraPosition.y / max(wd, 0.5), 1.0); fr = fr * fr * fr * fr * fr;     // 掠角越低反射越強（Schlick）：近處的水映不出整片天的亮度
      float lm = max(vSky.a, 0.24) * (0.82 + 0.23 * fr) * (1.0 + 5.0 * uSun) * (1.0 + 8.0 * (1.0 - smoothstep(0.25, 0.6, dot(uAmb, vec3(0.3333))))), rl   /* 太陽出來之後是逆光：水面映的是太陽和被照亮的霧，本來就比頭頂那片天亮 */ = dot(c, vec3(0.299, 0.587, 0.114)), x = rl / lm;
      float y = x < 0.6 ? x : 0.6 + 0.4 * (1.0 - exp(-(x - 0.6) / 0.4));
      // 燈的倒影不算：燈光比天暖得多。用「比這片天暖多少」來認，不看絕對亮度——深夜裡被燈照亮的霧映在水上很暗，但那不是天光
      float wr = (c.r - c.b) / max(rl, 0.04), skyW = max((vSky.r - vSky.b) / max(vSky.a, 0.04), 0.0);
      c *= mix(y / max(x, 1e-4), 1.0, clamp(max(C0.a * 1.6 * uRelit, smoothstep(0.08, 0.3, wr - skyW)), 0.0, 1.0));
    }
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
    st += lg * 1.5 * uLamp * mix(0.6, 0.25 + 0.75 * lb, exp(-wd * 0.2));
    c += st * vec3(1.0, 0.8, 0.55) * 0.38 * mix(0.75, br, exp(-wd * 0.2)) * (0.8 + 0.2 * ins);
    // 暗的水面不是一塊黑：細波的斜面偶爾會把頭頂的天光反過來，是一道道很細很淡的橫紋，越遠越密、最後看不出來
    float d1n = vn(vec2(wp.x * 7.0 + uTime * 0.12, wp.y * 9.0 - uTime * 0.35)), d2n = vn(vec2(wp.x * 15.0 - uTime * 0.2, wp.y * 19.0 + uTime * 0.5) + 5.3);
    float dash = smoothstep(0.5, 0.9, d1n * 0.6 + d2n * 0.4) * exp(-wd * 0.22) * ins;
    float lum = dot(c, vec3(0.299, 0.587, 0.114));
    c += vec3(0.5, 0.54, 0.68) * uAmb * dash * 0.06 * (1.0 - smoothstep(0.05, 0.4, lum));
    c *= 1.0 + 0.06 * (d1n - 0.5) * exp(-wd * 0.22) * ins;          // 亮的倒影上也有同一組細波的明暗
    // 起皺的那幾片：一道道橫向的細紋，亮的倒影被切暗、暗的水面被天光點亮。細到小於一個像素就收掉（不然遠處會閃）
    float fineK = (1.0 - smoothstep(0.25, 0.7, foot * 26.0)) * ruf;
    vec2 wq = wp + vec2(0.0, 0.16 * sin(wp.x * 2.3 + uTime * 0.2) + 0.08 * sin(wp.x * 5.1 - uTime * 0.31 + wp.y * 0.7));   // 波峰不是筆直的橫線
    float sp = vn(vec2(wq.x * 5.0 + uTime * 0.3, wq.y * 26.0 - uTime * 0.9)) * 0.6 + vn(vec2(wq.x * 11.0 - uTime * 0.2, wq.y * 47.0 + uTime * 1.3) + 9.2) * 0.4;
    c *= 1.0 - 0.2 * fineK * smoothstep(0.35, 0.75, sp) * smoothstep(0.08, 0.35, lum);
    c += vec3(0.5, 0.54, 0.68) * uAmb * fineK * smoothstep(0.62, 0.9, sp) * 0.05 * (1.0 - smoothstep(0.1, 0.45, lum));
    // 倒影裡的東西有多遠，就隔著多少霧：不然橋洞外那片天在水裡的倒影會比天本身還亮，像一顆打在玻璃上的燈
    float rk = (1.0 - exp(-wd * 0.05)) * (uMist / 0.62);
    c = mix(c, fogCol(textureLod(tPlate, pUv, 6.0).rgb * 1.3), clamp(rk * 0.42, 0.0, 0.36) * ins);
    // （遠處很亮的倒影以前在這裡另外壓一次；現在由上面「不比天亮」那一段統一處理，日出逆光時不壓）
    c += vec3(0.011, 0.013, 0.019) * uAmb * (1.0 - exp(-wd * 0.07)) * ins;                       // 遠處的暗水面不是死黑：掠角看過去有一層天光
    // 雨（或任何打進模擬的東西）：一圈圈往外走的波，坡面接到天光。小到不足一個像素的距離就不畫
    c += vec3(0.55, 0.6, 0.76) * uAmb * (smoothstep(0.012, 0.075, ring) * 0.13 * (1.0 - smoothstep(0.02, 0.09, foot)) + rring * 0.34) * uRain * ins;
    // 落葉：零星幾片漂在水上，靠岸的地方多一點，順著水慢慢往下游走。貼著水面看過去是一道道扁扁的小色塊
    vec2 lq = vec2(wp.x, wp.y + uTime * 0.01) / 0.6, lc = floor(lq), lf = lq - lc; float lr = h21(lc + 13.7);
    if (lr < mix(0.34, 0.08, opn) * smoothstep(0.42, 0.7, vn(lc * 0.21 + 3.0)) && wd > 2.5 && wd < 26.0) {
      vec2 ctr = 0.2 + 0.6 * vec2(h21(lc + 1.3), h21(lc + 7.9)); float ang = h21(lc + 4.4) * 6.2832, sz = mix(0.028, 0.05, h21(lc + 9.1));
      vec2 q = (lf - ctr) * 0.6; q = vec2(cos(ang) * q.x - sin(ang) * q.y, sin(ang) * q.x + cos(ang) * q.y) / vec2(sz, sz * 0.6);
      float aa = clamp(foot / sz, 0.08, 1.5), cov = (1.0 - smoothstep(1.0 - aa, 1.0 + aa, length(q))) * min(1.0, sz / max(foot, 1e-4)) * smoothstep(2.5, 4.0, wd) * (1.0 - smoothstep(18.0, 26.0, wd));
      vec3 leaf = mix(vec3(0.42, 0.11, 0.05), vec3(0.55, 0.36, 0.1), h21(lc + 21.0)) * (uAmb * 0.16 + textureLod(tPlate, pUv, 5.0).rgb * 0.75);
      c = mix(c, max(leaf, c * 0.55), cov * 0.85 * ins);   // 深夜裡落葉不會比它底下的水暗一大截（不然是一粒粒黑點）
    }
  }
  if (m < 0.5 && sd > 110.0) { vec3 b2 = textureLod(tPlate, pUv, 3.0).rgb; c = mix(c, b2, (1.0 - smoothstep(0.02, 0.07, length(c - b2))) * smoothstep(110.0, 170.0, sd)); }
  if (tear > 0.002) c = mix(c, textureLod(tPlate, pUv, 3.0).rgb, tear * 0.92);
  c += vec3(0.75, 0.8, 0.95) * uAmb * min(glint * 200.0, 0.03);     // 波峰帶一點天光
  // ---- 氛圍：燈在霧裡暈開、貼著水面的霧一團一團慢慢飄、越往前天越亮
  vec4 G4 = textureLod(tPlate, pUv, 4.0), G6 = textureLod(tPlate, pUv, 6.0); vec3 g4 = G4.rgb, g6 = G6.rgb;
  float farK = 1.0 - exp(-mistD * 0.05);
  float halo = min(uMist * 4.0, 1.0) * mix(max(g4.r - g4.b - 0.03, 0.0) * 0.55 + max(g6.r - g6.b - 0.02, 0.0) * 1.0, (G4.a * 0.55 + G6.a) * 0.3, uRelit);
  c += vec3(1.0, 0.72, 0.44) * halo * uHalo * (0.45 + 0.9 * farK) * (1.0 - smoothstep(0.55, 1.0, c.r)) * (1.0 + 0.07 * sin(uTime * 0.43));
  vec2 mq = mistP.xz * 0.2 + vec2(uTime * 0.017, -uTime * 0.03);
  float nearK = 1.0 - smoothstep(12.0, 26.0, mistD);
  float mn = mix(0.55, smoothstep(0.34, 0.78, fbm(mq) + 0.1 * sin(uTime * 0.09 + mistP.z * 0.27)), nearK);
  float dens = mn * exp(-max(mistP.y, 0.0) * 1.15) * farK * uMist * (1.0 - 0.25 * uDawn);
  // 第二層：比較高、比較薄的霧絲，順著水路拉長，飄得比底下那層快一點——霧不是一條均勻的帶子
  float wv = fbm(vec2(mistP.x * 0.55 + uTime * 0.021, mistP.z * 0.16 - uTime * 0.045) + 11.3);
  float wisp = pow(clamp(1.0 - abs(2.0 * wv - 1.0) * 1.7, 0.0, 1.0), 2.2);
  float hw = (mistP.y - 1.25) / 0.95;
  dens += wisp * exp(-hw * hw) * farK * farK * uMist * 0.5 * nearK;
  float farW = smoothstep(16.0, 38.0, mistD) * exp(-max(mistP.y, 0.0) * 0.9);
  { vec3 mc = fogCol(g6 * 1.45 + 0.03 * uAmb); c = mix(c, mc, clamp(dens * (1.0 + 0.35 * farW), 0.0, 0.55 + 0.08 * farW)); }   // 霧是被天光照亮的：天有多亮，霧至少有它的七成亮——天亮之後遠處的霧是白的，不是一團灰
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
      float dn = 1.0 - exp(-(m > 0.5 ? wd : mistD) * 0.07);
      c = mix(mix(vec3(1.0, 0.82, 0.5), vec3(0.85, 0.3, 0.35), smoothstep(0.0, 0.45, dn)), vec3(0.08, 0.1, 0.3), smoothstep(0.35, 1.0, dn)); { float cq = dn * 24.0; c *= 1.0 - 0.3 * (1.0 - smoothstep(0.0, 1.5, abs(fract(cq - 0.5) - 0.5) / max(fwidth(cq), 1e-4))); }   // 等距線：細細一條，不是一階一階的色帶
    } else if (uView < 2.5) { // 水面遮罩與「離岸多遠」：倒影的位移照它收斂到零
      float e = texture2D(tEdge, pUv).r;
      c = mix(c * 0.22, mix(vec3(0.95, 0.5, 0.2), vec3(0.15, 0.55, 0.9), smoothstep(0.5, 0.98, e)), step(0.5, m) * 0.85);
    } else if (uView > 3.5) { // 底圖原樣：離線算好的那張，什麼都不加
      if (gl_FragCoord.x < uSplit * uRes.x) c = textureLod(tPlate, pUv, 0.0).rgb;
    } else {                  // 漣漪模擬：128×512 的高度場，藍是凹、橘是凸
      c *= 0.2;
      if (m > 0.5) { vec2 su = (wp - uDomain.xy) / uDomain.zw; if (su.x > 0.0 && su.x < 1.0 && su.y > 0.0 && su.y < 1.0) { float hh = texture2D(tSim, su).r * 26.0; hh = sign(hh) * smoothstep(0.05, 0.9, abs(hh)); vec2 gq = abs(fract(su * vec2(16.0, 64.0)) - 0.5); c = vec3(0.1, 0.12, 0.16) + vec3(1.0, 0.55, 0.2) * max(hh, 0.0) + vec3(0.2, 0.55, 1.0) * max(-hh, 0.0) + 0.06 * step(0.47, max(gq.x, gq.y)); } }
    }
  }
  if (uWire > 0.5) { vec2 gq = vUv * uGrid / (max(uGrid.x, uGrid.y) > 300.0 ? 8.0 : 4.0), gd = abs(fract(gq - 0.5) - 0.5) / fwidth(gq); c = mix(c, vec3(1.0, 0.78, 0.5), 0.5 * (1.0 - smoothstep(0.0, 1.2, min(gd.x, gd.y)))); }
  float a = uAlpha;
  if (uFeather > 0.5) { vec2 e = min(pUv, 1.0 - pUv); a *= smoothstep(0.0, 0.08, min(e.x, e.y)); }
  // 「底圖」檢視：左半是離線算好的那張，右半是瀏覽器加完水、霧、光之後的成品，中間一條線可以拖
  float sx = gl_FragCoord.x - uSplit * uRes.x;
  vec3 oc = (uView > 3.5 && sx < 0.0) ? c : finish(c, gl_FragCoord.xy / uRes, uAspect, uSeed);
  if (uView > 3.5) oc = mix(oc, vec3(1.0, 0.82, 0.55), 1.0 - smoothstep(0.7, 1.7, abs(sx)));
  gl_FragColor = vec4(oc, a);
}`;

const SPRITE_VERT = /* glsl */`uniform vec4 uRect; uniform vec2 uPad; varying vec2 vUv; void main(){ vUv = uv * (1.0 + 2.0 * uPad) - uPad; gl_Position = vec4(mix(uRect.xy, uRect.zw, vUv), 0.0, 1.0); }`;   // 四邊各多畫一圈：糊開之後的邊才不會被方框切掉
const SPRITE_FRAG = /* glsl */`
precision highp float;
uniform sampler2D tMap; uniform float uSeed, uAspect, uTone; uniform vec2 uRes, uBlur;
varying vec2 vUv;
${GRAIN_GLSL}
// 船頭離鏡頭不到一公尺、焦點在十公尺外：它是失焦、壓暗的前景，不是主角
void main(){
  vec4 s = vec4(0.0); float wsum = 0.0;
  for (int i = 0; i < 32; i++) {
    float a = float(i) * 2.399963, r = sqrt((float(i) + 0.5) / 32.0);
    vec4 t = texture2D(tMap, clamp(vUv + uBlur * r * vec2(cos(a), sin(a)), vec2(0.002), vec2(0.998)));
    s += vec4(t.rgb * t.a, t.a); wsum += 1.0;
  }
  s /= wsum; vec3 c = s.rgb / max(s.a, 1e-3) * uTone * vec3(0.92, 0.97, 1.06);
  // 朝上的邊接得到天光：沿輪廓的上緣補一道很窄的冷色亮邊，船頭才讀得出是木頭的形狀，不是一塊黑色剪影
  float up1 = texture2D(tMap, clamp(vUv + vec2(0.0, uBlur.y * 1.6), vec2(0.002), vec2(0.998))).a, up2 = texture2D(tMap, clamp(vUv + vec2(uBlur.x * 0.9, uBlur.y * 1.2), vec2(0.002), vec2(0.998))).a;
  float rim = clamp(s.a - 0.5 * (up1 + up2), 0.0, 1.0);
  c += vec3(0.34, 0.37, 0.5) * rim * 0.4 + vec3(0.5, 0.36, 0.2) * rim * 0.1;
  gl_FragColor = vec4(finish(c, gl_FragCoord.xy / uRes, uAspect, uSeed), s.a);
}`;

// 螢火蟲：只有把時間拉回深夜才看得到。是真的立體的點——和底圖攤出來的深度做遮擋（飛到船後面會被擋住），
// 水面下另有一份鏡像的點：水面那一塊網格放的本來就是「倒影裡的世界」，鏡像的點落在裡面，就是牠們的倒影
const FLY_VERT = /* glsl */`
attribute vec4 aSeed; attribute float aMir;
uniform float uTime, uScale;
varying float vB; varying float vMir;
void main(){
  float t = uTime * (0.22 + 0.2 * aSeed.w) + aSeed.z * 40.0;
  vec3 p = vec3(mix(-2.2, 2.2, aSeed.x), 0.4 + 1.5 * fract(aSeed.z * 7.3), mix(-21.0, 2.5, aSeed.y));
  p += vec3(sin(t * 0.7 + aSeed.z * 9.0) * 0.5 + sin(t * 0.31) * 0.3, sin(t * 0.53 + aSeed.x * 6.0) * 0.28, cos(t * 0.45 + aSeed.y * 5.0) * 0.6);
  p.x = clamp(p.x, -2.35, 2.35); p.y = max(p.y, 0.12) * aMir;
  vec4 mv = viewMatrix * vec4(p, 1.0);
  gl_Position = projectionMatrix * mv;
  vB = smoothstep(0.15, 1.0, sin(uTime * (0.9 + aSeed.w) + aSeed.z * 31.0)) * (aMir > 0.0 ? 1.0 : 0.4);   // 一明一滅，各有各的節奏
  vMir = aMir > 0.0 ? 0.0 : 1.0;
  gl_PointSize = clamp(uScale * 0.066 / max(-mv.z, 0.5), 2.5, 30.0) * (1.0 + 1.6 * vMir);
}`;
const FLY_FRAG = /* glsl */`
precision highp float;
uniform float uAlpha; varying float vB; varying float vMir;
void main(){
  vec2 pc = (gl_PointCoord - 0.5) * 2.0; pc.x *= 1.0 + 3.2 * vMir;
  float d = length(pc), g = (exp(-d * d * 7.0) + 0.35 * exp(-d * d * 1.6)) * (1.0 - smoothstep(0.75, 1.0, d));
  gl_FragColor = vec4(vec3(0.74, 1.0, 0.36) * g * vB * uAlpha, 1.0);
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

/* ---------- 主體 ---------- */
export function createCanal(canvas, { reducedMotion = false, onReady = () => {}, onFail = () => {} } = {}) {
  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ canvas, antialias: false, alpha: false, powerPreference: 'high-performance' });
  } catch (err) {
    return null;
  }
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
  const simMat = new THREE.ShaderMaterial({
    vertexShader: FS_TRI, fragmentShader: SIM_FRAG, depthTest: false, depthWrite: false,
    uniforms: { tPrev: { value: null }, uTexel: { value: new THREE.Vector2(1 / SIM_W, 1 / SIM_H) }, uWorld: { value: new THREE.Vector2(DOMAIN.w, DOMAIN.l) }, uDrops: { value: drops } },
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
    simMat.uniforms.tPrev.value = simA.texture;
    renderer.setRenderTarget(simB); renderer.render(fsScene, fsCam);
    const t = simA; simA = simB; simB = t;
    renderer.setRenderTarget(null);
    stats.simSteps++;
  }
  // 表面連續性檢查：非有限值或相鄰格落差過大即視為斷裂，清空重來
  function probe() {
    if (!simOK) return { ok: true, sim: false };
    fsMesh.material = probeMat;
    probeMat.uniforms.tSim.value = simA.texture;
    renderer.setRenderTarget(probeRT); renderer.render(fsScene, fsCam);
    renderer.readRenderTargetPixels(probeRT, 0, 0, 8, 8, probeBuf);
    renderer.setRenderTarget(null);
    let mh = 0, ms = 0, bad = 0;
    for (let i = 0; i < 64; i++) { mh = Math.max(mh, probeBuf[i * 4]); ms = Math.max(ms, probeBuf[i * 4 + 1]); bad = Math.max(bad, probeBuf[i * 4 + 2]); }
    const res = { sim: true, maxHeight: +(mh / 255).toFixed(3), maxStep: +(ms / 255 / 2).toFixed(4), finite: bad === 0 };
    res.ok = res.finite && res.maxStep < 0.2 && res.maxHeight < 0.95;
    stats.probes++; stats.lastProbe = res;
    if (!res.ok) { clearSim(); stats.resets++; }
    return res;
  }

  /* 底圖：每一站一張圖、一張距離圖、一張水面遮罩 */
  const shared = {
    tSim: { value: null }, uDomain: { value: new THREE.Vector4(DOMAIN.x0, DOMAIN.z0, DOMAIN.w, DOMAIN.l) }, uSimTexel: { value: new THREE.Vector2(1 / SIM_W, 1 / SIM_H) },
    uVT: { value: 0.3 }, uSplit: { value: 0.5 }, uSun: { value: 0 }, uTime: { value: 0 }, uSimOn: { value: simOK ? 1 : 0 }, uSeed: { value: 0 }, uAspect: { value: 1.6 }, uRes: { value: new THREE.Vector2(1, 1) }, uCalm: { value: 1 }, uLive: { value: 1 }, uDawn: { value: 0 }, uMist: { value: 0.62 }, uHalo: { value: 0.5 }, uLamp: { value: 1 }, uView: { value: 0 }, uWire: { value: 0 }, uRain: { value: 0 }, uAmb: { value: new THREE.Vector3(1, 1, 1) },
    uRight: { value: new THREE.Vector3(1, 0, 0) }, uFwd: { value: new THREE.Vector3(0, 0, -1) },
  };
  let set = null;          // { dev, p, meta, stations: [...沿水路排好], extra: {...}, prow }
  let ready = false, failed = false;
  const scenes = [new THREE.Scene(), new THREE.Scene()];   // 後面那一站鋪底、前面那一站疊上去
  const spriteScene = new THREE.Scene();
  const up = new THREE.Vector3(0, 1, 0);

  function loadImage(url) {
    return new Promise((res, rej) => { const im = new Image(); im.decoding = 'async'; im.onload = () => res(im); im.onerror = () => rej(new Error('image ' + url)); im.src = url; });
  }
  async function loadPixels(url) {   // 距離圖要的是原始位元組：不做色彩轉換
    const blob = await (await fetch(url)).blob();
    const bmp = await createImageBitmap(blob, { colorSpaceConversion: 'none', premultiplyAlpha: 'none' });
    const cv = document.createElement('canvas'); cv.width = bmp.width; cv.height = bmp.height;
    const cx = cv.getContext('2d', { willReadFrequently: true }); cx.drawImage(bmp, 0, 0);
    return cx.getImageData(0, 0, bmp.width, bmp.height);
  }
  function tex(img, linear = true, mips = false) {   // mips：底圖要有逐級縮小的版本，光暈與霧色取的是很糊的那幾級
    const t = new THREE.Texture(img); t.colorSpace = THREE.NoColorSpace; t.generateMipmaps = mips;
    t.minFilter = mips ? THREE.LinearMipmapLinearFilter : linear ? THREE.LinearFilter : THREE.NearestFilter; t.magFilter = linear ? THREE.LinearFilter : THREE.NearestFilter; t.wrapS = t.wrapT = THREE.ClampToEdgeWrapping; t.needsUpdate = true; return t;
  }
  function edgeTex(msk) {   // 水面遮罩縮小後糊開（三次方框模糊 ≈ 高斯）：水域內部是 1、邊上是 0.5、往外是 0
    const w = Math.max(64, Math.round(msk.width / 4)), h = Math.max(64, Math.round(msk.height / 4));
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
    const w = Math.max(64, Math.round(img.width / 4)), h = Math.max(64, Math.round(img.height / 4));
    const cv = document.createElement('canvas'); cv.width = w; cv.height = h;
    const cx = cv.getContext('2d', { willReadFrequently: true }); cx.drawImage(img, 0, 0, w, h);
    const src = cx.getImageData(0, 0, w, h).data, G = new Float32Array(w * h * 3), ss = (a, b, x) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };
    const decay = Math.exp(-1 / (h * 0.3));
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const k = (y * w + x) * 4, r = src[k] / 255, g = src[k + 1] / 255, b = src[k + 2] / 255, e = ss(0.62, 0.8, r) * ss(0.1, 0.3, r - b), o = (y * w + x) * 3;
      for (let c = 0; c < 3; c++) { const v = [r, g, b][c] * e, up = y > 0 ? G[o - w * 3 + c] * decay : 0; G[o + c] = Math.max(v, up); }
    }
    const out = new Uint8Array(w * h * 4);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const k = ((h - 1 - y) * w + x) * 4;
      for (let c = 0; c < 3; c++) { let a = 0, ws = 0; for (let q = -4; q <= 4; q++) { const xx = Math.min(w - 1, Math.max(0, x + q)), wq = Math.exp(-q * q / 6.5); a += G[(y * w + xx) * 3 + c] * wq; ws += wq; } out[k + c] = Math.round(255 * a / ws); }   // 左右糊開：光帶沒有硬邊
      out[k + 3] = 255;
    }
    const t = new THREE.DataTexture(out, w, h, THREE.RGBAFormat); t.colorSpace = THREE.NoColorSpace; t.minFilter = t.magFilter = THREE.LinearFilter; t.wrapS = t.wrapT = THREE.ClampToEdgeWrapping; t.needsUpdate = true; return t;
  }
  function plateBasis(st) {   // 算圖那台相機的位置與三個軸：片段著色器用它把每一點投回底圖
    const o = new THREE.Vector3(...st.pos), f = new THREE.Vector3(...st.tgt).sub(o).normalize();
    const r = new THREE.Vector3().crossVectors(f, up).normalize(), u = new THREE.Vector3().crossVectors(r, f);
    return { uPO: { value: o }, uPR: { value: r }, uPU: { value: u }, uPF: { value: f } };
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
      const R = Math.round(6 * Math.max(GW, GH) / 240);   // 格數加倍之後，糊開的範圍（以公尺計）不變
      for (let pass = 0; pass < 2; pass++) {
        for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) { let a = 0, w = 0; for (let q = -R; q <= R; q++) { const ii = i + q; if (ii < 0 || ii >= nx) continue; a += A[j * nx + ii]; w += WA[j * nx + ii]; } B[j * nx + i] = a; WB[j * nx + i] = w; }
        for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) { let a = 0, w = 0; for (let q = -R; q <= R; q++) { const jj = j + q; if (jj < 0 || jj >= ny) continue; a += B[jj * nx + i]; w += WB[jj * nx + i]; } A[j * nx + i] = a; WA[j * nx + i] = w; }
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
    // 給霧用的平滑距離：沒有往外帶一格的原始距離（對數），水面那一塊換成水面本身的距離，再糊兩次
    let SA = new Float32Array(nx * ny), SB = new Float32Array(nx * ny);
    { let wm = null; if (msk) { const cv = document.createElement('canvas'); cv.width = nx; cv.height = ny; const cx = cv.getContext('2d', { willReadFrequently: true }); cx.drawImage(msk, 0, 0, nx, ny); wm = cx.getImageData(0, 0, nx, ny).data; }
      for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) { const k = j * nx + i; let dd = D0[k]; if (wm && wm[k * 4] > 127) { v.copy(f).addScaledVector(r, (2 * i / GW - 1) * tw).addScaledVector(u, (1 - 2 * j / GH) * th).normalize(); if (v.y < -0.003) dd = Math.min(o.y / -v.y, 200); } SA[k] = Math.log(Math.min(Math.max(dd, 0.2), FAR)); }
      for (let pass = 0; pass < (Math.max(GW, GH) > 300 ? 5 : 2); pass++) {
        for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) SB[j * nx + i] = 0.25 * SA[j * nx + Math.max(0, i - 1)] + 0.5 * SA[j * nx + i] + 0.25 * SA[j * nx + Math.min(nx - 1, i + 1)];
        for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) SA[j * nx + i] = 0.25 * SB[Math.max(0, j - 1) * nx + i] + 0.5 * SB[j * nx + i] + 0.25 * SB[Math.min(ny - 1, j + 1) * nx + i];
      } }
    const dh = new Uint16Array(nx * ny); for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) dh[(ny - 1 - j) * nx + i] = THREE.DataUtils.toHalfFloat(SA[j * nx + i]);
    const tDepth = new THREE.DataTexture(dh, nx, ny, THREE.RedFormat, THREE.HalfFloatType); tDepth.colorSpace = THREE.NoColorSpace; tDepth.minFilter = tDepth.magFilter = THREE.LinearFilter; tDepth.wrapS = tDepth.wrapT = THREE.ClampToEdgeWrapping; tDepth.needsUpdate = true;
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
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setAttribute('uv', new THREE.BufferAttribute(uv, 2)); g.setIndex(new THREE.BufferAttribute(idx, 1));
    g.userData.tDepth = tDepth;
    { const sky = [];
      for (let j = 2; j < ny - 2; j += 2) for (let i = 2; i < nx - 2; i += 2) { let ok = true; for (let dj = -2; dj <= 2 && ok; dj += 2) for (let di = -2; di <= 2; di += 2) if (D0[(j + dj) * nx + i + di] < 200) { ok = false; break; } if (ok) sky.push([i / GW, 1 - j / GH]); }
      g.userData.skyUv = Array.from({ length: Math.min(6, sky.length) }, (_, q) => sky[Math.floor((q + 0.5) * sky.length / Math.min(6, sky.length))]); }
    return g;
  }
  async function loadStation(st) {
    if (st.mesh || st.loading) return st.loading;
    st.loading = (async () => {
      const [img, msk, px] = await Promise.all([loadImage(asset(`${set.dev}-${st.name}.jpg`)), loadImage(asset(`${set.dev}-${st.name}-m.png`)), loadPixels(asset(`${set.dev}-${st.name}-d.png`))]);
      const mat = new THREE.ShaderMaterial({
        vertexShader: PLATE_VERT, fragmentShader: PLATE_FRAG, side: THREE.DoubleSide, transparent: true, depthTest: true, depthWrite: true,
        uniforms: { ...shared, tPlate: { value: tex(img, true, true) }, tMask: { value: tex(msk) }, tEdge: { value: edgeTex(msk) }, tGlow: { value: glowTex(img) }, uPlateTan: { value: new THREE.Vector2(st.tan * st.aspect, st.tan) }, ...plateBasis(st), uAlpha: { value: 1 }, uFeather: { value: 0 }, uRelit: { value: 0 }, uSkyN: { value: 0 }, uSkyUv: { value: Array.from({ length: 6 }, () => new THREE.Vector2(0.5, 0.95)) }, uGrid: { value: new THREE.Vector2(st.grid[0], st.grid[1]) }, tDepth: { value: null } },
      });
      st.plateTex = mat.uniforms.tPlate.value;
      const mesh = new THREE.Mesh(buildGeometry(st, px, msk), mat); mesh.frustumCulled = false; mat.uniforms.tDepth.value = mesh.geometry.userData.tDepth; { const su = mesh.geometry.userData.skyUv; mat.uniforms.uSkyN.value = su.length; su.forEach((q, i2) => mat.uniforms.uSkyUv.value[i2].set(q[0], q[1])); }
      st.mesh = mesh; stats.plates++;
    })();
    return st.loading;
  }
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

  /* 分層打光 */
  const relightMat = new THREE.ShaderMaterial({
    vertexShader: FS_TRI, fragmentShader: RELIGHT_FRAG, depthTest: false, depthWrite: false,
    uniforms: { tSky: { value: null }, tSun: { value: null }, tLan: { value: null }, tWin: { value: null }, uWSky: { value: new THREE.Vector3() }, uWSun: { value: new THREE.Vector3() }, uWLan: { value: new THREE.Vector3() }, uWWin: { value: new THREE.Vector3() }, uExpo: { value: 1 } },
  });
  const lowMem = (navigator.deviceMemory || 8) <= 2; let noRelight = false;
  const light = { tod: TOD_DEFAULT, want: TOD_DEFAULT, manual: null, solo: null, key: '', on: false, held: true };
  function loadLayers(st) {   // 只替鏡頭附近的站載四層（每站多四張圖）；離開之後釋放，回來再從瀏覽器快取取
    if (st.lit || st.layersLoading || st.layersFailed) return;
    const token = loadToken, dev = set.dev;
    st.layersLoading = Promise.all(LAYERS.map((g) => loadImage(asset(`${dev}-${st.name}-${g}.jpg`)).then((im) => (im.decode ? im.decode().then(() => im, () => im) : im)))).then((imgs) => {
      st.layersLoading = null;
      if (token !== loadToken || !st.mesh || !st.wantLayers) return;
      st.layerTex = imgs.map((im) => tex(im));
      st.lit = new THREE.WebGLRenderTarget(imgs[0].naturalWidth, imgs[0].naturalHeight, { depthBuffer: false, stencilBuffer: false, generateMipmaps: true, minFilter: THREE.LinearMipmapLinearFilter, magFilter: THREE.LinearFilter });
      st.lit.texture.colorSpace = THREE.NoColorSpace; st.litKey = ''; stats.relitStations++;
      if (!moving && ready) render();
    }).catch((e) => { st.layersLoading = null; st.layersFailed = true; console.warn(e); });
  }
  function dropLayers(st) {
    st.wantLayers = false;
    if (!st.lit) return;
    for (const t of st.layerTex) t.dispose();
    st.lit.dispose(); st.lit = null; st.layerTex = null; stats.relitStations--;
    if (st.mesh) { st.mesh.material.uniforms.tPlate.value = st.plateTex; st.mesh.material.uniforms.uRelit.value = 0; }
  }
  function relight(st) {
    if (!st.lit || st.litKey === light.key) return;
    const u = relightMat.uniforms;
    u.tSky.value = st.layerTex[0]; u.tSun.value = st.layerTex[1]; u.tLan.value = st.layerTex[2]; u.tWin.value = st.layerTex[3];
    fsMesh.material = relightMat;
    renderer.setRenderTarget(st.lit); renderer.render(fsScene, fsCam); renderer.setRenderTarget(null);
    st.litKey = light.key; stats.relights++;
    st.mesh.material.uniforms.tPlate.value = st.lit.texture; st.mesh.material.uniforms.uRelit.value = 1;
  }
  function updateLight(dt) {
    light.on = !!(set && set.meta.layers) && renderer.capabilities.isWebGL2 && !lowMem && !noRelight;
    light.want = light.manual != null ? light.manual : light.on && !light.held ? autoTod() : TOD_DEFAULT;   // 眼前這一站的四層還沒到：先停在合成好的那個時段，到了再慢慢過去（不會跳一下）
    light.tod = dt > 0 ? lerp(light.tod, light.want, 1 - Math.exp(-dt * 2.6)) : light.want;
    if (Math.abs(light.tod - light.want) < 0.0015) light.tod = light.want;
    const L = lightAt(light.on ? light.tod : TOD_DEFAULT), u = relightMat.uniforms, s = light.solo;
    const on = (g) => (s && s !== g ? 0 : 1), ex = s ? 1 : L.expo;
    u.uWSky.value.set(L.tint[0], L.tint[1], L.tint[2]).multiplyScalar((s === 'sky' ? 1 : L.sky) * on('sky')); u.uWSun.value.setScalar((s === 'sun' ? 1.5 : L.sun) * on('sun'));
    u.uWLan.value.setScalar((s === 'lan' ? 1 : L.lan) * on('lan')); u.uWWin.value.setScalar((s === 'win' ? 1 : L.win) * on('win')); u.uExpo.value = ex;
    light.key = [u.uWSky.value.x, u.uWSky.value.y, u.uWSky.value.z, u.uWSun.value.x, u.uWLan.value.x, u.uWWin.value.x, ex].map((v) => v.toFixed(3)).join();
    // 霧、水面上的天光、船頭：跟著環境光的量與色走（深夜的霧不該自己發亮）
    const amb = Math.min(L.sky * L.expo + 0.25 * L.sun * L.expo, 2.2);
    shared.uAmb.value.set(L.tint[0], L.tint[1], L.tint[2]).multiplyScalar(0.12 + 0.88 * amb);
    shared.uLamp.value = L.lan * L.expo; shared.uSun.value = Math.min(1, L.sun / 1.3) * (s && s !== 'sun' ? 0 : 1);
    spriteMat.uniforms.uTone.value = 0.8 * (0.45 + 0.55 * Math.min(amb, 1.7));
  }

  const spriteMat = new THREE.ShaderMaterial({
    vertexShader: SPRITE_VERT, fragmentShader: SPRITE_FRAG, transparent: true, depthTest: false, depthWrite: false,
    uniforms: { tMap: { value: null }, uRect: { value: new THREE.Vector4(0, 0, 0, 0) }, uSeed: shared.uSeed, uAspect: shared.uAspect, uRes: shared.uRes, uTone: { value: 0.8 }, uBlur: { value: new THREE.Vector2(0.03, 0.04) }, uPad: { value: new THREE.Vector2(0.07, 0.09) } },
  });
  const sprite = new THREE.Mesh(new THREE.PlaneGeometry(1, 1).translate(0.5, 0.5, 0), spriteMat); sprite.frustumCulled = false; sprite.visible = false; spriteScene.add(sprite);
  // 貼圖的 v 朝上、底圖座標的 y 朝下：平面的 uv(0,0) 對左下角
  let loadToken = 0;
  async function loadSet(dev) {
    const token = ++loadToken;
    const meta = await (await fetch(asset(`plates-${dev}.json`))).json();
    if (token !== loadToken) return;
    const all = Object.entries(meta.stations).map(([name, s]) => ({ name, ...s, p3: new THREE.Vector3(...s.pos), t3: new THREE.Vector3(...s.tgt) }));
    const next = { dev, p: dev === 'desk' ? 0 : 1, meta, stations: all.filter((s) => s.path).sort((a, b) => b.pos[2] - a.pos[2]), extra: all.filter((s) => !s.path), prow: meta.prow || null };
    const old = set; set = next;
    if (meta.boat) { bowW.fromArray(meta.boat.bow); sternW.fromArray(meta.boat.stern); }
    await loadStation(set.stations[0]);
    if (token !== loadToken) return;
    if (old) for (const s of [...old.stations, ...old.extra]) if (s.mesh) { dropLayers(s); s.mesh.geometry.userData.tDepth.dispose(); s.mesh.geometry.dispose(); s.plateTex.dispose(); s.mesh.material.uniforms.tMask.value.dispose(); s.mesh.material.uniforms.tEdge.value.dispose(); s.mesh.material.uniforms.tGlow.value.dispose(); s.mesh.material.dispose(); }
    if (SHOW_BOW && set.prow) loadImage(asset(`${dev}-prow.png`)).then((im) => { if (token === loadToken) { spriteMat.uniforms.tMap.value = tex(im); sprite.visible = true; } }).catch(() => {});
    // 其餘的站照水路順序在背景載入；捲到還沒載好的地方，先用最近一張已經有的
    (async () => { for (const s of set.stations) { if (token !== loadToken) return; try { await loadStation(s); } catch (e) { console.warn(e); } } })();
  }
  const pickDev = () => ((canvas.clientWidth || 1) / (canvas.clientHeight || 1) >= 0.8 ? 'desk' : 'm390');
  loadSet(pickDev()).then(() => { ready = true; resize(); start(); onReady(); }).catch((err) => { console.error(err); failed = true; onFail(); });

  /* 鏡頭 */
  let prog = { a: 0, b: 0, c: 0 }, covered = false, lastProgAt = -10, progKey = '';
  const wantPos = new THREE.Vector3(), wantTgt = new THREE.Vector3();
  let parallax = 0, focusD = 9, dbgCam = null, prowA = 0;
  const finePointer = matchMedia('(pointer: fine)').matches;
  function autoTod() {   // 沒有手動調的時候：頁首是破曉前，沿水路往前天色一點一點開
    const a = smooth(clamp01(prog.a)), b = clamp01(prog.b), c = smooth(clamp01(prog.c));
    return 0.24 + (0.26 * smooth(b) + 0.06 * c) * a;   // 頁首比合成好的那張再早一點（天更暗、燈更顯）；走到石橋時天色已開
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
  let roll = 0, viewTan = 0.3;
  const xf = { k: -1, set: null, w: 0, want: 0, at: 0 };   // 兩站之間的交接狀態
  const peek = { x: 0, y: 0, k: 0, on: false, px: null };   // 拆解模式的側移量（公尺）
  function applyCamera() {
    eye.copy(camPos); lookAt.copy(camTgt); roll = 0;
    if (moving && !dbgCam) { // 船身的微晃：只轉不移——純轉動不產生視差，停在站上的畫面仍是原封不動的算圖
      roll = Math.sin(time * 0.31 + 1.3) * 0.0035;
      lookAt.x += Math.sin(time * 0.17) * 0.1 + Math.sin(time * 0.41 + 2.0) * 0.03;
      lookAt.y += Math.sin(time * 0.9) * 0.018 + Math.sin(time * 0.37) * 0.014;
    }
    let fov = camFov, plateAspect = set ? set.stations[0].aspect : 1.6, ov = 1.08;
    if (dbgCam) { eye.fromArray(dbgCam.p); lookAt.fromArray(dbgCam.t); fov = dbgCam.f; }
    else if (peek.k > 0.001) { const r = shared.uRight.value; eye.addScaledVector(r, peek.x * peek.k); eye.y += peek.y * peek.k; }
    // 底圖比畫面多算了一圈；畫面比底圖還寬的時候，把視角收窄到蓋得滿
    const th = Math.tan(fov * Math.PI / 360), margin = dbgCam ? 0 : 0.014;
    viewTan = Math.min(th, (th * ov * plateAspect - margin) / camera.aspect, th * ov - margin * 0.5);
    if (!dbgCam && peek.k > 0.001) viewTan *= 1 - 0.12 * peek.k;
    shared.uVT.value = viewTan;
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
      if (best && !best.mesh) { loadStation(best); return [nearestStation(eye), null, 0]; }
      return [best, null, 0];
    }
    const S = set.stations, z = eye.z;
    let k = 0;
    while (k < S.length - 2 && S[k + 1].pos[2] > z) k++;
    const A = S[k], B = S[k + 1];
    if (!B) return [A, null, 0];
    // 兩張底圖怎麼交接：不照「走到哪」來疊化（那樣停在半路時畫面上永遠是兩張對不準的圖疊在一起，船和燈是雙重的影子）。
    // 改成走過這一段的四分之一時，用固定的 0.28 秒換到前面那一張——它往回投影是縮小的、比被放大的後面那張銳利，蓋不到的畫面邊緣才留給後面那張。
    // 不管停在哪裡，畫面上都只有一張圖；交接的那一瞬間發生在移動當中
    const t = clamp01((A.pos[2] - z) / Math.max(A.pos[2] - B.pos[2], 1e-3)), now = performance.now();
    if (xf.k !== k || xf.set !== set) { xf.k = k; xf.set = set; xf.want = t > 0.24 ? 1 : 0; xf.w = xf.want; xf.at = now; }
    else if (now !== xf.at) { xf.want = t > (xf.want ? 0.2 : 0.28) ? 1 : 0; xf.w = moving ? clamp01(xf.w + (xf.want ? 1 : -1) * Math.min(0.1, (now - xf.at) / 1000) / 0.28) : xf.want; xf.at = now; }
    const w = smooth(xf.w);
    if (A.mesh && B.mesh) return [A, B, w, t];
    const n = nearestStation(eye); return [n, null, 0];
  }

  function render() {
    if (!ready || !set) return;
    renderer.info.reset();
    applyCamera();
    const size = renderer.getDrawingBufferSize(new THREE.Vector2());
    shared.uRes.value.copy(size); shared.uAspect.value = camera.aspect; shared.uSeed.value = moving ? (stats.frames % 61) / 61 : 0.37;
    shared.tSim.value = simA.texture; shared.uLive.value = moving ? 1 : 0;
    const [A0, B0] = layers();
    light.held = !(A0 && A0.lit);
    if (light.on) {
      const S = set.stations, ia = S.indexOf(A0), near = new Set([A0, B0, ia >= 0 ? S[ia + 2] : null]);   // 眼前兩站，加上預先備好的下一站（不然每換一站都會先看到沒重新打光的那張）
      for (const s of [...S, ...set.extra]) { if (s === A0 || s === B0) { s.wantLayers = true; if (s.mesh) loadLayers(s); } else if (near.has(s) && s) { s.wantLayers = true; if (s.mesh && !api.busy) loadLayers(s); } else if (s.lit || s.wantLayers) dropLayers(s); }
      for (const s of [A0, B0]) if (s && s.lit) relight(s);
      for (const s of near) if (s && s.lit && s !== A0 && s !== B0 && s.litKey === '') relight(s);
    } else if (set) for (const s of [...set.stations, ...set.extra]) if (s.lit || s.wantLayers) dropLayers(s);
    const [A, B, w0, t = 0] = layers(), w = api.solo === 1 ? 0 : api.solo === 2 ? (B ? 1 : 0) : w0, atB = t > 0.996;   // 還沒到下一站之前，前一張要一直墊在底下：下一張往回投影時蓋不滿畫面四邊   // solo：除錯用，只畫其中一張
    renderer.setRenderTarget(null); renderer.clear();
    for (const sc of scenes) sc.clear();
    api.station = A ? A.name : null; api.blend = +w.toFixed(3); api.leg = +t.toFixed(3);
    if (A && A.mesh && (w < 0.999 || !atB) && api.solo !== 2) { A.mesh.material.uniforms.uAlpha.value = 1; A.mesh.material.uniforms.uFeather.value = 0; scenes[0].add(A.mesh); renderer.render(scenes[0], camera); }
    if (B && B.mesh && w > 0.001) {
      renderer.clearDepth();
      B.mesh.material.uniforms.uAlpha.value = w; B.mesh.material.uniforms.uFeather.value = atB ? 0 : 1; scenes[1].add(B.mesh); renderer.render(scenes[1], camera);
    }
    const flyA = (light.on && !light.solo ? clamp01((0.2 - light.tod) / 0.14) : 0) * (1 - clamp01(rain.k * 3));   // 下雨時牠們躲起來了
    if (flyA > 0.01 && !dbgCam && shared.uView.value < 0.5) { flyMat.uniforms.uAlpha.value = flyA; flyMat.uniforms.uScale.value = size.y / (2 * viewTan); flyMat.uniforms.uTime.value = time; renderer.render(flyScene, camera); }
    api.flies = +flyA.toFixed(2);
    if (rain.k > 0.01 && !dbgCam && shared.uView.value < 0.5) { rainMat.uniforms.uRain.value = rain.k; fsMesh.material = rainMat; renderer.render(fsScene, fsCam); }
    if (sprite.visible && set.prow && !dbgCam && prowShow > 0.01 && shared.uView.value < 0.5 && peek.k < 0.02) {   // 鏡頭自己的船頭：一張去背的算圖，釘在畫面下緣
      const pr = set.prow, b = pr.box, sx = pr.tan * pr.aspect / (viewTan * camera.aspect), sy = pr.tan / viewTan;
      const yaw = Math.atan2(lookAt.x - eye.x, eye.z - lookAt.z), yaw0 = Math.atan2(camTgt.x - camPos.x, camPos.z - camTgt.z);
      const low = set.p ? 0.17 : 0.1;   // 壓低一點：只露出艏尖，直式畫面尤其不能佔掉正中央
      const dx = -(yaw - yaw0) * 0.3 / (viewTan * camera.aspect) + (set.p ? 0.16 : 0), dy = -(1 - prowShow) * 1.5 - low + (moving ? Math.sin(time * 0.9) * 0.004 : 0);
      spriteMat.uniforms.uRect.value.set((b[0] * 2 - 1) * sx + dx, (1 - b[3] * 2) * sy + dy, (b[2] * 2 - 1) * sx + dx, (1 - b[1] * 2) * sy + dy);
      renderer.render(spriteScene, fsCam);
    }
    stats.frames++;
  }

  /* 更新：全部以 dt 推進 */
  let time = 0, simAcc = 0, nextDrip = 0.6, nextBob = 0, nextWake = 0, probeAt = 2, moving = !reducedMotion, prowShow = 0;
  function update(dt) {
    time += dt; shared.uTime.value = time;
    const fov = computePose();
    updateLight(dt);
    rain.k = lerp(rain.k, rain.on ? 1 : 0, 1 - Math.exp(-dt * 0.9)); if (!rain.on && rain.k < 0.004) rain.k = 0;
    shared.uMist.value = light.solo ? 0 : 0.62 + 0.22 * rain.k; shared.uRain.value = rain.k;
    peek.k = lerp(peek.k, peek.on ? 1 : 0, 1 - Math.exp(-dt * 4));
    if (peek.on) { const pk = set && set.p ? 0.4 : 1, tx = (peek.px != null ? peek.px * 0.45 : Math.sin(time * 0.55) * 0.36) * pk, ty = peek.px != null ? 0 : Math.sin(time * 0.37) * 0.06; peek.x = lerp(peek.x, tx, 1 - Math.exp(-dt * 5)); peek.y = lerp(peek.y, ty, 1 - Math.exp(-dt * 5)); }
    const key = `${prog.a.toFixed(4)},${prog.b.toFixed(4)},${prog.c.toFixed(4)}`;
    if (key !== progKey) { progKey = key; lastProgAt = time; }
    let tPos = wantPos, tTgt = wantTgt, tFov = fov;
    if (time - lastProgAt > 0.22 && set && !api.noSnap) { const s = nearestStation(wantPos); if (s) { tPos = s.p3; tTgt = s.t3; tFov = s.fov; } }
    const k = 1 - Math.exp(-dt * 3.0);
    const zBefore = camPos.z;
    camPos.lerp(tPos, k); camTgt.lerp(tTgt, k); camFov = lerp(camFov, tFov, k); prowShow = lerp(prowShow, prowA, k);
    const speed = Math.abs(camPos.z - zBefore) / Math.max(dt, 1e-3); api.speed = speed;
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
      if (rain.k > 0.02) {
        rain.acc += dt * 130 * rain.k;
        while (rain.acc >= 1 && dropQueue.length < 16) { rain.acc -= 1; queueDrop((rand() - 0.5) * 4.7, camPos.z + 1 - rand() * rand() * 22, 0.06 + rand() * 0.06, 0.016 + rand() * 0.02); }
        if (rain.acc > 8) rain.acc = 0;
      }
      if (time > nextBob) { // 屋形船船身起伏帶出的水紋
        nextBob = time + 1.7 + rand() * 0.8;
        const e = rand() < 0.5 ? bowW : sternW;
        queueDrop(e.x + (rand() - 0.5) * 0.5, e.z + (rand() - 0.5) * 0.4, 0.26, 0.014);
      }
      simAcc += dt;
      let n = 0;
      while (simAcc >= SIM_STEP && n < 4) { stepSim(); simAcc -= SIM_STEP; n++; }
      if (simAcc > SIM_STEP) simAcc = 0; // 掉幀時丟棄積欠，不追趕
      if (time > probeAt) { probeAt = time + 2; probe(); }
    }
  }
  function snapCamera() {
    camFov = computePose(); camPos.copy(wantPos); camTgt.copy(wantTgt); prowShow = prowA; updateLight(0);
    if (set) { const s = nearestStation(wantPos); if (s && !moving) { camPos.copy(s.p3); camTgt.copy(s.t3); camFov = s.fov; } }
  }
  function settleStill() { // 減少動態：預先推進出一張靜止但有微波的畫面
    time = 7.3; shared.uTime.value = time;
    if (simOK) {
      clearSim();
      const sr = mulberry(7);
      for (let i = 0; i < 70; i++) {
        if (i % 9 === 0) queueDrop((sr() - 0.5) * 4.2, 3 - sr() * 12, 0.18, 0.02);
        if (i === 20) { queueDrop(bowW.x, bowW.z, 0.26, 0.016); queueDrop(sternW.x, sternW.z, 0.26, 0.016); }
        stepSim();
      }
      probe();
    }
    snapCamera();
  }

  /* 尺寸 */
  // 畫質調節：連續量到每幀超過 24 毫秒，就把畫布的像素倍率降一級（2 → 1.75 → … → 0.75）。只降不升，避免來回跳
  let prCap = 2; const gov = { acc: 0, n: 0, slow: 0 }, pinned = window.CANAL_QUALITY === 'high', quality = { level: 0, pr: 1 };
  function govern(dt) {
    if (pinned || time < 3) return;
    gov.acc += dt; if (++gov.n < 45) return;
    const avg = gov.acc / gov.n; gov.acc = gov.n = 0;
    if (avg <= 0.024) { gov.slow = 0; return; }
    if (++gov.slow >= 2 && prCap > 0.75) { prCap = Math.max(0.75, Math.min(prCap, window.devicePixelRatio || 1) - 0.25); quality.level++; gov.slow = 0; resize(); }
  }
  function resize() {
    const w = canvas.clientWidth || 1, h = canvas.clientHeight || 1;
    const pr = Math.min(window.devicePixelRatio || 1, prCap) * (quality.boost || 1); quality.pr = +pr.toFixed(2);   // boost：只給量測用（stress），平常是 1
    renderer.setPixelRatio(pr);
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    if (set && pickDev() !== set.dev && !failed) loadSet(pickDev()).then(() => { snapCamera(); if (!moving) render(); }).catch((e) => console.warn(e));
    if (!moving) { snapCamera(); if (ready) render(); } else if (stats.frames === 0) snapCamera();
  }
  new ResizeObserver(resize).observe(canvas);

  /* 迴圈 */
  let raf = 0, last = 0;
  function frame(now) {
    raf = requestAnimationFrame(frame);
    const dt = Math.min((now - last) / 1000, 0.1); last = now;
    if (covered || document.hidden || dt <= 0) return;
    update(dt); render(); govern(dt);
  }
  function start() {
    cancelAnimationFrame(raf);
    if (!ready) return;
    if (moving) { last = performance.now(); raf = requestAnimationFrame(frame); }
    else { settleStill(); render(); }
  }

  clearSim();
  resize();

  canvas.addEventListener('webglcontextlost', (e) => { e.preventDefault(); cancelAnimationFrame(raf); });
  canvas.addEventListener('webglcontextrestored', () => { clearSim(); start(); });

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
    pointer, speed: 0, onDrip: null, station: null, blend: 0, leg: 0, noSnap: false,
    setProgress(p) { prog = p; },
    setCovered(v) { covered = v; },
    setReducedMotion(v) { moving = !v; start(); },
    probe, stats, quality, _shared: shared, busy: false,
    set noRelight(v) { noRelight = !!v; }, get noRelight() { return noRelight; },
    // 時段：0 深夜、0.35 破曉前、1 日出；傳 null 回到「跟著捲動走」
    setTod(v) { light.manual = v == null ? null : clamp01(+v); if (!moving && ready) { updateLight(0); render(); requestAnimationFrame(() => { if (!moving) render(); }); } },
    get light() { return { tod: +light.tod.toFixed(3), want: +light.want.toFixed(3), manual: light.manual, on: light.on, solo: light.solo, relit: stats.relitStations || 0 }; },
    // 拆解模式：view = 0 成品、1 深度、2 水面遮罩、3 漣漪模擬、4 底圖原樣；solo = 只看其中一層光；wire = 疊上深度網格的線框
    stress(k = 1) { k = Math.max(0.5, Math.min(4, +k || 1)); if (k !== 1 && (quality.boost || 1) === 1) gov.keep = [prCap, quality.level]; if (k === 1 && gov.keep) { [prCap, quality.level] = gov.keep; gov.keep = null; } quality.boost = k; gov.slow = 0; gov.acc = gov.n = 0; resize(); return quality.pr; },   // 量測用：把畫布像素放大 k 倍，看這張顯示卡還剩多少餘裕、調節器會不會動
    setView({ view = 0, solo = null, wire = false, peek: pk = false, px = null, split = null } = {}) { shared.uView.value = view; if (split != null) shared.uSplit.value = Math.min(1, Math.max(0, split)); light.solo = LAYERS.includes(solo) ? solo : null; api.wire = !!wire; shared.uWire.value = wire ? 1 : 0; peek.on = !!pk && moving; peek.px = px; if (!moving && ready) { updateLight(0); render(); } },
    wire: false, flies: 0,
    setRain(v) { rain.on = !!v && moving; }, get rain() { return +rain.k.toFixed(2); },
    get gpu() { const gl = renderer.getContext(), e = gl.getExtension('WEBGL_debug_renderer_info'); return e ? gl.getParameter(e.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER); },
    get renderInfo() { const i = renderer.info; return { calls: i.render.calls, triangles: i.render.triangles, textures: i.memory.textures, geometries: i.memory.geometries }; },
    debugCam: (p, t, f = 40, focus = 0) => { dbgCam = p ? { p, t, f, focus } : null; if (!moving && ready) render(); },
    info: () => ({ sim: [SIM_W, SIM_H], drawing: renderer.getDrawingBufferSize(new THREE.Vector2()).toArray(), pr: api.quality.pr, quality: api.quality.level, time, moving, set: set ? set.dev : null, plates: stats.plates, station: api.station, blend: api.blend, leg: api.leg }),
  };
  return api;
}
