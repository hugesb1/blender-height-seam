# SPDX-License-Identifier: GPL-3.0-or-later
import sys
import types
import unittest
from pathlib import Path

import numpy as np

# Load the numerical package without importing Blender or stubbing its API.
pkg = types.ModuleType("hsl_algorithms")
pkg.__path__ = [str(Path(__file__).resolve().parents[1]/"height_seam")]
sys.modules[pkg.__name__] = pkg
from hsl_algorithms.surface import join, gradients
from example import CORNERS, FACES, VERTICES, example


class SurfaceTests(unittest.TestCase):
    def setUp(self):
        self.img = example()
        self.p = np.array(VERTICES,dtype=float)
        self.n = np.zeros((*FACES.shape,3))
        self.n[:,:,2] = 1
        self.sheet = join(self.img,FACES,CORNERS)

    def test_centers_preserved(self):
        self.assertEqual(self.sheet.edges,{(1,4)})
        self.assertEqual(self.sheet.pixels,4096)
        self.assertEqual(self.sheet.image.shape,self.img.shape)
        # Read all texel centers from the joined rectangle in physical order.
        start = (self.sheet.uv[0,0]*128).astype(int)
        x,y = start
        actual = self.sheet.image[y:y+64,x:x+64]
        expected = np.column_stack([self.img[16:80,8:40],self.img[88:120,16:80].T[::-1]])
        np.testing.assert_array_equal(actual,expected)
        np.testing.assert_array_equal(self.img,example())

    def test_unit_metric_and_shared_slope(self):
        g = gradients(self.p,FACES,self.n,self.sheet)
        np.testing.assert_allclose(g,np.broadcast_to([[32,0],[0,32],[0,0]],g.shape),atol=1.e-6)
        # Twice as many texels per unit on the right. The seam averages both.
        self.p[[2,5],0] *= .5
        g = gradients(self.p,FACES,self.n,self.sheet)
        np.testing.assert_allclose(g[np.isin(FACES,[1,4]),0,0],48,atol=1.e-5)
        for a,i,j,b,k,m in self.sheet.pairs:
            np.testing.assert_array_equal(g[a,[i,j]],g[b,[k,m]])
            np.testing.assert_array_equal(self.sheet.uv[a,[i,j]],self.sheet.uv[b,[k,m]])

    def test_non_matching_uv(self):
        shifted = CORNERS.copy()
        shifted[2:,:,0] += .125/128
        with self.assertRaises(ValueError):
            join(self.img,FACES,shifted)
        with self.assertRaises(ValueError):
            join(self.img,FACES,CORNERS,marked={(0,1)})

    def test_hard_edge(self):
        self.n[2:,:,2] = -1
        with self.assertRaises(ValueError):
            gradients(self.p,FACES,self.n,self.sheet)

    def test_no_space(self):
        # Both islands fit separately, but cannot share a padded rectangle.
        tight = CORNERS.copy()*128
        tight[:2] *= [2,1]
        tight[:2] -= [10,14]
        tight[2:] -= [14,0]
        tight[2:,:,1] = (tight[2:,:,1]-88)*2+70
        with self.assertRaisesRegex(ValueError,"free rectangle"):
            join(np.zeros((134,128),dtype='f'),FACES,tight/[128,134])

    def test_mirror(self):
        mirrored = CORNERS.copy()
        mirrored[2:,:,0] = 1-mirrored[2:,:,0]
        flipped = self.img.copy()
        flipped[88:120] = self.img[88:120,::-1]
        other = join(flipped,FACES,mirrored)
        np.testing.assert_array_equal(self.sheet.uv,other.uv)
        np.testing.assert_array_equal(self.sheet.image[:68,:68],other.image[:68,:68])


if __name__=='__main__':
    unittest.main()
