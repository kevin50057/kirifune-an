"""Identify the scene source and artistic overrides used for a camera plate."""
import hashlib
from pathlib import Path


ART_SETTINGS = (
    'AUTO', 'BLOOM', 'DAMP', 'CANE_H', 'CANE_FWD', 'CANE_OUT', 'EATLAS', 'EGAMMA', 'EXPOSURE', 'FOG', 'FOGLOW',
    'FSTOP', 'HDRI', 'HORIZON', 'JPGQ', 'JPGQL', 'KCAM', 'KLIT',
    'MODELS', 'MODEL_DIR', 'OVERSCAN', 'PROW_CROP', 'PROW_KCAM', 'PROW_LIT', 'PROW_OFFX', 'PROW_OFFX_PORT', 'PROW_OFFZ', 'PROW_OFFZ_PORT', 'PROW_RIG', 'SKY', 'SKYROT', 'STONE_TARGET',
    'SUN', 'SUNGLOW', 'SUNRISE', 'SUN_AZ', 'SUN_EL', 'SUN_SOFT', 'TEX_DIR', 'WALLD', 'WAVE', 'WFINE', 'WFINE2', 'WFINE2_SCALE', 'WLOW', 'WROUGH',
)


def scene_revision(settings, source=None):
    source = Path(__file__).resolve().parent if source is None else Path(source)
    digest = hashlib.sha256()
    for name in ('build_street.py', 'dress.py', 'hull.py', 'render_plates.py'):
        digest.update((source / name).read_bytes())
    if settings.get('PROW_LIGHTS') == '1':
        digest.update((source / 'prow_lights.py').read_bytes())
    for key in ART_SETTINGS:
        if key in settings:
            digest.update(f'\0{key}={settings[key]}'.encode())
    return digest.hexdigest()[:20]
