import numpy as np
from PIL import Image


def render_black(states, pw, ph, x, y, dot, gain, jitter=0.0, ppm=3.0):
    ow = max(120, round(pw * ppm))
    oh = max(120, round(ph * ppm))
    canvas = np.ones((oh, ow, 3), dtype=np.float32)

    d = (dot + gain) * ppm / 2
    xs = np.linspace(0, ow - 1, x)
    ys = np.linspace(0, oh - 1, y)
    rng = np.random.default_rng(12345)
    jitter_px = max(0.0, float(jitter)) * ppm

    sy, sx = np.nonzero(states[:, :, 0])
    for gy, gx in zip(sy, sx):
        cx = float(xs[gx]) + rng.normal(0, jitter_px)
        cy = float(ys[gy]) + rng.normal(0, jitter_px)
        x0 = max(0, int(cx - d - 1))
        x1 = min(ow, int(cx + d + 2))
        y0 = max(0, int(cy - d - 1))
        y1 = min(oh, int(cy + d + 2))
        if x0 >= x1 or y0 >= y1:
            continue
        yy, xx = np.mgrid[y0:y1, x0:x1]
        circle = (xx - cx) ** 2 + (yy - cy) ** 2 <= d * d
        canvas[y0:y1, x0:x1] *= np.where(circle[..., None], 0.04, 1.0)

    return Image.fromarray(
        np.clip(canvas * 255 + 0.5, 0, 255).astype(np.uint8),
        "RGB",
    )
