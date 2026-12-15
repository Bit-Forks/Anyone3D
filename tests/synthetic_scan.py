"""Export the offline test head as a textured GLB for the import path."""
import json
from pathlib import Path
import sys
import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).absolute().parents[1]/'scripts'))
import baseline
import fit
import studio
from sheet import require_approval


def export(job):
    data = json.loads((job/'points.json').read_bytes())
    path = require_approval(job)
    dest = job/'initial.glb'
    if dest.exists() or 'scan' in data:
        raise ValueError('Expected a fresh smoke-test fixture')
    bpy.ops.wm.read_factory_settings(use_empty=True)
    obj = baseline.create(path, data['closed'], (512, 512))
    tree = obj.data.materials[0].node_tree
    tex = next(n for n in tree.nodes if n.type == 'TEX_IMAGE')
    shader = next(n for n in tree.nodes if n.type == 'BSDF_PRINCIPLED')
    tree.links.new(tex.outputs['Color'], shader.inputs['Base Color'])
    bpy.ops.export_scene.gltf(filepath=str(dest), export_format='GLB', use_selection=True)
    p = studio.coordinates(obj.data)
    center = (p.max(0)+p.min(0))/2
    factor = .273 / np.ptp(p[:, 2]) * studio.RES/studio.SPAN
    pose = fit.read_pose(data['closed'], (512, 512), .063)
    marks = {}
    for name in ('eyes','nose','mouth','chin'):
        px = (pose[name]-center[[0,2]])*[factor, -factor] + studio.RES/2
        marks[name] = px.round(2).squeeze().tolist()
    data['scan'] = marks
    (job/'points.json').write_text(json.dumps(data, indent=2), encoding='utf-8')


if __name__ == '__main__':
    export(Path(sys.argv[-1]))
