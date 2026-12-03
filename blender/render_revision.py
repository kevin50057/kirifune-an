"""Identify the scene source and artistic overrides used for a camera plate."""
import hashlib
from pathlib import Path


ART_SETTINGS = (
    'APERTURE_WATTS', 'AUTO', 'BLOOM', 'BOAT_PLATE', 'BP_Q', 'BP_TILE', 'CONTACT', 'DAMP', 'CANE_H', 'CANE_FWD', 'CANE_OUT', 'EATLAS', 'EGAMMA', 'EXPOSURE', 'FIT_TONE', 'FOG', 'FOG_GLOSSY', 'FOGLOW',
    'FSTOP', 'GUTTER_R', 'HDRI', 'HORIZON', 'JOINTS', 'JPGQ', 'JPGQL', 'KCAM', 'KLIT', 'MENISCUS',
    'MODELS', 'MODEL_DIR', 'OUTLETS', 'OUTLET_STAIN', 'OVERSCAN', 'PLINTH_OUT', 'PROW_CROP', 'PROW_KCAM', 'PROW_LIT', 'PROW_OFFX', 'PROW_OFFX_PORT', 'PROW_OFFZ', 'PROW_OFFZ_PORT', 'PROW_RIG', 'QUAY', 'REACH', 'RINGS', 'SCUM', 'SKY', 'SKYROT', 'STONE_TARGET',
    'SUN', 'SUNGLOW', 'SUNRISE', 'SUN_AZ', 'SUN_EL', 'SUN_SOFT', 'TEX_DIR', 'WALLD', 'WALLD_LO', 'WALL_LO', 'WALL_SZ', 'WALL_SZ_LO', 'WALL_TINT', 'WALL_UP', 'WAVE', 'WETROUGH', 'WET_SWELL', 'WET_TONGUE', 'WET_TOP', 'WFAR', 'WFAR_MIN', 'WFINE', 'WFINE2', 'WFINE2_SCALE', 'WGUSTR', 'WIND_ARCH', 'WLOW', 'WROUGH',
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
