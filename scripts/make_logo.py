"""Draw the Dotter Plotter logo as 1-bit pixel art, then save it as SVG and PNG.

Pixels: 0 = transparent, 1 = white paper, 2 = black ink.
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

# Usage: uv run python scripts/make_logo.py  (writes into the web static folder)
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "src/dotter_plotter/web/static"
OUT.mkdir(parents=True, exist_ok=True)
MONACO = "/System/Library/Fonts/Monaco.ttf"

BAYER8 = np.array([
    [0, 48, 12, 60, 3, 51, 15, 63], [32, 16, 44, 28, 35, 19, 47, 31],
    [8, 56, 4, 52, 11, 59, 7, 55], [40, 24, 36, 20, 43, 27, 39, 23],
    [2, 50, 14, 62, 1, 49, 13, 61], [34, 18, 46, 30, 33, 17, 45, 29],
    [10, 58, 6, 54, 9, 57, 5, 53], [42, 26, 38, 22, 41, 25, 37, 21],
]) / 64 + 1 / 128


def sphere(size, outline=2):
    """A lit ball, shaded with Bayer dithering: the printer's dots, in miniature."""
    px = np.zeros((size, size), np.uint8)
    c = (size - 1) / 2
    r = size / 2
    y, x = np.mgrid[0:size, 0:size]
    nx, ny = (x - c) / (r - outline), (y - c) / (r - outline)
    d2 = nx**2 + ny**2
    inside = d2 < 1
    nz = np.sqrt(np.clip(1 - d2, 0, 1))
    light = np.array([-0.55, -0.65, 0.52])
    light /= np.linalg.norm(light)
    lambert = np.clip(nx * light[0] + ny * light[1] + nz * light[2], 0, 1)
    shine = lambert**10  # small specular highlight, stays pure white
    ink = np.clip(1.0 - (0.12 + 1.05 * lambert) - shine, 0, 1)
    ink_px = ink > BAYER8[y % 8, x % 8]

    dist = np.hypot(x - c, y - c)
    px[dist < r] = 2                      # outline ring (and fill, overwritten below)
    px[inside] = np.where(ink_px, 2, 1)[inside]
    return px


def text(s, size, bold=True):
    font = ImageFont.truetype(MONACO, size)
    left, top, right, bottom = font.getbbox(s)
    img = Image.new("L", (right - left + 2, bottom - top + 1), 0)
    d = ImageDraw.Draw(img)
    for dx in (0, 1) if bold else (0,):
        d.text((-left + dx, -top), s, font=font, fill=255)
    return np.where(np.array(img) > 110, 2, 0).astype(np.uint8)


def paste(dst, src, x, y):
    h, w = src.shape
    region = dst[y:y + h, x:x + w]
    region[src > 0] = src[src > 0]


def window(w, h, title_h=17, shadow=4):
    """Classic Mac window: 2 px frame, striped title bar with a close box, hard shadow."""
    px = np.zeros((h + shadow, w + shadow), np.uint8)
    px[shadow:, shadow:] = 2                  # shadow
    px[:h, :w] = 2                            # frame
    px[2:h - 2, 2:w - 2] = 1                  # paper
    px[title_h:title_h + 2, :w] = 2           # line under the title bar
    for yy in range(4, title_h - 2, 3):       # stripes, like the site's panels
        px[yy, 5:w - 5] = 2
    bx, by, bs = 14, 3, 11                    # close box, with a white gap around it
    px[by:by + bs, bx - 3:bx + bs + 3] = 1
    px[by:by + bs, bx:bx + bs] = 2
    px[by + 2:by + bs - 2, bx + 2:bx + bs - 2] = 1
    return px


def dotted_rule(width, dot=2, gap=2):
    row = np.zeros((dot, width), np.uint8)
    for x in range(0, width - dot + 1, dot + gap):
        row[:, x:x + dot] = 2
    return row


