from __future__ import annotations

import numpy as np
import wgpu

from .line import Line


class SphereOverlay(Line):
    """A wireframe sphere drawn in simulation coordinates, used for 3D region selection."""

    def __init__(self, visualizer, position=(0, 0, 0), radius=1.0, segments=32, color=(1, 1, 0, 1), width=2.0):
        self._position = np.array(position, dtype=np.float32)
        self._radius = float(radius)
        self._segments = segments

        self._update_line_segments()

        super().__init__(visualizer, None, color, width)

    def _generate_wireframe_sphere(self):
        """
        Generate latitudinal and longitudinal lines forming a wireframe sphere.

        Returns an array of shape (2*N, 4), where consecutive pairs of rows are the start and end
        of each line segment.
        """
        lines = []
        pos = self._position
        r = self._radius
        seg = self._segments

        # Latitude rings (parallel to XY plane)
        for i in range(1, seg):
            lat = np.pi * i / seg
            z = r * np.cos(lat)
            ring_radius = r * np.sin(lat)
            for j in range(seg):
                theta1 = 2 * np.pi * j / seg
                theta2 = 2 * np.pi * (j + 1) / seg
                p1 = pos + np.array([ring_radius * np.cos(theta1), ring_radius * np.sin(theta1), z])
                p2 = pos + np.array([ring_radius * np.cos(theta2), ring_radius * np.sin(theta2), z])
                lines.append((*p1, 1.0))
                lines.append((*p2, 1.0))

        # Longitude lines
        for j in range(seg):
            theta = 2 * np.pi * j / seg
            for i in range(seg):
                phi1 = np.pi * i / seg
                phi2 = np.pi * (i + 1) / seg
                p1 = pos + r * np.array([
                    np.sin(phi1) * np.cos(theta),
                    np.sin(phi1) * np.sin(theta),
                    np.cos(phi1)
                ])
                p2 = pos + r * np.array([
                    np.sin(phi2) * np.cos(theta),
                    np.sin(phi2) * np.sin(theta),
                    np.cos(phi2)
                ])
                lines.append((*p1, 1.0))
                lines.append((*p2, 1.0))

        return np.array(lines, dtype=np.float32)

    def _update_line_segments(self):
        path = self._generate_wireframe_sphere()
        self._line_starts = np.ascontiguousarray(path[::2, :])
        self._line_ends = np.ascontiguousarray(path[1::2, :])

    def _upload_and_redraw(self):
        self._update_line_segments()
        self._device.queue.write_buffer(self._vertex_buffer_starts, 0, self._line_starts)
        self._device.queue.write_buffer(self._vertex_buffer_ends, 0, self._line_ends)
        self._visualizer.invalidate()

    def set_position_and_radius(self, position, radius):
        self._position = np.array(position, dtype=np.float32)
        self._radius = float(radius)
        self._upload_and_redraw()

    def set_radius(self, radius):
        self._radius = float(radius)
        self._upload_and_redraw()

    def move_by(self, delta):
        self._position = self._position + np.array(delta, dtype=np.float32)
        self._upload_and_redraw()

    @property
    def position(self):
        return self._position

    @property
    def radius(self):
        return self._radius

    def encode_render_pass(self, command_encoder: wgpu.GPUCommandEncoder,
                           target_texture_view: wgpu.GPUTextureView):
        # as for SimCube, render the sphere in simulation coordinates as a 3d object
        self._params["transform"] = (
            self._visualizer._sph.last_transform_params["transform"]
            @ self._visualizer.sph_clipspace_to_screen_clipspace_matrix()
        )
        super().encode_render_pass(command_encoder, target_texture_view)
