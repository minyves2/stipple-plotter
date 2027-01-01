"""Stipple Plotter GUI (PySide6). Left: parameters. Center: live mm-scale preview."""
from __future__ import annotations

import sys
import traceback

import numpy as np
from PIL import Image
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QKeySequence, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QMessageBox,
    QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout,
    QGroupBox, QHBoxLayout, QLabel, QMainWindow, QPushButton, QSlider, QVBoxLayout,
    QWidget,
)

from .core import Dot, Params, generate_dots, load_greyscale, serpentine_sort
from .svg_out import write_svg

DPI = 8  # preview px per mm


class ParamsPanel(QWidget):
    changed = None  # set by main window

    def __init__(self):
        super().__init__()
        self.setMinimumWidth(300)
        form = QFormLayout(self)

        self.out_w = QDoubleSpinBox(); self.out_w.setRange(10, 2000); self.out_w.setSuffix(" mm"); self.out_w.setValue(200)
        self.out_h = QDoubleSpinBox(); self.out_h.setRange(10, 2000); self.out_h.setSuffix(" mm"); self.out_h.setValue(200)
        self.dmin = QDoubleSpinBox(); self.dmin.setRange(0.0, 50); self.dmin.setDecimals(2); self.dmin.setSuffix(" mm"); self.dmin.setValue(0.5)
        self.dmax = QDoubleSpinBox(); self.dmax.setRange(0.1, 50); self.dmax.setDecimals(2); self.dmax.setSuffix(" mm"); self.dmax.setValue(3.0)
        self.spacing = QDoubleSpinBox(); self.spacing.setRange(0.0, 50); self.spacing.setDecimals(2); self.spacing.setSuffix(" mm"); self.spacing.setValue(0.5)
        self.angle = QDoubleSpinBox(); self.angle.setRange(0, 90); self.angle.setSuffix(" \u00b0"); self.angle.setValue(0)
        self.threshold = QDoubleSpinBox(); self.threshold.setRange(0.01, 1.0); self.threshold.setSingleStep(0.01); self.threshold.setValue(0.90)

        # Gamma: slider 1..50 mapping to 0.1..5.0 (value/10), linked spinbox
        self.gamma_spin = QDoubleSpinBox(); self.gamma_spin.setRange(0.1, 5.0); self.gamma_spin.setDecimals(1); self.gamma_spin.setSingleStep(0.1); self.gamma_spin.setValue(1.0)
        self.gamma_slider = QSlider(Qt.Horizontal); self.gamma_slider.setRange(1, 50); self.gamma_slider.setValue(10)
        self.gamma_slider.valueChanged.connect(lambda v: self.gamma_spin.setValue(v / 10))
        self.gamma_spin.valueChanged.connect(lambda v: self.gamma_slider.setValue(int(round(v * 10))))
        gamma_row = QWidget(); gl = QHBoxLayout(gamma_row); gl.setContentsMargins(0, 0, 0, 0)
        gl.addWidget(self.gamma_slider); gl.addWidget(self.gamma_spin)

        self.invert = QCheckBox("Invert (white-on-black source)")
        self.fit = QComboBox(); self.fit.addItems(["contain", "cover"])
        self.serpentine = QCheckBox("Serpentine plot order")

        form.addRow("Output width", self.out_w)
        form.addRow("Output height", self.out_h)
        form.addRow(QLabel("<b>Dots</b>"))
        form.addRow("Min dot diameter", self.dmin)
        form.addRow("Max dot diameter", self.dmax)
        form.addRow("Min dot spacing", self.spacing)
        form.addRow(QLabel("<b>Image mapping</b>"))
        form.addRow("Gamma", gamma_row)
        form.addRow("White threshold (no dot above)", self.threshold)
        form.addRow(self.invert)
        form.addRow("Fit into output size", self.fit)
        form.addRow(QLabel("<b>Grid</b>"))
        form.addRow("Grid angle", self.angle)
        form.addRow(self.serpentine)

        for wdg in (self.out_w, self.out_h, self.dmin, self.dmax, self.spacing,
                    self.angle, self.threshold, self.gamma_spin):
            wdg.valueChanged.connect(self._emit)
        self.invert.toggled.connect(self._emit)
        self.fit.currentIndexChanged.connect(self._emit)
        self.serpentine.toggled.connect(self._emit)

    def _emit(self):
        if self.changed:
            self.changed()

    def params(self) -> Params:
        return Params(
            output_w_mm=self.out_w.value(), output_h_mm=self.out_h.value(),
            dmin_mm=self.dmin.value(), dmax_mm=self.dmax.value(),
            spacing_mm=self.spacing.value(), grid_angle_deg=self.angle.value(),
            threshold=self.threshold.value(), gamma=self.gamma_spin.value(),
            invert=self.invert.isChecked(), fit=self.fit.currentText(),
        )