def save(px, name, scale, out=OUT):
    out.mkdir(parents=True, exist_ok=True)
    h, w = px.shape
    # PNG: nearest-neighbour upscale keeps the pixels crisp.
    rgba = np.zeros((h, w, 4), np.uint8)
    rgba[px == 1] = (255, 255, 255, 255)
    rgba[px == 2] = (0, 0, 0, 255)
    Image.fromarray(rgba).resize((w * scale, h * scale), Image.NEAREST).save(out / f"{name}.png")

    # SVG: one rect per horizontal run of same-coloured pixels.
    rects = []
    for yy in range(h):
        x = 0
        while x < w:
            v = px[yy, x]
            run = 1
            while x + run < w and px[yy, x + run] == v:
                run += 1
            if v:
                fill = "#000" if v == 2 else "#fff"
                rects.append(f'<rect x="{x}" y="{yy}" width="{run}" height="1" fill="{fill}"/>')
            x += run
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" '
           f'width="{w * scale}" height="{h * scale}" shape-rendering="crispEdges">'
           f'<title>Dotter Plotter</title>{"".join(rects)}</svg>\n')
    (out / f"{name}.svg").write_text(svg)


# --- Full logo: the ball and the name in a window ------------------------
ball = sphere(46)
word1, word2 = text("Dotter", 24), text("Plotter", 24)
tag = text("prints photos, one dot at a time", 10, bold=False)

pad, gap = 14, 12
text_w = max(word1.shape[1], word2.shape[1], tag.shape[1])
W = pad + ball.shape[1] + gap + text_w + pad
TITLE = 17
body_h = 2 + max(ball.shape[0], word1.shape[0] + word2.shape[0] + 4 + 2 + 6 + tag.shape[0]) + 2
H = TITLE + 2 + pad + body_h + pad - 6

logo = window(W, H, TITLE)
top = TITLE + 2 + pad
paste(logo, ball, pad, top + (body_h - ball.shape[0]) // 2 - 1)
tx = pad + ball.shape[1] + gap
ty = top
paste(logo, word1, tx, ty)
ty += word1.shape[0] + 4
paste(logo, word2, tx, ty)
ty += word2.shape[0] + 5
paste(logo, dotted_rule(text_w), tx, ty)
ty += 2 + 5
paste(logo, tag, tx, ty)
save(logo, "logo", 4)

# --- Icon: just the ball, for favicons and the nav bar ---------------------
for size in (16, 32, 64):
    save(sphere(size, outline=1 if size < 32 else 2), f"icon-{size}", 512 // size if size < 64 else 8)
print("ok", logo.shape)

# --- PCB silkscreen: ball + name, black only (silkscreen has no "white") ---
silk_ball = sphere(32)
s1, s2 = text("Dotter", 16), text("Plotter", 16)
sw = silk_ball.shape[1] + 5 + max(s1.shape[1], s2.shape[1])
silk = np.zeros((32, sw), np.uint8)
paste(silk, silk_ball, 0, 0)
tx = silk_ball.shape[1] + 5
paste(silk, s1, tx, 16 - s1.shape[0] - 2)
paste(silk, s2, tx, 16 + 2)
silk[silk == 1] = 0  # paper pixels become bare board
save(silk, "logo-silk", 4, Path(__file__).resolve().parents[1] / "pcb/art")

# --- Small silkscreen version for the compact board (fits about 18 x 5 mm) ---
small = np.zeros((24, 24 + 4 + max(text("Plotter", 12).shape[1], text("Dotter", 12).shape[1])), np.uint8)
paste(small, sphere(24), 0, 0)
t1, t2 = text("Dotter", 12), text("Plotter", 12)
paste(small, t1, 28, 12 - t1.shape[0] - 1)
paste(small, t2, 28, 12 + 2)
small[small == 1] = 0
save(small, "logo-silk-small", 4, Path(__file__).resolve().parents[1] / "pcb/art")
print("small", small.shape)
