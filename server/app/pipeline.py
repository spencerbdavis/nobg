"""Image -> transparent PNG. Pure functions, no I/O beyond bytes in / bytes out.

Steps: decode (EXIF-aware) -> ISNet matte at 1024 -> bilinear upscale of the
matte to full resolution -> blur-fusion foreground estimation (strips
background colour spill from hair and soft edges) -> RGBA PNG.
"""
from __future__ import annotations

import io
import os
import time
from dataclasses import dataclass

import cv2
import numpy as np
import onnxruntime as ort
from PIL import Image, ImageOps

Image.MAX_IMAGE_PIXELS = 60_000_000  # decompression-bomb guard

MODEL_SIZE = 1024
MAX_PIXELS = int(float(os.getenv("NOBG_MAX_MP", "16")) * 1_000_000)
WORK_SIZE = 1024
PNG_COMPRESS = int(os.getenv("NOBG_PNG_COMPRESS", "1"))

SIZE_LIMITS = {
    "preview": 250_000,      # ~0.25 MP (remove.bg preview)
    "small": 250_000,
    "regular": 4_000_000,    # 4 MP
    "medium": 1_500_000,     # 1.5 MP
    "hd": 4_000_000,
    "full": MAX_PIXELS,
    "4k": MAX_PIXELS,
    "auto": MAX_PIXELS,
}


class BadImage(ValueError):
    pass


@dataclass
class RemoveOptions:
    size: str = "auto"
    format: str = "png"  # png | webp | jpg
    bg_color: str | None = None  # hex like "#ffffff" or "ffffff"
    crop: bool = False
    crop_margin: str = "0px"


@dataclass
class Result:
    data: bytes
    media_type: str
    width: int
    height: int
    infer_ms: int
    total_ms: int

    @property
    def png(self) -> bytes:
        return self.data


class Remover:
    def __init__(self, model_path: str, threads: int = 2):
        so = ort.SessionOptions()
        so.intra_op_num_threads = threads
        so.inter_op_num_threads = 1
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        so.enable_cpu_mem_arena = os.getenv("NOBG_CPU_MEM_ARENA", "1") == "1"
        self.session = ort.InferenceSession(model_path, so, providers=["CPUExecutionProvider"])
        self.input_name = self.session.get_inputs()[0].name
        self.output_name = self.session.get_outputs()[0].name

    def matte(self, rgb: np.ndarray) -> np.ndarray:
        """rgb uint8 HxWx3 -> float32 alpha 1024x1024 in [0,1]."""
        x = cv2.resize(rgb, (MODEL_SIZE, MODEL_SIZE), interpolation=cv2.INTER_AREA).astype(np.float32)
        x = x / max(float(x.max()), 1e-6) - 0.5  # ISNet normalisation: mean .5, std 1
        x = x.transpose(2, 0, 1)[None]
        pred = self.session.run([self.output_name], {self.input_name: x})[0][0, 0]
        lo, hi = float(pred.min()), float(pred.max())
        return np.clip((pred - lo) / max(hi - lo, 1e-6), 0.0, 1.0).astype(np.float32)

    def warmup(self) -> None:
        self.matte(np.zeros((64, 64, 3), np.uint8))

    def remove(self, data: bytes, opts: RemoveOptions | None = None) -> Result:
        opts = opts or RemoveOptions()
        t0 = time.perf_counter()
        max_px = SIZE_LIMITS.get(opts.size.lower(), MAX_PIXELS)
        rgb = decode(data, max_pixels=max_px)
        t1 = time.perf_counter()
        small = self.matte(rgb)
        t2 = time.perf_counter()
        h, w = rgb.shape[:2]
        alpha = cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)
        fg = estimate_foreground(rgb, alpha)
        alpha_u8 = np.round(alpha * 255).astype(np.uint8)
        rgba = np.dstack([fg, alpha_u8])
        if opts.crop:
            rgba = crop_transparent(rgba, opts.crop_margin)
        out_h, out_w = rgba.shape[:2]
        encoded, media_type = encode_output(rgba, opts.format, opts.bg_color)
        t3 = time.perf_counter()
        return Result(encoded, media_type, out_w, out_h, int((t2 - t1) * 1000), int((t3 - t0) * 1000))


def decode(data: bytes, max_pixels: int = MAX_PIXELS) -> np.ndarray:
    try:
        im = Image.open(io.BytesIO(data))
        im.draft("RGB", (8192, 8192))  # cheap JPEG downscale for huge inputs
        im = ImageOps.exif_transpose(im)
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
            im = Image.alpha_composite(bg, im)
        im = im.convert("RGB")
    except Exception as e:  # noqa: BLE001 - any decoder failure is the caller's bad input
        raise BadImage("Could not read that image. Try JPG, PNG or WebP.") from e
    cap = min(max_pixels, MAX_PIXELS)
    if im.width * im.height > cap:
        s = (cap / (im.width * im.height)) ** 0.5
        im = im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.LANCZOS)
    return np.asarray(im)


