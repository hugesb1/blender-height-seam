# SPDX-License-Identifier: GPL-3.0-or-later
"""Small, offline height-gutter solver. UVs use Blender's bottom-left origin.

The returned patch contains only exterior texels. All donors come from the
immutable source. No texture sampling is chained through a newly written value.
"""
from collections import defaultdict
from dataclasses import dataclass
import math

import numpy as np


@dataclass
class Patch:
    index: np.ndarray
    ring: np.ndarray
    value: np.ndarray
    shape: tuple
    stats: dict

    def apply(self, source, mode="BOTH"):
        source = np.asarray(source, dtype=np.float32)
        if source.shape != self.shape:
            raise ValueError("Height dimensions changed")
        if mode not in {"ORIGINAL", "FIRST", "SECOND", "BOTH"}:
            raise ValueError("Unknown padding mode")
        out = np.array(source, copy=True, order="C")
        if mode == "BOTH":
            out.flat[self.index] = self.value
        elif mode != "ORIGINAL":
            which = self.ring == (1 if mode == "FIRST" else 2)
            out.flat[self.index[which]] = self.value[which]
        return out


def _charts(faces, uv):
    """Match actual mesh vertices, including UV splits without seam flags."""
    table = defaultdict(list)
    parent = list(range(len(faces)))

    def find(a):
        while a != parent[a]:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for t, face in enumerate(faces):
        for i in range(3):
            j = (i + 1) % 3
            a, b = int(face[i]), int(face[j])
            if a == b:
                raise ValueError("Degenerate mesh triangle")
            table[(min(a,b), max(a,b))].append((t, i if a < b else j, j if a < b else i))
    borders = []
    for key, sides in table.items():
        if len(sides) == 2:
            (a, i, j), (b, k, m) = sides
            if np.max(np.abs(uv[a, [i,j]] - uv[b, [k,m]])) < 1e-5:
                parent[find(a)] = find(b)
                continue
        borders.append((key, sides))
    return np.array([find(i) for i in range(len(faces))], dtype=np.int32), borders


def _raster(uv, chart, h, w, *, face_ids=False):
    """Covered centers own either a chart or a triangle. Keep edges occupied."""
    owner = np.full((h, w), -1, np.int32)
    inside = np.zeros((h, w), bool)
    for fi, (tri, number) in enumerate(zip(uv, chart)):
        a, b, c = tri
        bx, by = b-a
        cx, cy = c-a
        det = bx*cy-by*cx
        if abs(det) < 1.e-10:
            raise ValueError("Degenerate UV triangle. Unwrap all faces first")
        x, y = np.maximum(0, np.ceil(tri.min(0)-0.500001).astype(int))
        x1, y1 = np.minimum([w,h], np.floor(tri.max(0)+0.500001).astype(int))
        if x1 <= x or y1 <= y:
            continue
        dx = np.arange(x, x1, dtype=np.float64) + 0.5 - a[0]
        for y0 in range(y, y1, 64):
            end = min(y0+64, y1)
            dy = np.arange(y0, end, dtype=np.float64)[:,None] + 0.5 - a[1]
            p = (dx*cy-dy*cx)/det
            q = (dy*bx-dx*by)/det
            margin = np.minimum(np.minimum(p, q), 1-p-q)
            cover = margin >= -1.e-8
            solid = margin > 1.e-8
            v = owner[y0:end, x:x1]
            used = inside[y0:end, x:x1]
            previous = chart[v] if face_ids else v
            if np.any(cover & (v != -1) & (previous != number)) or np.any(used & solid):
                raise ValueError("Overlapping UVs detected at pixel centers. Use non-overlapping islands")
            v[cover] = fi if face_ids else number
            used |= solid
    return owner


def _basis(uv, side):
    tri, i, j = side
    a, b, c = uv[tri, [i,j,3-i-j]]
    tangent = b-a
    length = math.hypot(*tangent)
    tangent /= length
    normal = np.array([-tangent[1], tangent[0]])
    if (c-a) @ normal < 0:
        normal *= -1
    return a, tangent, normal, length


def _band(edge, h, w):
    """Enumerate a narrow one-sided strip even for a diagonal, in O(length)."""
    a, t, n, length = edge
    major = int(abs(t[1]) > abs(t[0]))
    minor = 1-major
    lo, hi = sorted((a[major], a[major] + length*t[major]))
    for k in range(max(0, math.floor(lo)-2), min((w,h)[major], math.ceil(hi)+2)):
        mid = a[minor]+(k+0.5-a[major])*t[minor]/t[major]
        for l in range(math.floor(mid)-3, math.floor(mid)+4):
            x, y = (l, k) if major else (k, l)
            if not (0 <= x < w and 0 <= y < h):
                continue
            u, v = x+0.5-a[0], y+0.5-a[1]
            distance = -(u*n[0]+v*n[1])
            along = u*t[0]+v*t[1]
            if 1.e-7 < distance <= 2 and -1.e-7 <= along <= length+1.e-7:
                yield x, y, along/length, distance


