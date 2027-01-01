"""Core stipple engine: half-drop grid sampling, gamma, grey -> dot diameter.

All units are millimetres.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from PIL import Image


@dataclass
class Params:
    output_w_mm: float = 200.0
    output_h_mm: float = 200.0
    dmin_mm: float = 0.5        # dot diameter at the lightest grey that gets a dot
    dmax_mm: float = 3.0        # dot diameter at pure black
    spacing_mm: float = 0.5     # minimum edge-to-edge distance between dots
    grid_angle_deg: float = 0.0 # rotation of the half-drop grid
    threshold: float = 0.90     # normalized grey >= threshold -> no dot (1.0 = white)
    gamma: float = 1.0          # <1 brightens (smaller dots), >1 darkens (bigger dots)
    invert: bool = False
    fit: str = "contain"        # "contain" | "cover"
    sample_patch: int = 2       # patch radius (px) averaged for sampling; 0 = point sample

    def pitch(self) -> float:
        """Center-to-center pitch: max dot + spacing (or tighter if user sets)."""
        return self.dmax_mm + self.spacing_mm

    def row_pitch(self) -> float:
        """Half-drop vertical row pitch.

        With a p/2 horizontal offset per row, the tightest neighbour is diagonal.
        Setting row pitch to pitch*sqrt(3)/2 makes every neighbour center
        distance exactly one pitch, so the worst-case edge gap equals spacing.
        """
        return self.pitch() * math.sqrt(3) / 2

    def validate(self) -> list[str]:
        errs = []
        if self.dmin_mm > self.dmax_mm:
            errs.append("Min dot diameter must be <= max dot diameter.")
        if self.dmin_mm < 0 or self.dmax_mm <= 0:
            errs.append("Dot diameters must be positive.")
        if self.spacing_mm < 0:
            errs.append("Spacing must be >= 0.")
        if self.output_w_mm <= 0 or self.output_h_mm <= 0:
            errs.append("Output size must be positive.")
        if self.gamma <= 0:
            errs.append("Gamma must be positive.")
        return errs


@dataclass
class Dot:
    x_mm: float
    y_mm: float
    d_mm: float


def load_greyscale(path: str, invert: bool = False) -> Image.Image:
    img = Image.open(path).convert("L")
    if invert:
        img = img.point(lambda v: 255 - v)
    return img


def _fit_transform(img: Image.Image, p: Params) -> tuple[float, float, float, float]:
    """Return (scale, offset_x, offset_y) mapping image pixels -> output mm."""
    iw, ih = img.size
    sx = p.output_w_mm / iw
    sy = p.output_h_mm / ih
    if p.fit == "cover":
        s = max(sx, sy)
    else:  # contain
        s = min(sx, sy)
    ox = (p.output_w_mm - iw * s) / 2
    oy = (p.output_h_mm - ih * s) / 2
    return s, ox, oy


def generate_dots(img: Image.Image, p: Params) -> list[Dot]:
    """Sample the image on a rotated half-drop grid and return dots."""
    if p.validate():
        raise ValueError("; ".join(p.validate()))

    arr = np.asarray(img, dtype=np.float64) / 255.0  # 0=black .. 1=white
    h, w = arr.shape
    s, ox, oy = _fit_transform(img, p)

    # Gamma on normalized brightness (after invert). 1/g so gamma>1 = darker = bigger dots.
    g = 1.0 / p.gamma
    arr_gamma = arr ** g

    pitch = p.pitch()
    rp = p.row_pitch()
    angle = math.radians(p.grid_angle_deg)
    cos_a, sin_a = math.cos(angle), math.sin(angle)

    dots: list[Dot] = []
    # Iterate enough rows/cols in unrotated grid space to cover the rotated output.
    span = math.hypot(p.output_w_mm, p.output_h_mm)
    n_rows = int(span / rp) + 2
    n_cols = int(span / pitch) + 2
    y0 = (p.output_h_mm - span) / 2
    x0 = (p.output_w_mm - span) / 2

    for r in range(n_rows):
        y_grid = y0 + r * rp
        x_off = (pitch / 2) if (r % 2) else 0.0  # half-drop offset
        for c in range(n_cols):
            x_grid = x0 + c * pitch + x_off
            # rotate grid point about output center
            cx, cy = p.output_w_mm / 2, p.output_h_mm / 2
            dx, dy = x_grid - cx, y_grid - cy
            x = cx + dx * cos_a - dy * sin_a
            y = cy + dx * sin_a + dy * cos_a
            if not (0 <= x <= p.output_w_mm and 0 <= y <= p.output_h_mm):
                continue
            # map output mm -> image pixel, sample a small patch average
            px = (x - ox) / s
            py = (y - oy) / s
            if not (0 <= px < w and 0 <= py < h):
                continue  # outside image (letterboxed)
            rad = p.sample_patch
            x0p, x1p = max(0, int(px) - rad), min(w, int(px) + rad + 1)
            y0p, y1p = max(0, int(py) - rad), min(h, int(py) + rad + 1)
            val = float(arr_gamma[y0p:y1p, x0p:x1p].mean())  # 0=black .. 1=white
            if val >= p.threshold:
                continue
            t = 1.0 - val / p.threshold  # 0 at threshold, 1 at black
            d = p.dmin_mm + t * (p.dmax_mm - p.dmin_mm)
            if d <= 0:
                continue
            dots.append(Dot(x_mm=x, y_mm=y, d_mm=d))
    return dots


def serpentine_sort(dots: list[Dot]) -> list[Dot]:
    """Sort dots row by row, alternating direction, to minimize plotter travel."""
    if not dots:
        return []
    key_y = lambda d: round(d.y_mm, 3)
    rows: dict[float, list[Dot]] = {}
    for d in dots:
        rows.setdefault(key_y(d), []).append(d)
    out: list[Dot] = []
    for i, y in enumerate(sorted(rows)):
        row = sorted(rows[y], key=lambda d: d.x_mm, reverse=(i % 2 == 1))
        out.extend(row)
    return out
