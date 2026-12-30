#!/usr/bin/env python3
"""Film frames in, vector drawings out: the lines of a line-drawn film.

  trace.py FRAMES.npy FILM.json OUT.lines [--only A,B,...] [--jobs 4]

For every drawing: frames that show the same drawing are found, laid over each
other and averaged (dust sits on one frame only, the drawing on all); uneven
background is taken off; lines are found as ridges of brightness, thinned to
their middle, followed into strokes, and written with their width. Solid white
parts become filled shapes. Photographed parts (the animator's hands) become
shapes in a few tones. Nothing is redrawn or smoothed beyond half a pixel of
the scan, so the hand-drawn wobble stays.

FILM.json holds what is particular to a film (see fantasmagorie.json).
Output format: see src/film.rs. Run with python3 -I.
"""
import argparse, json, struct, zlib
from multiprocessing import Pool
import numpy as np
import scipy.ndimage as nd

UP = 2  # drawings are traced and stored at twice the scan's resolution


# ---------- which frames are the same drawing ----------

def line_image(f):
    return nd.gaussian_filter(f - nd.gaussian_filter(nd.grey_opening(f, 13), 5), 1.5)


def shift_corr(a, b, reach=3):
    A, B = np.fft.rfft2(a - a.mean()), np.fft.rfft2(b - b.mean())
    c = np.fft.irfft2(A.conj() * B, s=a.shape)
    n = np.sqrt(((a - a.mean()) ** 2).sum() * ((b - b.mean()) ** 2).sum()) + 1e-3
    w = np.roll(c, (reach, reach), (0, 1))[:2 * reach + 1, :2 * reach + 1]
    j = np.unravel_index(w.argmax(), w.shape)
    return w.max() / n, (j[0] - reach, j[1] - reach)


def groups(frames, cfg):
    """[(first, count, shifts)]: runs of frames showing one drawing."""
    L = [line_image(f.astype(np.float32))[6:-6, 6:-6] for f in frames]
    live = [tuple(r) for r in cfg.get('photo', [])]
    out, k = [], 0
    while k < len(L):
        shifts = [(0, 0)]
        n = 1
        while k + n < len(L) and n < 60:
            i = k + n
            if any(a <= i < b for a, b in live):
                break
            c, s = shift_corr(L[k], L[i])
            c1, _ = shift_corr(L[i - 1], L[i])
            if min(c, c1) < cfg.get('same', 0.965):
                break
            shifts.append(s); n += 1
        out.append((k, n, shifts)); k += n
    return out


# ---------- one drawing ----------

def thin(m):
    """Zhang-Suen thinning."""
    m = np.pad(m.astype(np.uint8), 1)
    while True:
        changed = False
        for odd in (0, 1):
            p = [np.roll(m, s, (0, 1)) for s in ((1, 0), (1, -1), (0, -1), (-1, -1), (-1, 0), (-1, 1), (0, 1), (1, 1))]
            nb = sum(p)
            tr = sum(((p[i] == 0) & (p[(i + 1) % 8] == 1)).astype(np.uint8) for i in range(8))
            n, e, s, w = p[0], p[2], p[4], p[6]
            c = (n * e * s == 0) & (e * s * w == 0) if odd == 0 else (n * e * w == 0) & (n * s * w == 0)
            kill = (m == 1) & (nb >= 2) & (nb <= 6) & (tr == 1) & c
            if kill.any():
                m[kill] = 0; changed = True
        if not changed:
            return m[1:-1, 1:-1].astype(bool)


NB = [(-1, 0), (0, 1), (1, 0), (0, -1), (-1, 1), (1, 1), (1, -1), (-1, -1)]


