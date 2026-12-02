#!/usr/bin/env python3
"""把一個資料夾的算圖結果（render_all.py 的輸出）直接裝進網站：檔案平放在 assets/plates/，說明檔就是算圖器寫的那一份。
舊的分批資料夾（renders/）、右移機位、中點站都拿掉——這一版所有站來自同一個場景。
  python3 tools/install_flat.py <算圖資料夾>
"""
import json, shutil, sys
from pathlib import Path
from PIL import Image
ROOT = Path(__file__).resolve().parents[1]; SRC = Path(sys.argv[1]); DST = ROOT / 'assets' / 'plates'
SUF = ['.jpg', '-d.png', '-m.png', '-sky.jpg', '-sun.jpg', '-lan.jpg', '-win.jpg']
if (DST / 'renders').exists(): shutil.rmtree(DST / 'renders')
for dev in ('desk', 'm390'):
    if not (SRC / f'plates-{dev}.json').exists(): print('no renders for', dev); continue
    meta = json.loads((SRC / f'plates-{dev}.json').read_text())
    for key in ('midpoints', 'prowLight', 'rightViews'): meta.pop(key, None)
    for name, st in meta['stations'].items():
        for key in ('bundle', 'lightPreview', 'compactLights', 'farBankDepth', 'screenOnly'): st.pop(key, None)
        for suf in SUF:
            f = SRC / f'{dev}-{name}{suf}'
            if not f.exists(): sys.exit(f'missing {f}')
            shutil.copyfile(f, DST / f.name)
        for key in ('atlas', 'depth') if st.get('bp') else ():   # R7：自己那艘船的船層
            f = SRC / st['bp'][key]
            if not f.exists(): sys.exit(f'missing {f}')
            shutil.copyfile(f, DST / f.name)
    stale = [f for f in DST.glob(f'{dev}-*') if f.name.split('-')[1].split('.')[0] not in meta['stations'] and 'prow' not in f.name and not f.name.endswith('.webp')]
    for f in stale: f.unlink()
    if (SRC / f'{dev}-prow.png').exists(): shutil.copyfile(SRC / f'{dev}-prow.png', DST / f'{dev}-prow.png')
    else: meta.pop('prow', None)
    for f in DST.glob(f'{dev}-prow-*'): f.unlink()
    (DST / f'plates-{dev}.json').write_text(json.dumps(meta, separators=(',', ':')))
    Image.open(DST / f'{dev}-hero.jpg').save(DST / f'{dev}-hero.webp', quality=84, method=5)
    print(dev, sorted(meta['stations']), 'prow' in meta, [f.name for f in stale])
