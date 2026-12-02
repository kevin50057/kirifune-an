"""Publish the camera boat's four measured light groups at five registered canal positions."""
import argparse
import io
import json
from pathlib import Path

from PIL import Image

from install_plates import LIGHTS, SIZES, replace, serialize_catalog, store_prow_atlas


# 直式畫面的前景比底圖寬三成：比較寬的手機（或瀏覽器工具列佔掉高度時）船身兩側才不會露出裁切邊
SPRITE_SIZES = dict(SIZES, m390=(int(SIZES['m390'][0] * 1.3) // 2 * 2, SIZES['m390'][1]))


def stations(dev):
    return ('b0', 'b3', 'b6', 'c2', 'c4') if dev == 'm390' else ('b0', 'b3', 'b6', 'c1', 'c2')


@serialize_catalog
def install_travel_prow(source, target, dev):
    manifest_file = target / f'plates-{dev}.json'
    catalog = json.loads(manifest_file.read_bytes())
    names = stations(dev)
    positions = [catalog['stations'][name]['pos'][2] for name in names]
    if any(a <= b for a, b in zip(positions, positions[1:])):
        raise ValueError('Travel samples must follow the canal')
    common = None
    for row, name in enumerate(names):
        folder = source / dev / name
        metadata = json.loads((folder / f'plates-{dev}.json').read_bytes())
        pose = metadata['prow']
        if (pose['w'], pose['h']) != SPRITE_SIZES[dev] or pose['spp'] < 96 or not pose.get('sceneRevision') or metadata['layers'] != list(LIGHTS):
            raise ValueError(f'{dev}/{name} has an incomplete foreground render')
        measured = json.loads((folder / 'travel-pose.json').read_bytes())
        if measured['station'] != name or abs(measured['z'] - positions[row]) > .001:
            raise ValueError(f'{dev}/{name} was photographed at a different travel position')
        frame = json.loads((folder / f'{dev}-prow-lights.json').read_bytes())
        if any(frame[key] != pose[key] for key in ('box', 'tan', 'aspect')):
            raise ValueError(f'{dev}/{name} differs from its foreground camera')
        image = (folder / f'{dev}-prow-lights.webp').read_bytes()
        if name == 'b3':
            fallback = image
            still = (folder / f'{dev}-prow.png').read_bytes()
            still_pose = pose
        with Image.open(io.BytesIO(image)) as sheet:
            sheet.load()
            if sheet.mode != 'RGBA' or sheet.width % 2 or sheet.height % 2:
                raise ValueError(f'Invalid light tiles for {dev}/{name}')
            tile_w, tile_h = sheet.width // 2, sheet.height // 2
            frame = {key: frame[key] for key in ('box', 'tan', 'aspect')}
            signature = (pose['sceneRevision'], frame, sheet.size, metadata['exposure'])
            if common is None:
                common = signature
                anchor = {key: pose[key] for key in ('afloat', 'lamp', 'lampLocal', 'boatOffset') if key in pose}
                atlas = Image.new('RGBA', (4 * tile_w, len(names) * tile_h))
            if signature != common:
                raise ValueError(f'Unregistered travel camera, exposure or materials at {dev}/{name}')
            for i in range(4):
                x, y = i % 2 * tile_w, i // 2 * tile_h
                atlas.paste(sheet.crop((x, y, x + tile_w, y + tile_h)), (i * tile_w, row * tile_h))
    # Preserve the coverage channel exactly. Quality 98 keeps the mobile atlas compact
    # while retaining the low-contrast timber highlights in each exposure.
    buffer = io.BytesIO()
    atlas.save(buffer, format='WEBP', quality=98, method=6, exact=True)
    path = store_prow_atlas(target, f'{dev}-prow-travel', buffer.getvalue())
    single = catalog.get('prowLight') or {}
    if (single.get('sceneRevision') != common[0] or not single.get('atlas')
            or not (target / single['atlas']).is_file()
            or any(single.get(key) != value for key, value in common[1].items())):
        fallback_path = store_prow_atlas(target, f'{dev}-prow-lights', fallback)
        single = dict(common[1], atlas=fallback_path.as_posix(), sceneRevision=common[0])
    for key in ('afloat', 'lamp', 'lampLocal', 'boatOffset'):
        single.pop(key, None)
    single.update(anchor)
    single['travel'] = dict(common[1], **anchor, atlas=path.as_posix(), width=atlas.width,
                            height=atlas.height, positions=positions, sceneRevision=common[0])
    catalog['prowLight'] = single
    # 單張去背圖（光層還沒載入、或裝置不分光層時用）也換成同一個機位的那一張
    replace(target / f'{dev}-prow.png', still)
    catalog['prow'] = {key: value for key, value in still_pose.items() if key != 'bundle'}
    replace(manifest_file, json.dumps(catalog, separators=(',', ':')).encode())
    return path


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='root containing device/station render directories')
    parser.add_argument('--target', type=Path, default=Path(__file__).resolve().parents[1] / 'assets/plates')
    parser.add_argument('--device', choices=SIZES, required=True)
    args = parser.parse_args()
    print(install_travel_prow(args.source, args.target, args.device))