class Preview(QWidget):
    def __init__(self):
        super().__init__()
        self.dots: list[Dot] = []
        self.params: Params | None = None
        self.source: Image.Image | None = None
        self.zoom = 1.0
        self.show_source = True
        self.setMinimumSize(400, 400)

    def set_result(self, dots, params, source):
        self.dots, self.params, self.source = dots, params, source
        self.update()

    def paintEvent(self, ev):
        qp = QPainter(self)
        qp.fillRect(self.rect(), QColor("#ffffff"))
        if not self.params:
            qp.setPen(QColor("#888888"))
            qp.drawText(self.rect(), Qt.AlignCenter, "Open a greyscale image (File > Open image…, Ctrl+O)")
            qp.end()
            return
        # Auto-fit: scale so the whole output canvas fits the widget.
        fit = min(self.width() / self.params.output_w_mm,
                  self.height() / self.params.output_h_mm)
        scale = fit * self.zoom
        # mm ruler background grid every 10mm
        qp.setPen(QPen(QColor("#dddddd")))
        for x in range(0, int(self.params.output_w_mm) + 1, 10):
            qp.drawLine(int(x * scale), 0, int(x * scale), int(self.params.output_h_mm * scale))
        for y in range(0, int(self.params.output_h_mm) + 1, 10):
            qp.drawLine(0, int(y * scale), int(self.params.output_w_mm * scale), int(y * scale))
        if self.source and self.show_source:
            pm = QPixmap.fromImage(self._source_qimage())
            tw, th = int(self.params.output_w_mm * scale), int(self.params.output_h_mm * scale)
            qp.drawPixmap(0, 0, pm.scaled(tw, th, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        qp.setBrush(QBrush(QColor("#000000")))
        qp.setPen(Qt.NoPen)
        for d in self.dots:
            r = d.d_mm / 2 * scale
            if r < 0.4:
                r = 0.4
            qp.drawEllipse(int(d.x_mm * scale - r), int(d.y_mm * scale - r), int(2 * r), int(2 * r))
        qp.end()

    def _source_qimage(self):
        img = self.source
        data = np.asarray(img.convert("RGB"))
        h, w, ch = data.shape
        from PySide6.QtGui import QImage
        return QImage(data.copy(), w, h, ch * w, QImage.Format_RGB888)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Stipple Plotter (mm)")
        self.source: Image.Image | None = None
        self.debounce = QTimer(self); self.debounce.setSingleShot(True); self.debounce.setInterval(150)
        self.debounce.timeout.connect(self.recompute)

        self.panel = ParamsPanel()
        self.panel.changed = lambda: self.debounce.start()

        self.preview = Preview()
        self.info = QLabel("Open a greyscale image to begin (File > Open image…, Ctrl+O).")

        left = QGroupBox("Parameters")
        lv = QVBoxLayout(left); lv.addWidget(self.panel); lv.addStretch(1)
        open_btn = QPushButton("Open image…")
        open_btn.clicked.connect(self.open_image)
        save_btn = QPushButton("Save SVG…")
        save_btn.clicked.connect(self.save_svg)
        lv.addWidget(open_btn); lv.addWidget(save_btn)

        # Everything is parented through ONE layout tree attached to the central widget.
        layout = QHBoxLayout()
        layout.addWidget(left, 0)
        layout.addWidget(self.preview, 1)
        root = QVBoxLayout()
        root.addLayout(layout, 1)
        root.addWidget(self.info)
        central = QWidget()
        central.setLayout(root)
        self.setCentralWidget(central)

        menu = self.menuBar().addMenu("&File")
        act_open = menu.addAction("&Open image…")
        act_open.setShortcut(QKeySequence("Ctrl+O"))
        act_open.triggered.connect(self.open_image)
        menu.addSeparator()
        act_save = menu.addAction("&Save SVG…")
        act_save.setShortcut(QKeySequence("Ctrl+S"))
        act_save.triggered.connect(self.save_svg)
        act_quit = menu.addAction("E&xit")
        act_quit.setShortcut(QKeySequence("Ctrl+Q"))
        act_quit.triggered.connect(self.close)

        self.resize(1200, 800)

    def open_image(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open image", "", "Images (*.png *.jpg *.jpeg *.bmp *.tif *.tiff)")
        if not path:
            return
        self.source = load_greyscale(path, invert=False)
        self.info.setText(f"Loaded {self.source.size[0]}\u00d7{self.source.size[1]} px, computing dots…")
        QApplication.processEvents()
        self.recompute()

    def recompute(self):
        if not self.source:
            return
        try:
            self._recompute()
        except Exception:
            traceback.print_exc()
            QMessageBox.critical(self, "Error", traceback.format_exc())

    def _recompute(self):
        p = self.panel.params()
        errs = p.validate()
        if errs:
            self.info.setText("\u26a0 " + " ".join(errs))
            return
        img = self.source if not self.panel.invert.isChecked() else self.source.point(lambda v: 255 - v)
        dots = generate_dots(img, p)
        if self.panel.serpentine.isChecked():
            dots = serpentine_sort(dots)
        self.preview.set_result(dots, p, img)
        self.info.setText(f"{len(dots)} dots \u00b7 {p.output_w_mm:.0f}\u00d7{p.output_h_mm:.0f} mm \u00b7 gamma {p.gamma:.1f}")

    def save_svg(self):
        if not self.preview.dots:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save SVG", "stipple.svg", "SVG (*.svg)")
        if path:
            write_svg(path, self.preview.dots, self.preview.params)


def main():
    app = QApplication(sys.argv)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
