import numpy as np
from PIL import Image, ImageEnhance, ImageOps


def prepare(img, pw, ph, zoom=1.0, crop_x=0.0, crop_y=0.0):
    img = ImageOps.exif_transpose(img.convert("RGB"))
    zoom = max(1.0, float(zoom))
    crop_x = float(np.clip(crop_x, -5.0, 5.0))
    crop_y = float(np.clip(crop_y, -5.0, 5.0))

    sr = img.width / img.height
    tr = pw / ph

    if sr > tr:
        base_h = img.height
        base_w = round(base_h * tr)
        base_left = (img.width - base_w) / 2.0
        base_top = 0.0
    else:
        base_w = img.width
        base_h = round(base_w / tr)
        base_left = 0.0
        base_top = (img.height - base_h) / 2.0

    crop_w = base_w / zoom
    crop_h = base_h / zoom
    max_dx = (base_w - crop_w) / 2.0
    max_dy = (base_h - crop_h) / 2.0

    center_x = base_left + base_w / 2.0 + crop_x * max_dx
    center_y = base_top + base_h / 2.0 + crop_y * max_dy

    width = max(1, int(round(crop_w)))
    height = max(1, int(round(crop_h)))
    left = int(round(center_x - width / 2.0))
    top = int(round(center_y - height / 2.0))

    left = max(0, min(left, img.width - width))
    top = max(0, min(top, img.height - height))
    return img.crop((left, top, left + width, top + height))


def apply_levels(img, black_point=0, white_point=100):
    """Stretch the selected input range to full black..white."""
    black_point = float(np.clip(black_point, 0, 100)) / 100.0
    white_point = float(np.clip(white_point, 0, 100)) / 100.0
    white_point = max(white_point, black_point + 0.001)

    arr = np.asarray(img, dtype=np.float32) / 255.0
    arr = (arr - black_point) / (white_point - black_point)
    arr = np.clip(arr, 0.0, 1.0)
    return Image.fromarray(
        np.round(arr * 255.0).astype(np.uint8),
        "RGB",
    )


def apply_adjustments(
    img,
    saturation=0,
    contrast=0,
    brightness=0,
    black_point=0,
    white_point=100,
    sharpen=0,
):
    saturation = float(np.clip(saturation, -100, 100))
    contrast = float(np.clip(contrast, -100, 100))
    brightness = float(np.clip(brightness, -100, 100))
    black_point = float(np.clip(black_point, 0, 50))
    white_point = float(np.clip(white_point, 50, 100))
    sharpen = float(np.clip(sharpen, 0, 200))

    img = ImageEnhance.Color(img).enhance(1.0 + saturation / 100.0)
    img = ImageEnhance.Contrast(img).enhance(1.0 + contrast / 100.0)
    img = ImageEnhance.Brightness(img).enhance(1.0 + brightness / 100.0)
    img = apply_levels(img, black_point=black_point, white_point=white_point)
    img = ImageEnhance.Sharpness(img).enhance(1.0 + sharpen / 100.0)
    return img


def sample(img, x, y, method):
    res = {
        "Area average": Image.Resampling.BOX,
        "Nearest": Image.Resampling.NEAREST,
        "Bilinear": Image.Resampling.BILINEAR,
    }[method]
    return np.asarray(img.resize((x, y), resample=res), dtype=np.float32) / 255.0

