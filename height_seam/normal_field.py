# SPDX-License-Identifier: GPL-3.0-or-later
"""Evaluate the shared-gradient surface on the *original* split UVs.

Array origin is lower left. Vectors and frames are in object space. No scene,
renderer, temporary EXR, SciPy, or implicit color transform is involved.
"""
from dataclasses import dataclass
import numpy as np

from .core import _charts, _raster


def unit(x):
    return x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1.e-14)


def dot(a, b):
    return np.sum(a*b, axis=-1, keepdims=True)


def angle(a, b):
    return np.degrees(np.arctan2(np.linalg.norm(np.cross(a,b),axis=-1),
                                 np.sum(a*b,axis=-1)))


def encode(v):
    return np.rint(np.clip(v*.5+.5, 0., 1.)*65535.).astype(np.uint16)


def cubic(t):
    """Four uniform cubic B-spline weights at the fractional texel position t."""
    return np.stack([(1-t)**3, 4-6*t*t+3*t**3, 1+3*t+3*t*t-3*t**3, t**3], -1)/6


def derivative_weights(t):
    # Pad the 4-tap stencils to six positions to cross a cell boundary safely.
    out = np.zeros((len(t),6))
    for direction in (-1,1):
        u = t + direction/16
        carry = np.floor(u).astype(int)
        out[np.arange(len(t))[:,None], 1+carry[:,None]+np.arange(4)] += (
            8*direction*cubic(u-carry))
    return out


def derivatives(image, st):
    """Same difference of two Cubic samples per axis as the live node group."""
    h,w = image.shape
    v = st-.5
    base = np.floor(v).astype(int)
    x,y = (v-base).T
    a,b = cubic(x),cubic(y)
    da,db = derivative_weights(x),derivative_weights(y)
    u = np.clip(base[:,0,None]+np.arange(-2,4),0,w-1)
    v = np.clip(base[:,1,None]+np.arange(-2,4),0,h-1)
    samples = image[v[:,:,None],u[:,None,:]]
    return (np.einsum('ij,ijk,ik->i',b,samples[:,1:5,:],da),
            np.einsum('ij,ijk,ik->i',db,samples[:,:,1:5],a))


@dataclass
class Surface:
    image: np.ndarray       # shared scalar atlas
    coords: np.ndarray      # triangle x corner x 2, in normalized joined UV
    grad_u: np.ndarray      # object-space derivative of the U texel coordinate
    grad_v: np.ndarray
    distance: float

    def evaluate(self, f, weights, normal):
        def interp(attr):
            return np.einsum('ni,nij->nj', weights, attr[f])
        uv = interp(self.coords)*np.array(self.image.shape[::-1])
        du,dv = derivatives(self.image, uv)
        g = interp(self.grad_u)*du[:,None] + interp(self.grad_v)*dv[:,None]
        n = unit(normal)
        return unit(n-self.distance*(g-dot(g,n)*n))


@dataclass
class Geometry:
    faces: np.ndarray      # vertex IDs, not indices into the UV array
    uv: np.ndarray         # per triangle corner, original normalized UVs
    n: np.ndarray          # per-corner split normals
    t: np.ndarray          # per-corner MikkTSpace tangents
    sign: np.ndarray       # handedness of the bitangent

    def layout(self, shape, marked=None, joined=None):
        h,w = shape
        if not (1 <= h <= 4096 and 1 <= w <= 4096):
            raise ValueError("Normal maps require 1–4096 pixels per axis")
        dim = self.faces.shape
        if not len(self.faces) or dim[1:] != (3,) or self.uv.shape != (*dim,2):
            raise ValueError("No valid triangle UVs")
        if (self.n.shape != (*dim,3) or self.t.shape != self.n.shape
                or self.sign.shape != dim or not np.all(np.abs(self.sign)==1)
                or not all(np.isfinite(x).all() for x in (self.uv,self.n,self.t))):
            raise ValueError("Invalid tangent frame")
        if (self.uv.min() < -1.e-7 or self.uv.max() > 1+1.e-7
                or np.any(self.sign != self.sign[:,:1])):
            raise ValueError("Use one 0–1 tile and consistent tangent handedness per triangle")
        if np.min(np.linalg.norm(np.cross(self.n,self.t),axis=-1)) < .99:
            raise ValueError("Degenerate tangents. Check normals and UVs")
        uv = self.uv.astype(float)*[w,h]
        charts, borders = _charts(self.faces,uv)
        selected = {tuple(sorted(e)) for e in marked} if marked is not None else None
        pairs, blocked = [], []
        stats = dict(hard=0, unpaired=0, unselected=0)
        for key, sides in borders:
            if len(sides)!=2:
                stats['unpaired'] += 1
            elif selected is not None and key not in selected:
                stats['unselected'] += 1
            else:
                (a,i,j),(b,k,l) = sides
                if joined is not None and not np.array_equal(joined[a,[i,j]],joined[b,[k,l]]):
                    stats["unselected"] += 1
                elif np.max(abs(self.n[a,[i,j]]-self.n[b,[k,l]])) <= 1.e-5:
                    pairs.append(sides)
                    continue
                else:
                    stats['hard'] += 1
            # An open outline has no second surface to protect. A nearby cut
            # on its own chart can use its corner padding, but no other chart can.
            blocked.extend((*side, len(sides)==1) for side in sides)
        if not pairs:
            raise ValueError("No smooth matched UV cuts. Check seam marks and split normals. "
                             "未找到平滑共边，请检查分裂法线和缝合边标记")
        return Layout(self,uv,charts,np.asarray(pairs),blocked,
                      _raster(uv,charts,h,w,face_ids=True),stats)


