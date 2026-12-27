# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent numerical checks for the outside-only estimator and PNG format."""
import struct
import sys
import tempfile
import types
import unittest
import zlib
from pathlib import Path

import numpy as np

pkg = types.ModuleType('hsl_normals')
pkg.__path__ = [str(Path(__file__).resolve().parents[1]/'height_seam')]
sys.modules[pkg.__name__] = pkg
from hsl_normals.normal_field import Geometry, Surface, bake, derivatives, encode, unit
from hsl_normals.normal_fit import repair
from hsl_normals.normal_png import write_new, dimensions
from hsl_normals.surface import join, gradients
from example import CORNERS, FACES, VERTICES, example


def plane(uv=CORNERS):
    n = np.zeros((*FACES.shape,3))
    n[:,:,2] = 1
    t = np.zeros_like(n)
    sign = np.ones_like(FACES)
    points = np.array(VERTICES)
    for k,(triangle,uvw) in enumerate(zip(FACES,uv)):
        p = points[triangle]
        du,dv = np.linalg.solve(uvw[1:]-uvw[0],p[1:]-p[0])
        t[k] = unit(du)
        sign[k] = np.sign(np.cross(du,dv)[-1])
    return Geometry(FACES,uv,n,t,sign)


def shared(geometry):
    sheet = join(example(),FACES,geometry.uv)
    grad = gradients(VERTICES,FACES,geometry.n,sheet)
    return Surface(sheet.image,sheet.uv,grad[...,0],grad[...,1],.11)


def synthetic_map(layout):
    """Independent test field. A continuous slope on the two halves of a plane."""
    y,x = np.nonzero(layout.owner>=0)
    f = layout.owner[y,x]
    mesh = layout.mesh
    u = layout.uv[f]
    p = np.array(VERTICES)[mesh.faces[f]]
    ab = np.linalg.solve((u[:,1:]-u[:,:1]).transpose(0,2,1),
                         (np.stack([x+.5,y+.5],1)-u[:,0])[:,:,None])[:,:,0]
    s,t = (p[:,0]+np.einsum('ni,nij->nj',ab,p[:,1:]-p[:,:1]))[:,:2].T
    z = unit(np.stack([.5*np.sin(16*s+3*t),.38*np.cos(5*t+s),np.ones_like(t)],axis=1))
    n,tx = mesh.n[f,0],mesh.t[f,0]
    bit = np.cross(n,tx)*mesh.sign[f,0,None]
    colors = encode(np.einsum('nij,nj->ni',np.stack([tx,bit,n],1),z))
    absent = layout.owner<0
    out = np.zeros((*absent.shape,3),np.uint16)
    out[:] = [32768,32768,65535]
    out[y,x] = colors
    # Deliberately repeat inside colors into the exterior.
    for _ in range(3):
        for a,b in ((0,1),(1,0),(0,-1),(-1,0)):
            v = np.roll(absent,(a,b),axis=(0,1))
            update = absent & ~v
            out[update] = np.roll(out,(a,b),axis=(0,1))[update]
            absent[update] = False
    return out


