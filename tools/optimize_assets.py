#!/usr/bin/env python3
"""把 assets/plates 裡的圖無損地重新包一次：JPEG 用 mozjpeg 重排霍夫曼表並改成漸進式，PNG 用 oxipng 重新壓。
解出來的像素和原檔一模一樣（每一張都驗），只是檔案變小。安裝新的底圖之後跑一次即可；重複跑不會再變。
  pip install mozjpeg-lossless-optimization pyoxipng
  python3 tools/optimize_assets.py [資料夾]
"""
import io, sys
from pathlib import Path
from PIL import Image, ImageChops
import mozjpeg_lossless_optimization as mozjpeg
try: import oxipng
except ImportError: oxipng = None
ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / 'assets' / 'plates'
def same(a, b):
    x, y = Image.open(io.BytesIO(a)), Image.open(io.BytesIO(b))
    return x.mode == y.mode and x.size == y.size and x.tobytes() == y.tobytes()
before = after = n = 0
for f in sorted(ROOT.rglob('*')):
    if f.suffix not in ('.jpg', '.png'): continue
    raw = f.read_bytes()
    out = mozjpeg.optimize(raw) if f.suffix == '.jpg' else oxipng.optimize_from_memory(raw, level=4) if oxipng else raw
    before += len(raw)
    if len(out) < len(raw) and same(raw, out): f.write_bytes(out); after += len(out); n += 1
    else: after += len(raw)
print(f'{n} files repacked: {before / 1e6:.2f} MB -> {after / 1e6:.2f} MB ({100 * (1 - after / max(before, 1)):.1f}% smaller), pixels unchanged')