@dataclass
class Layout:
    mesh: Geometry
    uv: np.ndarray
    charts: np.ndarray
    pairs: np.ndarray
    blocked: list
    owner: np.ndarray
    stats: dict


def _dilate(image, occupied, radius):
    """Seed unoccupied samples only. Work on strips to bound temporary storage."""
    h,w = occupied.shape
    for _ in range(radius):
        grown = occupied.copy()
        for dx,dy in ((1,0),(-1,0),(0,1),(0,-1),(1,1),(1,-1),(-1,1),(-1,-1)):
            x, stop = max(0,-dx), w-max(0,dx)
            for start in range(max(0,-dy),h-max(0,dy),128):
                end = min(start+128, h-max(0,dy))
                hit = occupied[start+dy:end+dy,x+dx:stop+dx] & ~grown[start:end,x:stop]
                if not hit.any():
                    continue
                j,i = np.nonzero(hit)
                i += x
                j += start
                image[j,i] = image[j+dy,i+dx]
                grown[j,i] = True
        occupied = grown


def bake(layout, surface, padding=8):
    """Rasterize analytic height derivatives and solve TBN * v = desired normal.

    UV derivatives on the shared sheet define the surface. Original UVs and
    their split tangent frames define how to encode that surface for transport.
    """
    if not np.isfinite(surface.distance) or not 0 <= surface.distance:
        raise ValueError("Use a finite non-negative distance")
    mesh, uv, owner = layout.mesh, layout.uv, layout.owner
    h,w = owner.shape
    inv = np.linalg.inv(uv[:,1:]-uv[:,:1])
    out = np.empty((h,w,3),np.uint16)
    out[:] = [32768,32768,65535]
    for start in range(0,h,48):
        y,x = np.nonzero(owner[start:start+48]>=0)
        y += start
        for k in range(0,len(y),16384):
            i,j = x[k:k+16384],y[k:k+16384]
            f = owner[j,i]
            delta = np.stack((i+.5,j+.5),axis=1)-uv[f,0]
            ab = np.einsum('ni,nij->nj',delta,inv[f])
            weight = np.column_stack((1-ab.sum(axis=1),ab))
            n = unit(np.einsum('ni,nij->nj',weight,mesh.n[f]))
            t = np.einsum('ni,nij->nj',weight,mesh.t[f])
            goal = surface.evaluate(f,weight,n)
            # Interpolated tangents need not be unit or perpendicular to n.
            d = dot(t,n)
            det = dot(t,t)-d*d
            if (det < 1.e-7).any() or not np.isfinite(goal).all():
                raise ValueError("Unstable basis. Inspect UVs and smoothing")
            z = dot(goal,n)
            a = (dot(goal,t)-d*z)/det
            b = dot(goal,np.cross(n,t))*mesh.sign[f,:1]/det
            local = unit(np.concatenate((a,b,z-d*a),axis=1))
            if np.any(local[:,2]<0):
                raise ValueError("Normal faces below tangent plane. Lower distance or refine mesh")
            out[j,i] = encode(local)
    _dilate(out,owner>=0,padding)
    return out
