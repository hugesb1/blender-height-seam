# SPDX-License-Identifier: GPL-3.0-or-later
"""Fit previously uncovered texels for two reconstruction filters.

No dependency on model-specific coordinates. Each row of a constraint compares
the two encodings of the *same* point along a mesh edge. Work on sparse
stencils in bounded batches, never on a dense image-sized Jacobian.
"""
import numpy as np

from .normal_field import angle, cubic, dot, encode, unit


def _length(uv, sides):
    f,i,j = sides.T
    return np.linalg.norm(uv[f,i]-uv[f,j],axis=1)


def _groups(length, limit=1200):
    start = 0
    running = 0
    for i, size in enumerate(length):
        if running and running+size > limit:
            yield slice(start,i)
            running = 0
            start = i
        running += size
    if running:
        yield slice(start,len(length))


def _samples(length, rate, shift):
    count = np.maximum(3, np.ceil(length*rate).astype(int))
    rows = np.repeat(np.arange(len(length)),count)
    offset = np.arange(len(rows))-np.repeat(np.cumsum(count)-count,count)
    return rows, ((offset+shift)/count[rows])[:,None]


def _stencil(uv, shape):
    h,w = shape
    base = np.floor(uv-.5).astype(int)
    x,y = (uv-.5-base).T
    i,j = (base[:,:,None]+np.arange(-1,3)).transpose(1,0,2)
    keys = (np.clip(j,0,h-1)[:,:,None]*w+np.clip(i,0,w-1)[:,None,:])
    cubic_w = cubic(y)[:,:,None]*cubic(x)[:,None,:]
    linear_w = np.column_stack(((1-y)*(1-x), (1-y)*x, y*(1-x), y*x))
    return keys.reshape(-1,16),cubic_w.reshape(-1,16),linear_w


def _eligible(layout, length):
    """Reserve ambiguous taps for neither island, including unselected edges."""
    uv, owner, pairs = layout.uv, layout.owner, layout.pairs
    blocked = np.asarray(layout.blocked,dtype=int).reshape(-1,4)
    sides = np.concatenate([pairs[:,0],pairs[:,1],blocked[:,:3]])
    available = np.concatenate([np.ones(2*len(length),bool),blocked[:,3].astype(bool)])
    span = _length(uv,sides)
    if span.sum() > 400000:
        raise ValueError("Too much UV perimeter. Split this texture set into smaller tiles")
    # A density-independent ownership pass. Newly written texels are never donors.
    ids,labels,requested = [],[],[]
    for batch in _groups(span,4096):
        r,s = _samples(span[batch],2,.5)
        where = r+batch.start
        f,i,j = sides[where].T
        p = uv[f,i]*(1-s)+uv[f,j]*s
        keys = _stencil(p,owner.shape)[0]
        chart = np.where(available[where],layout.charts[f],-1)
        # Blocked includes the mesh outline, hard edges and unselected UV cuts.
        rows,col = np.nonzero(owner.ravel()[keys]<0)
        active = where[rows] < 2*len(length)
        pick = rows[active]
        cand = keys[pick,col[active]]
        # Do not optimize samples *behind* an endpoint where the only available
        # pixels actually belong to a perpendicular outline.
        u,v = cand % owner.shape[1]+.5,cand // owner.shape[1]+.5
        a = uv[f,i]
        edge = uv[f,j]-a
        third = uv[f,3-i-j]-a
        inside = edge[:,0]*third[:,1]-edge[:,1]*third[:,0]
        side = (v-a[pick,1])*edge[pick,0]-(u-a[pick,0])*edge[pick,1]
        requested.append(np.unique(cand[inside[pick]*side < 0]).astype(np.int32))
        values = np.unique(np.stack((keys[rows,col],chart[rows]),axis=1),axis=0)
        ids.append(values[:,0].astype(np.int32))
        labels.append(values[:,1].astype(np.int32))
    ids,labels = np.concatenate(ids),np.concatenate(labels)
    unique, index = np.unique(ids,return_inverse=True)
    index = index.ravel()
    claimed = np.full(len(unique),-1,np.int32)
    np.maximum.at(claimed,index,labels)
    conflict = np.zeros(len(unique),bool)
    conflict[index[labels!=claimed[index]]] = True
    free = (claimed>=0)&~conflict
    layout.stats['conflicts'] = int(conflict.sum())
    return np.intersect1d(unique[free],np.concatenate(requested))


