#!/usr/bin/env python3
"""前景的船頭：在沿途五個位置各拍一次，每次都用水道直線段（b3）的真實相機和船的相對位置、搬到那一站去吃那裡的光，四個光層分開存。
  python tools/render_prow_rows.py --device m390 --out render-jobs/r4-prow --gpu OPTIX
輸出 <out>/<device>/<站名>/，之後用 tools/install_travel_prow.py <out> --device <device> 裝進網站。"""
import argparse, os, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from install_travel_prow import SIZES, SPRITE_SIZES, stations
ROOT = Path(__file__).resolve().parents[1]
ap = argparse.ArgumentParser(); ap.add_argument('--device', choices=SIZES, required=True); ap.add_argument('--out', type=Path, required=True)
ap.add_argument('--spp', type=int, default=128); ap.add_argument('--gpu', default=''); ap.add_argument('--only', nargs='*'); ap.add_argument('--scale', type=float, default=1.0, help='試算用：縮小解析度（正式安裝要 1）')
a = ap.parse_args(); w, h = (int(v * a.scale) // 2 * 2 for v in SPRITE_SIZES[a.device])
for st in (a.only or stations(a.device)):
    folder = (ROOT / a.out / a.device / st).resolve(); folder.mkdir(parents=True, exist_ok=True)
    if (folder / f'{a.device}-prow-lights.webp').exists() and (folder / 'travel-pose.json').exists(): print('skip', a.device, st); continue
    env = dict(os.environ, MODE='plates', DEVICE=a.device, STATIONS='prow', RES=f'{w}x{h}', RSPP=str(a.spp), PROW_AT=st, PROW_LIGHTS='1',
               PROW_TILE='800', EXPOSURE='2.8', AUTO='0.04', PLATE_DIR=str(folder))
    if a.gpu: env['CYCLES_DEVICE'] = a.gpu
    print('>> prow', a.device, st, flush=True)
    r = subprocess.run([sys.executable, str(ROOT / 'blender' / 'travel_camera.py'), str(ROOT / 'blender' / 'build_street.py'), '2048', '6'], cwd=ROOT, env=env)
    if r.returncode: sys.exit(f'failed {a.device}/{st}')
print('done')
