"""Install completed 2x Cycles renders in the static site with a smaller screen variant."""
import argparse
from functools import wraps
import hashlib
import io
import json
import math
import os
from pathlib import Path
import shutil
import tempfile

import numpy as np
from PIL import Image, features
from far_bank import install_far_bank

SIZES = {'m390': (864, 1872), 'desk': (1728, 1080)}
LIGHTS = ('sky', 'sun', 'lan', 'win')
SUFFIXES = ['.jpg', '-m.png', '-d.png', *(f'-{group}.jpg' for group in LIGHTS)]


def serialize_catalog(operation):
    """Serialize read/modify/publish operations on a site's shared camera catalog."""
    @wraps(operation)
    def run(source, target, *args, **kwargs):
        if os.name == 'nt':
            import msvcrt
            key = hashlib.sha256(os.fsencode(target.resolve())).hexdigest()
            path = Path(tempfile.gettempdir()) / f'kirifune-{key}.lock'
            with path.open('a+b') as handle:
                if not handle.tell():
                    handle.write(b'0')
                    handle.flush()
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
                return operation(source, target, *args, **kwargs)
        import fcntl
        fd = os.open(target, os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            return operation(source, target, *args, **kwargs)
        finally:
            os.close(fd)
    return run


def web_poster(jpeg):
    # The HTML poster and the native-size hero share one download.
    output = io.BytesIO()
    with Image.open(io.BytesIO(jpeg)) as image:
        image.save(output, format='WEBP', quality=84, method=5)
    return output.getvalue()


def light_thumbnail(image, size):
    # Average radiance before encoding. Averaging the stored JPEG values dims lamp cores.
    code = (np.arange(256, dtype=np.float32) / 255) ** 2.2
    radiance = code / np.maximum(1 - code, 0.004)
    channels = []
    for band in image.convert('RGB').split():
        linear = Image.fromarray(radiance[np.asarray(band)])
        small = np.asarray(linear.resize(size, Image.Resampling.BOX))
        encoded = (small / (1 + small)) ** (1 / 2.2)
        channels.append(Image.fromarray(np.rint(encoded * 255).astype(np.uint8)))
    return Image.merge('RGB', channels)


def compact_lights(folder, prefix):
    """Make the optional screen-sized light maps before advertising them."""
    if 'avif' not in features.get_supported():
        return False
    for group in LIGHTS:
        source = folder / f'{prefix}-{group}.jpg'
        compact = folder / f'{prefix}-{group}-v1.avif'
        if not compact.exists():
            with Image.open(source) as light:
                data = io.BytesIO()
                light.save(data, format='AVIF', quality=86, speed=8, subsampling='4:4:4', max_threads=2)
            replace(compact, data.getvalue())
    return True


def install_station(source, target, dev, name, record, *, screen=False):
    base_size = SIZES[dev]
    full_size = tuple(v * 2 for v in base_size)
    expected = base_size if screen else full_size
    if (record.get('w'), record.get('h')) != expected or record.get('spp', 0) < (96 if screen else 512):
        return None
    prefix = f'{dev}-{name}'
    suffixes = ['.png'] if name == 'prow' else SUFFIXES
    parent = target / 'renders'
    parent.mkdir(exist_ok=True)
    # Include the processing version so previously cached URLs stay immutable.
    digest = hashlib.sha256(b'native-screen-v1' if screen else b'linear-box-v1')
    for suffix in suffixes:
        with (source / (prefix + suffix)).open('rb') as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b''):
                digest.update(block)
    folder = parent / (prefix + '-' + digest.hexdigest()[:16])
    if not folder.exists():
        with tempfile.TemporaryDirectory(dir=parent) as temporary:
            stage = Path(temporary) / 'station'
            (stage if screen else stage / 'full').mkdir(parents=True)
            for suffix in suffixes:
                file = source / (prefix + suffix)
                with Image.open(file) as image:
                    image.load()
                    if name == 'prow':
                        if image.mode != 'RGBA' or any(a > b for a, b in zip(image.size, expected)):
                            raise ValueError(f'Invalid cropped prow in {file}')
                    elif suffix == '-d.png':
                        if image.size != tuple(v + 1 for v in record['grid']):
                            raise ValueError(f'Invalid depth grid in {file}')
                        shutil.copyfile(file, stage / file.name)
                        continue
                    elif image.size != expected:
                        raise ValueError(f'Invalid image size in {file}: {image.size}')
                    if screen:
                        shutil.copyfile(file, stage / file.name)
                        continue
                    shutil.copyfile(file, stage / 'full' / file.name)
                    if suffix in ('.jpg', '-m.png', '.png'):
                        size = tuple(max(1, (v + 1) // 2) for v in image.size)
                        small = image.resize(size, Image.Resampling.BOX if suffix == '-m.png' else Image.Resampling.LANCZOS)
                    else:
                        small = light_thumbnail(image, base_size)
                    if file.suffix == '.jpg':
                        small.save(stage / file.name, quality=92, subsampling=0, optimize=True)
                    else:
                        small.save(stage / file.name, optimize=True)
            stage.rename(folder)
    result = dict(record, bundle=folder.relative_to(target).as_posix())
    if screen:
        result['screenOnly'] = True
    if name != 'prow':
        preview = folder / 'lighting-v1.jpg'
        if not preview.exists():
            w, h = (v // 6 for v in base_size)
            atlas = Image.new('RGB', (w * 2, h * 2))
            for i, group in enumerate(LIGHTS):
                with Image.open(folder / f'{prefix}-{group}.jpg') as image:
                    atlas.paste(light_thumbnail(image, (w, h)), (i % 2 * w, i // 2 * h))
            data = io.BytesIO()
            atlas.save(data, format='JPEG', quality=90, subsampling=0, optimize=True)
            replace(preview, data.getvalue())
        result['lightPreview'] = preview.relative_to(target).as_posix()
        if compact_lights(folder, prefix):
            result['compactLights'] = 'avif-v1'
        result = install_far_bank(target, result, prefix)
    return result


@serialize_catalog
def install(source, target, complete=False, *, screen=False):
    if complete and screen:
        raise ValueError('A complete master release requires the 2x source files')
    pending = {}
    revision = None
    for dev in SIZES:
        filename = f'plates-{dev}.json'
        if not (source / filename).exists():
            if complete:
                raise ValueError(f'Missing camera set: {dev}')
            continue
        incoming = json.loads((source / filename).read_text())
        original = (target / filename).read_text()
        manifest = json.loads(original)
        lamps = incoming.get('boat', {}).get('portLamps')
        old_lamps = manifest.get('boat', {}).get('portLamps', [])
        if lamps is not None and lamps != old_lamps:
            # Old catalogs stored lamp locations once for the whole river.
            for existing in manifest['stations'].values():
                existing.setdefault('portLamps', old_lamps)
        lit = set(manifest.get('layerStations', manifest['stations'] if manifest.get('layers') else []))
        records = dict(incoming.get('stations', {}))
        if any(record.get('sideOf') for record in records.values()):
            raise ValueError('Install comparison cameras separately using --right-view')
        if any(record.get('between') for record in records.values()):
            raise ValueError('Install intermediate cameras separately using --midpoints')
        if 'prow' in incoming:
            records['prow'] = incoming['prow']
        if complete:
            expected = set(manifest['stations']) | set(incoming.get('cameraNames', [])) | {'prow'}
            if set(records) != expected or set(incoming.get('layers', [])) != set(LIGHTS):
                raise ValueError(f'Incomplete set of cameras or light groups for {dev}')
            for record in records.values():
                current = record.get('sceneRevision')
                if not current or revision is not None and revision != current:
                    raise ValueError(f'Inconsistent scene revisions in {dev}')
                revision = current
        for name, record in records.items():
            if screen:
                previous = manifest.get('prow', {}) if name == 'prow' else manifest['stations'].get(name, {})
                if (previous.get('sceneRevision') == record.get('sceneRevision') and previous.get('bundle')
                        and not previous.get('screenOnly') and previous.get('spp', 0) >= 512):
                    if name != 'prow':
                        manifest['stations'][name] = install_far_bank(target, previous, f'{dev}-{name}')
                    continue
                result = install_station(source, target, dev, name, record, screen=True)
            else:
                result = install_station(source, target, dev, name, record)
            if result is None:
                if complete:
                    raise ValueError(f'Incomplete production render for {dev}/{name}')
                continue
            if name == 'prow':
                manifest['prow'] = result
            else:
                if lamps is not None:
                    result['portLamps'] = lamps
                manifest['stations'][name] = result
                lit.add(name)
            if name == 'hero' or (dev == 'desk' and name in ('boat', 'water')):
                # The HTML poster and the gallery's fallback URLs work without a manifest.
                poster = target / f'{dev}-{name}.jpg'
                content = (target / result['bundle'] / poster.name).read_bytes()
                changed = not poster.exists() or poster.read_bytes() != content
                if changed:
                    pending[poster] = content
                webp = poster.with_suffix('.webp')
                if name == 'hero' and (changed or not webp.exists()):
                    pending[webp] = web_poster(content)
        if lit:
            manifest.update(layers=incoming['layers'], layerStations=sorted(lit))
        if 'boat' in incoming:
            boat = incoming['boat']
            previous = manifest.get('boat', {})
            # Older runs exported only the two anchors for this same hull.
            same_pose = all(boat.get(key) == previous.get(key) for key in ('bow', 'stern'))
            manifest['boat'] = {**previous, **boat} if same_pose else boat
        if 'exposure' in incoming:
            manifest['exposure'] = incoming['exposure']
        updated = json.dumps(manifest, separators=(',', ':'))
        if updated != original:
            pending[target / filename] = updated.encode()
        print(f'{dev}: {len(lit)} layered stations')
    # Publish only after both devices' image files and metadata have passed validation.
    for path, content in pending.items():
        replace(path, content)


@serialize_catalog
def install_right_views(source, target):
    for dev in SIZES:
        manifest = source / f'plates-{dev}.json'
        if not manifest.exists():
            continue
        incoming = json.loads(manifest.read_text())
        center_manifest = json.loads((target / manifest.name).read_text())
        centers = {**center_manifest['stations'], **center_manifest.get('midpoints', {})}
        index = target / f'right-{dev}.json'
        catalog = json.loads(index.read_text()) if index.exists() else {}
        if set(incoming.get('layers', [])) != set(LIGHTS):
            raise ValueError(f'Incomplete light groups for {dev}')
        for name, record in incoming.get('stations', {}).items():
            parent = record.get('sideOf')
            if name != f'{parent}-right12' or parent not in centers or not centers[parent]['path']:
                raise ValueError(f'Unexpected camera in right-view source: {name}')
            center = centers[parent]
            x, y, z = center['pos']
            tx, _, tz = center['tgt']
            span = math.hypot(z - tz, tx - x)
            expected = (x + .12 * (z - tz) / span, y, z + .12 * (tx - x) / span)
            if (math.dist(record['pos'], expected) > .00025
                    or any(record[key] != center[key] for key in ('tgt', 'fov', 'focus', 'aspect'))):
                raise ValueError(f'Unmatched optical pose for {dev}/{name}')
            revision = record.get('referenceRevision') or record.get('sceneRevision')
            if not revision:
                raise ValueError(f'Missing scene identity for {dev}/{name}')
            screen = (record['w'], record['h']) == SIZES[dev]
            installed = install_station(source, target, dev, name, record, screen=screen)
            if not installed:
                raise ValueError(f'Incomplete right view for {dev}/{name}')
            versions = catalog.setdefault(parent, {})
            if screen and revision in versions and not versions[revision].get('screenOnly'):
                versions[revision] = install_far_bank(target, versions[revision], f'{dev}-{name}')
                continue
            if 'portLamps' in incoming.get('boat', {}):
                installed['portLamps'] = incoming['boat']['portLamps']
            versions[revision] = dict(installed, name=name)
        replace(index, json.dumps(catalog, separators=(',', ':')).encode())


@serialize_catalog
def install_midpoints(source, target):
    installed = False
    for dev in SIZES:
        file = f'plates-{dev}.json'
        if not (source / file).exists():
            continue
        incoming = json.loads((source / file).read_bytes())
        manifest = json.loads((target / file).read_bytes())
        samples = manifest.setdefault('midpoints', {})
        if set(incoming.get('layers', [])) != set(LIGHTS):
            raise ValueError(f'Incomplete light groups for {dev}')
        if not incoming.get('stations'):
            raise ValueError(f'No intermediate cameras for {dev}')
        route = sorted((n for n, st in manifest['stations'].items() if st['path']),
                       key=lambda n: manifest['stations'][n]['pos'][2], reverse=True)
        intervals = set(zip(route, route[1:]))
        for name, record in incoming.get('stations', {}).items():
            parents = record.get('between', [])
            if (name in manifest['stations'] or not record.get('path') or tuple(parents) not in intervals
                    or not record.get('parentSceneRevision') or not record.get('sceneRevision')):
                raise ValueError(f'Invalid route interval for {dev}/{name}')
            start, end = (manifest['stations'][n] for n in parents)
            fraction = record.get('fraction', 0.5)
            if type(fraction) not in (int, float) or not 0 < fraction < 1:
                raise ValueError(f'Invalid intermediate camera position for {dev}/{name}')
            for other, sample in samples.items():
                if (other != name and sample.get('between') == parents
                        and sample.get('parentSceneRevision') == record['parentSceneRevision']
                        and abs(sample.get('fraction', 0.5) - fraction) < .0001):
                    raise ValueError(f'Duplicate intermediate camera position for {dev}/{name}')
            for key in ('pos', 'tgt', 'fov'):
                expected = np.asarray(start[key]) * (1 - fraction) + np.asarray(end[key]) * fraction
                if not np.allclose(expected, record[key], atol=.001, rtol=0):
                    raise ValueError(f'{dev}/{name} differs from the specified position in {key}')
            focus = start['focus'] * (1 - fraction) + end['focus'] * fraction
            if abs(record['focus'] - focus) > .011:
                raise ValueError(f'{dev}/{name} differs from the specified focal distance')
            screen = (record['w'], record['h']) == SIZES[dev]
            previous = samples.get(name, {})
            if screen and previous.get('sceneRevision') == record['sceneRevision'] and not previous.get('screenOnly'):
                samples[name] = install_far_bank(target, previous, f'{dev}-{name}')
                installed = True
                continue
            result = install_station(source, target, dev, name, record, screen=screen)
            if result is None:
                raise ValueError(f'Incomplete intermediate camera for {dev}/{name}')
            if 'portLamps' in incoming.get('boat', {}):
                result['portLamps'] = incoming['boat']['portLamps']
            samples[name] = result
            installed = True
        replace(target / file, json.dumps(manifest, separators=(',', ':')).encode())
    if not installed:
        raise ValueError('No intermediate cameras found in the source directory')


def store_prow_atlas(target, prefix, content):
    digest = hashlib.sha256(content).hexdigest()[:16]
    path = Path('renders') / f'{prefix}-{digest}.webp'
    (target / path.parent).mkdir(exist_ok=True)
    if not (target / path).exists():
        replace(target / path, content)
    return path


@serialize_catalog
def install_prow_lights(source, target):
    installed = False
    for dev in SIZES:
        prefix = f'{dev}-prow-lights'
        metadata = source / f'{prefix}.json'
        if not metadata.exists():
            continue
        manifest_name = f'plates-{dev}.json'
        render = json.loads((source / manifest_name).read_bytes())['prow']
        camera = json.loads(metadata.read_bytes())
        if not render.get('sceneRevision') or render.get('spp', 0) < 96:
            raise ValueError(f'Incomplete foreground lighting render for {dev}')
        if any(camera[key] != render[key] for key in ('box', 'tan', 'aspect')):
            raise ValueError(f'Foreground lighting camera differs from its coverage for {dev}')
        content = (source / f'{prefix}.webp').read_bytes()
        with Image.open(io.BytesIO(content)) as atlas:
            atlas.load()
            if atlas.mode != 'RGBA' or atlas.width % 2 or atlas.height % 2:
                raise ValueError(f'Invalid foreground lighting atlas for {dev}')
        path = store_prow_atlas(target, prefix, content)
        manifest_path = target / manifest_name
        manifest = json.loads(manifest_path.read_bytes())
        manifest['prowLight'] = dict(camera, atlas=path.as_posix(), sceneRevision=render['sceneRevision'])
        replace(manifest_path, json.dumps(manifest, separators=(',', ':')).encode())
        installed = True
    if not installed:
        raise ValueError('No rendered foreground light atlas found in the source directory')


def replace(path, content):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        stream.write(content)
        tmp = Path(stream.name)
    try:
        tmp.chmod(0o644)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--target', type=Path, default=Path(__file__).resolve().parents[1] / 'assets/plates')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--complete', action='store_true', help='require every 2x camera, both prows and one scene revision before publishing')
    mode.add_argument('--screen', action='store_true', help='install native screen-size cameras rendered with at least 96 spp')
    mode.add_argument('--right-view', action='store_true', help='install optional 12 cm cameras without changing route cameras or posters')
    mode.add_argument('--prow-lights', action='store_true', help='install the four-light foreground at its calibrated crop')
    mode.add_argument('--midpoints', action='store_true', help='install sampled views between two existing route cameras')
    args = parser.parse_args()
    if args.midpoints:
        install_midpoints(args.source, args.target)
    elif args.prow_lights:
        install_prow_lights(args.source, args.target)
    elif args.right_view:
        install_right_views(args.source, args.target)
    else:
        install(args.source, args.target, args.complete, screen=args.screen)