def _mv(m,v):
    return np.einsum('nij,nj->ni',m,v)


class _Side:
    def __init__(self, frame, ids, weight):
        self.frame, self.ids, self.weight = frame,ids,weight

    def gather(self, p):
        return np.einsum('nij,ni->nj',p[self.ids],self.weight)

    def evaluate(self, p):
        return unit(_mv(self.frame,self.gather(p)))

    def linearize(self, p):
        raw = _mv(self.frame,self.gather(p))
        length = np.maximum(1.e-6,np.linalg.norm(raw,axis=1,keepdims=True))
        a = raw/length
        self.d = ((np.eye(3)-a[:,:,None]*a[:,None,:]) @ self.frame)/length[:,:,None]
        return a

    def push(self, v):
        return _mv(self.d,self.gather(v))

    def pull(self, b, n):
        g = np.einsum('nji,nj->ni',self.d,b)
        return np.column_stack([np.bincount(self.ids.ravel(),
                              (self.weight*z[:,None]).ravel(),minlength=n) for z in g.T])


def _filters(layout, pairs, length, shape, reference, rate, shift):
    rows,s = _samples(length,rate,shift)
    pieces = []
    for side in (0,1):
        f,i,j = pairs[rows,side].T
        def lerp(a):
            return a[f,i]*(1-s)+a[f,j]*s
        uv = lerp(layout.uv)
        n,t = lerp(layout.mesh.n),lerp(layout.mesh.t)
        sign = layout.mesh.sign[f,i,None]
        def basis(z):
            return np.stack([t, np.cross(z,t)*sign, z], axis=-1)
        if np.min(np.linalg.norm(np.cross(n,t),axis=1)) < .1:
            raise ValueError("Unstable interpolated tangent basis. Check the selected edges")
        target = None
        if reference is not None:
            weights = np.zeros((len(s),3))
            weights[np.arange(len(s)),i] = 1-s.ravel()
            weights[np.arange(len(s)),j] = s.ravel()
            target = reference.evaluate(f,weights,n)
        pieces.append((*_stencil(uv,shape),basis(n),basis(unit(n)),target))
    keys, ix = np.unique(np.stack([q[0] for q in pieces]),return_inverse=True)
    ix = ix.reshape(2,len(s),16)
    linear, smooth = [],[]
    for ids,(_,cw,lw,raw,normalized,_) in zip(ix,pieces):
        linear.append(_Side(raw,ids[:,[5,6,9,10]],lw))
        smooth.append(_Side(normalized,ids,cw))
    goal = unit(pieces[0][-1]+pieces[1][-1]) if reference is not None else None
    return keys, (linear,smooth),goal


def _cg(operator, rhs, iterations=16):
    """Matrix-free conjugate gradient with damping supplied by the caller."""
    x = np.zeros_like(rhs)
    r = rhs.copy()
    d = r.copy()
    rr = float(np.sum(r*r))
    cutoff = max(1.e-20,rr*1.e-8)
    for _ in range(iterations):
        if rr <= cutoff:
            break
        u = operator(d)
        alpha = rr/max(1.e-25,float(np.sum(d*u)))
        x += alpha*d
        r -= alpha*u
        rr_next = float(np.sum(r*r))
        d = r+(rr_next/rr)*d
        rr = rr_next
    return x