def _donor(height, owner, chart, pos, exact):
    x, y = pos-0.5
    h, w = height.shape
    ix, iy = round(x), round(y)
    if max(abs(x-ix), abs(y-iy)) < 0.0005:
        if 0 <= ix < w and 0 <= iy < h and owner[iy, ix] == chart:
            return float(height[iy, ix])
        return None
    if exact:
        return None
    ix, iy = math.floor(x), math.floor(y)
    value = 0.0
    for j in (iy, iy+1):
        for i in (ix, ix+1):
            weight = (1-abs(x-i))*(1-abs(y-j))
            if weight < 1.e-8:
                continue
            if not (0 <= i < w and 0 <= j < h and owner[j, i] == chart):
                return None
            value += weight*float(height[j,i])
    return value


def solve(source, faces, triangle_uv, *, marked=None, exact=True):
    """Return a sparse two-ring patch for a single 0–1 tile.

    faces: mesh vertex IDs (T,3). triangle_uv: normalized UV at each corner
    (T,3,2). marked: optional set of pairs of mesh vertex IDs, not UV indices.
    Approximate mode assumes locally similar UV parameterizations.
    """
    a = np.asarray(source, dtype=np.float32)
    ids = np.asarray(faces, dtype=np.int64)
    uv = np.asarray(triangle_uv, dtype=np.float64)
    if a.ndim != 2 or not a.size or not np.isfinite(a).all():
        raise ValueError("A finite scalar height map is required")
    if not len(ids) or ids.shape != (len(ids),3) or uv.shape != (len(ids),3,2):
        raise ValueError("No usable triangulated UV surface")
    if not np.isfinite(uv).all() or uv.min() < -1e-7 or uv.max() > 1+1e-7:
        raise ValueError("Only a single 0-1 UV tile is supported")
    h, w = a.shape
    uv = uv*np.array([w,h])
    chart, borders = _charts(ids, uv)
    owner = _raster(uv, chart, h, w)
    if marked is not None:
        marked = {tuple(sorted(e)) for e in marked}
    stats = dict(pairs=0, eligible=0, unmatched=0, skipped=0, conflicts=0,
                 unsafe_donors=0, first=0, second=0, changed_first=0, changed_second=0)
    candidates = {}
    excluded = set()
    for key, sides in borders:
        pair = len(sides) == 2
        stats["pairs" if pair else "unmatched"] += 1
        bases = [_basis(uv, side) for side in sides]
        usable = pair and (marked is None or key in marked)
        if usable:
            ratio = bases[0][3]/bases[1][3]
            if exact:
                usable = abs(bases[0][3]-bases[1][3]) < 0.0005
                for origin, t, n, length in bases:
                    usable &= (np.max(np.abs(origin*n - np.rint(origin*n))) < 0.0005
                               and min(abs(t)) < 1.e-7)
            else:
                usable = 0.8 <= ratio <= 1.25
        if pair:
            stats["eligible" if usable else "skipped"] += 1
        for i, side in enumerate(sides):
            if usable:
                b, t, n, length = bases[1-i]
                scale = length/bases[i][3]
                neighbor = chart[sides[1-i][0]]
            for x,y,f,depth in _band(bases[i], h, w):
                if owner[y,x] != -1:
                    continue
                index = y*w+x
                if not usable:
                    excluded.add(index)
                    continue
                pos = b+t*(length*f)+n*(depth*scale)
                v = _donor(a, owner, neighbor, pos, exact)
                if v is None:
                    stats["unsafe_donors"] += 1
                    excluded.add(index)
                    continue
                ring = 1 if depth <= 1 else 2
                if index in candidates:
                    old = candidates[index]
                    if old[0] != ring or old[2] != chart[side[0]] or max(abs(old[3]-pos)) > 0.001:
                        excluded.add(index)
                else:
                    candidates[index] = (ring, v, chart[side[0]], pos)
    stats["conflicts"] = len(excluded.intersection(candidates))
    idx = np.array(sorted(candidates.keys()-excluded), dtype=np.intp)
    ring = np.array([candidates[k][0] for k in idx], dtype=np.uint8)
    value = np.array([candidates[k][1] for k in idx], dtype=np.float32)
    assert np.all(owner.flat[idx] == -1)
    for j, name in enumerate(["first","second"], 1):
        stats[name] = int(np.count_nonzero(ring==j))
        stats["changed_"+name] = int(np.count_nonzero((ring==j) & (a.flat[idx] != value)))
    return Patch(idx, ring, value, a.shape, stats)
