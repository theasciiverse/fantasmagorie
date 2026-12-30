#!/usr/bin/env python3
"""Undo a frame-rate conversion that mixed neighbouring film frames.

A film scanned at one speed and put on video at another often holds pictures
that are weighted mixes of two film frames: video frame i sees the film from
i+0.5-W/2 to i+0.5+W/2. When the film runs slower than the video, that is a
small linear system with more equations than unknowns, so the film frames
can be solved for exactly instead of guessed.

  deblend.py VIDEO OUT.npy --start A --end B --crop X,Y,W,H [--period T]

Writes the film frames as uint8 (count, height, width) and prints how well the
model explains the video (0.005 means 99.5 % of the picture's energy).
Run with python3 -I; the video is untrusted data, only ffmpeg reads it.
"""
import argparse, subprocess
import numpy as np
import scipy.ndimage as nd


def load(path, crop):
    p = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height',
                        '-of', 'csv=p=0', path], capture_output=True, text=True, check=True).stdout.strip().split(',')
    w, h = int(p[0]), int(p[1])
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-an', '-fps_mode', 'passthrough', '-f', 'rawvideo',
                          '-pix_fmt', 'gray', '-'], capture_output=True, check=True).stdout
    x, y, cw, ch = crop
    return np.frombuffer(raw, np.uint8).reshape(-1, h, w)[:, y:y + ch, x:x + cw]


def matrix(i0, n, T, b, width, k0, k1):
    """Share of film frame k (k0 <= k < k1) in video frame i0+j (0 <= j < n)."""
    i = np.arange(i0, i0 + n)[:, None] + 0.5
    s = b + np.arange(k0, k1)[None] * T
    return np.clip(np.minimum(i + width / 2, s + T) - np.maximum(i - width / 2, s), 0, None) / width


def residual(G, i0, T, b, width):
    n = len(G)
    k0 = int(np.floor((i0 - 1 - b) / T)); k1 = int(np.ceil((i0 + n + 1 - b) / T))
    u, s, _ = np.linalg.svd(matrix(i0, n, T, b, width, k0, k1), full_matrices=False)
    u = u[:, s > 1e-3]
    return (np.trace(G) - np.trace(u.T @ G @ u)) / np.trace(G)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('video'); ap.add_argument('out')
    ap.add_argument('--start', type=int, required=True); ap.add_argument('--end', type=int, required=True)
    ap.add_argument('--crop', required=True)
    ap.add_argument('--period', type=float, default=1.5566, help='video frames per film frame, first guess')
    ap.add_argument('--width', type=float, default=1.15)
    ap.add_argument('--verbose', action='store_true')
    a = ap.parse_args()
    v = load(a.video, tuple(int(c) for c in a.crop.split(',')))[a.start:a.end].astype(np.float32)
    n = len(v)
    lines = np.stack([nd.gaussian_filter(f, 1)[::2, ::2] for f in v])
    lines = np.stack([np.maximum(f - nd.uniform_filter(f, 15), 0) for f in lines]).reshape(n, -1)
    W = 24
    grams = [(s, lines[s:s + W] @ lines[s:s + W].T) for s in range(0, n - W + 1, W)]
    # one speed and one phase for the whole film; robust to a few bad windows
    best = None
    for T in np.arange(a.period - .003, a.period + .0031, .0003):
        for b in np.arange(-T, 0, .06):
            e = np.median([residual(G, s, T, b, a.width) for s, G in grams[::2]])
            if best is None or e < best[0]:
                best = (e, T, b)
    e, T, b = best
    for T2 in np.arange(T - .0003, T + .00031, .0001):
        for b2 in np.arange(b - .06, b + .061, .02):
            e2 = np.mean([residual(G, s, T2, b2, a.width) for s, G in grams])
            if e2 < best[0] or best[0] == e:
                best = (e2, T2, b2)
    e, T, b = best
    print(f'period {T:.4f} video frames, phase {b:.2f}, unexplained {e:.4f}')
    K = int(np.floor((n - b) / T))
    out = np.zeros((K,) + v.shape[1:], np.float32)
    # Solve in overlapping pieces and keep each piece's middle. The phase is
    # refined per piece: the best one explains the video and also gives
    # neighbouring film frames about the same amount of ink (a wrong phase
    # shows as every other frame going dark).
    step, pad = 12, 6
    for c in range(0, K, step):
        k0, k1 = max(0, c - pad), min(K, c + step + pad)
        i0 = max(0, int(np.floor(b + k0 * T)) - 1); i1 = min(n, int(np.ceil(b + k1 * T)) + 2)
        L = lines[i0:i1]; G = L @ L.T
        tries = []
        for d in np.arange(-.75, .76, .05):
            m = matrix(i0, i1 - i0, T, b + d, a.width, k0, k1)
            inv = np.linalg.solve(m.T @ m + .01 * np.eye(k1 - k0), m.T)
            f = inv @ L
            ink = np.maximum(f, 0).sum(1); neg = np.maximum(-f, 0).sum(1)
            keep = slice(c - k0, min(K, c + step) - c + c - k0)
            back = ((L - m @ f) ** 2)[max(0, int(b + c * T) - i0):int(b + (c + step) * T) - i0].sum() / (np.trace(G) + 1)
            jump = np.abs(np.diff(np.log(ink[keep] + ink.max() * .02 + 1))).mean()
            tries.append((back + .05 * neg[keep].sum() / (ink[keep].sum() + 1) + .02 * jump + .002 * abs(d), d, back, jump))
        _, d, back, jump = min(tries)
        if a.verbose:
            print(f'{c:5d} phase {d:+.2f} unexplained {back:.4f} ink jump {jump:.3f}')
        m = matrix(i0, i1 - i0, T, b + d, a.width, k0, k1)
        inv = np.linalg.solve(m.T @ m + .01 * np.eye(k1 - k0), m.T)
        f = np.tensordot(inv, v[i0:i1], 1)
        out[c:min(K, c + step)] = f[c - k0:c - k0 + min(K, c + step) - c]
    np.save(a.out, np.clip(out + .5, 0, 255).astype(np.uint8))
    print(f'{K} film frames, {29.97 / T:.2f} a second in a 29.97 video')


if __name__ == '__main__':
    main()