def _fit(original, free, filters, goal):
    """Damped Gauss-Newton on unit vectors, with all covered centers locked."""
    l2 = 1.e-5
    p = original.copy()
    ext = free[:,None]
    if not free.any():
        return p
    p[free] = unit(p[free])
    bad = free & (p[:,2]<.001)
    p[bad] = [0,0,1]
    base = p.copy()
    targets = [goal if goal is not None else unit(a.evaluate(p)+b.evaluate(p))
               for a,b in filters]

    def energy(v):
        result = l2*np.sum((v-base)**2)
        for (a,b),ref in zip(filters,targets):
            x,y = a.evaluate(v),b.evaluate(v)
            result += np.sum((x-y)**2)+anchor*np.sum((x+y-2*ref)**2)
        return result

    def project(v):
        return (v-p*dot(p,v))*ext

    def back(a,b,x,y):
        diff = x-y
        same = anchor*(x+y)
        return a.pull(diff+same,len(p))+b.pull(same-diff,len(p))

    for it in range(5):
        # Approach the desired slope first, then favor agreement without
        # allowing a large drift from that solution on the last refinements.
        anchor = (.045 if goal is not None else .008)*[1.,1.,.5,.12,.04][it]
        damping = .001*.18**it
        grad = l2*(p-base)
        for (a,b),ref in zip(filters,targets):
            grad += back(a,b,a.linearize(p)-ref,b.linearize(p)-ref)

        def normal_eq(v):
            v = project(v)
            acc = (l2+damping)*v
            for a,b in filters:
                acc += back(a,b,a.push(v),b.push(v))
            return project(acc)

        delta = _cg(normal_eq,-project(grad))
        old = energy(p)
        for step in (1.,.5,.25,.125,.0625):
            trial = p.copy()
            moved = trial[free]+step*delta[free]
            moved[:,2] = np.maximum(moved[:,2],.001)
            trial[free] = unit(moved)
            if energy(trial) < old-1.e-14:
                p = trial
                break
        else:
            break
    return p


def _angles(p, filters):
    return np.stack([angle(a.evaluate(p),b.evaluate(p)) for a,b in filters])


def repair(rgb, layout, reference=None):
    """Return an exterior-only, quantized patch and independent edge estimates.

    rgb is RGB16 (OpenGL +Y) in bottom-up row order. A validation grid with a
    different density and phase screens the final patch for regressions.
    """
    if rgb.dtype != np.uint16 or rgb.shape != (*layout.owner.shape,3):
        raise ValueError("Expected RGB16 matching the UV raster")
    pairs = layout.pairs
    length = np.maximum(*[_length(layout.uv,pairs[:,k]) for k in (0,1)])
    writable = _eligible(layout,length)
    if not len(writable):
        raise ValueError("No free exterior samples. Increase UV island spacing")
    flat = rgb.reshape(-1,3)
    ids, colors = [],[]
    stats = dict(layout.stats, edges=len(pairs), rejected=0)
    for batch in _groups(length):
        args = (layout,pairs[batch],length[batch],rgb.shape[:2])
        keys, filters, goal = _filters(*args,reference,3,.5)
        movable = np.isin(keys,writable,assume_unique=True,kind='sort')
        source = flat[keys].astype(float)/32767.5-1
        solved = _fit(source,movable,filters,goal)
        new = encode(solved)
        chosen = movable & np.any(new!=flat[keys],axis=1)
        ids.append(keys[chosen])
        colors.append(new[chosen])
    # The same gutter can be reached at group boundaries. Reconcile in vector
    # space, then validate the *final quantized* result at unseen positions.
    index = np.concatenate(ids)
    unique, inv = np.unique(index,return_inverse=True)
    values = np.concatenate(colors)
    sums = np.zeros((len(unique),3))
    np.add.at(sums,inv.ravel(),values.astype(float)-32767.5)
    patch = encode(unit(sums))
    if np.any(layout.owner.ravel()[unique]>=0):
        raise RuntimeError("Would overwrite an interior texel")
    before,after = [],[]
    for batch in _groups(length):
        args = (layout,pairs[batch],length[batch],rgb.shape[:2])
        keys, filters,_ = _filters(*args,None,4,.307)
        pix = flat[keys].astype(float)/32767.5-1
        before.append(_angles(pix,filters))
        _,i,j = np.intersect1d(keys,unique,assume_unique=True,return_indices=True)
        pix[i] = patch[j].astype(float)/32767.5-1
        after.append(_angles(pix,filters))
    b,a = np.hstack(before),np.hstack(after)
    # Both models get a veto. Tolerance covers the RGB16 rounding floor.
    if np.any(a.mean(1)>b.mean(1)+.002) or np.any((a*a).mean(1)>(b*b).mean(1)+.0001):
        unique,patch = unique[:0],patch[:0]
        stats['rejected'] = 1
        a = b
    for i,tag in enumerate(('linear','cubic')):
        stats[tag+'_before'] = float(b[i].mean())
        stats[tag+'_after'] = float(a[i].mean())
        stats[tag+'_p95'] = float(np.percentile(a[i],95))
    stats['samples'] = int(a.shape[1])
    stats['changed'] = len(unique)
    return unique,patch,stats
