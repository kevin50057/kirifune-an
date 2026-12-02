"""Photograph the visitor's bow at five positions with the same four light groups as the canal."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from install_travel_prow import SIZES, stations


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--device', choices=SIZES, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--spp', type=int, default=96)
    parser.add_argument('--gpu', help='Cycles backend, for example METAL')
    parser.add_argument('--measure-only', action='store_true', help='record the evaluated pose without another exposure')
    parser.add_argument('--laid-rope', action='store_true', help='use three twisted hemp strands on the passenger boat')
    args = parser.parse_args()
    if args.spp < 96:
        parser.error('Use at least 96 samples for native foreground exposures')
    base = Path(__file__).resolve().parents[1] / 'blender'
    with tempfile.TemporaryDirectory(prefix='kirifune-rig-') as temp:
        scene = Path(temp)
        local = scene / 'blender'
        local.mkdir()
        for src in base.glob('*.py'):
            shutil.copyfile(src, local / src.name)
        for name in ('textures', 'models', 'fonts'):
            (local / name).symlink_to(base / name, target_is_directory=True)
        # The photographic setup rounds only the camera boat's gunwale and coats
        # its wet wood. The regular canal exposure keeps its original geometry.
        subprocess.run(['git', 'apply', str(base / 'variants/travel-prow.patch')], cwd=scene, check=True)
        if args.laid_rope:
            subprocess.run(['git', 'apply', str(base / 'variants/laid-rope.patch')], cwd=scene, check=True)
        width, height = SIZES[args.device]
        for station in stations(args.device):
            folder = args.out.resolve() / args.device / station
            folder.mkdir(parents=True, exist_ok=True)
            env = dict(os.environ, MODE='plates', DEVICE=args.device, STATIONS='prow', RES=f'{width}x{height}',
                       RSPP=str(args.spp), PROW_AT=station, PROW_LIGHTS='1', EXPOSURE='2.8',
                       AUTO='0.04', MEASURE_PROW_ONLY=str(int(args.measure_only)), PLATE_DIR=str(folder))
            if args.gpu:
                env['CYCLES_DEVICE'] = args.gpu
            subprocess.run([sys.executable, local/'travel_camera.py', local/'build_street.py', '2048', '6'],
                           cwd=scene, env=env, check=True)


if __name__ == '__main__':
    main()
