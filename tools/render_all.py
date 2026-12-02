#!/usr/bin/env python3
# 全部底圖依序重算（跨平台；一站一個行程，記憶體不累積；已經有的站跳過，中斷後重跑即可接續）
#   python3 tools/render_all.py                          # CPU、正式解析度、48 取樣 → assets/plates
#   python3 tools/render_all.py --gpu OPTIX --scale 2 --spp 512   # 有顯卡：兩倍解析度、512 取樣
#   python3 tools/render_all.py --only desk hero b0      # 只算指定的站
#   python3 tools/render_all.py --dry                    # 只列出會算哪些
import argparse, json, os, shutil, subprocess, sys, tempfile
from contextlib import contextmanager
from pathlib import Path
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'blender'))
from render_revision import scene_revision
SCENE_PATCHES = {
    'opening': ('opening',),
    'fitted-hull': ('opening', 'fitted-hull'),
    'wet-hull': ('opening', 'fitted-hull', 'wet-hull'),
    'bridge-approach': ('opening', 'bridge-approach'),
    'channel-fog': ('opening', 'bridge-approach', 'channel-fog'),
    'repaired-quay': ('opening', 'fitted-hull', 'repaired-quay'),
}
ap = argparse.ArgumentParser()
ap.add_argument('--gpu', default='', help='OPTIX / CUDA / HIP / METAL / ONEAPI；不給就用 CPU')
ap.add_argument('--scale', type=float, default=1.0, help='解析度倍率（2 = 桌面 3456×2160、手機 1728×3744）')
ap.add_argument('--spp', type=int, default=48)
ap.add_argument('--out', help='render output directory')
ap.add_argument('--scene', choices=('default', *SCENE_PATCHES, 'opening-midpoints', 'fitted-hull-midpoints', 'repaired-quay-midpoints'), default='default',
                help='choose a scene and its associated cameras')
ap.add_argument('--only', nargs='+', default=None, metavar=('DEVICE', 'STATION'), help='desk|m390 後面接站名')
ap.add_argument('--dry', action='store_true')
ap.add_argument('--right-view', action='store_true', help='render the 12 cm comparison cameras to a separate --out directory')
a = ap.parse_args()
default_out = Path(ROOT) / ('assets/plates' if a.scene == 'default' else 'renders/' + a.scene)
a.out = os.path.abspath(a.out or default_out)
if a.scale <= 0 or a.spp <= 0:
    ap.error('scale and spp must be positive')
if a.right_view and a.out == os.path.join(ROOT, 'assets', 'plates'):
    ap.error('--right-view needs a separate --out directory')
SETS = {
    'desk': ((1728, 1080), ['hero', 'a0', 'a1', 'b0', 'b1', 'b2', 'b3', 'b4', 'b5', 'b6', 'c1', 'c2', 'prow', 'boat', 'left', 'right', 'water']),
    'm390': ((864, 1872), ['hero', 'a0', 'a1', 'b0', 'b1', 'b2', 'b3', 'b4', 'b5', 'b6', 'c1', 'c2', 'c3', 'c4', 'prow']),
}
settings = dict(os.environ, EXPOSURE=os.environ.get('EXPOSURE', '2.8'), AUTO='0.04')
def station_complete(dev, st, size, spp, revision):
    folder = Path(a.out)
    try:
        metadata = json.loads((folder / f'plates-{dev}.json').read_text())
        record = metadata['prow'] if st == 'prow' else metadata['stations'][st]
        if record.get('sceneRevision') != revision:
            return False
        if (record.get('w'), record.get('h'), record.get('spp')) != (*size, spp):
            return False
        suffixes = ['.png'] if st == 'prow' else [
            '.jpg', '-d.png', '-m.png', '-sky.jpg', '-sun.jpg', '-lan.jpg', '-win.jpg']
        if st == 'prow' and settings.get('PROW_LIGHTS') == '1':
            suffixes += ['-lights.webp', '-lights.json']
        return all((folder / f'{dev}-{st}{suffix}').stat().st_size > 0 for suffix in suffixes)
    except (OSError, KeyError, ValueError):
        return False


