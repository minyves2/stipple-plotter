"""SVG export: one black circle per dot, sizes in millimetres."""
from __future__ import annotations

from .core import Dot, Params


def fmt(v: float) -> str:
    s = f"{v:.3f}".rstrip("0").rstrip(".")
    return s if s else "0"


def write_svg(path: str, dots: list[Dot], p: Params) -> None:
    w, h = fmt(p.output_w_mm), fmt(p.output_h_mm)
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}mm" height="{h}mm" '
        f'viewBox="0 0 {w} {h}">',
        '<g fill="#000000" stroke="none">',
    ]
    for d in dots:
        lines.append(
            f'<circle cx="{fmt(d.x_mm)}" cy="{fmt(d.y_mm)}" r="{fmt(d.d_mm / 2)}"/>'
        )
    lines.append("</g>")
    lines.append("</svg>")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