class NormalTests(unittest.TestCase):
    def test_continuous_ramp(self):
        v,u = np.mgrid[:16,:16]
        coordinates = np.array([[4.5,7.5],[3.51,6.94],[8.49,8.52],[7.,8.]])
        du,dv = derivatives(.3*u-2.2*v+4,coordinates)
        np.testing.assert_allclose(du,.3,atol=1.e-10)
        np.testing.assert_allclose(dv,-2.2,atol=1.e-10)

    def test_flat_and_positive_y(self):
        g = plane()
        s = shared(g)
        r = g.layout((128,128),joined=s.coords)
        s.image[:] = 1.
        rgb = bake(r,s)
        np.testing.assert_array_equal(rgb,np.broadcast_to([32768,32768,65535],rgb.shape))
        s.image[:] = np.arange(128)[:,None]/128
        rgb = bake(r,s)
        # On the first island +V is +Y, and on the second +U is -Y.
        self.assertLess(rgb[44,22,1],32768)
        self.assertGreater(rgb[97,44,0],32768)
        self.assertAlmostEqual(int(rgb[44,22,1])+int(rgb[97,44,0]),65535,delta=1)

    def test_two_filters_with_known_gradient(self):
        g = plane()
        s = shared(g)
        r = g.layout((128,128),joined=s.coords)
        rgb = bake(r,s)
        old = rgb.copy()
        ix,patch,stats = repair(rgb,r,s)
        np.testing.assert_array_equal(old,rgb)
        self.assertTrue(len(ix)>0 and np.all(r.owner.ravel()[ix]<0))
        self.assertTrue((patch[:,2]>=32768).all())
        for k in ('linear','cubic'):
            self.assertGreater(stats[k+'_before'],5)
            self.assertLess(stats[k+'_after'],.05)

    def test_mirrored_and_oblique(self):
        for theta,reflect in [(0,-1),(.29,1),(.29,-1)]:
            with self.subTest(angle=theta,reflection=reflect):
                uv = CORNERS.copy()
                m = [.375,.8125]
                c,s = np.cos(theta),np.sin(theta)
                uv[2:] = .90*(uv[2:]-m) @ [[c*reflect,s*reflect],[-s,c]] + [.62,.80]
                g = plane(uv)
                layout = g.layout((256,256))
                src = synthetic_map(layout)
                ix,patch,d = repair(src,layout)
                self.assertTrue(len(ix)>0 and np.all(layout.owner.ravel()[ix]<0))
                self.assertTrue(np.isfinite(patch).all())
                for k in ('linear','cubic'):
                    self.assertLess(d[k+'_after'],.45*d[k+'_before'])

    def test_open_hard_and_pinned(self):
        g = plane()
        with self.assertRaisesRegex(ValueError,'No smooth'):
            g.layout((128,128),marked={(0,1)})
        with self.assertRaisesRegex(ValueError,'No smooth'):
            g.layout((128,128),joined=g.uv)
        g.n[2:,:,2] = -1
        with self.assertRaisesRegex(ValueError,'No smooth'):
            g.layout((128,128))
        with self.assertRaisesRegex(ValueError,'4096'):
            g.layout((4097,128))

    def test_thin_gap(self):
        uv = CORNERS.copy()
        uv[2:] = np.array([[[42,16],[74,16],[74,80]],[[42,16],[74,80],[42,80]]])/128
        r = plane(uv).layout((128,128))
        with self.assertRaisesRegex(ValueError,'No free'):
            repair(synthetic_map(r),r)

    def test_png_round_trip_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'tangent.png'
            data = np.random.default_rng(371).integers(0,65536,(70,41,3),dtype=np.uint16)
            write_new(path,data)
            self.assertEqual(dimensions(path),(41,70,16))
            with self.assertRaises(FileExistsError):
                write_new(path,65535-data)
            blocks = []
            stream = path.read_bytes()[8:]
            while stream:
                n,name = struct.unpack('>I4s',stream[:8])
                self.assertEqual(zlib.crc32(stream[4:8+n]),int.from_bytes(stream[8+n:12+n],'big'))
                if name==b'IDAT':
                    blocks.append(stream[8:8+n])
                stream = stream[12+n:]
            rows = np.frombuffer(zlib.decompress(b''.join(blocks)),dtype='u1').reshape(70,1+41*6)
            self.assertTrue(np.all(rows[:,0]==1))
            rgb = np.cumsum(rows[:,1:].reshape(70,-1,6),axis=1,dtype='u1')
            np.testing.assert_array_equal(rgb.view('>u2')[::-1],data)
            with self.assertRaises(ValueError):
                write_new(path.with_suffix('.jpg'),data)
            invalid = path.with_suffix('.bad')
            invalid.write_bytes(b'invalid')
            with self.assertRaises(ValueError):
                dimensions(invalid)


if __name__=='__main__':
    unittest.main()
