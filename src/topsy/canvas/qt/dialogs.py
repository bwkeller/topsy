"""Qt dialogs and popups added during the UofM Spring 2025 capstone:

* importing custom colormaps from files
* manually setting vmin/vmax
* displaying particle information (e.g. averages within the selection sphere)
"""

from __future__ import annotations

import os
import re

import matplotlib as mpl
import numpy as np
from matplotlib.colors import ListedColormap, to_rgb
from PySide6 import QtWidgets, QtGui, QtCore

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from ...visualizer import Visualizer


def load_colormap(path: str) -> np.ndarray:
    """Load a colormap from a file, returning an (N, 4) RGBA numpy array.

    Supported formats: .npy arrays; text files containing hex colours (one per line, or as a
    bracketed comma-separated list); RGB rows (0-1 or 0-255); or CMYK rows (0-1 or percentages).
    """
    if path.endswith(".npy"):
        colors = np.asarray(np.load(path), dtype=np.float64)
        if colors.ndim != 2 or colors.shape[1] not in (3, 4):
            raise ValueError("Numpy colormap must have shape (N, 3) or (N, 4)")
        if colors.max() > 1.0:
            colors = colors / 255.0
        if colors.shape[1] == 3:
            colors = np.hstack([colors, np.ones((colors.shape[0], 1))])
        return colors

    with open(path, 'r') as f:
        content = f.read()

    if "[" in content and "#" in content and "," in content:
        # hex matrix style files: [#000000, #FFFFFF, #FF0000]
        content = content.strip("[] \n")
        lines = [l.strip() for l in content.split(",") if l.strip()]
    elif "[" in content and ";" in content:
        # matrix style files: [r g b; r g b; ...]
        content = content.strip("[] \n")
        lines = content.split(";")
    else:
        lines = content.splitlines()

    rgb_list = []

    for line in lines:
        line = line.strip().strip("[],'\"")

        if not line or ("style" in line.lower()) or ("format" in line.lower()):
            continue

        if re.match(r"^#([0-9a-fA-F]{6})$", line):
            rgb_list.append(to_rgb(line))
            continue

        try:
            parts = [float(p) for p in re.split(r"[,\s]+", line) if p]
        except ValueError:
            continue

        if len(parts) == 4:
            c, m, y, k = parts
            if any(v > 1.0 for v in (c, m, y, k)):
                # assume percentages
                c, m, y, k = [v / 100.0 for v in (c, m, y, k)]
            rgb_list.append([(1.0 - c) * (1.0 - k), (1.0 - m) * (1.0 - k), (1.0 - y) * (1.0 - k)])
        elif len(parts) == 3:
            if any(v > 1.0 for v in parts):
                # assume 0-255
                parts = [v / 255.0 for v in parts]
            rgb_list.append(parts)

    if not rgb_list:
        raise ValueError("No valid RGB/HEX values found")

    colors = np.array(rgb_list, dtype=np.float64)
    alpha = np.ones((colors.shape[0], 1), dtype=colors.dtype)
    return np.hstack([colors, alpha])


def _colormap_to_pixmap(cmap, width=256, height=24) -> QtGui.QPixmap:
    gradient = np.linspace(0, 1, width)
    rgba = (cmap(gradient) * 255).astype(np.uint8)
    rgba = np.ascontiguousarray(np.repeat(rgba[np.newaxis, :, :], height, axis=0))
    image = QtGui.QImage(rgba.data, width, height, 4 * width, QtGui.QImage.Format.Format_RGBA8888)
    return QtGui.QPixmap.fromImage(image.copy())