def follow(sk):
    """Skeleton pixels to paths between ends and crossings."""
    pts = set(map(tuple, np.argwhere(sk)))

    def near(p):
        r = [(p[0] + d[0], p[1] + d[1]) for d in NB[:4]]
        r = [q for q in r if q in pts]
        for d in NB[4:]:
            q = (p[0] + d[0], p[1] + d[1])
            # a diagonal step only where no straight one leads the same way
            if q in pts and (p[0] + d[0], p[1]) not in pts and (p[0], p[1] + d[1]) not in pts:
                r.append(q)
        return r
    nb = {p: near(p) for p in pts}
    nodes = {p for p in pts if len(nb[p]) != 2}
    paths, used = [], set()
    for a in nodes:
        for b in nb[a]:
            if (a, b) in used:
                continue
            path = [a, b]; used.add((a, b))
            while path[-1] not in nodes:
                n = [q for q in nb[path[-1]] if q != path[-2]]
                if not n:
                    break
                path.append(n[0])
            used.add((path[-1], path[-2]))
            paths.append(path)
    seen = {p for q in paths for p in q}
    for p in pts:  # closed rings without a crossing
        if p in seen or len(nb[p]) != 2:
            continue
        path = [p]; seen.add(p); q = nb[p][0]
        while q not in seen:
            path.append(q); seen.add(q)
            n = [r for r in nb[q] if r not in seen]
            if not n:
                break
            q = n[0]
        paths.append(path + [p])
    return paths, {p: len(nb[p]) for p in nodes}


def join(paths, deg):
    """Leave out spurs, then run strokes on through crossings the straight way."""
    paths = [p for p in paths if not (len(p) < 4 * UP and (deg.get(p[0], 0) == 1) != (deg.get(p[-1], 0) == 1))]
    paths = [list(p) for p in paths]
    ends = {}
    for i, p in enumerate(paths):
        if p[0] == p[-1]:
            continue
        ends.setdefault(p[0], []).append((i, 0)); ends.setdefault(p[-1], []).append((i, 1))
    link = {}
    for node, es in ends.items():
        def direction(e):
            p = paths[e[0]]; q = p[min(7, len(p) - 1)] if e[1] == 0 else p[max(-8, -len(p))]
            v = np.array(q, float) - node; return v / (np.linalg.norm(v) + 1e-6)
        ds = [direction(e) for e in es]
        cand = sorted((float(ds[a] @ ds[b]), a, b) for a in range(len(es)) for b in range(a))
        done = set()
        for c, a, b in cand:
            if (c < -.7 or len(es) == 2) and a not in done and b not in done and es[a][0] != es[b][0]:
                link[es[a]] = es[b]; link[es[b]] = es[a]; done |= {a, b}
    out, used = [], set()
    order = [(i, s) for i in range(len(paths)) for s in (0, 1) if (i, s) not in link] + [(i, 0) for i in range(len(paths))]
    for i, s in order:
        if i in used:
            continue
        chain = []
        cur = (i, s)
        while cur and cur[0] not in used:
            used.add(cur[0])
            p = paths[cur[0]] if cur[1] == 0 else paths[cur[0]][::-1]
            chain += p if not chain else p[1:]
            cur = link.get((cur[0], 1 - cur[1]))
        out.append(chain)
    return out


def smooth(p, s):
    p = np.asarray(p, float)
    if len(p) < 4:
        return p
    if np.abs(p[0] - p[-1]).max() < 1.5 and len(p) > 12:
        q = nd.gaussian_filter1d(p[:-1], s, axis=0, mode='wrap')
        return np.vstack([q, q[:1]])
    # mirror about the ends so that they stay where they are
    n = min(len(p) - 1, int(4 * s) + 1)
    q = np.vstack([2 * p[0] - p[n:0:-1], p, 2 * p[-1] - p[-2:-n - 2:-1]])
    return nd.gaussian_filter1d(q, s, axis=0)[n:n + len(p)]


def simplify(p, eps):
    if len(p) < 3:
        return p
    keep = np.zeros(len(p), bool); keep[[0, -1]] = True
    todo = [(0, len(p) - 1)]
    while todo:
        a, b = todo.pop()
        if b - a < 2:
            continue
        d = p[b] - p[a]; q = p[a + 1:b] - p[a]; n = np.hypot(*d)
        e = np.abs(q[:, 0] * d[1] - q[:, 1] * d[0]) / n if n > 1e-6 else np.hypot(q[:, 0], q[:, 1])
        i = e.argmax()
        if e[i] > eps:
            m = a + 1 + i; keep[m] = True; todo += [(a, m), (m, b)]
    return p[keep]


def outlines(field, level, eps, least):
    import contourpy
    f = np.pad(field, 1, constant_values=min(field.min(), level - 1))
    r = []
    for c in contourpy.contour_generator(z=f).lines(level):
        area = abs(np.dot(c[:-1, 0], c[1:, 1]) - np.dot(c[1:, 0], c[:-1, 1])) / 2
        if area >= least:
            r.append(simplify(c - 1, eps))
    return r


