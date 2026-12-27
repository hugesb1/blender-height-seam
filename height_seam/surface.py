# SPDX-License-Identifier: GPL-3.0-or-later
"""Join one rigidly compatible pair of UV charts without resampling height."""
from collections import defaultdict
from dataclasses import dataclass

import numpy as np
from .core import _basis, _charts, _raster


@dataclass
class Sheet:
    image: np.ndarray
    uv: np.ndarray
    edges: set
    pairs: list
    max_snap: float
    pixels: int


def _match(uv, charts, borders, marks):
    groups = defaultdict(list)
    for key, sides in borders:
        if len(sides) != 2:
            continue
        a, b = sorted(sides, key=lambda s: charts[s[0]])
        ca, cb = charts[a[0]], charts[b[0]]
        if ca == cb:
            continue
        x, u, n, la = _basis(uv, a)
        y, v, m, lb = _basis(uv, b)
        if abs(la-lb) >= .0005 or min(abs(u)) > 1e-7 or min(abs(v)) > 1e-7:
            continue
        if any(abs(p @ z - round(p @ z)) >= .0005 for p,z in ((x,n),(y,m))):
            continue
        # Same directed edge, opposite inward normals. Allow reflected UVs.
        R = np.rint(np.outer(u, v) - np.outer(n, m)).astype(int)
        t = np.rint(x - R @ y).astype(int)
        aa, bb = (uv[f, [i,j]] for f,i,j in (a,b))
        if np.max(abs(aa - (bb @ R.T + t))) < .0005:
            groups[(ca, cb, tuple(R.flat), tuple(t))].append((key,a,b))
    if marks is not None:
        chosen = {tuple(sorted(e)) for e in marks}
        groups = {g:rows for g,rows in groups.items() if any(r[0] in chosen for r in rows)}
    if len(groups) != 1:
        raise ValueError("Need one pixel-aligned chart pair. Mark one target edge if there are several. "
                         "需要一组像素对齐的岛边。若有多组，请只标记目标边并勾选标记筛选")
    (a,b,R,t), pairs = next(iter(groups.items()))
    return a,b,np.reshape(R,(2,2)),np.array(t),pairs


def _place(uv, charts, selected, size):
    """Keep other islands fixed. Fit a padded rectangle into a free gap."""
    lower = np.floor(uv[selected].min(axis=(0,1))).astype(int)-2
    upper = np.ceil(uv[selected].max(axis=(0,1))).astype(int)+2
    extent = upper-lower
    obstacles = []
    others = np.unique(charts[~selected])
    if others.size > 512:
        raise ValueError("Surface mode supports up to 512 other charts")
    for c in others:
        other = uv[charts==c]
        obstacles.append((np.floor(other.min(axis=(0,1))).astype(int)-2,
                          np.ceil(other.max(axis=(0,1))).astype(int)+2))
    # For each possible left wall, jump above any intersecting obstacle.
    for x in sorted({0, *(int(hi[0]) for _,hi in obstacles)}):
        if x + extent[0] > size[0]:
            continue
        y = 0
        for lo,hi in sorted(obstacles, key=lambda b: b[0][1]):
            if (x < hi[0] and x+extent[0] > lo[0] and
                    y < hi[1] and y+extent[1] > lo[1]):
                y = int(hi[1])
        if y + extent[1] <= size[1]:
            return np.array([x,y])-lower
    raise ValueError("No free rectangle for the joined charts and their gutters. "
                     "原尺寸内没有足够空间排放合并后的两座岛及留边")


def _copy_sheet(src, owner, steps):
    """Transfer centers exactly. Copy two rings of original padding at free sides."""
    h,w = src.shape
    out = src.copy()
    free = np.ones(src.shape, dtype=bool)
    count = 0
    for depth in range(3):
        for chart,R,t in steps:
            mask = owner == chart
            for _ in range(depth):
                grown = mask.copy()
                grown[1:] |= mask[:-1]
                grown[:-1] |= mask[1:]
                mask = grown.copy()
                mask[:,1:] |= grown[:,:-1]
                mask[:,:-1] |= grown[:,1:]
            # A center (i + .5) reflected through zero maps to index -i-1.
            off = t + (R.sum(axis=1)-1)//2
            for start in range(0,h,128):
                y,x = np.nonzero(mask[start:start+128])
                y += start
                i = R[0,0]*x + R[0,1]*y + off[0]
                j = R[1,0]*x + R[1,1]*y + off[1]
                if (i<0).any() or (i>=w).any() or (j<0).any() or (j>=h).any():
                    raise ValueError("Joined UVs exceed the image")
                keep = free[j,i]
                if not depth:
                    if not keep.all():
                        raise ValueError("Joined charts overlap")
                    count += len(x)
                out[j[keep],i[keep]] = src[y[keep],x[keep]]
                free[j,i] = False
    return out, count