class CustomColormapDialog(QtWidgets.QDialog):
    """Dialog for importing a colormap from a file and applying it to the visualizer"""

    def __init__(self, visualizer: Visualizer, parent=None):
        super().__init__(parent)
        self._parent_canvas = parent
        self._visualizer = visualizer
        self.setWindowTitle("Import Colormap")
        self.setFixedSize(300, 150)
        self._pending_colormap = None

        current_name = self._current_colormap_name()
        if parent is not None and not current_name.startswith("imported_"):
            # remember the most recent non-imported colormap so that 'Reset' can return to it
            parent._colormap_before_import = current_name

        self._layout = QtWidgets.QVBoxLayout()
        self.setLayout(self._layout)

        import_color = QtWidgets.QPushButton("Import Colormap")
        import_color.clicked.connect(self.import_colormap)
        self._layout.addWidget(import_color)

        self._preview_bar = QtWidgets.QLabel(self)
        try:
            default_cmap = mpl.colormaps[current_name]
        except KeyError:
            default_cmap = mpl.colormaps["twilight_shifted"]
        self.update_preview_colormap(default_cmap)

        preview_layout = QtWidgets.QHBoxLayout()
        preview_layout.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        preview_layout.addWidget(self._preview_bar)
        self._layout.addLayout(preview_layout)

        button_layout = QtWidgets.QHBoxLayout()
        apply = QtWidgets.QPushButton("Apply")
        cancel = QtWidgets.QPushButton("Cancel")
        reset = QtWidgets.QPushButton("Reset")
        apply.clicked.connect(self.apply_colormap)
        cancel.clicked.connect(self.reject)
        reset.clicked.connect(self.reset_colormap)
        button_layout.addWidget(apply)
        button_layout.addWidget(cancel)
        button_layout.addWidget(reset)
        self._layout.addLayout(button_layout)

    def _current_colormap_name(self) -> str:
        return self._visualizer.colormap.get_parameter('colormap_name')

    def update_preview_colormap(self, cmap):
        self._preview_bar.setPixmap(_colormap_to_pixmap(cmap))

    def import_colormap(self):
        file_path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "Import Custom Colormap", "", "Colormap Files (*.csv *.npy *.txt)"
        )
        if not file_path:
            return

        try:
            colors = load_colormap(file_path)
            name = "imported_" + os.path.splitext(os.path.basename(file_path))[0]
            self._pending_colormap = ListedColormap(colors[:, :3], name=name)
            self.update_preview_colormap(self._pending_colormap)
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Error", f"Failed to load colormap:\n{str(e)}")

    def apply_colormap(self):
        if self._pending_colormap is not None:
            self._visualizer.set_colormap(self._pending_colormap)
            QtWidgets.QMessageBox.information(self, "Success", "Colormap applied.")
        else:
            QtWidgets.QMessageBox.warning(self, "No Colormap", "Please import a colormap.")

    def reset_colormap(self):
        """Reset to the most recently selected built-in (non-imported) colormap"""
        name = getattr(self._parent_canvas, "_colormap_before_import", None) or "twilight_shifted"
        if name not in mpl.colormaps:
            name = "twilight_shifted"
        self._pending_colormap = None
        self._visualizer.set_colormap(name)
        self.update_preview_colormap(mpl.colormaps[name])
        QtWidgets.QMessageBox.information(self, "Reset", f"Reset to colormap '{name}'.")


