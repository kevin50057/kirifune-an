#!/usr/bin/env python3
"""船頭貼圖和各站底圖裡那艘（鏡頭看不到的）船在同一個浮水位置時：在說明檔上記下來，並量出提燈在貼圖裡的位置。
  python3 tools/mark_afloat.py   # 對 assets/plates 的兩份說明檔"""
import json
from pathlib import Path
import numpy as np
from PIL import Image
P = Path(__file__).resolve().parents[1] / 'assets' / 'plates'
for dev in ('desk', 'm390'):
    f = P / f'plates-{dev}.json'; m = json.loads(f.read_text())
    if not any(s.get('prowAfloat') for s in m['stations'].values()) or 'prow' not in m: print(dev, 'no afloat stations'); continue
    png = P / (m['prow'].get('bundle', '') + '/' if m['prow'].get('bundle') else '') / f'{dev}-prow.png'
    im = np.asarray(Image.open(png).convert('RGBA')).astype(float); r, b, a = im[..., 0], im[..., 2], im[..., 3]
    ys, xs = np.nonzero((r > 150) & (r - b > 60) & (a > 200))
    lamp = [round(float(xs.mean() / im.shape[1]), 4), round(float(ys.mean() / im.shape[0]), 4), round(float((ys.max() - ys.min()) / im.shape[0] / 2), 4)] if len(xs) > 50 else None
    for key in ('prow', 'prowLight'):
        if key in m:
            m[key]['afloat'] = True
            if lamp: m[key]['lamp'] = lamp
    f.write_text(json.dumps(m, separators=(',', ':'))); print(dev, 'afloat', lamp)
