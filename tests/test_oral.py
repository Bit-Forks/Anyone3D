"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/test_oral.py."""
from pathlib import Path
import sys
import unittest

try:
    import bpy
except ImportError:
    raise unittest.SkipTest("Run this test inside Blender")

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import oral


def scan(atlas_cut=False):
    x, z = np.meshgrid(np.linspace(-.065, .065, 131), np.linspace(-.054, .054, 109))
    y = .011*(x/.035)**2 - .004*np.exp(-(z/.013)**2)
    p = np.stack((x, y, z), axis=2).reshape(-1, 3)
    i = np.arange(x.size).reshape(x.shape)[:-1, :-1].ravel()
    cols = x.shape[1]
    tri = np.concatenate([np.stack((i, i+1, i+cols), 1), np.stack((i+1, i+cols+1, i+cols), 1)])
    if atlas_cut:
        seam = np.arange(65, len(p), cols)
        remap = np.arange(len(p))
        remap[seam] = np.arange(len(seam)) + len(p)
        right = p[tri, 0].mean(1) > 0
        tri[right] = remap[tri[right]]
        p = np.vstack((p, p[seam]))
    mesh = bpy.data.meshes.new("Curved scan")
    mesh.from_pydata(p.tolist(), [], tri.tolist())
    mesh.materials.append(bpy.data.materials.new("Skin A"))
    mesh.materials.append(bpy.data.materials.new("Skin B"))
    mesh.polygons.foreach_set("material_index", (np.arange(len(tri)) % 2).astype(np.int32))
    uv = np.random.default_rng(0).random((tri.size, 2), dtype=np.float32)
    mesh.uv_layers.new(name="Atlas").data.foreach_set("uv", uv.ravel())
    tint = mesh.color_attributes.new("Color", "FLOAT_COLOR", "POINT")
    tint.data.foreach_set("color", np.full(len(p)*4, .55, np.float32))
    mesh.update()
    obj = bpy.data.objects.new("Scan", mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj, uv, p


class TestMouth(unittest.TestCase):
    def setUp(self):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.seam = [(-.025,.001), (-.012,0), (0,-.001), (.012,0), (.025,.001)]

    def test_closed_mouth(self):
        self.check_mouth(False)

    def test_texture_boundary(self):
        self.check_mouth(True)

    def test_landmarks_rejected_before_mesh_changes(self):
        obj, uv, p = scan()
        for seal in (self.seam[::-1], [(x,z+2) for x,z in self.seam]):
            with self.assertRaises(ValueError):
                oral.prepare(obj, seal, .015)
        self.assertIsNone(obj.data.shape_keys)
        self.assertEqual(len(obj.data.vertices), len(p))

    def test_cavity_occlusion(self):
        obj, _, _ = scan()
        oral.prepare(obj, self.seam, .018)
        for amount in (0., 1.):
            obj.data.shape_keys.key_blocks["jawOpen"].value = amount
            bpy.context.view_layer.update()
            dag = bpy.context.evaluated_depsgraph_get()
            visible = set()
            for x in np.arange(-.036, .036, .0011):
                for z in np.arange(-.025, .018, .0011):
                    hit, _, n, _, mesh, _ = bpy.context.scene.ray_cast(dag, (x,-1,z), (0,1,0))
                    self.assertTrue(hit)
                    self.assertLess(n.y, 0, mesh.name)
                    visible.add(mesh.name)
            if amount == 0:
                self.assertEqual(visible, {obj.name}, "Lining pokes through a closed cheek")
            else:
                self.assertTrue({"Upper teeth", "Lower teeth", "Tongue"} <= visible)

    def check_mouth(self, atlas_cut):
        obj, uv, p = scan(atlas_cut)
        result = oral.prepare(obj, self.seam, .018)
        self.assertGreater(result["vertices_added"], 42)
        self.assertAlmostEqual(result["opening_mm"], 18., delta=.15)
        mesh = obj.data
        self.assertFalse(mesh.validate(verbose=True))
        self.assertFalse(any(edge.is_loose for edge in mesh.edges))
        actual = np.empty_like(uv)
        mesh.uv_layers["Atlas"].data.foreach_get("uv", actual.ravel())
        np.testing.assert_array_equal(uv, actual)
        tri = np.empty((len(mesh.polygons), 3), np.int32)
        mesh.loops.foreach_get("vertex_index", tri.ravel())
        colors = np.empty((len(mesh.vertices), 4), np.float32)
        mesh.color_attributes["Color"].data.foreach_get("color", colors.ravel())
        np.testing.assert_allclose(colors, .55)
        materials = np.empty(len(mesh.polygons), np.int32)
        mesh.polygons.foreach_get("material_index", materials)
        np.testing.assert_array_equal(materials, np.arange(len(tri)) % 2)
        keys = mesh.shape_keys.key_blocks
        basis = oral._points(keys["Basis"].data)
        np.testing.assert_array_equal(basis[:len(p)], p.astype(np.float32))
        full = oral._points(keys["jawOpen"].data)
        for amount in (.25, .5, .75, 1.):
            q = basis + amount*(full - basis)
            a,b,c = q[tri].transpose((1,0,2))
            n = np.cross(b-a, c-a)
            self.assertLess(n[:,1].max(), 0, "Triangle reversed during articulation")

        obj.shape_key_add(name="smile", from_mix=False)
        pose = basis.copy()
        pose[:, 2] += .004*np.exp(-((abs(pose[:,0])-.025)/.014)**2)
        keys["smile"].data.foreach_set("co", pose.ravel())
        oral.sync_smile(obj)
        self.assertEqual(len(obj.children), 6)
        lining = next(ch for ch in obj.children if ch.get("lip_contact"))
        ids = np.asarray(lining["lip_contact"])
        for label, target in (("Basis",basis), ("smile",pose), ("jawOpen",full)):
            rim = oral._points(lining.data.shape_keys.key_blocks[label].data)
            np.testing.assert_allclose(rim[:len(ids)], target[ids], atol=1e-7)

        lower = next(ch for ch in obj.children if ch.name.startswith("Lower teeth"))
        k = lower.data.shape_keys.key_blocks
        self.assertLess(oral._points(k["jawOpen"].data)[:,2].max(), oral._points(k["Basis"].data)[:,2].max())
        for amount in (.5, 1., 0.):
            keys["jawOpen"].value = amount
            bpy.context.view_layer.update()
            self.assertAlmostEqual(k["jawOpen"].value, amount, places=5)
            self.assertAlmostEqual(lining.data.shape_keys.key_blocks["jawOpen"].value, amount, places=5)


if __name__ == "__main__":
    unittest.main(argv=[__file__], verbosity=2)