class VminVmaxDialog(QtWidgets.QDialog):
    """Dialog for manually entering the colormap vmin/vmax"""

    def __init__(self, visualizer: Visualizer, parent=None):
        super().__init__(parent)
        self._visualizer = visualizer
        self.setWindowTitle("Set vmin/vmax")
        self.setFixedSize(325, 150)

        self._layout = QtWidgets.QVBoxLayout()
        self.setLayout(self._layout)

        form_layout = QtWidgets.QFormLayout()

        self._vmin_input = QtWidgets.QLineEdit(self)
        self._vmin_input.setFixedWidth(150)
        self._vmin_input.setText(self.format_precision(self._visualizer.vmin))
        form_layout.addRow("vmin:", self._vmin_input)

        self._vmax_input = QtWidgets.QLineEdit(self)
        self._vmax_input.setFixedWidth(150)
        self._vmax_input.setText(self.format_precision(self._visualizer.vmax))
        form_layout.addRow("vmax:", self._vmax_input)

        form_layout.setVerticalSpacing(10)

        centered_layout = QtWidgets.QHBoxLayout()
        centered_layout.addStretch()
        centered_layout.addLayout(form_layout)
        centered_layout.addStretch()
        self._layout.addLayout(centered_layout)

        # temporary success/error message
        self.temp_label = QtWidgets.QLabel("")
        self.temp_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self._layout.addWidget(self.temp_label)

        button_layout = QtWidgets.QHBoxLayout()
        apply = QtWidgets.QPushButton("Apply")
        reset = QtWidgets.QPushButton("Reset")
        apply.clicked.connect(self.on_apply_vmin_vmax)
        reset.clicked.connect(self.on_reset_vmin_vmax)
        button_layout.addWidget(apply)
        button_layout.addWidget(reset)
        self._layout.addLayout(button_layout)

    def on_reset_vmin_vmax(self):
        self._visualizer.colormap_autorange()
        self._vmin_input.setText(self.format_precision(self._visualizer.vmin))
        self._vmax_input.setText(self.format_precision(self._visualizer.vmax))
        self.temp_message("Reset: vmin/vmax to default", success=True)

    def on_apply_vmin_vmax(self):
        try:
            vmin = float(self._vmin_input.text())
            vmax = float(self._vmax_input.text())
        except ValueError:
            self.temp_message("Error: vmin and vmax must be numeric values", success=False)
            return

        if vmin < vmax:
            self._visualizer.set_vmin_vmax(vmin, vmax)
            self._vmin_input.setText(self.format_precision(vmin))
            self._vmax_input.setText(self.format_precision(vmax))
            self.temp_message(f"Success: vmin set to {self.format_precision(vmin)} and "
                              f"vmax set to {self.format_precision(vmax)}", success=True)
        else:
            self.temp_message("Error: vmin must be less than vmax", success=False)

    def temp_message(self, message, success=True, duration=2000):
        self.temp_label.setText(message)
        self.temp_label.setStyleSheet("color: green; padding-top: 5px;" if success
                                      else "color: red; padding-top: 5px;")
        QtCore.QTimer.singleShot(duration, self.temp_label.clear)

    def format_precision(self, value):
        """Format a value with precision appropriate to the span of the data (e.g. iord has a very small span)"""
        if value is None:
            return ""
        vmin, vmax = self._visualizer.original_vmin, self._visualizer.original_vmax
        if vmin is None or vmax is None:
            vmin, vmax = self._visualizer.vmin, self._visualizer.vmax
        span = abs(vmax - vmin) if (vmin is not None and vmax is not None) else 1.0
        if span < 1e-5:
            return f"{value:.8e}"
        elif span < 0.001:
            return f"{value:.6f}"
        elif span < 0.1:
            return f"{value:.4f}"
        else:
            return f"{value:.2f}"


class ParticleInfoPopup(QtWidgets.QWidget):
    """Popup window to display selected particle details."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Particle Information")
        self.setGeometry(100, 100, 350, 250)
        self.setWindowFlags(QtCore.Qt.WindowType.Window)

        self._layout = QtWidgets.QVBoxLayout()
        self.label = QtWidgets.QLabel("No particle selected")
        self._layout.addWidget(self.label)

        self.close_button = QtWidgets.QPushButton("Close")
        self.close_button.clicked.connect(self.hide)
        self._layout.addWidget(self.close_button)

        self.setLayout(self._layout)

    @staticmethod
    def _format_value(value):
        if isinstance(value, (int, np.integer)):
            return str(value)
        try:
            return f"{float(value):.4g}"
        except (TypeError, ValueError):
            return str(value)

    def update_info(self, properties: dict):
        """Display (e.g. averaged) particle properties."""
        if not properties:
            self.label.setText("No particles found.")
        else:
            self.label.setText("\n".join(f"{key}: {self._format_value(value)}" for key, value in properties.items()))
        self.show()