def parse_hex_color(color: str) -> tuple[int, int, int]:
    c = color.strip().lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    if len(c) != 6:
        raise BadImage(f"Invalid bg_color: {color!r}. Use 6-digit hex like 'ffffff'.")
    try:
        return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16))
    except ValueError as e:
        raise BadImage(f"Invalid bg_color: {color!r}.") from e


def crop_transparent(rgba: np.ndarray, margin: str = "0px") -> np.ndarray:
    ys, xs = np.where(rgba[..., 3] > 10)
    if len(ys) == 0:
        return rgba
    h, w = rgba.shape[:2]
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    m = margin.strip().lower()
    pad_x = pad_y = 0
    if m.endswith("%"):
        try:
            pct = max(0.0, min(50.0, float(m[:-1]))) / 100.0
            pad_x = int((x1 - x0) * pct)
            pad_y = int((y1 - y0) * pct)
        except ValueError:
            pass
    else:
        try:
            pad_x = pad_y = max(0, int(float(m.removesuffix("px"))))
        except ValueError:
            pass
    y0, y1 = max(0, y0 - pad_y), min(h, y1 + pad_y)
    x0, x1 = max(0, x0 - pad_x), min(w, x1 + pad_x)
    return rgba[y0:y1, x0:x1]


def encode_output(rgba: np.ndarray, fmt: str = "png", bg_color: str | None = None) -> tuple[bytes, str]:
    fmt = fmt.lower()
    if fmt == "auto":
        fmt = "jpg" if bg_color else "png"
    im = Image.fromarray(rgba, "RGBA")
    if bg_color:
        rgb_bg = parse_hex_color(bg_color)
        bg = Image.new("RGBA", im.size, (*rgb_bg, 255))
        im = Image.alpha_composite(bg, im)
    buf = io.BytesIO()
    if fmt in ("jpg", "jpeg"):
        im.convert("RGB").save(buf, "JPEG", quality=92, optimize=False)
        return buf.getvalue(), "image/jpeg"
    if fmt == "webp":
        im.save(buf, "WEBP", quality=90, method=0)
        return buf.getvalue(), "image/webp"
    im.save(buf, "PNG", compress_level=PNG_COMPRESS)
    return buf.getvalue(), "image/png"


def _blur_fusion_fields(img: np.ndarray, alpha: np.ndarray, r1: int, r2: int) -> tuple[np.ndarray, np.ndarray]:
    a = alpha[..., None]
    # Level 1
    bA1 = cv2.blur(alpha, (r1, r1))[..., None]
    bF1 = cv2.blur(img * a, (r1, r1)) / (bA1 + 1e-5)
    bB1 = cv2.blur(img * (1.0 - a), (r1, r1)) / ((1.0 - bA1) + 1e-5)
    F1 = np.clip(bF1 + a * (img - a * bF1 - (1.0 - a) * bB1), 0.0, 1.0)
    # Level 2
    bA2 = cv2.blur(alpha, (r2, r2))[..., None]
    bF2 = cv2.blur(F1 * a, (r2, r2)) / (bA2 + 1e-5)
    bB2 = cv2.blur(bB1 * (1.0 - a), (r2, r2)) / ((1.0 - bA2) + 1e-5)
    return np.clip(bF2, 0.0, 1.0), np.clip(bB2, 0.0, 1.0)


def estimate_foreground(rgb: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    """Fast Multi-Level Foreground Estimation: compute smooth fields at <=1024px, combine on edge pixels."""
    h, w = rgb.shape[:2]
    scale = min(1.0, WORK_SIZE / max(h, w))
    sw, sh = max(1, round(w * scale)), max(1, round(h * scale))
    if scale < 1.0:
        lo_img = cv2.resize(rgb, (sw, sh), interpolation=cv2.INTER_AREA).astype(np.float32) / 255.0
        lo_a = cv2.resize(alpha, (sw, sh), interpolation=cv2.INTER_AREA)
    else:
        lo_img = rgb.astype(np.float32) / 255.0
        lo_a = alpha

    side = max(sw, sh) / 1024.0
    r1, r2 = max(3, int(90 * side)), max(3, int(6 * side))
    fg_lo, bg_lo = _blur_fusion_fields(lo_img, lo_a, r1, r2)

    if scale < 1.0:
        fg_field = cv2.resize(fg_lo, (w, h), interpolation=cv2.INTER_LINEAR)
        bg_field = cv2.resize(bg_lo, (w, h), interpolation=cv2.INTER_LINEAR)
    else:
        fg_field, bg_field = fg_lo, bg_lo

    # Only blend semi-transparent edge pixels; opaque pixels equal rgb, transparent pixels are zeroed for better PNG compression.
    out = rgb.copy()
    out[alpha <= 0.002] = 0
    edge = (alpha > 0.002) & (alpha < 0.996)
    if np.any(edge):
        a = alpha[edge, None]
        f = fg_field[edge]
        b = bg_field[edge]
        img_e = rgb[edge].astype(np.float32) / 255.0
        blended = np.clip(f + a * (img_e - a * f - (1.0 - a) * b), 0.0, 1.0)
        out[edge] = np.round(blended * 255.0).astype(np.uint8)
    return out