@contextmanager
def render_source():
    base = Path(ROOT) / 'blender'
    if a.scene == 'default':
        yield base, None
        return
    with tempfile.TemporaryDirectory(prefix='kirifune-opening-') as tmp:
        root = Path(tmp)
        bl = root / 'blender'
        bl.mkdir()
        for src in base.glob('*.py'):
            shutil.copyfile(src, bl / src.name)
        for name in ('fonts', 'models', 'textures'):
            (bl / name).symlink_to(base / name, target_is_directory=True)
        for patch in SCENE_PATCHES[a.scene.removesuffix('-midpoints')]:
            subprocess.run(['git', 'apply', str(base / 'variants' / (patch + '.patch'))], cwd=root, check=True)
        parent = scene_revision(settings, bl)
        if a.scene.endswith('-midpoints'):
            subprocess.run(['git', 'apply', str(base / 'variants/opening-midpoints.patch')], cwd=root, check=True)
        yield bl, parent


def record_midpoint(dev, name, parent):
    if not a.scene.endswith('-midpoints') or a.right_view:
        return
    from install_plates import replace
    file = Path(a.out) / f'plates-{dev}.json'
    data = json.loads(file.read_bytes())
    record = data['stations'][name]
    fields = dict(between=['hero', 'a0'], fraction=.5 if name == 'a00' else .75, parentSceneRevision=parent)
    if any(record.get(k) != v for k, v in fields.items()):
        record.update(fields)
        replace(file, json.dumps(data, separators=(',', ':')).encode())


def cameras(dev):
    if a.scene in ('bridge-approach', 'channel-fog'):
        return ['b6', 'c1', 'c2', 'c3', 'c4'] if dev == 'm390' else ['b6', 'c1', 'c2']
    if a.scene.endswith('-midpoints'):
        return ['a00', 'a75'] if dev == 'm390' else ['a00']
    if a.scene == 'opening':
        return ['hero', 'a0', 'a1', 'b0', 'b1', 'b2', 'b3', 'b4', 'b5']
    return SETS[dev][1]


def batch_revision(source):
    # Archived scene directories also use this runner with their original hash function.
    if a.scene == 'default':
        return scene_revision(settings)
    return scene_revision(settings, source)


def run(source, parent):
    if a.only:
        dev, *names = a.only
        if dev not in SETS:
            ap.error('unknown device')
        valid = cameras(dev) + (['a00'] if a.scene == 'default' else []) + (['c34'] if a.scene == 'default' and dev == 'm390' else [])
        if any(name not in valid for name in names):
            ap.error(f'unknown station for {dev}/{a.scene}')
    revision = batch_revision(source)
    jobs = []
    for dev, ((w, h), _) in SETS.items():
        if a.only and a.only[0] != dev:
            continue
        names = a.only[1:] if a.only and len(a.only) > 1 else cameras(dev)
        for name in names:
            if a.right_view and name in ('prow', 'boat', 'left', 'right', 'water'):
                if a.only and len(a.only) > 1:
                    ap.error('right views apply to the scroll route')
                continue
            st = name + '-right12' if a.right_view else name
            size = tuple(max(4, round(v * a.scale / 4) * 4) for v in (w, h))
            spp = max(a.spp, 64) if st == 'hero' else a.spp
            if station_complete(dev, st, size, spp, revision):
                if not a.dry:
                    record_midpoint(dev, st, parent)
                print('skip', dev, st)
            else:
                jobs.append((dev, st, size, spp))
    print(len(jobs), 'to render →', a.out, 'scene', revision)
    for dev, st, size, spp in jobs:
        res = '%dx%d' % size
        env = dict(settings, MODE='plates', DEVICE=dev, PLATE_DIR=a.out, RES=res, RSPP=str(spp), STATIONS=st)
        if a.gpu:
            env['CYCLES_DEVICE'] = a.gpu
        print('>>', dev, st, res, spp, 'spp', a.gpu or 'CPU', flush=True)
        if a.dry:
            continue
        if batch_revision(source) != revision:
            sys.exit('Scene changed during the batch. Start a new render directory for the revised scene.')
        result = subprocess.run([sys.executable, source / 'build_street.py', '2048', '6'], cwd=source.parent, env=env)
        if result.returncode != 0 or not station_complete(dev, st, size, spp, revision):
            sys.exit(f'Incomplete render: {dev}/{st}. See the first error above; the next run will retry this station.')
        record_midpoint(dev, st, parent)
    print('done')


with render_source() as (source, parent):
    run(source, parent)