def join(source, faces, triangle_uv, marked=None):
    """Return a detached scalar image and matching per-corner UVs."""
    src = np.asarray(source,dtype=np.float32)
    faces = np.asarray(faces,dtype=np.int64)
    size = np.array(src.shape[::-1])
    uv = np.asarray(triangle_uv,dtype=np.float64)*size
    if (not len(faces) or not np.isfinite(uv).all() or not np.isfinite(src).all()
            or uv.min() < -1e-6 or (uv-size).max() > 1e-6):
        raise ValueError("Expected a finite 0–1 UV layout and finite height values")
    charts, borders = _charts(faces,uv)
    owner = _raster(uv, charts, *src.shape)
    a,b,R,t,rows = _match(uv,charts,borders,marked)
    selected = (charts==a) | (charts==b)
    sheet = uv.copy()
    sheet[charts==b] = uv[charts==b] @ R.T + t
    shift = _place(sheet,charts,selected,size)
    sheet[selected] += shift
    # Canonicalize small float noise only at the paired vertex/UV keys.
    snaps = {}
    pairs = []
    for key,(f,i,j),(g,k,m) in rows:
        pairs.append((f,i,j,g,k,m))
        for r,s in ((i,k),(j,m)):
            snaps[(int(faces[f,r]), *uv[f,r])] = sheet[g,s].copy()
    original = sheet.copy()
    for f in np.flatnonzero(charts==a):
        for i,v in enumerate(faces[f]):
            pos = snaps.get((int(v),*uv[f,i]))
            if pos is not None:
                sheet[f,i] = pos
    snap = float(np.max(abs(sheet-original)))
    if snap >= .0005:
        raise ValueError("UV matching tolerance exceeded")
    final = np.asarray(sheet/size,dtype=np.float32)
    final[~selected] = triangle_uv[~selected]
    for f,i,j,g,k,m in pairs:
        if not np.array_equal(final[f,[i,j]], final[g,[k,m]]):
            raise ValueError("Shared UV mismatch")
    # Verify that snapping did not flip or collapse a triangle.
    def area(x):
        return np.linalg.det(x[:,1:]-x[:,:1])
    if np.any(area(final)*area(original)<=0):
        raise ValueError("Joined layout would invert or collapse a triangle")
    steps = ((a,np.eye(2,dtype=int),shift),(b,R,t+shift))
    image,count = _copy_sheet(src,owner,steps)
    return Sheet(image,final,{key for key,_,_ in rows},pairs,snap,count)


def gradients(vertices, faces, corner_normals, sheet):
    """Angle-weighted gradients of the two texel coordinates in local space."""
    faces = np.asarray(faces,dtype=np.int64)
    normals = np.asarray(corner_normals,dtype=np.float64)
    if normals.shape != (*faces.shape,3) or not np.isfinite(normals).all():
        raise ValueError("Invalid corner normals")
    for f,i,j,g,k,m in sheet.pairs:
        if not np.array_equal(normals[f,[i,j]],normals[g,[k,m]]):
            raise ValueError("Normals differ across target edge. Check smoothing and split normals. "
                             "目标边法线不连续，请先检查平滑和分裂法线")
    p = np.asarray(vertices,dtype=np.float64)[faces]
    t = sheet.uv.astype(np.float64)*np.array(sheet.image.shape[::-1])
    # Split normals stay separate. At a joined vertex only equal inputs share.
    keys = np.concatenate((faces[:,:,None], sheet.uv, normals),axis=2)
    _, group = np.unique(keys.reshape(-1,6),axis=0,return_inverse=True)
    group = group.reshape(faces.shape)
    total = np.zeros((group.max()+1,3,2))
    weight = np.zeros(len(total))
    for k in range(3):
        other = [(k+1)%3,(k+2)%3]
        edges = p[:,other]-p[:,k:k+1]
        dt = t[:,other]-t[:,k:k+1]
        normal = normals[:,k]
        a,b = edges[:,0],edges[:,1]
        cross = np.cross(a,b)
        length = np.linalg.norm(cross,axis=1)
        if np.any(abs(np.sum(cross*normal,axis=1)) <= 1e-6*length):
            raise ValueError("Degenerate triangle or unstable vertex tangent plane")
        angles = np.arctan2(length,np.sum(a*b,axis=1))
        system = np.concatenate((edges,normal[:,None,:]),axis=1)
        rhs = np.concatenate((dt,np.zeros((len(faces),1,2))),axis=1)
        grad = np.linalg.solve(system,rhs)
        np.add.at(total,group[:,k],grad*angles[:,None,None])
        np.add.at(weight,group[:,k],angles)
    vectors = np.asarray(total/weight[:,None,None],dtype=np.float32)[group]
    if not np.isfinite(vectors).all():
        raise ValueError("Non-finite surface gradient")
    return vectors