def disk(r):
    y, x = np.mgrid[-r:r + 1, -r:r + 1]
    return x * x + y * y <= r * r + r * .5


def ink(stack, shifts):
    """The drawing's frames on top of each other, dust taken down."""
    s = np.stack([nd.shift(f.astype(np.float32), (-d[0], -d[1]), order=1, mode='nearest') if d != (0, 0)
                  else f.astype(np.float32) for f, d in zip(stack, shifts)])
    s *= (np.percentile(s, 99, (1, 2)).max() / np.maximum(np.percentile(s, 99, (1, 2)), 1))[:, None, None].clip(1, 1.6)
    if len(s) == 1:
        return s[0]
    return .5 * s.mean(0) + .5 * np.sort(s, 0)[(len(s) - 1) // 2] if len(s) > 2 else .4 * s.mean(0) + .6 * s.min(0)


def draw(job):
    index, stack, shifts, cfg, photo = job
    img = ink(stack, shifts)
    H, W = img.shape
    ground = nd.gaussian_filter(nd.grey_opening(img, 13), 5)
    x = img - ground
    scale = max(np.percentile(x[4:-4, 4:-4], 99.3), cfg.get('faintest', 30))
    big = np.zeros((H, W), bool)
    shapes = []
    if photo:
        soft = nd.gaussian_filter(img, 1.0)
        # a hand is wider than any knot of lines
        core = nd.binary_opening(soft > 1.5 * cfg['photo_floor'], disk(cfg.get('photo_core', 7)))
        lab, n = nd.label(nd.binary_dilation(core, disk(6)) & (soft > cfg['photo_floor']))
        if n:
            size = nd.sum_labels(np.ones_like(lab), lab, range(1, n + 1))
            big = np.isin(lab, 1 + np.flatnonzero(size > 500))
            big = nd.binary_dilation(big, disk(3)) & (soft > cfg['photo_floor'] * .7)
        tone = nd.zoom(np.where(nd.binary_dilation(big, disk(2)), soft, 0), UP, order=1)
        for lv, t in enumerate(cfg['photo_tones']):
            shapes += [(lv + 1, c) for c in outlines(tone, t, .8, 60 * UP * UP)]
    # filled white: bright, and evenly so (a knot of lines has gaps)
    soft = nd.gaussian_filter(img, .7); med = np.percentile(img, 50)
    core = nd.minimum_filter(soft, footprint=disk(5))
    core = (core - med > .75 * scale) & (core - med > .78 * (nd.maximum_filter(soft, footprint=disk(6)) - med))
    solid = nd.binary_dilation(core, disk(6)) & (soft - med > .6 * scale) & ~big
    lab, n = nd.label(solid)
    if n:
        # white paint has a sharp edge, a bright cloud on the print has none
        rim = solid & ~nd.binary_erosion(solid, disk(1))
        steep = nd.gaussian_gradient_magnitude(img, 1.0)
        ids = range(1, n + 1)
        area = nd.sum_labels(solid, lab, ids)
        sharp = nd.sum_labels(np.where(rim, steep, 0), lab, ids) / np.maximum(nd.sum_labels(rim, lab, ids), 1)
        solid = np.isin(lab, 1 + np.flatnonzero((area >= cfg.get('solid', 90)) & (sharp > .13 * scale)))
    if solid.any():
        s = nd.zoom(np.where(nd.binary_dilation(solid, disk(2)), img - np.percentile(img, 50), 0), UP, order=1)
        shapes += [(9, c) for c in outlines(nd.gaussian_filter(s, 1.5), .5 * scale, .5, 30 * UP * UP)]
    u = nd.zoom(x / scale, UP, order=3)[:H * UP, :W * UP]
    s = cfg.get('sigma', 1.35) * UP
    yy, xx, xy = (nd.gaussian_filter(u, s, order=o) * s * s for o in ((2, 0), (0, 2), (1, 1)))
    r = -((yy + xx) / 2 - np.sqrt(((yy - xx) / 2) ** 2 + xy * xy))
    r[u < .06] = 0
    lo, hi = cfg.get('low', .085), cfg.get('high', .11)
    lab, n = nd.label(r > lo, np.ones((3, 3)))
    if n:
        top = nd.maximum(r, lab, range(1, n + 1))
        r = np.where(np.isin(lab, 1 + np.flatnonzero(top > hi)), r, 0)
    m = r > lo
    l, t, rt, bt = (v * UP for v in cfg.get('edge', [3, 3, 3, 3]))
    m[:t] = m[-bt:] = False; m[:, :l] = m[:, -rt:] = False
    inside = nd.zoom((nd.binary_erosion(solid, disk(2)) | nd.binary_dilation(big, disk(1))).astype(np.uint8), UP, order=0).astype(bool)
    m &= ~inside[:m.shape[0], :m.shape[1]]
    sk = thin(m)
    half = nd.distance_transform_edt(u > .5)
    paths = join(*follow(sk))
    # pieces that hang together, to tell specks from lines
    lab, n = nd.label(sk, np.ones((3, 3)))
    size = np.bincount(lab.ravel())
    # an eye or a button thins to a pixel or two: keep it as a dot
    have = {int(lab[p[0]]) for p in paths}
    for c in range(1, n + 1):
        if c not in have:
            y, z = np.argwhere(lab == c)[0]
            paths.append([(y, z), (y, z)])
    strokes = []
    for p in paths:
        a = np.array(p)
        c = int(lab[p[0]])
        if len(a) < 3 * UP and size[c] > 4 * UP:
            continue
        w = 2 * np.median(half[a[:, 0], a[:, 1]]) / UP
        q = simplify(smooth(a, .9 * UP), .25 * UP)[:, ::-1]
        strokes.append(dict(p=q, w=float(np.clip(w, 1.5, 9)), s=float(np.mean(r[a[:, 0], a[:, 1]])), c=c, n=len(a) / UP))
    return index, clean(strokes, shapes, W * UP, H * UP, cfg), shapes


def clean(strokes, shapes, W, H, cfg):
    """Dust: short pieces far from everything, and thin upright scratches."""
    comp = {}
    for s in strokes:
        comp.setdefault(s['c'], []).append(s)
    info = {}
    for c, ss in comp.items():
        p = np.vstack([s['p'] for s in ss])
        info[c] = (p, sum(s['n'] for s in ss), np.average([s['s'] for s in ss], weights=[s['n'] for s in ss]))
    large = [info[c][0] for c in comp if info[c][1] >= 22] + [s[1] for s in shapes]
    ref = np.vstack(large) if large else np.zeros((0, 2))
    small = [c for c in comp if info[c][1] < 22]
    drop, doubt = set(), set()
    for c in comp:
        p, n, s = info[c]
        ext = np.ptp(p, 0) / UP
        if ext[0] < 3.5 and ext[1] > 40 and s < .22 and cfg.get('scratches', True):
            drop.add(c)
        if n < 22:
            d = dense(ref, p) if len(ref) else 1e9
            mates = sum(1 for o in small if o != c and np.abs(info[o][0][:, None] - p[None]).max(2).min() < 26 * UP)
            if s < .10:
                drop.add(c)
            elif d > 13 * UP and mates < 2:
                doubt.add(c)
    for s in strokes:
        s['doubt'] = s['c'] in doubt
    return [s for s in strokes if s['c'] not in drop]


def lasting(res):
    """A lone speck stays when drawings before and after have it near there:
    an eye in a large face does, dust does not."""
    at = [[s['p'].mean(0) for s in r[1] if s['n'] < 12] for r in res]

    def seen(p, i, d):
        return any(np.hypot(*(p - q)) < 11 * UP for j in (i + d, i + 2 * d) if 0 <= j < len(at) for q in at[j])
    for i, r in enumerate(res):
        r[1][:] = [s for s in r[1] if not s['doubt'] or seen(s['p'].mean(0), i, -1) and seen(s['p'].mean(0), i, 1)]


def dense(ref, p):
    return float(np.hypot(*(ref[:, None] - p[None]).transpose(2, 0, 1)).min())


# ---------- the file ----------

def varint(v):
    v = (v << 1) ^ (v >> 31); o = bytearray()
    while v > 127:
        o.append(v & 127 | 128); v >>= 7
    o.append(v); return bytes(o)


def pack(points):
    q = np.round(np.asarray(points) * 2).astype(int)  # quarter pixels of the scan
    o = varint(len(q)); x = y = 0
    for a, b in q:
        o += varint(int(a) - x) + varint(int(b) - y); x, y = int(a), int(b)
    return o


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('frames'); ap.add_argument('film'); ap.add_argument('out')
    ap.add_argument('--only'); ap.add_argument('--jobs', type=int, default=4)
    a = ap.parse_args()
    cfg = json.load(open(a.film))
    F = np.load(a.frames, mmap_mode='r')[cfg['first']:cfg['last']]
    skip = {k for r in cfg.get('skip', []) for k in range(*r)}
    kept = [k for k in range(len(F)) if k + cfg['first'] not in skip]
    F = np.stack([F[k] for k in kept]); number = [k + cfg['first'] for k in kept]
    # film frames the video hardly shows (their turn fell between two video
    # frames) come out faint: the drawing before them is held instead
    lit = np.array([np.percentile(line_image(f.astype(np.float32))[6:-6, 6:-6], 99.3) for f in F])
    photo = {k for r in cfg.get('photo', []) for k in range(*r)}
    weak = [i for i in range(1, len(F) - 1) if number[i] not in photo
            and lit[i] < cfg.get('weak', .5) * np.median(lit[max(0, i - 4):i + 5]) and lit[i] < 60]
    print('held over weak frames:', [number[i] for i in weak])
    for i in weak:
        F[i] = F[i - 1]
    where = {k: i for i, k in enumerate(number)}
    at = lambda k: min((i for i, n in enumerate(number) if n >= k), default=len(number))
    cfg['photo'] = [[at(p), at(q)] for p, q in cfg.get('photo', [])]
    G = groups(F, cfg)
    only = None
    if a.only:
        want = [where[int(v)] for v in a.only.split(',')]
        only = {next(i for i, g in enumerate(G) if g[0] <= w < g[0] + g[1]) for w in want}
    jobs = [(i, F[k:k + n], s, cfg, any(p <= k < q for p, q in cfg['photo'])) for i, (k, n, s) in enumerate(G)
            if only is None or i in only]
    with Pool(a.jobs) as pool:
        res = sorted(pool.imap_unordered(draw, jobs, 4), key=lambda r: r[0])
    lasting(res)
    # the pen was one pen: even out the width of the lines over a few drawings
    mid = [np.average([s['w'] for s in r[1]], weights=[s['n'] for s in r[1]]) if r[1] else np.nan for r in res]
    for i, r in enumerate(res):
        near = np.array(mid[max(0, i - 6):i + 7]); near = near[~np.isnan(near)]
        m = np.median(near) if len(near) else 4
        for s in r[1]:
            s['w'] = float(np.clip(s['w'], .82 * m, 1.2 * m))
    # drawings that lost many lines against both neighbours
    total = np.array([sum(s['n'] for s in r[1]) + 1 for r in res])
    poor = [number[G[r[0]][0]] for i, r in enumerate(res)
            if 1 < i < len(res) - 2 and total[i] < .7 * min(np.median(total[i - 2:i]), np.median(total[i + 1:i + 3]))]
    print('fewer lines than their neighbours:', poor)
    H, W = F.shape[1:]
    body = b''
    for i, strokes, shapes in res:
        hold = sum(cfg.get('extra_hold', {}).get(str(number[G[i][0]] + d), 0) for d in range(G[i][1])) + G[i][1]
        body += varint(hold) + varint(number[G[i][0]]) + varint(len(shapes)) + varint(len(strokes))
        for lv, p in shapes:
            body += bytes([lv]) + pack(p)
        for s in strokes:
            body += bytes([round(s['w'] * 16)]) + pack(s['p'])
    head = b'LINES1' + struct.pack('<HHHI', W * UP * 2, H * UP * 2, len(res), len(body))
    open(a.out, 'wb').write(head + zlib.compress(body, 9))
    print(f'{len(F)} film frames, {len(G)} drawings ({sum(g[1] > 1 for g in G)} held), traced {len(res)}, '
          f'{sum(len(r[1]) for r in res)} strokes, {len(body)} bytes, {len(zlib.compress(body, 9))} packed')


if __name__ == '__main__':
    main()
