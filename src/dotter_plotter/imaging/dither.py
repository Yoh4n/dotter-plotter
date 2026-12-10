import math
from functools import cache
from pathlib import Path

import numpy as np

BAYER8 = np.array(
    [
        [0, 48, 12, 60, 3, 51, 15, 63],
        [32, 16, 44, 28, 35, 19, 47, 31],
        [8, 56, 4, 52, 11, 59, 7, 55],
        [40, 24, 36, 20, 43, 27, 39, 23],
        [2, 50, 14, 62, 1, 49, 13, 61],
        [34, 18, 46, 30, 33, 17, 45, 29],
        [10, 58, 6, 54, 9, 57, 5, 53],
        [42, 26, 38, 22, 41, 25, 37, 21],
    ],
    dtype=np.float32,
) / 64.0


BLUE_NOISE_FILE = Path(__file__).with_name("blue_noise_128.npy")


def make_blue_noise(size=128, sigma=1.5, seed=0):
    """Void-and-cluster (Ulichney 1993): rank every pixel 0..n-1 so that the
    first k ranks are always as evenly spread out as possible, for any k."""
    rng = np.random.default_rng(seed)
    n = size * size

    # Gaussian "energy" kernel centred on (0, 0). Distances wrap around the
    # edges so the finished tile repeats without visible seams.
    d = np.minimum(np.arange(size), size - np.arange(size))
    kernel = np.exp(-(d[:, None] ** 2 + d[None, :] ** 2) / (2 * sigma**2))

    def toggle(ones, energy, i, on):
        ones.flat[i] = on
        energy += (1 if on else -1) * np.roll(kernel, divmod(i, size), axis=(0, 1))

    def tightest_cluster(ones, energy):  # the "1" with the most crowded neighbourhood
        return np.where(ones, energy, -np.inf).argmax()

    def largest_void(ones, energy):  # the "0" with the emptiest neighbourhood
        return np.where(ones, np.inf, energy).argmin()

    # 1. Scatter 10% random dots, then keep moving the most crowded dot into
    #    the biggest gap until that no longer changes anything.
    ones = np.zeros((size, size), dtype=bool)
    energy = np.zeros((size, size))
    for i in rng.choice(n, n // 10, replace=False):
        toggle(ones, energy, i, True)
    while True:
        c = tightest_cluster(ones, energy)
        toggle(ones, energy, c, False)
        v = largest_void(ones, energy)
        toggle(ones, energy, v, True)
        if v == c:
            break

    ranks = np.zeros(n, dtype=np.uint16)
    start = int(ones.sum())

    # 2. Ranks below `start`: peel dots off the starting pattern, most crowded first.
    o, e = ones.copy(), energy.copy()
    for rank in range(start - 1, -1, -1):
        c = tightest_cluster(o, e)
        toggle(o, e, c, False)
        ranks[c] = rank

    # 3. Ranks from `start` up: fill the biggest gap each time.
    for rank in range(start, n):
        v = largest_void(ones, energy)
        toggle(ones, energy, v, True)
        ranks[v] = rank

    return ranks.reshape(size, size)


@cache
def blue_noise():
    # Generating takes a few seconds (minutes on a Pi Zero), so do it once
    # and keep the result next to this file.
    if not BLUE_NOISE_FILE.exists():
        np.save(BLUE_NOISE_FILE, make_blue_noise())
    ranks = np.load(BLUE_NOISE_FILE)
    return (ranks.astype(np.float32) + 0.5) / ranks.size


def tile(matrix, h, w):
    th, tw = matrix.shape
    return np.tile(matrix, (math.ceil(h / th), math.ceil(w / tw)))[:h, :w]


def black_quantize(rgb, dither, k_balance=100.0):
    gray = np.mean(rgb, axis=2)

    # K balance scales requested dot coverage before binary dithering.
    # 100% is neutral; 0% disables K and 200% doubles requested coverage.
    strength = (1.0 - gray) * (float(k_balance) / 100.0)
    strength = np.clip(strength, 0.0, 1.0)

    if dither == "None / threshold":
        return (strength >= 0.5).astype(np.uint8)[:, :, None]

    if dither in ("Bayer 8×8", "Blue noise 128×128"):
        matrix = BAYER8 if dither == "Bayer 8×8" else blue_noise()
        noise = tile(matrix, *gray.shape)
        return (strength > noise).astype(np.uint8)[:, :, None]

    kernel = JJN if dither == "Jarvis-Judice-Ninke" else FLOYD_STEINBERG
    return error_diffuse(strength, kernel)[:, :, None]


# Error-diffusion kernels: (dx, dy, weight). Each dot's rounding error is
# shared out to neighbours that haven't been visited yet (right and below).
FLOYD_STEINBERG = [
    (1, 0, 7 / 16),
    (-1, 1, 3 / 16), (0, 1, 5 / 16), (1, 1, 1 / 16),
]

# Jarvis-Judice-Ninke spreads the error over 12 neighbours, two rows down.
# Smoother gradients and fewer "worm" artifacts than Floyd-Steinberg, but slower.
JJN = [
    (1, 0, 7 / 48), (2, 0, 5 / 48),
    (-2, 1, 3 / 48), (-1, 1, 5 / 48), (0, 1, 7 / 48), (1, 1, 5 / 48), (2, 1, 3 / 48),
    (-2, 2, 1 / 48), (-1, 2, 3 / 48), (0, 2, 5 / 48), (1, 2, 3 / 48), (2, 2, 1 / 48),
]


def error_diffuse(strength, kernel):
    h, w = strength.shape
    work = strength.tolist()  # plain lists are much faster than numpy per pixel
    out = np.zeros((h, w), dtype=np.uint8)

    for yy in range(h):
        # Serpentine: go left-to-right on even rows, right-to-left on odd rows,
        # mirroring the kernel so the error always flows "forward".
        direction = 1 if yy % 2 == 0 else -1
        xs = range(w) if direction == 1 else range(w - 1, -1, -1)

        for xx in xs:
            value = min(max(work[yy][xx], 0.0), 1.0)
            q = 1 if value >= 0.5 else 0
            out[yy, xx] = q
            e = value - q

            for dx, dy, weight in kernel:
                x2, y2 = xx + dx * direction, yy + dy
                if 0 <= x2 < w and y2 < h:
                    work[y2][x2] += e * weight

    return out
