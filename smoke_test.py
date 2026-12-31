#!/usr/bin/env python3
"""CLI smoke test for the stipple engine (no GUI needed).

Creates a synthetic gradient image, generates dots, writes test.svg,
and validates the non-overlap constraint on a sample.
"""
import math
import os

from stipple.core import Dot, Params, generate_dots, serpentine_sort
from stipple.svg_out import write_svg

try:
    from PIL import Image
except ImportError:
    raise SystemExit("Install deps first: pip install -r requirements.txt")

# Synthetic image: horizontal gradient black (left) -> white (right), 400x400
img = Image.new("L", (400, 400))
img.putdata([int(255 * (x / 399)) for y in range(400) for x in range(400)])
img.save("test_input.png")

p = Params()
dots = generate_dots(img, p)
print(f"generated {len(dots)} dots")

# Non-overlap check (same-row and half-drop diagonal neighbours)
worst = 1e9
for d in dots:
    for e in dots:
        if d is e:
            continue
        dx, dy = d.x_mm - e.x_mm, d.y_mm - e.y_mm
        dist = math.hypot(dx, dy)
        if dist < 1e-6:
            worst = -1
            break
        if dist < 1.0:  # only near neighbours matter
            worst = min(worst, dist - (d.d_mm + e.d_mm) / 2)
print(f"worst edge gap: {worst:.3f} mm (must be >= {p.spacing_mm})")

dots = serpentine_sort(dots)
write_svg("test_output.svg", dots, p)
print("wrote test_output.svg,", os.path.getsize("test_output.svg"), "bytes")
