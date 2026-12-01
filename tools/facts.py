# 產生 review/FACTS.md：量得到的數字與沒測的項目（給技術展示的評審看）
import os, json, glob, sys
R = '/home/claude/kyoto-ryokan'; A = f'{R}/assets/plates'
sz = lambda *p: sum(os.path.getsize(x) for x in p if os.path.exists(x))
kb = lambda n: f'{n / 1024:.0f} KB'; mb = lambda n: f'{n / 1048576:.1f} MB'
code = sz(f'{R}/index.html', f'{R}/src/styles.css', f'{R}/src/main.js', f'{R}/src/plates.js'); three = sz(f'{R}/vendor/three.module.min.js'); fonts = sz(*glob.glob(f'{R}/fonts/*.woff2'))
rows = []
for dev in ('desk', 'm390'):
    m = json.load(open(f'{A}/plates-{dev}.json')); sts = [s for s, v in m['stations'].items() if v.get('path')]
    base = lambda s: sz(f'{A}/{dev}-{s}.jpg', f'{A}/{dev}-{s}-d.png', f'{A}/{dev}-{s}-m.png')
    lay = lambda s: sz(*[f'{A}/{dev}-{s}-{g}.jpg' for g in m.get('layers', [])])
    rows.append((dev, len(sts), base('hero'), lay('hero'), sum(base(s) for s in sts), sum(lay(s) for s in sts), sz(f'{A}/{dev}-prow.png'), m['stations']['hero']['w'], m['stations']['hero']['h']))
extra = open(sys.argv[1]).read() if len(sys.argv) > 1 and os.path.exists(sys.argv[1]) else ''
out = ['# FACTS — measured numbers and what was not tested (written by the author)', '',
'## Payload (bytes on disk, uncompressed transfer)',
f'- Page code: {kb(code)} (HTML + CSS + two JS modules); three.js r187 single file: {kb(three)}; fonts (Latin subsets): {kb(fonts)}.']
for dev, n, b0, l0, bs, ls, pr, w, h in rows:
    out.append(f'- {"Desktop" if dev == "desk" else "Phone (portrait)"} set: {n} stations at {w}×{h}. First paint needs one station: {kb(b0)} (plate + distance map + water mask). Its four light layers: {kb(l0)}, fetched after first paint. All stations: plates {mb(bs)}, light layers {mb(ls)}; light layers are only fetched for the two stations in view plus the next one.')
out += ['', '## Scene numbers',
'- Depth mesh per station: desktop 240×150 quads = 72,000 triangles, phone 120×260 quads = 62,400 triangles; 1 draw call per plate (2 while two stations cross-fade), fireflies and rain add 1 each when visible (the camera-bow sprite is no longer drawn or fetched in this build).',
'- Ripple simulation: 128×512 half-float, fixed 1/50 s step, at most 4 steps per frame; an 8×8 read-back probe checks it for non-finite values every 2 s.',
'- Relight pass: one full-screen pass per visible station at plate resolution, only on frames where the light weights changed.',
'- Pixel-ratio governor: drops the canvas pixel ratio by 0.25 (floor 0.75) after two consecutive 45-frame windows averaging over 24 ms. Never raises it.',
'', extra.strip(), '']
open('/home/claude/tools/review/FACTS.md', 'w').write('\n'.join(out)); print('\n'.join(out)[:1500])
