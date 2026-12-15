"""blender -b --factory-startup --python-exit-code 1 -P tests/test_baseline.py"""
from pathlib import Path
import sys
import tempfile
import unittest

try:
    import bpy
except ImportError:
    raise unittest.SkipTest("Run this test inside Blender")

import numpy as np

sys.path.insert(0, str(Path(__file__).absolute().parents[1] / "scripts"))
import baseline
import fit
import oral
import studio


def fixture(path):
    size = 512
    image = bpy.data.images.new("Test face", width=size, height=size)
    y, x = np.indices((size, size))
    mask = ((x-256)/137)**2 + ((y-256)/219)**2 < 1
    rgba = np.ones((size, size, 4), "f")
    rgba[mask, :3] = [.79, .58, .46]
    rgba[mask & (y > 363), :3] = [.18, .12, .11]
    image.pixels.foreach_set(rgba.ravel())
    image.filepath_raw, image.file_format = str(path), "PNG"
    image.save()
    bpy.data.images.remove(image)
    anchors = dict(eyes=[[203, 241], [309, 239]], nose=[256, 305],
                   mouth=[[211, 358], [230, 363], [256, 365], [281, 364], [300, 361]],
                   chin=[255, 455])
    return anchors, (size, size)


class TestBaseline(unittest.TestCase):
    def test_round_trip(self):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as tmp:
            path = Path(tmp) / "synthetic.png"
            anchors, size = fixture(path)
            obj = baseline.create(path, anchors, size)
        self.assertEqual(len(bpy.context.scene.objects), 1)
        mesh = obj.data
        tex = next(node for node in mesh.materials[0].node_tree.nodes if node.type == "TEX_IMAGE")
        self.assertTrue(tex.image.packed_file)
        self.assertEqual(len(mesh.uv_layers), 1)
        points = studio.coordinates(mesh)
        self.assertTrue(np.isfinite(points).all())
        self.assertGreater(np.ptp(points[:, 1]), .17)
        self.assertGreater(np.ptp(points[:, 2]), .22)
        self.assertGreater(np.ptp(points[:, 0]), .15)
        colors = np.empty((len(points), 4), "f")
        mesh.color_attributes["Estimated sides"].data.foreach_get("color", colors.ravel())
        self.assertEqual(colors[points[:, 1] > .065, 3].max(), 0, "Portrait leaks onto back")
        self.assertEqual(colors[points[:, 1] < -.083, 3].max(), 1, "Missing projected colour")
        self.assertEqual(len(mesh.loops), 3*len(mesh.polygons))
        triangles = np.empty((len(mesh.polygons), 3), np.int32)
        mesh.loops.foreach_get("vertex_index", triangles.ravel())
        pairs = np.stack([triangles, np.roll(triangles, -1, axis=1)], -1).reshape(-1, 2)
        edges, counts = np.unique(np.sort(pairs, axis=1), axis=0, return_counts=True)
        self.assertTrue((counts == 2).all(), "Head has a boundary or non-manifold edge")
        self.assertEqual(len(points)-len(edges)+len(triangles), 2)
        a, b, c = points[triangles].transpose(1, 0, 2)
        normals = np.cross(b-a, c-a)
        self.assertTrue((np.linalg.norm(normals, axis=1) > 1e-10).all())
        self.assertGreater((normals*a).sum(), 0)
        pose = fit.read_pose(anchors, size, .063)
        left, right, nose = fit.centers(points, np.vstack([pose["eyes"], pose["nose"]]))
        self.assertLess(nose[1]+.012, min(left[1], right[1]))
        summary = oral.prepare(obj, pose["mouth"], .017)
        self.assertGreater(summary["seam_points"], 35)
        self.assertAlmostEqual(summary["opening_mm"], 17., delta=.4)
        self.assertIn("jawOpen", obj.data.shape_keys.key_blocks)
        self.assertEqual(len(mesh.color_attributes["Estimated sides"].data), len(mesh.vertices))
        mesh.loops.foreach_get("vertex_index", triangles.ravel())
        keys = obj.data.shape_keys.key_blocks
        closed, opened = [oral._points(keys[k].data) for k in ("Basis", "jawOpen")]
        for amount in (.5, 1.):
            posed = closed + amount*(opened-closed)
            a, b, c = posed[triangles].transpose(1, 0, 2)
            self.assertTrue((np.sum(normals*np.cross(b-a, c-a), axis=1) > 0).all())
        print("Coarse head", len(points), len(triangles), summary)


if __name__ == "__main__":
    result = unittest.main(argv=[__file__], verbosity=2, exit=False)
    if not result.result.wasSuccessful():
        raise RuntimeError("Coarse head test failed")
