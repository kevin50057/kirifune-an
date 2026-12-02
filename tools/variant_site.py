#!/usr/bin/env python3
"""A throwaway copy of the site in which some stations come from a test render: everything else links to the
installed plates, so a same-camera comparison changes only the rendered stations.
  python3 tools/variant_site.py <render folder> <site folder>
Stations rendered without boat layers keep the installed station's boat layer."""
import json, os, shutil, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; SRC = Path(sys.argv[1]); OUT = Path(sys.argv[2])
SUF = ['.jpg', '-d.png', '-m.png', '-sky.jpg', '-sun.jpg', '-lan.jpg', '-win.jpg']
if OUT.exists(): shutil.rmtree(OUT)
OUT.mkdir(parents=True)
for item in ROOT.iterdir():
    if item.name not in ('assets', '.git'): (OUT / item.name).symlink_to(item)
(OUT / 'assets').mkdir(); plates = OUT / 'assets' / 'plates'; plates.mkdir()
for item in (ROOT / 'assets').iterdir():
    if item.name != 'plates': (OUT / 'assets' / item.name).symlink_to(item)
base = ROOT / 'assets' / 'plates'
replaced = set()
for dev in ('desk', 'm390'):
    meta = json.loads((base / f'plates-{dev}.json').read_text())
    if (SRC / f'plates-{dev}.json').exists():
        test = json.loads((SRC / f'plates-{dev}.json').read_text())
        for name, st in test['stations'].items():
            if name not in meta['stations']: continue
            bp = meta['stations'][name].get('bp')
            for key in ('bundle', 'lightPreview', 'compactLights', 'farBankDepth', 'screenOnly'): st.pop(key, None)
            if not st.get('bp') and bp: st['bp'] = bp
            meta['stations'][name] = st
            for suf in SUF:
                shutil.copyfile(SRC / f'{dev}-{name}{suf}', plates / f'{dev}-{name}{suf}'); replaced.add(f'{dev}-{name}{suf}')
            if st.get('bp') and st['bp'] is not bp:
                for key in ('atlas', 'depth'):
                    shutil.copyfile(SRC / st['bp'][key], plates / st['bp'][key]); replaced.add(st['bp'][key])
            print('test', dev, name)
    (plates / f'plates-{dev}.json').write_text(json.dumps(meta, separators=(',', ':'))); replaced.add(f'plates-{dev}.json')
for f in base.iterdir():
    if f.name not in replaced and not (plates / f.name).exists(): (plates / f.name).symlink_to(f)
