"""
eWoodX - Effective Projection Styles.

Resolve normalized source styling into generic projection
objects without changing the original imported properties.

Independent of DXF, PDF and raster parsing.

Responsibilities:
    - Transform source styling into workspace units.
    - Resolve manual versus source styling.
    - Preserve clipped geometry identity.
    - Prepare generic projection object dictionaries.
    - Preserve source dash phase across clipped fragments.

The physical projector remains independent of file formats.
"""

from __future__ import annotations

import copy
import math
import re

from typing import Any


DEFAULT_PROJECTION_STYLE = {
    "color_mode": "fabrication",
    "line_pattern_mode": "manual",
    "line_width_mode": "manual",
    "text_size_mode": "manual",

    "cut_width_px": 3,
    "mill_width_px": 2,
    "point_radius_px": 7,

    "font_scale": 0.45,
    "text_stroke_px": 1,

    "minimum_source_width_mm": 0.5,
    "pdf_cap_height_ratio": 0.7,
}

DEFAULT_ROLE_COLORS = {
    "cut": "#FF3B30",
    "mill": "#00DCFF",
    "points": "#30D158",
    "reference": "#FFD60A",
}

MAX_PHYSICAL_WIDTH_MM = 1000.0
MAX_PHYSICAL_TEXT_HEIGHT_MM = 1000.0

MIN_PATTERN_MM = 0.1
MAX_PATTERN_ELEMENTS = 32


# =============================================================
# Validation and configuration
# =============================================================

def _number(value, default=None):

    if value is None or isinstance(value, bool):
        return default

    try:
        result = float(value)

        if math.isfinite(result):
            return result

    except (TypeError, ValueError, OverflowError):
        pass

    return default


def _positive(value):

    result = _number(value)

    if result is None or result <= 0.0:
        return None

    return result


def _bounded(value, default, minimum, maximum):

    result = _number(value, default)

    return max(
        minimum,
        min(maximum, result),
    )


def normalize_projection_style(
    settings: dict[str, Any] | None = None,
) -> dict[str, Any]:

    result = copy.deepcopy(
        DEFAULT_PROJECTION_STYLE
    )

    if not isinstance(settings, dict):
        return result

    allowed_modes = {
        "color_mode": (
            "fabrication",
            "source",
            "layer",
        ),
        "line_pattern_mode": (
            "manual",
            "source",
        ),
        "line_width_mode": (
            "manual",
            "source",
        ),
        "text_size_mode": (
            "manual",
            "source",
        ),
    }

    for key, allowed in allowed_modes.items():

        value = settings.get(key)

        if value in allowed:
            result[key] = value

    for key in (
        "cut_width_px",
        "mill_width_px",
        "text_stroke_px",
    ):

        result[key] = int(round(
            _bounded(
                settings.get(key),
                result[key],
                1,
                64,
            )
        ))

    result["point_radius_px"] = int(round(
        _bounded(
            settings.get("point_radius_px"),
            result["point_radius_px"],
            1,
            128,
        )
    ))

    result["font_scale"] = _bounded(
        settings.get("font_scale"),
        result["font_scale"],
        0.1,
        10.0,
    )

    result["minimum_source_width_mm"] = _bounded(
        settings.get("minimum_source_width_mm"),
        result["minimum_source_width_mm"],
        0.001,
        100.0,
    )

    result["pdf_cap_height_ratio"] = _bounded(
        settings.get("pdf_cap_height_ratio"),
        result["pdf_cap_height_ratio"],
        0.1,
        1.0,
    )

    if "width_overrides" in settings:
        result["width_overrides"] = normalize_width_overrides(
            settings.get("width_overrides")
        )

    return result


