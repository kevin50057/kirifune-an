"""Run the optional foreground exposure and retain the actual Cycles camera position."""
import json
import os
from pathlib import Path
import runpy
import sys

import bpy


@bpy.app.handlers.persistent
def record(scene, *_):
    camera = scene.camera
    receipt = dict(station=os.environ['PROW_AT'], z=-camera.location.y,
                   camera=list(camera.location), boat=list(bpy.data.objects['prow'].location))
    folder = Path(os.environ['PLATE_DIR'])
    target = folder / 'travel-pose.json'
    partial = target.with_suffix('.tmp')
    partial.write_text(json.dumps(receipt, separators=(',', ':')))
    partial.replace(target)
    if os.environ.get('MEASURE_PROW_ONLY') == '1':
        # This worker exists just to evaluate the rig on entering Cycles.
        os._exit(0)


bpy.app.handlers.render_pre.append(record)
script = Path(sys.argv[1]).resolve()
sys.argv = sys.argv[1:]
sys.path.insert(0, str(script.parent))
runpy.run_path(str(script), run_name='__main__')
