#!/usr/bin/env python3
# 全部底圖依序重算（跨平台；一站一個行程，記憶體不累積；已經有的站跳過，中斷後重跑即可接續）
#   python3 tools/render_all.py                          # CPU、正式解析度、48 取樣 → assets/plates
#   python3 tools/render_all.py --gpu OPTIX --scale 2 --spp 512   # 有顯卡：兩倍解析度、512 取樣
#   python3 tools/render_all.py --only desk hero b0      # 只算指定的站
#   python3 tools/render_all.py --dry                    # 只列出會算哪些
import argparse, os, subprocess, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ap = argparse.ArgumentParser()
ap.add_argument('--gpu', default='', help='OPTIX / CUDA / HIP / METAL / ONEAPI；不給就用 CPU')
ap.add_argument('--scale', type=float, default=1.0, help='解析度倍率（2 = 桌面 3456×2160、手機 1728×3744）')
ap.add_argument('--spp', type=int, default=48)
ap.add_argument('--out', default=os.path.join(ROOT, 'assets', 'plates'))
ap.add_argument('--only', nargs='+', default=None, metavar=('DEVICE', 'STATION'), help='desk|m390 後面接站名')
ap.add_argument('--dry', action='store_true')
a = ap.parse_args()
SETS = {
    'desk': ((1728, 1080), ['hero', 'a1', 'b0', 'b1', 'b2', 'b3', 'b4', 'b5', 'b6', 'c1', 'c2', 'prow', 'boat', 'left', 'right', 'water']),
    'm390': ((864, 1872), ['hero', 'a1', 'b0', 'b1', 'b2', 'b3', 'b4', 'b5', 'b6', 'c1', 'c2', 'c3', 'c4', 'prow']),
}
jobs = []
for dev, ((w, h), sts) in SETS.items():
    if a.only and a.only[0] != dev: continue
    for st in (a.only[1:] or sts) if a.only else sts:
        done = os.path.join(a.out, '%s-prow.png' % dev if st == 'prow' else '%s-%s.jpg' % (dev, st))
        if os.path.exists(done): print('skip', dev, st); continue
        r4 = lambda v: int(round(v * a.scale / 4)) * 4   # 泛光那一步要整除 4
        jobs.append((dev, st, '%dx%d' % (r4(w), r4(h))))
print(len(jobs), 'to render →', a.out)
for dev, st, res in jobs:
    env = dict(os.environ, MODE='plates', DEVICE=dev, PLATE_DIR=a.out, RES=res, RSPP=str(a.spp if st != 'hero' else max(a.spp, 64)), STATIONS=st, EXPOSURE=os.environ.get('EXPOSURE', '2.8'), AUTO='0.04')
    env.setdefault('TEX_DIR', os.path.join(ROOT, 'blender', 'textures', 'cache', 'tex'))
    if a.gpu: env['CYCLES_DEVICE'] = a.gpu
    print('>>', dev, st, res, env['RSPP'], 'spp', a.gpu or 'CPU', flush=True)
    if a.dry: continue
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'blender', 'build_street.py'), '2048', '6'], cwd=ROOT, env=env)
    if r.returncode != 0: print('!! 失敗（記憶體不足時常見）：', dev, st, '— 重跑這支腳本會從這一站接續', flush=True)
print('done')
