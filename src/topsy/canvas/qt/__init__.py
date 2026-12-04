from __future__ import annotations


import PySide6 # noqa: F401 (need to import to select the qt backend)
from PySide6 import QtWidgets, QtGui, QtCore

from rendercanvas.qt import RenderCanvas, QRenderWidget, loop

from .colormap import ColorMapControls
from .lineedit import MyLineEdit
from .recording import RecordingSettingsDialog, VisualizationRecorderWithQtProgressbar
from .dialogs import CustomColormapDialog, VminVmaxDialog, ParticleInfoPopup
from .. import VisualizerCanvasBase
from ...drawreason import DrawReason

import os
import logging

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    pass


logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

def _get_icon(name):
    this_dir = os.path.dirname(os.path.abspath(__file__))
    return QtGui.QIcon(os.path.join(this_dir, "icons", name))


class VisualizerCanvas(VisualizerCanvasBase, RenderCanvas):

    _all_instances = []
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._all_instances.append(self)

        self.popup = ParticleInfoPopup()  # shows e.g. average properties of particles within the sphere
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.StrongFocus)

        self._toolbar = QtWidgets.QToolBar()
        self._toolbar.setIconSize(QtCore.QSize(16, 16))

        # setup toolbar to show text and icons
        self._toolbar.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonTextBesideIcon)

        self._load_icons()

        self._record_action = QtGui.QAction(self._record_icon, "Record", self)
        self._record_action.triggered.connect(self.on_click_record)

        self._save_action = QtGui.QAction(self._save_icon, "Snapshot", self)
        self._save_action.triggered.connect(self.on_click_save)

        self._save_movie_action = QtGui.QAction(self._save_movie_icon, "Save mp4", self)
        self._save_movie_action.triggered.connect(self.on_click_save_movie)
        self._save_movie_action.setDisabled(True)

        self._save_script_action = QtGui.QAction(self._export_icon, "Save timestream", self)
        self._save_script_action.triggered.connect(self.on_click_save_script)
        self._save_script_action.setDisabled(True)

        self._load_script_action = QtGui.QAction(self._import_icon, "Load timestream", self)
        self._load_script_action.triggered.connect(self.on_click_load_script)

        self._link_action = QtGui.QAction(self._unlinked_icon, "Link to other windows", self)
        self._link_action.setIconText("Link")
        self._link_action.triggered.connect(self.on_click_link)




        self._cmap_icon = _get_icon("rgb.png")
        self._open_cmap = QtGui.QAction(self._cmap_icon, "Color", self)

        self._splitscreen_action = QtGui.QAction(self._splitscreen_icon, "Splitscreen", self)
        self._splitscreen_action.setCheckable(True)
        self._splitscreen_action.triggered.connect(self.on_click_splitscreen)

        self._sphere_toggle = QtGui.QAction("Sphere", self)
        self._sphere_toggle.setCheckable(True)
        self._sphere_toggle.setChecked(False)
        self._sphere_toggle.triggered.connect(lambda checked: self._visualizer.toggle_sphere_visibility(checked))

        # contrast slider shifts vmin/vmax to boost dark or bright areas
        self._contrast_slider = QtWidgets.QSlider(QtCore.Qt.Orientation.Horizontal)
        self._contrast_slider.setMinimum(50)
        self._contrast_slider.setMaximum(150)
        self._contrast_slider.setValue(100)
        self._contrast_slider.setFixedWidth(150)
        self._contrast_slider.valueChanged.connect(self.on_contrast_slider_changed)

        self._set_vmin_vmax_action = QtGui.QAction(self._minmax_icon, "Set vmin/vmax", self)
        self._set_vmin_vmax_action.triggered.connect(self.on_click_set_vmin_vmax)

        self._import_colormap_action = QtGui.QAction(self._import_cmap_icon, "Import Colormap", self)
        self._import_colormap_action.triggered.connect(self.on_click_import_colormap)



        self._toolbar.addAction(self._load_script_action)
        self._toolbar.addAction(self._save_script_action)
        self._toolbar.addAction(self._record_action)
        self._toolbar.addAction(self._save_movie_action)

        self._toolbar.addSeparator()
        self._toolbar.addAction(self._save_action)
        self._toolbar.addSeparator()

        self._toolbar.addAction(self._open_cmap)

        self._toolbar.addSeparator()


        self._toolbar.addAction(self._link_action)
        self._toolbar.addAction(self._sphere_toggle)
        self._toolbar.addSeparator()
        self._toolbar.addAction(self._splitscreen_action)
        self._toolbar.addSeparator()
        self._toolbar.addWidget(QtWidgets.QLabel("Contrast"))
        self._toolbar.addWidget(self._contrast_slider)
        self._toolbar.addSeparator()
        self._toolbar.addAction(self._set_vmin_vmax_action)
        self._toolbar.addSeparator()
        self._toolbar.addAction(self._import_colormap_action)
        self._recorder = None

        # second view for split-screen mode, which mirrors the main view
        self._splitscreen_enabled = False
        self._second_subwidget = None

        # now replace the wgpu layout with our own
        layout = self.layout()
        layout.removeWidget(self._subwidget)

        self._splitter = QtWidgets.QSplitter(QtCore.Qt.Orientation.Horizontal)
        self._splitter.addWidget(self._subwidget)
        self._splitter.setChildrenCollapsible(False)

        our_layout = PySide6.QtWidgets.QVBoxLayout()
        our_layout.addWidget(self._splitter)
        our_layout.addWidget(self._toolbar)
        our_layout.setContentsMargins(0, 0, 0, 0)
        our_layout.setSpacing(0)

        self._toolbar.adjustSize()

        self._toolbar_update_timer = QtCore.QTimer(self)
        self._toolbar_update_timer.timeout.connect(self._update_toolbar)
        self._toolbar_update_timer.start(100)

        layout.addLayout(our_layout)
        self.call_later(0, self._prepare_colormap_pane)

    def _prepare_colormap_pane(self):
        if hasattr(self, '_cmap_connection'):
            self._open_cmap.disconnect(self._cmap_connection)

        self._colormap_controls = ColorMapControls(self)

        self._cmap_connection = self._open_cmap.triggered.connect(self._colormap_controls.open)


    def __del__(self):
        try:
            self._all_instances.remove(self)
        except ValueError:
            pass
        super().__del__()

    def _load_icons(self):
        self._record_icon = _get_icon("record.png")
        self._stop_icon = _get_icon("stop.png")
        self._save_icon = _get_icon("camera.png")
        self._linked_icon = _get_icon("linked.png")
        self._unlinked_icon = _get_icon("unlinked.png")
        self._save_movie_icon = _get_icon("movie.png")
        self._import_icon = _get_icon("load_script.png")
        self._export_icon = _get_icon("save_script.png")
        self._minmax_icon = _get_icon("elevator.png")
        self._import_cmap_icon = _get_icon("pallete.png")
        self._splitscreen_icon = _get_icon("splitscreen.png")

    def on_contrast_slider_changed(self, value):
        # slider runs from 50 to 150; the visualizer expects 0.5 to 1.5
        self._visualizer.set_colormap_exponent(value / 100)

    def on_click_set_vmin_vmax(self):
        dialog = VminVmaxDialog(self._visualizer, parent=self)
        dialog.exec()

    def on_click_import_colormap(self):
        dialog = CustomColormapDialog(self._visualizer, parent=self)
        dialog.exec()

    def on_click_splitscreen(self):
        """Toggle split-screen mode, in which a second view mirrors the main view."""
        self._splitscreen_enabled = self._splitscreen_action.isChecked()

        if self._splitscreen_enabled:
            if self._second_subwidget is None:
                self._second_subwidget = QRenderWidget(self._splitter, update_mode="ondemand")
                self._second_subwidget.setMinimumSize(100, 100)
                self._second_context = self._second_subwidget.get_context("wgpu")
                self._second_context.configure(device=self._visualizer.device,
                                               format=self._visualizer.canvas_format)
                self._splitter.addWidget(self._second_subwidget)
            self._second_subwidget.show()
            self._splitter.setSizes([self._splitter.width() // 2] * 2)
            self._visualizer.enable_split_view(self._second_subwidget)
            self._request_second_draw()
        else:
            self._visualizer.disable_split_view()
            if self._second_subwidget is not None:
                self._second_subwidget.hide()

    def _draw_second_view(self):
        if not self._splitscreen_enabled or self._second_subwidget is None:
            return
        texture_view = self._second_context.get_current_texture().create_view()
        self._visualizer.draw(DrawReason.PRESENTATION_CHANGE, target_texture_view=texture_view)

    def _request_second_draw(self):
        if getattr(self, "_splitscreen_enabled", False) and self._second_subwidget is not None:
            self._second_subwidget.request_draw(self._draw_second_view)

    def on_click_record(self):

        if self._recorder is None or not self._recorder.recording:
            logger.info("Starting recorder")
            self._recorder = VisualizationRecorderWithQtProgressbar(self._visualizer, self)
            self._recorder.record()
            self._record_action.setIconText("Stop")
            self._record_action.setIcon(self._stop_icon)
        else:
            logger.info("Stopping recorder")
            self._recorder.stop()
            self._record_action.setIconText("Record")
            self._record_action.setIcon(self._record_icon)

    def on_click_save_movie(self):
        # show the options dialog first:
        dialog = RecordingSettingsDialog(self)
        dialog.exec()
        if dialog.result() == QtWidgets.QDialog.DialogCode.Accepted:
            fd = QtWidgets.QFileDialog(self)
            fname, _ = fd.getSaveFileName(self, "Save video", "", "MP4 (*.mp4)")
            if fname:
                logger.info("Saving video to %s", fname)
                self._recorder.save_mp4(fname, show_colorbar=dialog.show_colorbar,
                                        show_scalebar=dialog.show_scalebar,
                                        fps=dialog.fps,
                                        resolution=dialog.resolution,
                                        smooth=dialog.smooth,
                                        set_vmin_vmax=dialog.set_vmin_vmax,
                                        set_quantity=dialog.set_quantity)
                QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(fname))

    def on_click_save(self):
        fd = QtWidgets.QFileDialog(self)
        fname, _ = fd.getSaveFileName(self, "Save snapshot", "", "PNG (*.png);; PDF (*.pdf);; numpy (*.npy)")
        if fname:
            logger.info("Saving snapshot to %s", fname)
            self._visualizer.save(fname)
            QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(fname))

    def on_click_save_script(self):
        fd = QtWidgets.QFileDialog(self)
        fname, _ = fd.getSaveFileName(self, "Save camera movements", "", "Python Pickle (*.pickle)")
        if fname:
            logger.info("Saving timestream to %s", fname)
            self._recorder.save_timestream(fname)

    def on_click_load_script(self):
        fd = QtWidgets.QFileDialog(self)
        fname, _ = fd.getOpenFileName(self, "Load camera movements", "", "Python Pickle (*.pickle)")
        if fname:
            logger.info("Loading timestream from %s", fname)
            self._recorder = VisualizationRecorderWithQtProgressbar(self._visualizer, self)
            self._recorder.load_timestream(fname)


    def on_click_link(self):
        if self._visualizer.is_synchronizing():
            logger.info("Stop synchronizing")
            self._visualizer.stop_synchronizing()
        else:
            logger.info("Start synchronizing")
            from ... import view_synchronizer
            synchronizer = view_synchronizer.ViewSynchronizer()
            for instance in self._all_instances:
                synchronizer.add_view(instance._visualizer)

    def _update_toolbar(self):
        if self._recorder is not None or len(self._all_instances)<2:
            self._link_action.setDisabled(True)
        else:
            self._link_action.setDisabled(False)
            if self._visualizer.is_synchronizing():
                self._link_action.setIcon(self._linked_icon)
                self._link_action.setIconText("Unlink")
            else:
                self._link_action.setIcon(self._unlinked_icon)
                self._link_action.setIconText("Link")
        if self._recorder is not None and not self._recorder.recording:
            self._save_movie_action.setDisabled(False)
            self._save_script_action.setDisabled(False)
        else:
            self._save_movie_action.setDisabled(True)
            self._save_script_action.setDisabled(True)




    def request_draw(self, function=None):
        # As a side effect, wgpu gui layer stores our function call, to enable it to be
        # repainted later. But we want to distinguish such repaints and handle them
        # differently, so we need to replace the function with our own
        call_count = 0
        def function_wrapper():
            nonlocal call_count
            if call_count == 0:
                function()
            else:
                # we have been cached!
                self._visualizer.draw(DrawReason.PRESENTATION_CHANGE)
            call_count += 1
            self._request_second_draw()

        super().request_draw(function_wrapper)

    @classmethod
    def call_later(cls, delay, fn, *args):
        loop.call_later(delay, fn, *args)