def normalize_width_overrides(
    overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Normalize optional runtime-only Design stroke overrides."""

    overrides = overrides if isinstance(overrides, dict) else {}

    def width(value):
        number = _number(value)
        if number is not None and 1 <= number <= 64:
            return int(round(number))
        return None

    result = {
        "global": width(overrides.get("global")),
        "layers": {},
        "objects": {},
    }

    for scope in ("layers", "objects"):
        values = overrides.get(scope)
        if isinstance(values, dict):
            result[scope] = {
                key: width(value)
                for key, value in values.items()
                if isinstance(key, str) and width(value) is not None
            }

    return result


def resolve_width_override(record: dict, settings: dict) -> int | None:
    """Object > layer > global. Fragment IDs never own overrides."""

    overrides = settings.get("width_overrides") or {}
    source_id = record.get("source_id") or record.get("id")

    for value in (
        overrides.get("objects", {}).get(source_id),
        overrides.get("layers", {}).get(record.get("layer")),
        overrides.get("global"),
    ):
        if value is not None:
            return value

    return None


# =============================================================
# Source-style transformations
# =============================================================

def transform_source_style(
    source_style: dict[str, Any] | None,
    scale: float = 1.0,
    rotation_deg: float = 0.0,
    flip_x: bool = False,
    flip_y: bool = False,
) -> dict[str, Any]:
    """
    Convert design-local source styling into workspace
    styling while preserving the original dictionary.

    Geometric widths, text heights and spatial patterns
    scale with the design.

    CAD plotting lineweights remain independent of
    design scale.
    """

    if not isinstance(source_style, dict):
        return {}

    result = copy.deepcopy(source_style)

    factor = _positive(scale) or 1.0

    physical_fields = (
        "line_width_mm",
        "text_height_mm",
        "font_size_mm",
        "text_box_width_mm",
        "dot_spacing_mm",
        "dash_phase_mm",
    )

    for field in physical_fields:

        value = _number(
            result.get(field)
        )

        if value is not None:

            result[field] = (
                value * factor
            )

    for field in (
        "dash_pattern_mm",
        "signed_pattern_mm",
        "source_dash_lengths_mm",
    ):

        values = result.get(field)

        if isinstance(values, list):

            converted = []

            for value in values:

                numeric = _number(value)

                if numeric is None:
                    converted = []
                    break

                converted.append(
                    numeric * factor
                )

            if converted:

                result[field] = converted

    segment_widths = result.get(
        "segment_widths_mm"
    )

    if isinstance(segment_widths, list):

        for segment in segment_widths:

            if not isinstance(segment, dict):
                continue

            for field in (
                "start_mm",
                "end_mm",
            ):

                value = _number(
                    segment.get(field)
                )

                if value is not None:

                    segment[field] = (
                        value * factor
                    )

    # Transform the text baseline direction using
    # the same reflection and rotation convention
    # as design geometry.
    source_rotation = _number(
        result.get("rotation_deg")
    )

    if source_rotation is not None:

        angle = math.radians(
            source_rotation
        )

        dx = math.cos(angle)
        dy = math.sin(angle)

        if flip_x:
            dx = -dx

        if flip_y:
            dy = -dy

        result["rotation_deg"] = (
            math.degrees(
                math.atan2(dy, dx)
            )
            + rotation_deg
        ) % 360.0

        result["mirrored"] = (
            bool(flip_x) ^ bool(flip_y)
        )

    return result


# =============================================================
# Clipped-fragment metadata
# =============================================================

def path_distance_to_point(
    path: list,
    position: list,
) -> float:
    """
    Find the cumulative distance along a polyline
    to the nearest point on that polyline.

    Used to estimate the original dash phase for
    clipped fragments.
    """

    if len(path) < 2:
        return 0.0

    px = float(position[0])
    py = float(position[1])

    cumulative = 0.0

    best_distance_sq = float("inf")
    best_path_distance = 0.0

    for a, b in zip(path[:-1], path[1:]):

        ax = float(a[0])
        ay = float(a[1])

        dx = float(b[0]) - ax
        dy = float(b[1]) - ay

        length_sq = dx * dx + dy * dy

        if length_sq <= 1e-16:
            continue

        length = math.sqrt(length_sq)

        t = (
            (px - ax) * dx
            + (py - ay) * dy
        ) / length_sq

        t = max(0.0, min(1.0, t))

        qx = ax + dx * t
        qy = ay + dy * t

        distance_sq = (
            (px - qx) ** 2
            + (py - qy) ** 2
        )

        if distance_sq < best_distance_sq:

            best_distance_sq = distance_sq

            best_path_distance = (
                cumulative + t * length
            )

        cumulative += length

    return best_path_distance


def make_clipped_polyline_record(
    source: dict[str, Any],
    points_mm: list,
    fragment_index: int,
    unshifted_points_mm: list | None = None,
) -> dict[str, Any]:
    """
    Retain the identity and styling of a clipped
    design polyline.

    For uniform mosaic mode, unshifted_points_mm
    refers to the fragment before tile translation.
    """

    reference_points = (
        unshifted_points_mm
        if unshifted_points_mm is not None
        else points_mm
    )

    source_id = str(
        source.get("id", "E")
    )

    style = copy.deepcopy(
        source.get("source_style") or {}
    )

    distance = 0.0

    if (
        reference_points
        and style.get("line_style")
        in ("dashed", "dotted")
    ):

        distance = path_distance_to_point(
            source.get("points", []),
            reference_points[0],
        )

    closed = (
        len(points_mm) >= 3
        and math.dist(
            points_mm[0],
            points_mm[-1],
        ) <= 1e-3
    )

    return {
        "id": (
            f"{source_id}_F"
            f"{fragment_index:04d}"
        ),
        "source_id": source_id,
        "type": "polyline",
        "name": source.get("name"),
        "layer": source.get("layer"),
        "part_id": source.get("part_id"),
        "part_name": source.get("part_name"),

        "role": source.get("role", "cut"),
        "color": source.get("color"),

        "points_mm": copy.deepcopy(points_mm),
        "closed": closed,

        "source_style": style,
        "path_offset_mm": distance,
    }


def make_position_record(
    source: dict[str, Any],
    position_mm: list,
    kind: str,
) -> dict[str, Any]:

    result = {
        "id": source.get("id"),
        "type": kind,
        "name": source.get("name"),
        "layer": source.get("layer"),
        "part_id": source.get("part_id"),
        "part_name": source.get("part_name"),

        "role": source.get(
            "role",
            "points" if kind == "point"
            else "reference",
        ),

        "color": source.get("color"),

        "position_mm": copy.deepcopy(
            position_mm
        ),

        "source_style": copy.deepcopy(
            source.get("source_style") or {}
        ),
    }

    if kind == "text":

        result["text"] = source.get(
            "text",
            "",
        )

    return result


# =============================================================
# Effective colors
# =============================================================

def _visible_color(
    color,
    fallback: str,
) -> str:
    """
    Resolve RGB hex colors for additive light projection.

    Near-black source colors cannot provide useful
    visible projection on a black framebuffer.
    """

    if not isinstance(color, str):
        return fallback

    color = color.strip()

    if not re.fullmatch(
        r"#[0-9A-Fa-f]{6}",
        color,
    ):

        return fallback

    channels = [
        int(color[1:3], 16),
        int(color[3:5], 16),
        int(color[5:7], 16),
    ]

    if max(channels) < 40:
        return "#FFFFFF"

    return color.upper()


def _role_color(
    role: str,
    colors: dict,
) -> str:

    key = {
        "cut": "cut_color",
        "mill": "mill_color",
        "points": "point_color",
        "reference": "label_color",
    }.get(role, "cut_color")

    return _visible_color(
        colors.get(key),
        DEFAULT_ROLE_COLORS.get(
            role,
            "#FF3B30",
        ),
    )


def resolve_projection_color(
    record: dict,
    settings: dict,
    colors: dict,
) -> str:

    fallback = _role_color(
        record.get("role", "cut"),
        colors,
    )

    mode = settings["color_mode"]

    source_style = (
        record.get("source_style") or {}
    )

    if mode == "source":

        return _visible_color(
            source_style.get("color"),
            fallback,
        )

    if mode == "layer":

        return _visible_color(
            record.get("color"),
            fallback,
        )

    return fallback


# =============================================================
# Effective stroke styling
# =============================================================

def resolve_stroke_style(
    record: dict,
    settings: dict,
    colors: dict,
) -> dict:

    source = record.get(
        "source_style"
    ) or {}

    role = record.get(
        "role",
        "cut",
    )

    width_px = (
        settings["mill_width_px"]
        if role == "mill"
        else settings["cut_width_px"]
    )

    style = {
        "color": resolve_projection_color(
            record,
            settings,
            colors,
        ),

        "line_width_px": width_px,
        "line_style": "solid",
    }

    # ---------------------------------------------------------
    # Source width
    # ---------------------------------------------------------

    if (
        settings["line_width_mode"] == "source"
        and resolve_width_override(record, settings) is None
    ):

        width_mm = _positive(
            source.get("line_width_mm")
        )

        if width_mm is None:

            width_mm = _positive(
                source.get("cad_lineweight_mm")
            )

            if width_mm is not None:

                # CAD plotting weights can be too
                # narrow for practical projection.
                width_mm = max(
                    width_mm,
                    settings[
                        "minimum_source_width_mm"
                    ],
                )

        if (
            width_mm is not None
            and 0.001 <= width_mm
            <= MAX_PHYSICAL_WIDTH_MM
        ):

            style["line_width_mm"] = (
                width_mm
            )

    override = resolve_width_override(record, settings)
    if override is not None:
        style["line_width_px"] = override
        style.pop("line_width_mm", None)

    # ---------------------------------------------------------
    # Source linetype
    # ---------------------------------------------------------

    if settings["line_pattern_mode"] == "source":

        line_style = source.get(
            "line_style",
            "solid",
        )

        phase = (
            _number(
                source.get("dash_phase_mm"),
                0.0,
            )
            +
            _number(
                record.get("path_offset_mm"),
                0.0,
            )
        )

        if line_style == "dashed":

            raw = source.get(
                "dash_pattern_mm"
            )

            if (
                isinstance(raw, (list, tuple))
                and 0 < len(raw)
                <= MAX_PATTERN_ELEMENTS
            ):

                pattern = [
                    _positive(value)
                    for value in raw
                ]

                if all(
                    value is not None
                    and MIN_PATTERN_MM
                    <= value <= 1000000.0

                    for value in pattern
                ):

                    if len(pattern) % 2:
                        pattern = pattern * 2

                    cycle = sum(pattern)

                    style.update({
                        "line_style": "dashed",
                        "dash_pattern_mm": pattern,
                        "dash_phase_mm": (
                            phase % cycle
                        ),
                    })

        elif line_style == "dotted":

            spacing = _positive(
                source.get("dot_spacing_mm")
            )

            if (
                spacing is not None
                and spacing >= MIN_PATTERN_MM
            ):

                style.update({
                    "line_style": "dotted",
                    "dot_spacing_mm": spacing,
                    "dot_phase_mm": (
                        phase % spacing
                    ),
                })

        # Unsupported complex source patterns remain
        # solid until their renderer is implemented.

    return style


# =============================================================
# Effective text styling
# =============================================================

def resolve_text_style(
    record: dict,
    settings: dict,
    colors: dict,
) -> dict:

    source = (
        record.get("source_style") or {}
    )

    style = {
        "color": resolve_projection_color(
            record,
            settings,
            colors,
        ),

        "font_scale": settings["font_scale"],
        "line_width_px": settings["text_stroke_px"],
        "alignment": "left",
    }

    override = resolve_width_override(record, settings)
    if override is not None:
        style["line_width_px"] = override
        style["stroke_override_px"] = override

    if settings["text_size_mode"] != "source":
        return style

    height = _positive(
        source.get("text_height_mm")
    )

    if height is None:

        font_size = _positive(
            source.get("font_size_mm")
        )

        if font_size is not None:

            height = (
                font_size
                * settings["pdf_cap_height_ratio"]
            )

    if (
        height is not None
        and 0.1 <= height
        <= MAX_PHYSICAL_TEXT_HEIGHT_MM
    ):

        style["text_height_mm"] = height
        style["coordinate_system"] = "y_up"
        style["mirrored"] = bool(
            source.get("mirrored", False)
        )

        style["rotation_deg"] = _number(
            source.get("rotation_deg"),
            0.0,
        )

        # The current renderer supports horizontal
        # alignment relative to a baseline anchor.
        if (
            source.get("vertical_alignment")
            in (None, "baseline")
            and source.get(
                "source_alignment_point_mm"
            ) is None
            and source.get("alignment")
            in ("left", "center", "right")
        ):

            style["alignment"] = (
                source["alignment"]
            )

    return style


# =============================================================
# Generic projection object builder
# =============================================================

def build_design_projection_object(
    record: dict,
    settings: dict,
    colors: dict | None = None,
) -> dict | None:

    colors = colors or {}

    kind = record.get("type")
    override = resolve_width_override(record, settings)

    item = {
        "id": record.get("id"),
        "source_id": record.get("source_id") or record.get("id"),
        "name": record.get("name"),
        "layer": record.get("layer"),
        "part_id": record.get("part_id"),
        "part_name": record.get("part_name"),
        "type": kind,
        "visible": True,
    }

    if kind == "polyline":

        points = record.get(
            "points_mm",
            [],
        )

        if len(points) < 2:
            return None

        item.update({
            "points_mm": copy.deepcopy(points),

            "closed": bool(
                record.get("closed", False)
            ),

            "style": resolve_stroke_style(
                record,
                settings,
                colors,
            ),

            "z_index": 20,
        })

    elif kind == "point":

        item.update({
            "position_mm": copy.deepcopy(
                record["position_mm"]
            ),

            "style": {
                "color": resolve_projection_color(
                    record,
                    settings,
                    colors,
                ),

                "radius_px": (
                    settings["point_radius_px"]
                ),

                "marker": "circle_cross" if override is not None else "circle",
                "line_width_px": override if override is not None else 2,
            },

            "z_index": 25,
        })

    elif kind == "text":

        if not record.get("text"):
            return None

        item.update({
            "position_mm": copy.deepcopy(
                record["position_mm"]
            ),

            "text": record["text"],

            "style": resolve_text_style(
                record,
                settings,
                colors,
            ),

            "z_index": 26,
        })

    else:

        return None

    return item

# =============================================================
# Full design table preview
# =============================================================

def build_table_preview_objects(
    world_design: dict[str, Any],
    projection_style: dict[str, Any] | None = None,
    colors: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """
    Build styled objects for the full design Table view.

    Unlike physical projection objects, these objects are not
    clipped to the active board, tile or fabrication region.

    The existing world design geometry already contains:
        - transformed workspace coordinates
        - layer visibility filtering
        - effective layer roles and colors
        - transformed source styles

    This function is independent of the physical projector
    payload and does not modify the supplied world geometry.
    """

    settings = normalize_projection_style(
        projection_style
    )

    colors = colors or {}

    objects: list[dict[str, Any]] = []

    # ---------------------------------------------------------
    # Full design polylines
    # ---------------------------------------------------------

    for pl in world_design.get(
        "polylines",
        [],
    ):

        points = pl.get("points", [])

        if len(points) < 2:
            continue

        record = {
            "id": pl.get("id"),
            "type": "polyline",

            "name": pl.get("name"),
            "layer": pl.get("layer"),
            "part_id": pl.get("part_id"),
            "part_name": pl.get("part_name"),

            "role": pl.get("role", "cut"),
            "color": pl.get("color"),

            "points_mm": points,
            "closed": bool(
                pl.get("closed", False)
            ),

            "source_style": (
                pl.get("source_style") or {}
            ),

            # Full, unclipped polyline.
            "path_offset_mm": 0.0,
        }

        item = build_design_projection_object(
            record=record,
            settings=settings,
            colors=colors,
        )

        if item is not None:

            objects.append(item)

    # ---------------------------------------------------------
    # Full design points
    # ---------------------------------------------------------

    for pt in world_design.get(
        "points",
        [],
    ):

        position = pt.get("pos")

        if position is None or len(position) < 2:
            continue

        record = make_position_record(
            source=pt,
            position_mm=position,
            kind="point",
        )

        item = build_design_projection_object(
            record=record,
            settings=settings,
            colors=colors,
        )

        if item is not None:

            objects.append(item)

    # ---------------------------------------------------------
    # Full design text
    # ---------------------------------------------------------

    for lb in world_design.get(
        "labels",
        [],
    ):

        position = lb.get("pos")

        if position is None or len(position) < 2:
            continue

        record = make_position_record(
            source=lb,
            position_mm=position,
            kind="text",
        )

        item = build_design_projection_object(
            record=record,
            settings=settings,
            colors=colors,
        )

        if item is not None:

            objects.append(item)

    return objects