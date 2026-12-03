"""
eWoodX - Handdraw Projection Objects.

Convert detected hand-drawn shapes into generic projection
objects compatible with ProjectionObjectRenderer.

Responsibilities:
    - Read existing handdraw measurement geometry.
    - Validate workspace coordinates.
    - Preserve timber and detection associations.
    - Assign independent handdraw projection styles.
    - Convert shapes into generic projection objects.

All geometry is already expressed in workspace millimeters.

This module does not manage:
    - Handdraw detection or YOLO
    - Camera calibration
    - Camera parallax correction
    - Projector calibration
    - Streaming
    - Measurement persistence
    - Design or mosaic transformations
"""

from __future__ import annotations

import math

from typing import Any


# =============================================================
# Default projection styling
# =============================================================

# RGB equivalents of the existing BGR detection colors
# defined in vision/detection/handdraw.py.

HANDDRAW_CLASS_COLORS = {
    0: "#FFA500",  # Ellipse
    1: "#B400FF",  # Rectangle
    2: "#00B4FF",  # Triangle
}

HANDDRAW_SHAPE_COLORS = {
    "ellipse": "#FFA500",
    "circle": "#FFA500",
    "rectangle": "#B400FF",
    "square": "#B400FF",
    "triangle": "#00B4FF",
}

DEFAULT_HANDDRAW_COLOR = "#FFFF00"
DEFAULT_HANDDRAW_LINE_WIDTH_PX = 2

DEFAULT_HANDDRAW_LAYER = "handdraw"

MAX_HANDDRAW_OBJECTS = 4096
MAX_POINTS_PER_SHAPE = 20000
MAX_TOTAL_POINTS = 250000

MAX_COORDINATE_MM = 1000000.0


# =============================================================
# Validation helpers
# =============================================================

def _finite_number(
    value: Any,
) -> float | None:

    if value is None or isinstance(value, bool):
        return None

    try:

        result = float(value)

        if math.isfinite(result):
            return result

    except (TypeError, ValueError, OverflowError):
        pass

    return None


def _validate_points(
    raw: Any,
    minimum: int = 2,
) -> list[list[float]]:
    """
    Validate a workspace coordinate collection.

    Invalid shapes are rejected rather than partially
    reconstructed from an incomplete point collection.
    """

    if not isinstance(raw, (list, tuple)):
        return []

    if not minimum <= len(raw) <= MAX_POINTS_PER_SHAPE:
        return []

    points = []

    for point in raw:

        if not isinstance(point, (list, tuple)):
            return []

        if len(point) != 2:
            return []

        x = _finite_number(point[0])
        y = _finite_number(point[1])

        if x is None or y is None:
            return []

        if (
            abs(x) > MAX_COORDINATE_MM
            or abs(y) > MAX_COORDINATE_MM
        ):
            return []

        points.append([x, y])

    if len({
        (point[0], point[1])
        for point in points
    }) < minimum:

        return []

    return points


def _resolve_shape_color(
    detection: dict[str, Any],
) -> str:
    """
    Use the original detector class color.

    Shape-name lookup is available as a fallback for
    measurements without a recognized class ID.
    """

    class_id = detection.get("class_id")

    try:

        class_id = int(class_id)

    except (TypeError, ValueError, OverflowError):

        class_id = None

    if class_id in HANDDRAW_CLASS_COLORS:

        return HANDDRAW_CLASS_COLORS[class_id]

    shape_type = str(
        detection.get("shape_type")
        or detection.get("class_name")
        or ""
    ).strip().lower()

    return HANDDRAW_SHAPE_COLORS.get(
        shape_type,
        DEFAULT_HANDDRAW_COLOR,
    )


def _resolve_line_width(
    value: Any,
) -> int:

    width = _finite_number(value)

    if width is None:

        return DEFAULT_HANDDRAW_LINE_WIDTH_PX

    return int(round(
        max(1.0, min(64.0, width))
    ))


