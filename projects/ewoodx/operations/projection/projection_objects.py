"""
eWoodX - Generic Projection Objects.

Independent renderer for styled 2D projection geometry.

Supports:
    - Open and closed polylines
    - Solid, dashed and dotted lines
    - Custom dash patterns
    - Polygons and internal holes
    - Solid fills, hatches and cross-hatches
    - Points and markers
    - Directional arrows
    - Text annotations
    - Object visibility and drawing order

All spatial geometry uses workspace millimeters.
Stroke widths and marker sizes use projector pixels.

ProjectorGeometry remains responsible for:
    - XY offsets
    - Thickness / parallax compensation
    - Calibrated homography
    - RGB to BGR conversion

This module does not manage:
    - Streaming
    - Projection source selection
    - Calibration
    - Projector windows
    - Design or mosaic operations
"""

from __future__ import annotations

import json
import math
import logging

import cv2
import numpy as np

from projects.ewoodx.operations.projection.projector_geometry import (
    ProjectorGeometry,
)


LOGGER = logging.getLogger(__name__)


class ProjectionObjectRenderer:
    """
    Prepare and render optional generic projection objects.

    The renderer does not modify the incoming payload.

    Prepared workspace geometry is cached independently
    of the current projector offset and timber thickness.
    """

    DEFAULT_COLOR = "#FFFFFF"
    DEFAULT_LINE_WIDTH_PX = 2

    DEFAULT_DASH_PATTERN_MM = (12.0, 6.0)
    DEFAULT_DOT_SPACING_MM = 6.0

    DEFAULT_HATCH_SPACING_MM = 12.0
    DEFAULT_HATCH_ANGLE_DEG = 45.0

    DEFAULT_POINT_RADIUS_PX = 5
    DEFAULT_TEXT_SCALE = 0.6

    DEFAULT_ARROW_HEAD_MM = 15.0
    DEFAULT_ARROW_ANGLE_DEG = 25.0

    # Resource limits for incoming geometry.
    MAX_OBJECTS = 4096
    MAX_POINTS_PER_OBJECT = 20000
    MAX_GENERATED_SEGMENTS = 20000
    MAX_TOTAL_POINTS = 250000

    MAX_HATCH_LINES = 4096
    MAX_HATCH_WORK = 2000000

    MAX_COORDINATE_MM = 1000000.0
    MAX_PROJECTED_COORDINATE = 10000000.0

    MAX_LINE_WIDTH_PX = 64
    MAX_MARKER_RADIUS_PX = 128
    MAX_TEXT_LENGTH = 256

    # Physical geometry limits.
    MAX_LINE_WIDTH_MM = 1000.0
    MAX_TEXT_HEIGHT_MM = 1000.0

    # Physical text is generated as a local glyph mask,
    # then transformed into calibrated projector space.
    PHYSICAL_TEXT_REFERENCE_HEIGHT_PX = 64
    MAX_TEXT_MASK_PIXELS = 4000000

    # Resolution of round stroke joins and caps.
    PHYSICAL_STROKE_CIRCLE_STEPS = 16

    MIN_PATTERN_LENGTH_MM = 0.1

    def __init__(
        self,
        geometry: ProjectorGeometry,
    ) -> None:

        self.geometry = geometry

        # Cached workspace geometry.
        self._cache_key = None
        self._prepared_objects = []

        # Suppress repeated warnings during continuous rendering.
        self._reported_errors = set()

    # =========================================================
    # Validation helpers
    # =========================================================

    @staticmethod
    def _number(
        value,
        minimum=None,
        maximum=None,
    ) -> float:

        if isinstance(value, bool):
            raise ValueError("Boolean is not a numeric value.")

        result = float(value)

        if not math.isfinite(result):
            raise ValueError("Numeric value must be finite.")

        if minimum is not None and result < minimum:
            raise ValueError("Numeric value is below minimum.")

        if maximum is not None and result > maximum:
            raise ValueError("Numeric value exceeds maximum.")

        return result

    @classmethod
    def _points(
        cls,
        raw,
        minimum=2,
    ) -> np.ndarray:

        if not isinstance(raw, (list, tuple, np.ndarray)):
            raise ValueError("Points must be an array.")

        if len(raw) > cls.MAX_POINTS_PER_OBJECT:
            raise ValueError("Too many geometry points.")

        points = np.asarray(raw, dtype=np.float64)

        if (
            points.ndim != 2
            or points.shape[1] != 2
            or len(points) < minimum
        ):
            raise ValueError("Expected an Nx2 coordinate array.")

        if not np.isfinite(points).all():
            raise ValueError("Geometry contains non-finite points.")

        if np.max(np.abs(points)) > cls.MAX_COORDINATE_MM:
            raise ValueError("Geometry exceeds coordinate limits.")

        return points

    @classmethod
    def _position(cls, raw) -> np.ndarray:

        return cls._points(
            [raw],
            minimum=1,
        )[0]

    @staticmethod
    def _closed_path(points: np.ndarray) -> np.ndarray:

        if not np.allclose(
            points[0],
            points[-1],
            rtol=0.0,
            atol=1e-8,
        ):
            return np.vstack((points, points[0]))

        return points

    @staticmethod
    def _style(item: dict) -> dict:

        style = item.get("style", {})

        if not isinstance(style, dict):
            raise ValueError("Object style must be a dictionary.")

        return style

    def _color(self, value):

        color = self.geometry.parse_color(
            value,
            default_bgr=(255, 255, 255),
        )

        return tuple(
            max(0, min(255, int(channel)))
            for channel in color[:3]
        )

    def _line_width(self, value) -> int:

        return int(round(
            self._number(
                value,
                minimum=1,
                maximum=self.MAX_LINE_WIDTH_PX,
            )
        ))

    def _warn_once(self, message: str) -> None:

        if message in self._reported_errors:
            return

        if len(self._reported_errors) >= 128:
            return

        self._reported_errors.add(message)

        LOGGER.warning(
            "[ProjectionObjects] %s",
            message,
        )

    # =========================================================
    # Workspace line patterns
    # =========================================================

    def _dash_pattern(self, style: dict) -> list[float]:

        raw = style.get(
            "dash_pattern_mm",
            self.DEFAULT_DASH_PATTERN_MM,
        )

        if not isinstance(raw, (list, tuple)):
            raise ValueError("Invalid dash pattern.")

        if not raw or len(raw) > 32:
            raise ValueError("Invalid dash pattern length.")

        pattern = [
            self._number(
                value,
                minimum=self.MIN_PATTERN_LENGTH_MM,
                maximum=self.MAX_COORDINATE_MM,
            )
            for value in raw
        ]

        # Repeat odd-length patterns so drawing and gap
        # phases remain consistent across repetitions.
        if len(pattern) % 2:
            pattern = pattern + pattern

        return pattern

    def _dashed_segments(
        self,
        points: np.ndarray,
        pattern: list[float],
        phase_mm: float = 0.0,
    ) -> list[np.ndarray]:
        """
        Generate dash segments in workspace coordinates.

        Pattern phase is preserved across polyline vertices.
        """

        segments = []

        pattern_index = 0

        cycle_length = sum(pattern)

        phase = float(phase_mm) % cycle_length

        while phase >= pattern[pattern_index]:

            phase -= pattern[pattern_index]

            pattern_index = (
                pattern_index + 1
            ) % len(pattern)

        remaining = (
            pattern[pattern_index] - phase
        )

        iterations = 0

        for p0, p1 in zip(points[:-1], points[1:]):

            vector = p1 - p0
            length = float(np.linalg.norm(vector))

            if length <= 1e-8:
                continue

            direction = vector / length
            travelled = 0.0

            while travelled < length - 1e-8:

                iterations += 1

                if iterations > self.MAX_GENERATED_SEGMENTS * 2:
                    raise ValueError("Dash pattern is too dense.")

                step = min(
                    remaining,
                    length - travelled,
                )

                if step <= 1e-8:

                    pattern_index = (
                        pattern_index + 1
                    ) % len(pattern)

                    remaining = pattern[pattern_index]

                    continue

                if pattern_index % 2 == 0:

                    a = p0 + direction * travelled

                    b = p0 + direction * (
                        travelled + step
                    )

                    segments.append(
                        np.asarray([a, b], dtype=np.float64)
                    )

                    if len(segments) > self.MAX_GENERATED_SEGMENTS:
                        raise ValueError("Too many dash segments.")

                travelled += step
                remaining -= step

                if remaining <= 1e-8:

                    pattern_index = (
                        pattern_index + 1
                    ) % len(pattern)

                    remaining = pattern[pattern_index]

        return segments

    def _dotted_positions(
        self,
        points: np.ndarray,
        spacing_mm: float,
        phase_mm: float = 0.0,
    ) -> np.ndarray:
        """
        Generate regularly spaced points along a polyline.

        Spacing remains continuous across vertices.
        """

        phase = float(phase_mm) % spacing_mm

        if phase <= 1e-8:

            dots = [points[0].copy()]
            remaining = spacing_mm

        else:

            dots = []
            remaining = spacing_mm - phase

        for p0, p1 in zip(points[:-1], points[1:]):

            vector = p1 - p0
            length = float(np.linalg.norm(vector))

            if length <= 1e-8:
                continue

            direction = vector / length
            distance = remaining

            while distance <= length + 1e-8:

                dots.append(
                    p0 + direction * min(distance, length)
                )

                if len(dots) > self.MAX_GENERATED_SEGMENTS:
                    raise ValueError("Dot pattern is too dense.")

                distance += spacing_mm

            remaining = distance - length

        return np.asarray(
            dots,
            dtype=np.float64,
        ).reshape(-1, 2)

    def _physical_stroke_polygons(
        self,
        paths: list[np.ndarray],
        dots: np.ndarray | None,
        width_mm: float,
    ) -> list[np.ndarray]:
        """
        Generate physical-width stroke geometry in workspace mm.

        Each segment becomes a rectangular polygon.
        Circular joins and caps connect adjacent segments.

        The complete geometry is subsequently transformed
        through the existing calibrated projector mapping.
        """

        radius = width_mm * 0.5
        polygons = []
        total_points = 0

        angles = np.linspace(
            0.0,
            2.0 * math.pi,
            self.PHYSICAL_STROKE_CIRCLE_STEPS,
            endpoint=False,
        )

        circle_offsets = radius * np.column_stack((
            np.cos(angles),
            np.sin(angles),
        ))

        def append_polygon(polygon):

            nonlocal total_points

            total_points += len(polygon)

            if (
                total_points > self.MAX_TOTAL_POINTS
                or len(polygons) >= self.MAX_GENERATED_SEGMENTS
            ):

                raise ValueError(
                    "Physical stroke exceeds geometry limits."
                )

            polygons.append(
                np.asarray(
                    polygon,
                    dtype=np.float64,
                )
            )

        for path in paths:

            if len(path) < 2:
                continue

            for p0, p1 in zip(
                path[:-1],
                path[1:],
            ):

                vector = p1 - p0

                length = float(
                    np.linalg.norm(vector)
                )

                if length <= 1e-8:
                    continue

                direction = vector / length

                normal = radius * np.array([
                    -direction[1],
                    direction[0],
                ])

                append_polygon([
                    p0 + normal,
                    p1 + normal,
                    p1 - normal,
                    p0 - normal,
                ])

            # Rounded joins and endpoints.
            for point in path:

                append_polygon(
                    circle_offsets + point
                )

        # A dotted physical stroke consists of circles
        # whose diameters match the supplied width_mm.
        if dots is not None:

            for point in dots:

                append_polygon(
                    circle_offsets + point
                )

        return polygons

    def _prepare_stroke(
        self,
        points: np.ndarray,
        style: dict,
        closed=False,
    ) -> dict:

        line_style = str(
            style.get("line_style", "solid")
        ).strip().lower()

        color = self._color(
            style.get("color", self.DEFAULT_COLOR)
        )

        width = self._line_width(
            style.get(
                "line_width_px",
                self.DEFAULT_LINE_WIDTH_PX,
            )
        )

        if closed:
            points = self._closed_path(points)

        command = {
            "kind": "stroke",
            "color": color,
            "width": width,
            "paths": [],
            "dots": None,
        }

        if line_style == "solid":

            command["paths"] = [points]

        elif line_style == "dashed":

            phase = self._number(
                style.get(
                    "dash_phase_mm",
                    0.0,
                )
            )

            command["paths"] = self._dashed_segments(
                points,
                self._dash_pattern(style),
                phase_mm=phase,
            )

        elif line_style == "dotted":

            spacing = self._number(
                style.get(
                    "dot_spacing_mm",
                    self.DEFAULT_DOT_SPACING_MM,
                ),
                minimum=self.MIN_PATTERN_LENGTH_MM,
            )

            phase = self._number(
                style.get(
                    "dot_phase_mm",
                    0.0,
                )
            )

            command["dots"] = self._dotted_positions(
                points,
                spacing,
                phase_mm=phase,
            )

        else:

            raise ValueError(
                f"Unsupported line style: {line_style}"
            )

        # -----------------------------------------------------
        # Optional physical stroke width
        # -----------------------------------------------------
        # Physical width takes priority when supplied.
        # Otherwise, preserve the existing pixel-based stroke.

        physical_width = style.get("line_width_mm")

        if physical_width is not None:

            width_mm = self._number(
                physical_width,
                minimum=0.001,
                maximum=self.MAX_LINE_WIDTH_MM,
            )

            command["stroke_polygons"] = (
                self._physical_stroke_polygons(
                    paths=command["paths"],
                    dots=command["dots"],
                    width_mm=width_mm,
                )
            )

            command["line_width_mm"] = width_mm

            # Physical polygons replace the original
            # pixel-based centerline drawing commands.
            command["paths"] = []
            command["dots"] = None

        return command

    # =========================================================
    # Polygon and hatch geometry
    # =========================================================

    def _polygon_rings(
        self,
        item: dict,
    ) -> list[np.ndarray]:

        outer = self._points(
            item.get("points_mm"),
            minimum=3,
        )

        rings = [
            self._closed_path(outer)
        ]

        holes = item.get("holes_mm", [])

        if not isinstance(holes, list):
            raise ValueError("Polygon holes must be a list.")

        total_points = len(rings[0])

        for hole in holes:

            ring = self._closed_path(
                self._points(hole, minimum=3)
            )

            total_points += len(ring)

            if total_points > self.MAX_POINTS_PER_OBJECT:
                raise ValueError("Polygon has too many points.")

            rings.append(ring)

        return rings

    def _hatch_segments(
        self,
        rings: list[np.ndarray],
        angle_deg: float,
        spacing_mm: float,
        phase_mm: float = 0.0,
    ) -> list[np.ndarray]:
        """
        Generate hatch segments using an even-odd rule.

        Polygon boundaries and internal holes are respected.
        Hatch geometry is generated in workspace millimeters.

        Polygon rings are expected to describe valid,
        non-self-intersecting boundaries.
        """

        angle = math.radians(angle_deg)

        direction = np.array([
            math.cos(angle),
            math.sin(angle),
        ])

        normal = np.array([
            -math.sin(angle),
            math.cos(angle),
        ])

        # Transform into hatch-local coordinates.
        # u: along hatch direction.
        # v: perpendicular to hatch direction.
        transformed = []

        for ring in rings:

            transformed.append(
                np.column_stack((
                    ring @ direction,
                    ring @ normal,
                ))
            )

        all_points = np.concatenate(
            transformed,
            axis=0,
        )

        v_min = float(np.min(all_points[:, 1]))
        v_max = float(np.max(all_points[:, 1]))

        first_index = math.ceil(
            (v_min - phase_mm) / spacing_mm
        )

        last_index = math.floor(
            (v_max - phase_mm) / spacing_mm
        )

        line_count = max(
            0,
            last_index - first_index + 1,
        )

        if line_count > self.MAX_HATCH_LINES:
            raise ValueError("Hatch pattern is too dense.")

        edge_count = sum(
            len(ring) - 1
            for ring in transformed
        )

        if line_count * edge_count > self.MAX_HATCH_WORK:
            raise ValueError("Hatch geometry exceeds work limit.")

        starts = np.concatenate([
            ring[:-1]
            for ring in transformed
        ])

        ends = np.concatenate([
            ring[1:]
            for ring in transformed
        ])

        u0 = starts[:, 0]
        v0 = starts[:, 1]

        u1 = ends[:, 0]
        v1 = ends[:, 1]

        segments = []

        for index in range(
            first_index,
            last_index + 1,
        ):

            level = phase_mm + index * spacing_mm

            # Half-open crossing rule avoids counting
            # polygon vertices twice.
            active = (
                ((v0 <= level) & (v1 > level))
                |
                ((v1 <= level) & (v0 > level))
            )

            if not np.any(active):
                continue

            intersections = (
                u0[active]
                +
                (level - v0[active])
                *
                (u1[active] - u0[active])
                /
                (v1[active] - v0[active])
            )

            intersections.sort()

            if len(intersections) % 2 != 0:
                raise ValueError("Invalid polygon hatch boundary.")

            # Even-odd pairing naturally excludes holes.
            for a, b in zip(
                intersections[::2],
                intersections[1::2],
            ):

                if b - a <= 1e-8:
                    continue

                start = (
                    direction * a
                    + normal * level
                )

                end = (
                    direction * b
                    + normal * level
                )

                segments.append(
                    np.asarray(
                        [start, end],
                        dtype=np.float64,
                    )
                )

                if len(segments) > self.MAX_GENERATED_SEGMENTS:
                    raise ValueError("Too many hatch segments.")

        return segments

    def _prepare_polygon(
        self,
        item: dict,
        style: dict,
    ) -> list[dict]:

        rings = self._polygon_rings(item)

        commands = []

        fill = style.get("fill")

        if fill is not None:

            if not isinstance(fill, dict):
                raise ValueError("Polygon fill must be a dictionary.")

            fill_type = str(
                fill.get("type", "none")
            ).strip().lower()

            fill_color = self._color(
                fill.get(
                    "color",
                    style.get("color", self.DEFAULT_COLOR),
                )
            )

            opacity = self._number(
                fill.get("opacity", 1.0),
                minimum=0.0,
                maximum=1.0,
            )

            if fill_type == "solid":

                commands.append({
                    "kind": "fill",
                    "rings": rings,
                    "color": fill_color,
                    "opacity": opacity,
                })

            elif fill_type in ("hatch", "crosshatch"):

                angle = self._number(
                    fill.get(
                        "angle_deg",
                        self.DEFAULT_HATCH_ANGLE_DEG,
                    )
                ) % 360.0

                spacing = self._number(
                    fill.get(
                        "spacing_mm",
                        self.DEFAULT_HATCH_SPACING_MM,
                    ),
                    minimum=self.MIN_PATTERN_LENGTH_MM,
                )

                phase = self._number(
                    fill.get("phase_mm", 0.0),
                ) % spacing

                width = self._line_width(
                    fill.get("line_width_px", 1)
                )

                hatch_paths = self._hatch_segments(
                    rings,
                    angle_deg=angle,
                    spacing_mm=spacing,
                    phase_mm=phase,
                )

                if fill_type == "crosshatch":

                    hatch_paths.extend(
                        self._hatch_segments(
                            rings,
                            angle_deg=angle + 90.0,
                            spacing_mm=spacing,
                            phase_mm=phase,
                        )
                    )

                commands.append({
                    "kind": "hatch",
                    "rings": rings,
                    "paths": hatch_paths,
                    "color": fill_color,
                    "width": width,
                    "opacity": opacity,
                })

            elif fill_type != "none":

                raise ValueError(
                    f"Unsupported fill type: {fill_type}"
                )

        # Polygon outline remains independent of its fill.
        if style.get("show_outline", True):

            for ring in rings:

                commands.append(
                    self._prepare_stroke(
                        ring,
                        style,
                        closed=True,
                    )
                )

        return commands

    # =========================================================
    # Point, text and arrow preparation
    # =========================================================

    def _prepare_point(
        self,
        item: dict,
        style: dict,
    ) -> dict:

        marker = str(
            style.get("marker", "circle")
        ).strip().lower()

        if marker not in (
            "circle",
            "circle_cross",
            "dot",
            "cross",
            "x",
            "square",
            "diamond",
        ):
            raise ValueError(
                f"Unsupported point marker: {marker}"
            )

        return {
            "kind": "point",
            "position": self._position(
                item.get("position_mm")
            ),
            "marker": marker,
            "color": self._color(
                style.get("color", self.DEFAULT_COLOR)
            ),
            "radius": int(round(
                self._number(
                    style.get(
                        "radius_px",
                        self.DEFAULT_POINT_RADIUS_PX,
                    ),
                    minimum=1,
                    maximum=self.MAX_MARKER_RADIUS_PX,
                )
            )),
            "width": self._line_width(
                style.get("line_width_px", 2)
            ),
        }

    def _prepare_physical_text(
        self,
        command: dict,
        style: dict,
    ) -> dict:
        """
        Prepare a text mask with a physical character height.

        The mask is cached in local text coordinates.
        Physical positioning and projector calibration
        are applied during rendering.

        Text position represents the baseline anchor.

        Rotation is expressed in workspace coordinates.
        Marked Design text uses +X right, +Y up, and
        counterclockwise positive rotation. Unmarked
        text retains the existing +Y-down convention.
        """

        height_mm = self._number(
            style["text_height_mm"],
            minimum=0.1,
            maximum=self.MAX_TEXT_HEIGHT_MM,
        )

        rotation_deg = self._number(
            style.get("rotation_deg", 0.0)
        ) % 360.0

        text = command["text"]

        if not text:
            return command

        font = cv2.FONT_HERSHEY_SIMPLEX

        stroke_override = style.get("stroke_override_px")
        stroke_override = (
            self._line_width(stroke_override)
            if stroke_override is not None else None
        )
        stroke_width = 1 if stroke_override is not None else command["width"]

        reference_height = (
            self.PHYSICAL_TEXT_REFERENCE_HEIGHT_PX
        )

        reference_scale = (
            cv2.getFontScaleFromHeight(
                font,
                reference_height,
                stroke_width,
            )
        )

        (text_width, text_height), baseline = (
            cv2.getTextSize(
                text,
                font,
                reference_scale,
                stroke_width,
            )
        )

        padding = max(
            4,
            stroke_width + 2,
        )

        mask_width = (
            text_width + padding * 2 + 1
        )

        mask_height = (
            text_height
            + baseline
            + padding * 2
            + 1
        )

        if (
            mask_width * mask_height
            > self.MAX_TEXT_MASK_PIXELS
        ):

            raise ValueError(
                "Physical text mask exceeds size limit."
            )

        mask = np.zeros(
            (mask_height, mask_width),
            dtype=np.uint8,
        )

        baseline_x = padding

        baseline_y = (
            padding + text_height
        )

        cv2.putText(
            mask,
            text,
            (baseline_x, baseline_y),
            font,
            reference_scale,
            255,
            stroke_width,
            cv2.LINE_AA,
        )

        mm_per_pixel = (
            height_mm / max(1, text_height)
        )

        alignment = command["alignment"]

        anchor_x = float(baseline_x)

        if alignment == "center":

            anchor_x += text_width * 0.5

        elif alignment == "right":

            anchor_x += text_width

        anchor_y = float(baseline_y)

        source_corners = np.array([
            [0.0, 0.0],
            [mask_width - 1.0, 0.0],
            [
                mask_width - 1.0,
                mask_height - 1.0,
            ],
            [0.0, mask_height - 1.0],
        ], dtype=np.float64)

        local_corners = (
            source_corners
            - np.array([anchor_x, anchor_y])
        ) * mm_per_pixel

        # OpenCV glyph masks use +Y down. Convert only
        # explicitly marked Design text to its +Y-up frame.
        # The resolved baseline direction already includes
        # reflection, so reflect its perpendicular for parity.
        if style.get("coordinate_system") == "y_up":
            local_corners[:, 1] *= -1.0

            if style.get("mirrored", False):
                local_corners[:, 1] *= -1.0

        angle = math.radians(rotation_deg)

        rotation = np.array([
            [
                math.cos(angle),
                -math.sin(angle),
            ],
            [
                math.sin(angle),
                math.cos(angle),
            ],
        ], dtype=np.float64)

        world_corners = (
            local_corners @ rotation.T
            + command["position"]
        )

        command["physical_text"] = {
            "mask": mask,
            "source_corners": source_corners,
            "world_corners": world_corners,
            "text_height_mm": height_mm,
            "rotation_deg": rotation_deg,
            "stroke_override_px": stroke_override,
        }

        return command

    def _prepare_text(
        self,
        item: dict,
        style: dict,
    ) -> dict:

        raw_text = str(
            item.get("text", "")
        )[:self.MAX_TEXT_LENGTH]

        # OpenCV Hershey fonts do not provide full
        # Unicode text rendering.
        text = (
            raw_text
            .replace("→", "->")
            .replace("←", "<-")
            .replace("°", " deg")
            .replace("·", " ")
            .encode("ascii", errors="replace")
            .decode("ascii")
        )

        alignment = str(
            style.get("alignment", "left")
        ).lower()

        if alignment not in (
            "left",
            "center",
            "right",
        ):
            raise ValueError(
                "Unsupported text alignment."
            )

        background = style.get(
            "background_color"
        )

        command = {
            "kind": "text",
            "position": self._position(
                item.get("position_mm")
            ),
            "text": text,
            "color": self._color(
                style.get(
                    "color",
                    self.DEFAULT_COLOR,
                )
            ),
            "background": (
                self._color(background)
                if background is not None
                else None
            ),
            "font_scale": self._number(
                style.get(
                    "font_scale",
                    self.DEFAULT_TEXT_SCALE,
                ),
                minimum=0.1,
                maximum=10.0,
            ),
            "width": self._line_width(
                style.get("line_width_px", 1)
            ),
            "alignment": alignment,
        }

        # Optional physical text height.
        # If omitted, preserve the existing text renderer.

        if style.get("text_height_mm") is not None:

            command = self._prepare_physical_text(
                command,
                style,
            )

        return command

    def _prepare_arrow(
        self,
        item: dict,
        style: dict,
    ) -> list[dict]:

        points = self._points(
            item.get("points_mm"),
            minimum=2,
        )

        tip = points[-1]

        direction = None

        # Find the last nonzero segment.
        for previous in reversed(points[:-1]):

            vector = tip - previous

            length = float(
                np.linalg.norm(vector)
            )

            if length > 1e-8:

                direction = vector / length
                break

        if direction is None:
            raise ValueError("Arrow has zero length.")

        head_length = self._number(
            style.get(
                "head_length_mm",
                self.DEFAULT_ARROW_HEAD_MM,
            ),
            minimum=0.1,
            maximum=self.MAX_COORDINATE_MM,
        )

        head_length = min(
            head_length,
            length * 0.8,
        )

        angle = math.radians(
            self._number(
                style.get(
                    "head_angle_deg",
                    self.DEFAULT_ARROW_ANGLE_DEG,
                ),
                minimum=1.0,
                maximum=89.0,
            )
        )

        normal = np.array([
            -direction[1],
            direction[0],
        ])

        left = (
            tip
            - direction * head_length * math.cos(angle)
            + normal * head_length * math.sin(angle)
        )

        right = (
            tip
            - direction * head_length * math.cos(angle)
            - normal * head_length * math.sin(angle)
        )

        # Arrow shaft can use any supported line style.
        shaft = self._prepare_stroke(
            points,
            style,
        )

        # Arrowhead is always a solid stroke.
        head_style = {
            **style,
            "line_style": "solid",
        }

        head = self._prepare_stroke(
            np.asarray([left, tip, right]),
            head_style,
        )

        return [shaft, head]

    # =========================================================
    # Generic object preparation
    # =========================================================

    def _prepare_object(
        self,
        item: dict,
    ) -> dict | None:

        if not isinstance(item, dict):
            raise ValueError("Projection object must be a dictionary.")

        if not item.get("visible", True):
            return None

        kind = str(
            item.get("type", "")
        ).strip().lower()

        style = self._style(item)

        if kind in ("line", "polyline"):

            points = self._points(
                item.get("points_mm"),
                minimum=2,
            )

            commands = [
                self._prepare_stroke(
                    points,
                    style,
                    closed=bool(
                        item.get("closed", False)
                    ),
                )
            ]

        elif kind == "polygon":

            commands = self._prepare_polygon(
                item,
                style,
            )

        elif kind == "point":

            commands = [
                self._prepare_point(item, style)
            ]

        elif kind == "text":

            commands = [
                self._prepare_text(item, style)
            ]

        elif kind == "arrow":

            commands = self._prepare_arrow(
                item,
                style,
            )

        else:

            raise ValueError(
                f"Unsupported projection object type: {kind}"
            )

        return {
            "id": item.get("id"),
            "name": item.get("name"),
            "layer": item.get("layer"),
            "part_id": item.get("part_id"),
            "part_name": item.get("part_name"),
            "type": kind,
            "z_index": int(
                self._number(
                    item.get("z_index", 0)
                )
            ),
            "commands": commands,
        }

    @staticmethod
    def _command_point_count(command: dict) -> int:

        count = sum(
            len(path)
            for path in command.get("paths", [])
        )

        count += sum(
            len(ring)
            for ring in command.get("rings", [])
        )

        count += sum(
            len(polygon)
            for polygon in command.get(
                "stroke_polygons", []
            )
        )

        dots = command.get("dots")

        if dots is not None:
            count += len(dots)

        if "position" in command:
            count += 1

        physical_text = command.get(
            "physical_text"
        )

        if physical_text is not None:

            count += len(
                physical_text["world_corners"]
            )

        return count

    def prepare(
        self,
        objects: list,
    ) -> list[dict]:
        """
        Prepare validated world-space drawing commands.

        Invalid individual objects are skipped.
        """

        if not isinstance(objects, list):

            self._warn_once(
                "projection_objects must be a list."
            )

            return []

        if len(objects) > self.MAX_OBJECTS:

            self._warn_once(
                "Projection object count exceeds limit."
            )

            return []

        # Stream payloads are JSON-compatible.
        # Cache by content, not by Python object identity.
        # ProjectorState returns a fresh snapshot each frame.
        try:

            cache_key = json.dumps(
                objects,
                sort_keys=True,
                separators=(",", ":"),
            )

        except (TypeError, ValueError, OverflowError):

            cache_key = None

        if (
            cache_key is not None
            and cache_key == self._cache_key
        ):
            return self._prepared_objects

        self._reported_errors.clear()

        prepared = []
        total_points = 0
        total_text_mask_pixels = 0

        for index, item in enumerate(objects):

            try:

                result = self._prepare_object(item)

                if result is None:
                    continue

                point_count = sum(
                    self._command_point_count(command)
                    for command in result["commands"]
                )

                if (
                    total_points + point_count
                    > self.MAX_TOTAL_POINTS
                ):

                    self._warn_once(
                        "Total prepared geometry exceeds limit."
                    )

                    break

                text_mask_pixels = sum(
                    command["physical_text"]["mask"].size
                    for command in result["commands"]
                    if command.get("physical_text")
                    is not None
                )

                if (
                    total_text_mask_pixels
                    + text_mask_pixels
                    > self.MAX_TEXT_MASK_PIXELS * 4
                ):

                    self._warn_once(
                        "Total physical text cache "
                        "exceeds limit."
                    )

                    continue

                total_text_mask_pixels += (
                    text_mask_pixels
                )

                total_points += point_count

                prepared.append(result)

            except Exception as exc:

                self._warn_once(
                    f"Object {index} skipped: {exc}"
                )

        # Python sorting is stable. Objects with equal
        # z_index retain their incoming order.
        prepared.sort(
            key=lambda item: item["z_index"]
        )

        self._cache_key = cache_key
        self._prepared_objects = prepared

        return prepared

    # =========================================================
    # Calibrated projection
    # =========================================================

    def _project(
        self,
        points,
        thickness_mm: float,
        offset_x_mm: float,
        offset_y_mm: float,
    ) -> np.ndarray:

        projected = self.geometry.world_to_projector(
            points,
            off_x=offset_x_mm,
            off_y=offset_y_mm,
            thickness_mm=thickness_mm,
        )

        if not np.isfinite(projected).all():
            raise ValueError("Invalid projected coordinates.")

        if (
            projected.size
            and np.max(np.abs(projected))
            > self.MAX_PROJECTED_COORDINATE
        ):
            raise ValueError("Projected coordinates exceed limit.")

        return np.round(projected).astype(np.int32)

    @staticmethod
    def _cv_path(points: np.ndarray) -> np.ndarray:

        return points.reshape(-1, 1, 2)

    @staticmethod
    def _xy(point) -> tuple[int, int]:

        return int(point[0]), int(point[1])

    # =========================================================
    # Pixel rendering
    # =========================================================

    def _draw_stroke(
        self,
        canvas,
        command,
        project,
    ) -> None:

        # -----------------------------------------------------
        # Physical-width geometry
        # -----------------------------------------------------

        stroke_polygons = command.get(
            "stroke_polygons"
        )

        if stroke_polygons is not None:

            if not stroke_polygons:
                return

            lengths = [
                len(polygon)
                for polygon in stroke_polygons
            ]

            projected = project(
                np.concatenate(
                    stroke_polygons,
                    axis=0,
                )
            )

            indices = np.cumsum(lengths)[:-1]

            contours = np.split(
                projected,
                indices,
            )

            # Draw individually so overlapping joins and
            # caps form a union, rather than producing
            # even-odd cancellation between polygons.
            for contour in contours:

                if len(contour) < 3:
                    continue

                cv2.fillConvexPoly(
                    canvas,
                    self._cv_path(contour),
                    command["color"],
                    lineType=cv2.LINE_AA,
                )

            return

        # -----------------------------------------------------
        # Existing pixel-width geometry
        # -----------------------------------------------------

        paths = command.get("paths", [])

        if paths:

            lengths = [len(path) for path in paths]

            projected = project(
                np.concatenate(paths, axis=0)
            )

            indices = np.cumsum(lengths)[:-1]

            contours = [
                self._cv_path(path)
                for path in np.split(projected, indices)
                if len(path) >= 2
            ]

            if contours:

                cv2.polylines(
                    canvas,
                    contours,
                    False,
                    command["color"],
                    command["width"],
                    cv2.LINE_AA,
                )

        dots = command.get("dots")

        if dots is not None and len(dots):

            radius = max(
                1,
                int(round(command["width"] / 2)),
            )

            for point in project(dots):

                cv2.circle(
                    canvas,
                    self._xy(point),
                    radius,
                    command["color"],
                    -1,
                    cv2.LINE_AA,
                )

    def _polygon_mask(
        self,
        canvas,
        rings,
        project,
    ) -> np.ndarray:

        mask = np.zeros(
            canvas.shape[:2],
            dtype=np.uint8,
        )

        # Explicit outer fill followed by hole exclusion.
        outer = self._cv_path(
            project(rings[0])
        )

        cv2.fillPoly(
            mask,
            [outer],
            255,
            lineType=cv2.LINE_8,
        )

        for ring in rings[1:]:

            hole = self._cv_path(
                project(ring)
            )

            cv2.fillPoly(
                mask,
                [hole],
                0,
                lineType=cv2.LINE_8,
            )

        return mask

    @staticmethod
    def _composite_color(
        canvas,
        mask,
        color,
        opacity,
    ) -> None:

        if opacity <= 0.0:
            return

        selected = mask > 0

        if not np.any(selected):
            return

        if opacity >= 1.0 and np.all(mask[selected] == 255):

            canvas[selected] = color
            return

        alpha = (
            mask[selected].astype(np.float32)
            * (opacity / 255.0)
        )[:, None]

        source = canvas[selected].astype(
            np.float32
        )

        target = np.asarray(
            color,
            dtype=np.float32,
        )

        canvas[selected] = np.round(
            source * (1.0 - alpha)
            + target * alpha
        ).astype(np.uint8)

    def _draw_fill(
        self,
        canvas,
        command,
        project,
    ) -> None:

        mask = self._polygon_mask(
            canvas,
            command["rings"],
            project,
        )

        self._composite_color(
            canvas,
            mask,
            command["color"],
            command["opacity"],
        )

    def _draw_hatch(
        self,
        canvas,
        command,
        project,
    ) -> None:

        paths = command["paths"]

        if not paths:
            return

        polygon_mask = self._polygon_mask(
            canvas,
            command["rings"],
            project,
        )

        hatch_mask = np.zeros_like(
            polygon_mask
        )

        projected = project(
            np.concatenate(paths, axis=0)
        )

        contours = [
            self._cv_path(segment)
            for segment in projected.reshape(-1, 2, 2)
        ]

        cv2.polylines(
            hatch_mask,
            contours,
            False,
            255,
            command["width"],
            cv2.LINE_AA,
        )

        # Clip stroke thickness as well as centerlines.
        hatch_mask = cv2.bitwise_and(
            hatch_mask,
            polygon_mask,
        )

        self._composite_color(
            canvas,
            hatch_mask,
            command["color"],
            command["opacity"],
        )

    def _draw_point(
        self,
        canvas,
        command,
        project,
    ) -> None:

        center = self._xy(
            project([command["position"]])[0]
        )

        color = command["color"]
        radius = command["radius"]
        width = command["width"]
        marker = command["marker"]

        if marker in ("circle", "circle_cross", "dot"):

            cv2.circle(
                canvas,
                center,
                radius,
                color,
                -1 if marker == "dot" else width,
                cv2.LINE_AA,
            )

            if marker == "circle_cross":
                cv2.drawMarker(
                    canvas,
                    center,
                    color,
                    cv2.MARKER_CROSS,
                    markerSize=radius * 2,
                    thickness=width,
                    line_type=cv2.LINE_AA,
                )

            return

        marker_types = {
            "cross": cv2.MARKER_CROSS,
            "x": cv2.MARKER_TILTED_CROSS,
            "square": cv2.MARKER_SQUARE,
            "diamond": cv2.MARKER_DIAMOND,
        }

        cv2.drawMarker(
            canvas,
            center,
            color,
            marker_types[marker],
            markerSize=radius * 2,
            thickness=width,
            line_type=cv2.LINE_AA,
        )

    def _draw_physical_text(
        self,
        canvas,
        command,
        project,
    ) -> None:
        """
        Project a prepared physical text mask.

        Only the visible bounding region of the projected
        text is allocated for perspective warping.
        """

        physical = command.get(
            "physical_text"
        )

        if physical is None:
            return

        mask = physical["mask"]

        source_corners = np.asarray(
            physical["source_corners"],
            dtype=np.float32,
        )

        destination = np.asarray(
            project(
                physical["world_corners"]
            ),
            dtype=np.float32,
        )

        if not np.isfinite(destination).all():
            return

        # Skip degenerate projected text.
        if abs(
            cv2.contourArea(destination)
        ) < 1.0:
            return

        canvas_height, canvas_width = (
            canvas.shape[:2]
        )

        stroke_override = physical.get("stroke_override_px")
        pad = 1 if stroke_override is None else 1 + (stroke_override // 2)

        x0 = max(
            0,
            int(np.floor(
                destination[:, 0].min()
            )) - pad,
        )

        y0 = max(
            0,
            int(np.floor(
                destination[:, 1].min()
            )) - pad,
        )

        x1 = min(
            canvas_width,
            int(np.ceil(
                destination[:, 0].max()
            )) + pad + 1,
        )

        y1 = min(
            canvas_height,
            int(np.ceil(
                destination[:, 1].max()
            )) + pad + 1,
        )

        if x1 <= x0 or y1 <= y0:
            return

        roi_width = x1 - x0
        roi_height = y1 - y0

        local_destination = (
            destination
            - np.array(
                [x0, y0],
                dtype=np.float32,
            )
        )

        matrix = cv2.getPerspectiveTransform(
            source_corners,
            local_destination,
        )

        if not np.isfinite(matrix).all():
            return

        warped_mask = cv2.warpPerspective(
            mask,
            matrix,
            (roi_width, roi_height),
            flags=cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_CONSTANT,
            borderValue=0,
        )

        if stroke_override is not None and stroke_override > 1:
            kernel = cv2.getStructuringElement(
                cv2.MORPH_ELLIPSE,
                (stroke_override, stroke_override),
            )
            warped_mask = cv2.dilate(warped_mask, kernel)

        roi = canvas[
            y0:y1,
            x0:x1,
        ]

        background = command["background"]

        if background is not None:

            background_mask = np.zeros(
                (roi_height, roi_width),
                dtype=np.uint8,
            )

            cv2.fillConvexPoly(
                background_mask,
                np.round(
                    local_destination
                ).astype(np.int32),
                255,
                lineType=cv2.LINE_8,
            )

            self._composite_color(
                roi,
                background_mask,
                background,
                1.0,
            )

        self._composite_color(
            roi,
            warped_mask,
            command["color"],
            1.0,
        )

    def _draw_text(
        self,
        canvas,
        command,
        project,
    ) -> None:

        text = command["text"]

        if not text:
            return

        # Physical text uses calibrated workspace geometry.
        if command.get("physical_text") is not None:

            self._draw_physical_text(
                canvas,
                command,
                project,
            )

            return

        # Existing pixel-based text renderer.
        x, y = self._xy(
            project([command["position"]])[0]
        )

        font = cv2.FONT_HERSHEY_SIMPLEX
        scale = command["font_scale"]
        width = command["width"]

        (text_width, text_height), baseline = (
            cv2.getTextSize(
                text,
                font,
                scale,
                width,
            )
        )

        if command["alignment"] == "center":
            x -= text_width // 2

        elif command["alignment"] == "right":
            x -= text_width

        background = command["background"]

        if background is not None:

            padding = 4

            cv2.rectangle(
                canvas,
                (
                    x - padding,
                    y - text_height - padding,
                ),
                (
                    x + text_width + padding,
                    y + baseline + padding,
                ),
                background,
                -1,
            )

        cv2.putText(
            canvas,
            text,
            (x, y),
            font,
            scale,
            command["color"],
            width,
            cv2.LINE_AA,
        )

    # =========================================================
    # Main rendering interface
    # =========================================================

    def render(
        self,
        canvas: np.ndarray,
        objects: list,
        thickness_mm: float = 0.0,
        offset_x_mm: float = 0.0,
        offset_y_mm: float = 0.0,
    ) -> None:
        """
        Render generic projection objects onto an existing canvas.

        The supplied canvas is modified in place.
        Existing geometry is not cleared.
        """

        if objects is None:
            return

        prepared = self.prepare(objects)

        def project(points):

            return self._project(
                points,
                thickness_mm=thickness_mm,
                offset_x_mm=offset_x_mm,
                offset_y_mm=offset_y_mm,
            )

        for item in prepared:

            try:

                for command in item["commands"]:

                    kind = command["kind"]

                    if kind == "stroke":

                        self._draw_stroke(
                            canvas,
                            command,
                            project,
                        )

                    elif kind == "fill":

                        self._draw_fill(
                            canvas,
                            command,
                            project,
                        )

                    elif kind == "hatch":

                        self._draw_hatch(
                            canvas,
                            command,
                            project,
                        )

                    elif kind == "point":

                        self._draw_point(
                            canvas,
                            command,
                            project,
                        )

                    elif kind == "text":

                        self._draw_text(
                            canvas,
                            command,
                            project,
                        )

            except Exception as exc:

                self._warn_once(
                    f"Rendering object {item.get('id')} "
                    f"failed: {exc}"
                )