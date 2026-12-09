import math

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



def black_quantize(rgb, dither, k_balance=100.0):
    gray = np.mean(rgb, axis=2)

    # K balance scales requested dot coverage before binary dithering.
    # 100% is neutral; 0% disables K and 200% doubles requested coverage.
    strength = (1.0 - gray) * (float(k_balance) / 100.0)
    strength = np.clip(strength, 0.0, 1.0)

    if dither == "None / threshold":
        return (strength >= 0.5).astype(np.uint8)[:, :, None]

    if dither == "Bayer 8×8":
        h, w = gray.shape
        noise = np.tile(
            BAYER8, (math.ceil(h / 8), math.ceil(w / 8))
        )[:h, :w]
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
