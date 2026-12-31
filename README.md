# Stipple Plotter

Converts greyscale raster images into plotter-ready SVGs made of non-overlapping
black dots on a half-drop grid. Dot size follows the grey value (black = biggest
dot, white = no dot). **All units are millimetres.**

## Install

```
pip install -r requirements.txt
```

## Run

```
# GUI
python -m stipple.main

# Engine smoke test (no GUI)
python smoke_test.py
```

## Use

1. **Open image…** — load any PNG/JPEG/TIFF/BMP; it is converted to greyscale.
2. Adjust parameters on the left (preview re-renders live, debounced):
   - **Output size** in mm (SVG is emitted with `width="…mm" height="…mm"`).
   - **Min / Max dot diameter** in mm.
   - **Min dot spacing** in mm (edge-to-edge; the grid pitch is derived as
     `max dot + spacing`, guaranteeing no overlap).
   - **Gamma** slider (0.1–5.0): shapes the grey→size curve. <1 brightens
     (fewer/smaller dots in midtones), >1 darkens (more/bigger dots). 1.0 = linear.
   - **White threshold** — grey above this gets no dot.
   - **Grid angle**, **invert**, **contain/cover** fit.
   - **Serpentine plot order** — sorts dots row-by-row, alternating direction,
     to minimize plotter head travel.
3. **Save SVG…** — one black <circle> per dot, coordinates in mm.

## Layout of the code

- `stipple/core.py` — parameters, half-drop grid sampling, gamma, grey→diameter mapping, serpentine sort.
- `stipple/svg_out.py` — SVG writer.
- `stipple/main.py` — PySide6 GUI (left parameters, centre live mm-scale preview with 10 mm grid and source overlay).
- `smoke_test.py` — headless test: builds a gradient image, checks the non-overlap constraint, writes `test_output.svg`.

## Notes

- Non-overlap is guaranteed by construction: the row pitch is `pitch·√3/2` with
  `pitch = dmax + spacing`, so every neighbour centre distance is at least one
  pitch and the worst-case edge gap equals the requested spacing (verified by
  neighbour enumeration).
