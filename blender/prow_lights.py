"""Pack four Cycles light groups with the camera boat's own silhouette."""
import json
from pathlib import Path

import numpy as np
from PIL import Image


def save_prow_lights(output, device, camera, groups, radiance, alpha, crop, exposure):
    left, top, right, bottom = crop
    w, h = right - left, bottom - top
    scale = min(1, int(__import__('os').environ.get('PROW_TILE', 512)) / max(w, h))
    size = (max(1, round(w * scale)), max(1, round(h * scale)))
    weights = alpha[top:bottom, left:right]

    def downsample(values):
        return np.asarray(Image.fromarray(values.astype(np.float32)).resize(size, Image.Resampling.BOX))

    coverage = downsample(weights)
    alpha8 = np.uint8(np.clip(coverage * 255 + .5, 0, 255))
    atlas = Image.new('RGBA', (size[0] * 2, size[1] * 2))
    for index, group in enumerate(groups):
        source = radiance[group][top:bottom, left:right]
        linear = np.stack([downsample(source[:, :, band] * weights) for band in range(3)], axis=-1)
        linear *= exposure / np.maximum(coverage[:, :, None], .004)
        encoded = (linear / (1 + linear)) ** (1 / 2.2)
        rgb = np.uint8(np.clip(encoded * 255 + .5, 0, 255))
        tile = Image.fromarray(np.dstack((rgb, alpha8)))
        atlas.paste(tile, (index % 2 * size[0], index // 2 * size[1]))

    prefix = Path(output) / f'{device}-prow-lights'
    atlas.save(prefix.with_suffix('.webp'), quality=96, method=6, exact=True)
    prefix.with_suffix('.json').write_text(json.dumps(camera))
