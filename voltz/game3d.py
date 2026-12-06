"""A small software 3D renderer for Voltz, built on the 2D game loop.

The built-in ``game3d(settings)`` function accepts the same settings map as
``game()`` but gives the ``draw`` callback a ``world`` object instead of a flat
``screen``.  The world has a camera, a ground grid, lines, points, polygons and
shaded cubes.  Everything is projected to the Tkinter canvas with a simple
perspective transform, so it works on any Python build with Tkinter and no
extra graphics packages.
"""

from __future__ import annotations

import math

from .game import Game
from .values import NativeFunction, is_number

NEAR = 0.05


def _shade(color: str, factor: float) -> str:
    """Darken or brighten a ``#rrggbb`` colour for a cube face."""
    if len(color) == 7 and color.startswith("#"):
        try:
            red = int(color[1:3], 16)
            green = int(color[3:5], 16)
            blue = int(color[5:7], 16)
        except ValueError:
            return color
        red = max(0, min(255, int(red * factor)))
        green = max(0, min(255, int(green * factor)))
        blue = max(0, min(255, int(blue * factor)))
        return f"#{red:02x}{green:02x}{blue:02x}"
    return color


class Game3D(Game):
    """A game window with a perspective 3D camera."""

    def __init__(self, interp, settings: dict, node) -> None:
        self.cam_x = 0.0
        self.cam_y = 1.6
        self.cam_z = -6.0
        self.yaw = 0.0
        self.pitch = 0.0
        self.fov_degrees = 60.0
        self.focal = 1.0
        super().__init__(interp, settings, node)

    # ------------------------------------------------------------------
    # Camera maths
    # ------------------------------------------------------------------
    def _to_camera(self, x: float, y: float, z: float):
        """World point -> camera space.  +Z is forward, +Y is up."""
        dx = x - self.cam_x
        dy = y - self.cam_y
        dz = z - self.cam_z

        cy = math.cos(self.yaw)
        sy = math.sin(self.yaw)
        x1 = dx * cy - dz * sy
        z1 = dx * sy + dz * cy

        cp = math.cos(self.pitch)
        sp = math.sin(self.pitch)
        y2 = dy * cp - z1 * sp
        z2 = dy * sp + z1 * cp
        return x1, y2, z2

    def _project_camera(self, x: float, y: float, z: float):
        if z < NEAR:
            return None
        scale = self.focal / z
        return (
            self.width / 2 + x * scale,
            self.height / 2 - y * scale,
            z,
        )

    def _project(self, x: float, y: float, z: float):
        return self._project_camera(*self._to_camera(x, y, z))

    # ------------------------------------------------------------------
    # Drawing helpers
    # ------------------------------------------------------------------
    def _line_3d(
        self,
        x1: float,
        y1: float,
        z1: float,
        x2: float,
        y2: float,
        z2: float,
        color: str,
        width: int,
        node,
    ) -> None:
        a = self._to_camera(x1, y1, z1)
        b = self._to_camera(x2, y2, z2)

        if a[2] <= NEAR and b[2] <= NEAR:
            return
        if a[2] <= NEAR:
            t = (NEAR - a[2]) / (b[2] - a[2])
            a = (
                a[0] + t * (b[0] - a[0]),
                a[1] + t * (b[1] - a[1]),
                NEAR,
            )
        elif b[2] <= NEAR:
            t = (NEAR - b[2]) / (a[2] - b[2])
            b = (
                b[0] + t * (a[0] - b[0]),
                b[1] + t * (a[1] - b[1]),
                NEAR,
            )

        pa = self._project_camera(*a)
        pb = self._project_camera(*b)
        if pa is None or pb is None:
            return
        self._draw(
            lambda: self.canvas.create_line(
                pa[0], pa[1], pb[0], pb[1], fill=color, width=width
            ),
            "line()",
            node,
        )

    def _polygon_3d(self, points, color: str, node) -> None:
        camera_points = []
        for index, item in enumerate(points):
            if not isinstance(item, list) or len(item) != 3:
                raise self.interp.rt(
                    f"poly() point {index + 1} must be [x, y, z]", node
                )
            for value in item:
                if not is_number(value):
                    raise self.interp.rt(
                        f"poly() point {index + 1} must contain numbers",
                        node,
                    )
            camera = self._to_camera(item[0], item[1], item[2])
            if camera[2] <= NEAR:
                return
            camera_points.append(camera)

        projected = [self._project_camera(*camera) for camera in camera_points]
        if any(point is None for point in projected):
            return

        coords = []
        for point in projected:
            coords.extend([point[0], point[1]])
        self._draw(
            lambda: self.canvas.create_polygon(
                coords, fill=color, outline=""
            ),
            "poly()",
            node,
        )

    # ------------------------------------------------------------------
    # The world object exposed to Voltz
    # ------------------------------------------------------------------
    def _make_screen(self) -> dict:
        self.focal = (self.height / 2) / math.tan(
            math.radians(self.fov_degrees) / 2
        )
        canvas = self.canvas

        def camera(interp, args, node):
            x = self._number(args[0], "camera() x", node)
            y = self._number(args[1], "camera() y", node)
            z = self._number(args[2], "camera() z", node)
            yaw = self._number(args[3], "camera() yaw", node)
            pitch = self._number(args[4], "camera() pitch", node)
            fov = 60.0
            if len(args) > 5:
                fov = self._number(args[5], "camera() fov", node)
            if fov <= 1 or fov >= 179:
                raise interp.rt(
                    "camera() fov must be between 1 and 179 degrees", node
                )
            self.cam_x = x
            self.cam_y = y
            self.cam_z = z
            self.yaw = math.radians(yaw)
            self.pitch = math.radians(pitch)
            self.fov_degrees = fov
            self.focal = (self.height / 2) / math.tan(
                math.radians(fov) / 2
            )
            return None

        def clear(interp, args, node):
            color = self.background
            if args:
                color = self._text(args[0], "clear() colour", node)
            self._draw(
                lambda: (canvas.configure(bg=color), canvas.delete("all")),
                "clear()",
                node,
            )
            return None

        def line(interp, args, node):
            x1 = self._number(args[0], "line() x1", node)
            y1 = self._number(args[1], "line() y1", node)
            z1 = self._number(args[2], "line() z1", node)
            x2 = self._number(args[3], "line() x2", node)
            y2 = self._number(args[4], "line() y2", node)
            z2 = self._number(args[5], "line() z2", node)
            color = self._text(args[6], "line() colour", node)
            width = 2
            if len(args) > 7:
                width = int(self._number(args[7], "line() width", node))
            self._line_3d(x1, y1, z1, x2, y2, z2, color, width, node)
            return None

        def point(interp, args, node):
            x = self._number(args[0], "point() x", node)
            y = self._number(args[1], "point() y", node)
            z = self._number(args[2], "point() z", node)
            color = self._text(args[3], "point() colour", node)
            size = 6.0
            if len(args) > 4:
                size = self._number(args[4], "point() size", node)
            projected = self._project(x, y, z)
            if projected is None:
                return None
            radius = size / 2
            self._draw(
                lambda: canvas.create_oval(
                    projected[0] - radius,
                    projected[1] - radius,
                    projected[0] + radius,
                    projected[1] + radius,
                    fill=color,
                    outline="",
                ),
                "point()",
                node,
            )
            return None

        def poly(interp, args, node):
            points = args[0]
            color = self._text(args[1], "poly() colour", node)
            if not isinstance(points, list):
                raise interp.rt("poly() points must be an array", node)
            if len(points) < 3:
                raise interp.rt(
                    "poly() needs at least 3 points", node
                )
            self._polygon_3d(points, color, node)
            return None

        def cube(interp, args, node):
            cx = self._number(args[0], "cube() x", node)
            cy = self._number(args[1], "cube() y", node)
            cz = self._number(args[2], "cube() z", node)
            size = self._number(args[3], "cube() size", node)
            color = self._text(args[4], "cube() colour", node)
            turn = 0.0
            if len(args) > 5:
                turn = math.radians(
                    self._number(args[5], "cube() yaw", node)
                )
            if size <= 0:
                raise interp.rt(
                    "cube() size must be greater than zero", node
                )

            half = size / 2
            local = [
                (-half, -half, -half),
                (half, -half, -half),
                (half, half, -half),
                (-half, half, -half),
                (-half, -half, half),
                (half, -half, half),
                (half, half, half),
                (-half, half, half),
            ]
            cos_turn = math.cos(turn)
            sin_turn = math.sin(turn)
            world = []
            for lx, ly, lz in local:
                rx = lx * cos_turn - lz * sin_turn
                rz = lx * sin_turn + lz * cos_turn
                world.append((cx + rx, cy + ly, cz + rz))

            faces = [
                (4, 5, 6, 7),
                (1, 0, 3, 2),
                (0, 4, 7, 3),
                (5, 1, 2, 6),
                (3, 7, 6, 2),
                (0, 1, 5, 4),
            ]
            factors = [1.0, 0.72, 0.62, 0.82, 1.12, 0.5]
            rendered = []
            for face, factor in zip(faces, factors):
                camera_points = [
                    self._to_camera(*world[index]) for index in face
                ]
                if any(camera[2] <= NEAR for camera in camera_points):
                    continue
                depth = sum(camera[2] for camera in camera_points) / len(
                    camera_points
                )
                projected = [
                    self._project_camera(*camera)
                    for camera in camera_points
                ]
                if any(item is None for item in projected):
                    continue
                rendered.append((depth, projected, factor))

            rendered.sort(key=lambda item: item[0], reverse=True)
            for _depth, projected, factor in rendered:
                coords = []
                for item in projected:
                    coords.extend([item[0], item[1]])
                fill = _shade(color, factor)
                self._draw(
                    lambda coords=coords, fill=fill: canvas.create_polygon(
                        coords, fill=fill, outline=""
                    ),
                    "cube()",
                    node,
                )
            return None

        def grid(interp, args, node):
            size = self._number(args[0], "grid() size", node)
            spacing = self._number(args[1], "grid() spacing", node)
            color = self._text(args[2], "grid() colour", node)
            if size <= 0:
                raise interp.rt(
                    "grid() size must be greater than zero", node
                )
            if spacing <= 0:
                raise interp.rt(
                    "grid() spacing must be greater than zero", node
                )
            count = int(size / spacing)
            if count > 200:
                raise interp.rt(
                    "grid() is too large", node,
                    "Use a larger spacing or a smaller size.",
                )
            for index in range(-count, count + 1):
                value = index * spacing
                self._line_3d(
                    value, 0, -size, value, 0, size, color, 1, node
                )
                self._line_3d(
                    -size, 0, value, size, 0, value, color, 1, node
                )
            return None

        def rect(interp, args, node):
            x = self._number(args[0], "rect() x", node)
            y = self._number(args[1], "rect() y", node)
            width = self._number(args[2], "rect() width", node)
            height = self._number(args[3], "rect() height", node)
            color = self._text(args[4], "rect() colour", node)
            self._draw(
                lambda: canvas.create_rectangle(
                    x, y, x + width, y + height, fill=color, outline=""
                ),
                "rect()",
                node,
            )
            return None

        def text(interp, args, node):
            value = self._text(args[0], "text() text", node)
            x = self._number(args[1], "text() x", node)
            y = self._number(args[2], "text() y", node)
            color = "#ffffff"
            size = 16
            if len(args) > 3:
                color = self._text(args[3], "text() colour", node)
            if len(args) > 4:
                size = int(self._number(args[4], "text() size", node))
            self._draw(
                lambda: canvas.create_text(
                    x,
                    y,
                    text=value,
                    fill=color,
                    font=("Consolas", size),
                    anchor="nw",
                ),
                "text()",
                node,
            )
            return None

        return {
            "width": self.width,
            "height": self.height,
            "camera": NativeFunction("camera", camera, 5, 6),
            "clear": NativeFunction("clear", clear, 0, 1),
            "line": NativeFunction("line", line, 7, 8),
            "point": NativeFunction("point", point, 4, 5),
            "poly": NativeFunction("poly", poly, 2, 2),
            "cube": NativeFunction("cube", cube, 5, 6),
            "grid": NativeFunction("grid", grid, 3, 3),
            "rect": NativeFunction("rect", rect, 5, 5),
            "text": NativeFunction("text", text, 2, 5),
        }
