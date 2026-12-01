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
  float n = 0.6 * (h21(gl_FragCoord.xy + seed * vec2(37.0, 17.0)) + h21(gl_FragCoord.xy + vec2(71.0, 113.0) + seed * vec2(11.0, 53.0)) - 1.0) + 0.8 * (h21(floor(gl_FragCoord.xy * 0.5) + vec2(301.0, 77.0) + seed * vec2(5.0, 29.0)) - 0.5);
  return c + n * 0.02 * (0.3 + 0.7 * smoothstep(0.02, 0.25, l) * smoothstep(0.85, 0.35, l));
}`;

const PLATE_VERT = /* glsl */`
varying vec2 vUv; varying vec3 vWorld;
void main(){ vUv = uv; vWorld = position; gl_Position = projectionMatrix * viewMatrix * vec4(position, 1.0); }`;

const PLATE_FRAG = /* glsl */`
precision highp float;
uniform sampler2D tPlate; uniform sampler2D tMask; uniform sampler2D tEdge; uniform sampler2D tGlow; uniform sampler2D tSim;
uniform vec4 uDomain; uniform vec2 uSimTexel; uniform vec2 uPlateTan; uniform vec3 uRight; uniform vec3 uFwd;
uniform float uTime, uAlpha, uFeather, uSimOn, uSeed, uAspect, uCalm, uLive, uDawn, uMist, uHalo; uniform vec2 uRes;
uniform vec3 uPO, uPR, uPU, uPF;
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
float fbm(vec2 p){ return 0.5 * vn(p) + 0.3 * vn(p * 2.07 + 3.1) + 0.2 * vn(p * 4.3 + 7.7); }
vec3 warmOf(vec3 c){ return c * smoothstep(0.08, 0.28, c.r - c.b) * smoothstep(0.3, 0.75, c.r); }
vec3 warmW(vec3 c){ return c * smoothstep(0.05, 0.2, c.r - c.b) * smoothstep(0.13, 0.5, c.r); }   // 水裡的燈影本來就比燈暗：門檻放低
void main(){
  // 底圖座標不用頂點內插的那一份：一個三角形的三個角如果一近一遠（前景的輪廓、倒影的輪廓都是），內插出來的座標在三角形裡是歪的，
  // 輪廓上就會出現一格一格的鋸齒。改成把這一點投回算圖那台相機去取——站在算圖位置看時，畫面和底圖逐點對齊
  vec3 pd = vWorld - uPO; vec2 pUv = clamp(0.5 + 0.5 * vec2(dot(pd, uPR), dot(pd, uPU)) / (max(dot(pd, uPF), 1e-4) * uPlateTan), 0.0, 1.0);
  vec2 uv = pUv; float glint = 0.0, soft = 0.0, ins = 0.0, wd = 0.0; vec2 blurR = vec2(0.0); vec2 wp = vec2(0.0); vec3 mistP = vWorld; float mistD = length(vWorld - cameraPosition); vec2 svx = vec2(0.0);
  float m = texture2D(tMask, uv).r;
  if (m > 0.5) {
    // 這個像素看到的是倒影：視線穿過水面的那一點才是水。只用視線方向來算（不用倒影的距離），位移場才是連續的、不會沿著倒影的輪廓撕開
    vec3 dirv = normalize(vWorld - cameraPosition);
    float d1 = min(cameraPosition.y / max(-dirv.y, 0.004), 200.0);
    vec3 pw = cameraPosition + dirv * d1; mistP = pw; mistD = d1;
    float stretch = 1.0 + 2.2 * (1.0 - abs(dirv.y));
    float foldK = 1.6 * stretch * d1 * d1 / max(cameraPosition.y, 0.3);     // 斜率 × 波數 → 相鄰像素的位移差
    vec2 slope = ambient(pw.xz, uTime, 0.0042 * foldK / 0.2) * 0.0042 * uCalm;
    if (uSimOn > 0.5) {
      vec2 su = (pw.xz - uDomain.xy) / uDomain.zw;
      if (su.x > 0.0 && su.x < 1.0 && su.y > 0.0 && su.y < 1.0) {
        float hl = texture2D(tSim, su - vec2(uSimTexel.x, 0.0)).r, hr = texture2D(tSim, su + vec2(uSimTexel.x, 0.0)).r;
        float hd = texture2D(tSim, su - vec2(0.0, uSimTexel.y)).r, hu = texture2D(tSim, su + vec2(0.0, uSimTexel.y)).r;
        vec2 ss = vec2(hr - hl, hu - hd) * 2.0;
        slope += ss / (1.0 + length(ss) * 14.0 * foldK / 0.3);
      }
    }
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
    glint = dot(sv, sv) * inside; svx = sv * inside; ins = inside; wd = d1; wp = pw.xz;
    blurR = R * 0.22 * clamp(soft, 0.0, 1.0);
  }
  vec3 c = textureLod(tPlate, uv, 0.0).rgb;   // 第 0 級：分支裡的隱含微分不可靠，讓它自己挑縮圖層級會在水邊與深度落差處冒出一點一點的碎屑
  if (m > 0.5) {
    // 水面上有無數看不見的細波，每一道都把倒影往上下推一點：合起來是「上下方向被抹開」，左右仍然銳利。
    // 樁、燈這些直的東西因此還是清楚的，橫的邊（橋面、屋脊、天光的輪廓）則化成一段柔和的過渡——
    // 不再是一條筆直的線，也蓋掉離線算圖在水波邊緣留下的一格一格。靠近岸邊、船身時抹的長度收到零，不會把岸上的顏色帶進水裡
    float dz = h21(gl_FragCoord.xy + 19.0) - 0.5;
    float L = (0.0035 + 0.0085 * clamp(soft, 0.0, 1.0) + 0.004 * exp(-wd * 0.12)) * ins;
    vec3 acc = c; float ws = 1.0;
    for (int k = 1; k <= 4; k++) {
      float o = (float(k) - 0.5 + dz) * 0.25, w = exp(-2.2 * o * o);
      vec2 dx = vec2(blurR.x * 0.35 * (mod(float(k), 2.0) - 0.5), 0.0);
      acc += (textureLod(tPlate, uv + dx + vec2(0.0, o * L), 0.0).rgb + textureLod(tPlate, uv - dx - vec2(0.0, o * L), 0.0).rgb) * w; ws += 2.0 * w;
    }
    c = acc / ws;
    // 燈落在水裡不是一個點：被波面拉成一道朝著看的人伸過來的、斷斷續續的暖色光帶（往遠處取得長、往近處取得短）
    vec3 st = vec3(0.0); float jx = svx.x * 9.0;
    for (int k = 1; k <= 9; k++) {
      float o = (float(k) - 0.5 + dz) * 0.0135, w = 1.0 - float(k) / 10.0, j = jx * float(k) * 0.3;
      st += warmW(textureLod(tPlate, uv + vec2(j, o), 0.0).rgb) * w;
      if (k <= 4) st += warmW(textureLod(tPlate, uv + vec2(-j, -o * 0.7), 0.0).rgb) * w * 0.7;
    }
    // 細波把光帶切成一段一段：用水面上的位置（不是畫面座標）來切，鏡頭動的時候碎光留在水上
    float br = 0.5 + 0.5 * smoothstep(0.3, 0.7, vn(vec2(wp.x * 4.0 + uTime * 0.25, wp.y * 6.0 - uTime * 0.5)));
    // 更上面的燈與亮窗：在它們正下方的水面拖出一道長光。靠近水的那一段常被船身、石岸擋掉，算圖裡的倒影因此很暗——
    // 但波面每一道小斜面都有機會把燈光折過來，實際看到的是一條比鏡像長得多的碎光。tGlow 是載入時算好的小圖：很亮的暖色往下拖、越遠越淡
    vec3 lg = texture2D(tGlow, uv + vec2(jx * 0.7, 0.0)).rgb;
    float lb = smoothstep(0.3, 0.7, 0.6 * vn(vec2(wp.x * 2.6 + uTime * 0.2, wp.y * 4.5 - uTime * 0.5) + 2.7) + 0.4 * vn(vec2(wp.x * 6.0 - uTime * 0.15, wp.y * 11.0 + uTime * 0.6) + 8.1));     // 一段一段的橫向碎光
    st += lg * 1.5 * mix(0.6, 0.25 + 0.75 * lb, exp(-wd * 0.2));
    c += st * vec3(1.0, 0.8, 0.55) * 0.26 * mix(0.75, br, exp(-wd * 0.2)) * (0.8 + 0.2 * ins);
    // 暗的水面不是一塊黑：細波的斜面偶爾會把頭頂的天光反過來，是一道道很細很淡的橫紋，越遠越密、最後看不出來
    float d1n = vn(vec2(wp.x * 7.0 + uTime * 0.12, wp.y * 9.0 - uTime * 0.35)), d2n = vn(vec2(wp.x * 15.0 - uTime * 0.2, wp.y * 19.0 + uTime * 0.5) + 5.3);
    float dash = smoothstep(0.5, 0.9, d1n * 0.6 + d2n * 0.4) * exp(-wd * 0.22) * ins;
    float lum = dot(c, vec3(0.299, 0.587, 0.114));
    c += vec3(0.5, 0.54, 0.68) * dash * 0.06 * (1.0 - smoothstep(0.05, 0.4, lum));
    c *= 1.0 + 0.06 * (d1n - 0.5) * exp(-wd * 0.22) * ins;          // 亮的倒影上也有同一組細波的明暗
  }
  c += vec3(0.75, 0.8, 0.95) * min(glint * 200.0, 0.03);     // 波峰帶一點天光
  // ---- 氛圍：燈在霧裡暈開、貼著水面的霧一團一團慢慢飄、越往前天越亮
  vec3 g4 = textureLod(tPlate, pUv, 4.0).rgb, g6 = textureLod(tPlate, pUv, 6.0).rgb;
  float farK = 1.0 - exp(-mistD * 0.05);
  float halo = max(g4.r - g4.b - 0.03, 0.0) * 0.55 + max(g6.r - g6.b - 0.02, 0.0) * 1.0;
  c += vec3(1.0, 0.72, 0.44) * halo * uHalo * (0.45 + 0.9 * farK) * (1.0 - smoothstep(0.55, 1.0, c.r)) * (1.0 + 0.07 * sin(uTime * 0.43));
  vec2 mq = mistP.xz * 0.2 + vec2(uTime * 0.017, -uTime * 0.03);
  float mn = smoothstep(0.34, 0.78, fbm(mq) + 0.1 * sin(uTime * 0.09 + mistP.z * 0.27));
  float dens = mn * exp(-max(mistP.y, 0.0) * 1.15) * farK * uMist * (1.0 - 0.25 * uDawn);
  // 第二層：比較高、比較薄的霧絲，順著水路拉長，飄得比底下那層快一點——霧不是一條均勻的帶子
  float wv = fbm(vec2(mistP.x * 0.55 + uTime * 0.021, mistP.z * 0.16 - uTime * 0.045) + 11.3);
  float wisp = pow(clamp(1.0 - abs(2.0 * wv - 1.0) * 1.7, 0.0, 1.0), 2.2);
  float hw = (mistP.y - 1.25) / 0.95;
  dens += wisp * exp(-hw * hw) * farK * farK * uMist * 0.5;
  c = mix(c, mix(vec3(0.38, 0.39, 0.5), g6 * 1.45 + 0.03, 0.6), clamp(dens, 0.0, 0.55));
  c = mix(c, c * vec3(1.08, 1.02, 0.94) + vec3(0.014, 0.007, 0.0), uDawn * 0.7);   // 破曉：冷色慢慢讓出一點暖
  if (uLive > 0.5) {
    // 燭火：暖而亮的地方各自微微明滅（每一小塊畫面有自己的節奏）
    float warm = smoothstep(0.08, 0.3, c.r - c.b) * smoothstep(0.35, 0.8, c.r);
    // 用連續的雜訊來決定各處的明滅（不是一格一格各自的節奏）：亮的大面——燈籠、暖簾、紙窗——上面才不會浮出方格
    float fl = (vn(pUv * vec2(20.0, 13.0) + vec2(uTime * 1.3, -uTime * 0.9)) - 0.5) * 1.2 + (vn(pUv * vec2(11.0, 7.0) - vec2(uTime * 2.3, uTime * 1.9) + 4.0) - 0.5) * 0.8;
    c *= 1.0 + warm * 0.035 * fl;
  }
  float a = uAlpha;
  if (uFeather > 0.5) { vec2 e = min(pUv, 1.0 - pUv); a *= smoothstep(0.0, 0.035, min(e.x, e.y)); }
  gl_FragColor = vec4(finish(c, gl_FragCoord.xy / uRes, uAspect, uSeed), a);
}`;

const SPRITE_VERT = /* glsl */`uniform vec4 uRect; varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(mix(uRect.xy, uRect.zw, uv), 0.0, 1.0); }`;
const SPRITE_FRAG = /* glsl */`
precision highp float;
uniform sampler2D tMap; uniform float uSeed, uAspect, uTone; uniform vec2 uRes, uBlur;
varying vec2 vUv;
${GRAIN_GLSL}
// 船頭離鏡頭不到一公尺、焦點在十公尺外：它是失焦、壓暗的前景，不是主角
void main(){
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
  try {
    renderer = new THREE.WebGLRenderer({ canvas, antialias: false, alpha: false, powerPreference: 'high-performance' });
  } catch (err) {
    return null;
  }
  const ink = new THREE.Color(INK);
  renderer.setClearColor(ink, 1);
  renderer.toneMapping = THREE.NoToneMapping;
  renderer.autoClear = false;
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
  const stats = { frames: 0, simSteps: 0, resets: 0, probes: 0, lastProbe: null, simOK, plates: 0 };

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
    uTime: { value: 0 }, uSimOn: { value: simOK ? 1 : 0 }, uSeed: { value: 0 }, uAspect: { value: 1.6 }, uRes: { value: new THREE.Vector2(1, 1) }, uCalm: { value: 1 }, uLive: { value: 1 }, uDawn: { value: 0 }, uMist: { value: 0.62 }, uHalo: { value: 0.5 },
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
      const R = 6;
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
    return g;
  }
  async function loadStation(st) {
    if (st.mesh || st.loading) return st.loading;
    st.loading = (async () => {
      const [img, msk, px] = await Promise.all([loadImage(asset(`${set.dev}-${st.name}.jpg`)), loadImage(asset(`${set.dev}-${st.name}-m.png`)), loadPixels(asset(`${set.dev}-${st.name}-d.png`))]);
      const mat = new THREE.ShaderMaterial({
        vertexShader: PLATE_VERT, fragmentShader: PLATE_FRAG, side: THREE.DoubleSide, transparent: true, depthTest: true, depthWrite: true,
        uniforms: { ...shared, tPlate: { value: tex(img, true, true) }, tMask: { value: tex(msk) }, tEdge: { value: edgeTex(msk) }, tGlow: { value: glowTex(img) }, uPlateTan: { value: new THREE.Vector2(st.tan * st.aspect, st.tan) }, ...plateBasis(st), uAlpha: { value: 1 }, uFeather: { value: 0 } },
      });
      const mesh = new THREE.Mesh(buildGeometry(st, px, msk), mat); mesh.frustumCulled = false;
      st.mesh = mesh; stats.plates++;
    })();
    return st.loading;
  }
  const spriteMat = new THREE.ShaderMaterial({
    vertexShader: SPRITE_VERT, fragmentShader: SPRITE_FRAG, transparent: true, depthTest: false, depthWrite: false,
    uniforms: { tMap: { value: null }, uRect: { value: new THREE.Vector4(0, 0, 0, 0) }, uSeed: shared.uSeed, uAspect: shared.uAspect, uRes: shared.uRes, uTone: { value: 0.8 }, uBlur: { value: new THREE.Vector2(0.007, 0.0095) } },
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
    if (old) for (const s of [...old.stations, ...old.extra]) if (s.mesh) { s.mesh.geometry.dispose(); s.mesh.material.uniforms.tPlate.value.dispose(); s.mesh.material.uniforms.tMask.value.dispose(); s.mesh.material.uniforms.tEdge.value.dispose(); s.mesh.material.uniforms.tGlow.value.dispose(); s.mesh.material.dispose(); }
    if (set.prow) loadImage(asset(`${dev}-prow.png`)).then((im) => { if (token === loadToken) { spriteMat.uniforms.tMap.value = tex(im); sprite.visible = true; } }).catch(() => {});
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
  function applyCamera() {
    eye.copy(camPos); lookAt.copy(camTgt); roll = 0;
    if (moving && !dbgCam) { // 船身的微晃：只轉不移——純轉動不產生視差，停在站上的畫面仍是原封不動的算圖
      roll = Math.sin(time * 0.31 + 1.3) * 0.0035;
      lookAt.x += Math.sin(time * 0.17) * 0.1 + Math.sin(time * 0.41 + 2.0) * 0.03;
      lookAt.y += Math.sin(time * 0.9) * 0.018 + Math.sin(time * 0.37) * 0.014;
    }
    let fov = camFov, plateAspect = set ? set.stations[0].aspect : 1.6, ov = 1.08;
    if (dbgCam) { eye.fromArray(dbgCam.p); lookAt.fromArray(dbgCam.t); fov = dbgCam.f; }
    // 底圖比畫面多算了一圈；畫面比底圖還寬的時候，把視角收窄到蓋得滿
    const th = Math.tan(fov * Math.PI / 360), margin = dbgCam ? 0 : 0.014;
    viewTan = Math.min(th, (th * ov * plateAspect - margin) / camera.aspect, th * ov - margin * 0.5);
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
    // 兩張底圖只在路程中間那一段疊化（30%–70%）：頭尾各自靠重新投影撐著。整段都疊的話，近處的東西兩張對不準，
    // 捲動時船和樁會一直是雙重的影子；縮短之後大部分時間畫面上只有一張圖
    const t = clamp01((A.pos[2] - z) / Math.max(A.pos[2] - B.pos[2], 1e-3)), w = smooth(clamp01((t - 0.3) / 0.4));
    if (A.mesh && B.mesh) return [A, B, w, t];
    const n = nearestStation(eye); return [n, null, 0];
  }

  function render() {
    if (!ready || !set) return;
    applyCamera();
    const size = renderer.getDrawingBufferSize(new THREE.Vector2());
    shared.uRes.value.copy(size); shared.uAspect.value = camera.aspect; shared.uSeed.value = moving ? (stats.frames % 61) / 61 : 0.37;
    shared.tSim.value = simA.texture; shared.uLive.value = moving ? 1 : 0;
    const [A, B, w0, t = 0] = layers(), w = api.solo === 1 ? 0 : api.solo === 2 ? (B ? 1 : 0) : w0, atB = t > 0.996;   // 還沒到下一站之前，前一張要一直墊在底下：下一張往回投影時蓋不滿畫面四邊   // solo：除錯用，只畫其中一張
    renderer.setRenderTarget(null); renderer.clear();
    for (const sc of scenes) sc.clear();
    api.station = A ? A.name : null; api.blend = +w.toFixed(3); api.leg = +t.toFixed(3);
    if (A && A.mesh && (w < 0.999 || !atB) && api.solo !== 2) { A.mesh.material.uniforms.uAlpha.value = 1; A.mesh.material.uniforms.uFeather.value = 0; scenes[0].add(A.mesh); renderer.render(scenes[0], camera); }
    if (B && B.mesh && w > 0.001) {
      renderer.clearDepth();
      B.mesh.material.uniforms.uAlpha.value = w; B.mesh.material.uniforms.uFeather.value = atB ? 0 : 1; scenes[1].add(B.mesh); renderer.render(scenes[1], camera);
    }
    if (sprite.visible && set.prow && !dbgCam && prowShow > 0.01) {   // 鏡頭自己的船頭：一張去背的算圖，釘在畫面下緣
      const pr = set.prow, b = pr.box, sx = pr.tan * pr.aspect / (viewTan * camera.aspect), sy = pr.tan / viewTan;
      const yaw = Math.atan2(lookAt.x - eye.x, eye.z - lookAt.z), yaw0 = Math.atan2(camTgt.x - camPos.x, camPos.z - camTgt.z);
      const low = set.p ? 0.13 : 0.05;   // 壓低一點：只露出艏尖，直式畫面尤其不能佔掉正中央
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
    camFov = computePose(); camPos.copy(wantPos); camTgt.copy(wantTgt); prowShow = prowA;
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
  function resize() {
    const w = canvas.clientWidth || 1, h = canvas.clientHeight || 1;
    const pr = Math.min(window.devicePixelRatio || 1, 2);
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
    update(dt); render();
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
    probe, stats, quality: { level: 0 }, _shared: shared,
    debugCam: (p, t, f = 40, focus = 0) => { dbgCam = p ? { p, t, f, focus } : null; if (!moving && ready) render(); },
    info: () => ({ sim: [SIM_W, SIM_H], drawing: renderer.getDrawingBufferSize(new THREE.Vector2()).toArray(), time, moving, set: set ? set.dev : null, plates: stats.plates, station: api.station, blend: api.blend, leg: api.leg }),
  };
  return api;
}
