# 用四層底圖在離線端合出幾個時段，確認編碼解碼與網頁端的算式一致
import json, sys, numpy as np
from pathlib import Path
from PIL import Image
d, dev, name, out = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
manifest = Path(d) / f'plates-{dev}.json'
if manifest.exists():
    station = json.loads(manifest.read_text()).get('stations', {}).get(name, {})
    d = Path(d) / station.get('bundle', '')
def dec(g):
    v = np.asarray(Image.open('%s/%s-%s-%s.jpg' % (d, dev, name, g)).convert('RGB'), dtype=np.float32) / 255
    t = v ** 2.2; return t / np.maximum(1 - t, 0.004)
L = {g: dec(g) for g in ('sky', 'sun', 'lan', 'win')}
def film(x):
    x = np.maximum(x - 0.005, 0) * 0.88
    return np.clip((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14), 0, 1) ** (1 / 2.2)
def grade(x):
    c = film(x); l = c @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    c = l[..., None] * 0.08 + c * 0.92
    tt = np.clip((l - 0.06) / 0.54, 0, 1); tt = tt * tt * (3 - 2 * tt)
    return np.clip(c * (np.array([0.88, 0.96, 1.1]) * (1 - tt[..., None]) + np.array([1.04, 1.0, 0.94]) * tt[..., None]), 0, 1)
KEYS = [  # tod, sky(w,tint), sun, lan, win, expo
    (0.00, 0.10, (0.75, 0.9, 1.25), 0.0, 1.05, 1.0, 1.15),
    (0.35, 1.00, (1.0, 1.0, 1.0), 0.0, 1.0, 1.0, 1.0),
    (0.56, 1.78, (1.08, 0.99, 0.94), 0.0, 0.87, 0.74, 0.87),
    (0.70, 2.30, (1.12, 0.98, 0.9), 0.9, 0.8, 0.6, 0.8),
    (1.00, 3.60, (1.25, 1.0, 0.82), 2.6, 0.4, 0.2, 0.62),
]
def at(t):
    for a, b in zip(KEYS, KEYS[1:]):
        if t <= b[0]:
            k = (t - a[0]) / (b[0] - a[0]); k = k * k * (3 - 2 * k)
            m = lambda x, y: x + (y - x) * k
            return m(a[1], b[1]), tuple(m(x, y) for x, y in zip(a[2], b[2])), m(a[3], b[3]), m(a[4], b[4]), m(a[5], b[5]), m(a[6], b[6])
    return KEYS[-1][1:]
def compose(t):
    ws, ts, wu, wl, ww, ex = at(t)
    return grade((L['sky'] * ws * np.array(ts, dtype=np.float32) + L['sun'] * wu + L['lan'] * wl + L['win'] * ww) * ex)
tods = [float(v) for v in sys.argv[5].split(',')] if len(sys.argv) > 5 else [0.0, 0.35, 0.7, 1.0]
ims = [compose(t) for t in tods]
ref = np.asarray(Image.open('%s/%s-%s.jpg' % (d, dev, name)).convert('RGB'), dtype=np.float32) / 255
print('parity vs default plate: mean abs diff', float(np.abs(compose(0.35) - ref).mean()), 'max', float(np.abs(compose(0.35) - ref).max()))
if len(sys.argv) > 6:   # 各層單獨看
    ims += [grade(L[g] * 1.0) for g in ('sky', 'sun', 'lan', 'win')]
n = len(ims); cols = 2 if n > 3 else n; rows = (n + cols - 1) // cols; H, W = ims[0].shape[:2]
sheet = np.zeros((rows * H, cols * W, 3), dtype=np.float32)
for i, im in enumerate(ims): sheet[(i // cols) * H:(i // cols + 1) * H, (i % cols) * W:(i % cols + 1) * W] = im
Image.fromarray((sheet * 255 + 0.5).astype(np.uint8)).save(out, quality=90)
