#!/usr/bin/env python3
"""Numbers for the same-camera water comparisons (screenshots from station_stills.py).
  grain    mean |L - blur(L, 1.5 px)| / mean L over open water: the fine speckle
  mirror   std of blur(L, 5 px) over the water under the bridge: how much of the arch and buildings is reflected
  python3 tools/water_metrics.py DIR [DIR ...]"""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter
# Fractions of the frame: open water away from the bow lantern, and the reflected arch.
REGIONS = {
    'desk-c2': dict(grain=(0.12, 0.70, 0.40, 0.95), mirror=(0.36, 0.52, 0.62, 0.68)),
    'desk-b3': dict(grain=(0.16, 0.70, 0.40, 0.95), mirror=(0.40, 0.50, 0.58, 0.62)),
    'desk-hero': dict(grain=(0.05, 0.78, 0.35, 0.97), mirror=(0.30, 0.62, 0.55, 0.85)),
    'm390-c4': dict(grain=(0.55, 0.62, 0.95, 0.80), mirror=(0.15, 0.55, 0.85, 0.68)),
    'm390-c4-sunrise': dict(grain=(0.55, 0.62, 0.95, 0.80), mirror=(0.15, 0.55, 0.85, 0.68)),
    'm390-hero': dict(grain=(0.05, 0.75, 0.45, 0.95), mirror=(0.2, 0.62, 0.8, 0.8)),
}
def lum(im): a = np.asarray(im.convert('RGB'), dtype=np.float32) / 255; return a @ np.array([0.2126, 0.7152, 0.0722], np.float32)
def crop(a, r): h, w = a.shape; x0, y0, x1, y1 = r; return a[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)]
def measure(path):
    im = Image.open(path); L = lum(im)
    b1 = lum(im.filter(ImageFilter.GaussianBlur(1.5 * im.width / 1440 if im.width > 800 else 3)))
    b5 = lum(im.filter(ImageFilter.GaussianBlur(5 * im.width / 1440 if im.width > 800 else 10)))
    r = REGIONS[path.stem]
    g = crop(np.abs(L - b1), r['grain']).mean() / max(crop(L, r['grain']).mean(), 1e-3)
    m = crop(b5, r['mirror']).std()
    return g, m, crop(L, r['mirror']).mean()
for d in sys.argv[1:]:
    for p in sorted(Path(d).glob('*.png')):
        if p.stem in REGIONS:
            g, m, mean = measure(p); print(f'{d:28s} {p.stem:18s} grain {g:.3f}  mirror {m:.4f}  level {mean:.3f}')