# =============================================================
# Single detection conversion
# =============================================================

def build_handdraw_projection_object(
    detection: dict[str, Any],
    index: int,
    color: str | None = None,
    line_width_px: int = DEFAULT_HANDDRAW_LINE_WIDTH_PX,
) -> dict[str, Any] | None:
    """
    Convert one detected shape into a generic projection
    object.

    The original detection is not modified.

    Only existing workspace-space shape geometry is used.
    Camera pixel coordinates are never interpreted as
    workspace millimeters.
    """

    if not isinstance(detection, dict):
        return None

    if detection.get("visible", True) is False:
        return None

    shape_type = str(
        detection.get("shape_type")
        or detection.get("class_name")
        or "shape"
    ).strip().lower()

    # Current sensing classes produce closed outlines.
    # Retain support for future open line detections.
    if isinstance(detection.get("closed"), bool):

        closed = detection["closed"]

    else:

        closed = shape_type not in (
            "line",
            "polyline",
            "open_curve",
        )

    minimum_points = 3 if closed else 2

    points = _validate_points(
        detection.get("shape_points_mm"),
        minimum=minimum_points,
    )

    if not points:

        return None

    timber_id = detection.get("timber_id")

    if timber_id is None:
        timber_id = "unknown"

    object_id = (
        f"HANDDRAW_T{timber_id}_{index:04d}"
    )

    display_name = str(
        detection.get("class_name")
        or shape_type
        or "shape"
    )

    confidence = _finite_number(
        detection.get("confidence")
    )

    result = {
        "id": object_id,

        "name": (
            f"Detected {display_name}"
        ),

        "layer": DEFAULT_HANDDRAW_LAYER,

        "type": "polyline",

        "points_mm": points,

        "closed": closed,

        "visible": True,

        "style": {
            "color": (
                color
                if color is not None
                else _resolve_shape_color(detection)
            ),

            "line_width_px": _resolve_line_width(
                line_width_px
            ),

            "line_style": "solid",
        },

        "z_index": 0,

        # Additional source metadata.
        # The generic renderer does not need to
        # interpret these properties.
        "source": "sensing_handdraw",

        "timber_id": timber_id,

        "shape_type": shape_type,

        "class_name": detection.get(
            "class_name"
        ),

        "class_id": detection.get(
            "class_id"
        ),
    }

    if confidence is not None:

        result["confidence"] = confidence

    return result


# =============================================================
# Public collection conversion
# =============================================================

def build_handdraw_projection_objects(
    shapes: list[dict[str, Any]] | None,
    color: str | None = None,
    line_width_px: int = DEFAULT_HANDDRAW_LINE_WIDTH_PX,
) -> list[dict[str, Any]]:
    """
    Convert normalized handdraw measurement shapes into
    generic physical projection objects.

    Empty or missing collections produce no geometry.

    Invalid individual detections are skipped without
    affecting the remaining valid detections.

    Geometry is independent of:
        - Imported design placement
        - Design rotation and scaling
        - Mosaic tile translations
        - DXF layer visibility
        - Fabrication and source styling modes
    """

    if not isinstance(shapes, (list, tuple)):
        return []

    objects = []
    total_points = 0

    for index, detection in enumerate(
        shapes,
        start=1,
    ):

        if len(objects) >= MAX_HANDDRAW_OBJECTS:

            break

        item = build_handdraw_projection_object(
            detection=detection,
            index=index,
            color=color,
            line_width_px=line_width_px,
        )

        if item is None:

            continue

        point_count = len(
            item["points_mm"]
        )

        # The generic renderer may append the first
        # vertex to close an open coordinate sequence.
        if (
            item["closed"]
            and item["points_mm"][0]
            != item["points_mm"][-1]
        ):

            point_count += 1

        if (
            total_points + point_count
            > MAX_TOTAL_POINTS
        ):

            break

        total_points += point_count

        objects.append(item)

    return objects