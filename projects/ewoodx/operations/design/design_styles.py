"""
eWoodX - Design Styles.

Format-independent source styling extraction for imported
design geometry.

Supported sources:
    - DXF vector geometry and text
    - PDF vector paths and text
    - Raster image metadata
    - Generated / vectorized geometry

This module preserves source properties without modifying
geometry or selecting effective fabrication styles.

Conventions:
    - Geometric dimensions use millimeters.
    - CAD lineweights use plotting millimeters.
    - Rotation uses design-local coordinates (+X right,
      +Y up).
    - Colors use RGB hexadecimal strings.
    - Missing source properties are omitted.
    - Raster-derived geometry is explicitly identified
      as generated geometry.

The module does not manage:
    - Design placement or transformations
    - Mosaic clipping
    - Fabrication roles
    - Projector calibration
    - Physical rendering
    - Web application settings
"""

from __future__ import annotations

import copy
import math
import re
import logging

from typing import Any

import ezdxf
import pymupdf as fitz


LOGGER = logging.getLogger(__name__)

PT_TO_MM = 25.4 / 72.0

STYLE_SCHEMA_VERSION = 1

MAX_PATTERN_ELEMENTS = 256
MAX_PDF_TEXT_SPANS = 10000

_NUMBER_PATTERN = (
    r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)"
    r"(?:[eE][-+]?\d+)?"
)


# =============================================================
# Common style utilities
# =============================================================

def _finite_number(
    value: Any,
    default: float | None = None,
) -> float | None:

    if value is None or isinstance(value, bool):
        return default

    try:

        result = float(value)

        if math.isfinite(result):
            return result

    except (TypeError, ValueError, OverflowError):
        pass

    return default


def _positive_number(
    value: Any,
) -> float | None:

    result = _finite_number(value)

    if result is None or result <= 0.0:
        return None

    return result


def _nonnegative_number(
    value: Any,
) -> float | None:

    result = _finite_number(value)

    if result is None or result < 0.0:
        return None

    return result


def _dxf_get(
    entity: Any,
    name: str,
    default: Any = None,
) -> Any:
    """
    Read an optional DXF attribute without requiring it
    to exist on every entity type or DXF version.
    """

    if entity is None:
        return default

    try:

        value = entity.dxf.get(
            name,
            default,
        )

        return (
            default
            if value is None
            else value
        )

    except Exception:
        return default


def _rgb_to_hex(
    rgb: Any,
    normalized: bool = False,
) -> str | None:

    if rgb is None:
        return None

    try:

        values = list(rgb)

        if len(values) < 3:
            return None

        channels = []

        for value in values[:3]:

            number = _finite_number(value)

            if number is None:
                return None

            if normalized:
                number *= 255.0

            channels.append(
                int(round(
                    max(0.0, min(255.0, number))
                ))
            )

        return (
            f"#{channels[0]:02X}"
            f"{channels[1]:02X}"
            f"{channels[2]:02X}"
        )

    except Exception:
        return None


def _integer_rgb_to_hex(
    value: Any,
) -> str | None:

    if value is None:
        return None

    try:

        color = int(value)

        if not 0 <= color <= 0xFFFFFF:
            return None

        return f"#{color:06X}"

    except (ValueError, TypeError, OverflowError):
        return None


def _opacity(
    value: Any,
) -> float | None:

    result = _finite_number(value)

    if result is None:
        return None

    return max(
        0.0,
        min(1.0, result),
    )


def _point_xy(
    point: Any,
    unit_scale: float = 1.0,
) -> list[float] | None:

    try:

        x = _finite_number(point[0])
        y = _finite_number(point[1])

        if x is None or y is None:
            return None

        return [
            x * unit_scale,
            y * unit_scale,
        ]

    except Exception:
        return None


def _new_style(
    source_format: str,
    entity_type: str,
    origin: str = "imported",
) -> dict[str, Any]:

    return {
        "schema_version": STYLE_SCHEMA_VERSION,
        "source_format": source_format,
        "entity_type": entity_type,
        "origin": origin,
    }


def copy_source_style(
    style: dict[str, Any] | None,
) -> dict[str, Any]:

    return (
        copy.deepcopy(style)
        if isinstance(style, dict)
        else {}
    )


# =============================================================
# DXF layer and property resolution
# =============================================================

def get_dxf_layer(
    doc: Any,
    layer_name: str,
) -> Any:

    try:

        return doc.layers.get(
            layer_name
        )

    except Exception:
        return None


def _aci_color(
    index: Any,
) -> str | None:

    try:

        aci = abs(int(index))

        if not 1 <= aci <= 255:
            return None

        return _rgb_to_hex(
            ezdxf.colors.aci2rgb(aci)
        )

    except Exception:
        return None


def _resolve_dxf_color(
    entity: Any,
    layer: Any,
    parent_style: dict[str, Any] | None,
) -> tuple[str | None, str]:

    # Explicit true color takes precedence over ACI.
    true_color = _integer_rgb_to_hex(
        _dxf_get(entity, "true_color")
    )

    if true_color is not None:

        return true_color, "entity_true_color"

    try:

        aci = int(
            _dxf_get(entity, "color", 256)
        )

    except Exception:

        aci = 256

    # BYBLOCK.
    if aci == 0:

        if parent_style is not None:

            color = parent_style.get(
                "color"
            )

            if color is not None:
                return color, "byblock"

        return None, "byblock_unresolved"

    # BYLAYER.
    if aci == 256:

        if layer is not None:

            layer_true_color = (
                _integer_rgb_to_hex(
                    _dxf_get(
                        layer,
                        "true_color",
                    )
                )
            )

            if layer_true_color is not None:

                return (
                    layer_true_color,
                    "bylayer_true_color",
                )

            return (
                _aci_color(
                    _dxf_get(
                        layer,
                        "color",
                    )
                ),
                "bylayer",
            )

        return None, "bylayer_unresolved"

    return (
        _aci_color(aci),
        "entity_aci",
    )


def _resolve_dxf_lineweight(
    entity: Any,
    layer: Any,
    parent_style: dict[str, Any] | None,
) -> tuple[float | None, str, int]:
    """
    Resolve CAD lineweight.

    DXF lineweight values are hundredths of a millimeter.
    They are not drawing units.
    """

    try:

        original = int(
            _dxf_get(
                entity,
                "lineweight",
                -1,
            )
        )

    except Exception:

        original = -1

    value = original
    source = "entity"

    # BYLAYER.
    if value == -1:

        value = int(
            _dxf_get(
                layer,
                "lineweight",
                -3,
            )
        )

        source = "bylayer"

    # BYBLOCK.
    if value == -2:

        if parent_style is not None:

            inherited = (
                _nonnegative_number(
                    parent_style.get(
                        "cad_lineweight_mm"
                    )
                )
            )

            if inherited is not None:

                return (
                    inherited,
                    "byblock",
                    original,
                )

        return (
            None,
            "byblock_unresolved",
            original,
        )

    # DEFAULT.
    # Retain this distinction rather than inventing
    # a numerical plotting weight.
    if value == -3:

        return (
            None,
            "default",
            original,
        )

    if value < 0:

        return (
            None,
            "unresolved",
            original,
        )

    return (
        value / 100.0,
        source,
        original,
    )


def _resolve_dxf_linetype(
    entity: Any,
    layer: Any,
    parent_style: dict[str, Any] | None,
) -> tuple[str | None, str, str]:

    original = str(
        _dxf_get(
            entity,
            "linetype",
            "BYLAYER",
        )
    )

    name = original
    source = "entity"

    if name.upper() == "BYLAYER":

        name = str(
            _dxf_get(
                layer,
                "linetype",
                "CONTINUOUS",
            )
        )

        source = "bylayer"

    if name.upper() == "BYBLOCK":

        if parent_style is not None:

            inherited = (
                parent_style.get("linetype")
            )

            if inherited is not None:

                return (
                    str(inherited),
                    "byblock",
                    original,
                )

        return (
            None,
            "byblock_unresolved",
            original,
        )

    return (
        name,
        source,
        original,
    )


# =============================================================
# Common line pattern interpretation
# =============================================================

def _describe_signed_pattern(
    values_mm: list[float],
) -> dict[str, Any]:
    """
    Describe a CAD-style signed line pattern.

    Positive: drawn segment.
    Negative: gap.
    Zero: dot.

    Preserve the original pattern separately from any
    simplified renderer-compatible representation.
    """

    if not values_mm:

        return {
            "line_style": "solid",
        }

    result = {
        "signed_pattern_mm": values_mm,
    }

    has_draw = any(
        value > 0.0
        for value in values_mm
    )

    has_gap = any(
        value < 0.0
        for value in values_mm
    )

    has_dot = any(
        abs(value) <= 1e-10
        for value in values_mm
    )

    if has_dot and not has_draw and has_gap:

        gaps = [
            abs(value)
            for value in values_mm
            if value < 0.0
        ]

        if gaps and all(
            math.isclose(
                gap,
                gaps[0],
                rel_tol=1e-6,
                abs_tol=1e-8,
            )
            for gap in gaps
        ):

            result.update({
                "line_style": "dotted",
                "dot_spacing_mm": gaps[0],
            })

            return result

    if (
        has_draw
        and has_gap
        and not has_dot
        and len(values_mm) % 2 == 0
        and all(
            value > 0.0
            if index % 2 == 0
            else value < 0.0

            for index, value in enumerate(
                values_mm
            )
        )
    ):

        result.update({
            "line_style": "dashed",
            "dash_pattern_mm": [
                abs(value)
                for value in values_mm
            ],
        })

        return result

    if has_draw and not has_gap and not has_dot:

        result["line_style"] = "solid"

        return result

    # Complex or mixed dot/dash patterns are retained.
    # They are not silently reduced to a different
    # pattern at the source extraction stage.
    result["line_style"] = "custom"

    return result


def _extract_dxf_pattern(
    doc: Any,
    linetype: str | None,
    scale_mm: float,
) -> dict[str, Any]:

    if linetype is None:

        return {
            "linetype_resolved": False,
        }

    if linetype.upper() == "CONTINUOUS":

        return {
            "line_style": "solid",
            "linetype_resolved": True,
        }

    try:

        entry = doc.linetypes.get(
            linetype
        )

        pattern_tags = (
            entry.pattern_tags.tags
        )

        raw_pattern = []

        complex_pattern = False

        for tag in pattern_tags:

            if tag.code == 49:

                value = _finite_number(
                    tag.value
                )

                if value is not None:

                    raw_pattern.append(
                        value
                    )

            # Group 74 identifies complex elements
            # such as embedded shape or text patterns.
            elif tag.code == 74:

                if int(tag.value) != 0:
                    complex_pattern = True

        if (
            len(raw_pattern)
            > MAX_PATTERN_ELEMENTS
        ):

            return {
                "linetype_resolved": False,
                "complex_linetype": True,
            }

        values_mm = [
            value * scale_mm
            for value in raw_pattern
        ]

        if complex_pattern:

            return {
                "linetype_resolved": True,
                "complex_linetype": True,
                "line_style": "custom",
                "signed_pattern_mm": values_mm,
            }

        return {
            "linetype_resolved": True,
            **_describe_signed_pattern(
                values_mm
            ),
        }

    except Exception:

        return {
            "linetype_resolved": False,
        }


# =============================================================
# DXF geometric polyline width
# =============================================================

def _extract_dxf_polyline_widths(
    entity: Any,
    unit_scale: float,
) -> dict[str, Any]:
    """
    Preserve constant and variable geometric widths.

    Segment widths are kept in native entity order.
    They are not indexed against tessellated curve
    vertices, since tessellation changes the topology.
    """

    kind = entity.dxftype()

    if kind not in (
        "LWPOLYLINE",
        "POLYLINE",
    ):

        return {}

    widths = []

    try:

        if kind == "LWPOLYLINE":

            constant = _positive_number(
                _dxf_get(
                    entity,
                    "const_width",
                )
            )

            if constant is not None:

                # Constant width overrides the
                # individual LWPolyline widths.
                return {
                    "line_width_mm": (
                        constant * unit_scale
                    ),
                    "width_source": (
                        "constant_polyline_width"
                    ),
                }

            vertices = list(
                entity.get_points("xyseb")
            )

            closed = bool(
                entity.closed
            )

            segment_count = (
                len(vertices)
                if closed
                else max(0, len(vertices) - 1)
            )

            for index in range(
                segment_count
            ):

                vertex = vertices[index]

                start = (
                    _nonnegative_number(
                        vertex[2]
                    )
                    or 0.0
                )

                end = (
                    _nonnegative_number(
                        vertex[3]
                    )
                    or 0.0
                )

                widths.append({
                    "segment_index": index,
                    "start_mm": (
                        start * unit_scale
                    ),
                    "end_mm": (
                        end * unit_scale
                    ),
                })

        elif kind == "POLYLINE":

            # Mesh polylines do not have the same
            # geometric width semantics.
            if not getattr(
                entity,
                "is_2d_polyline",
                False,
            ):

                return {}

            default_start = (
                _nonnegative_number(
                    _dxf_get(
                        entity,
                        "default_start_width",
                    )
                )
                or 0.0
            )

            default_end = (
                _nonnegative_number(
                    _dxf_get(
                        entity,
                        "default_end_width",
                    )
                )
                or 0.0
            )

            vertices = list(
                entity.vertices
            )

            segment_count = (
                len(vertices)
                if entity.is_closed
                else max(0, len(vertices) - 1)
            )

            for index in range(
                segment_count
            ):

                vertex = vertices[index]

                start = (
                    _nonnegative_number(
                        _dxf_get(
                            vertex,
                            "start_width",
                            default_start,
                        )
                    )
                    or 0.0
                )

                end = (
                    _nonnegative_number(
                        _dxf_get(
                            vertex,
                            "end_width",
                            default_end,
                        )
                    )
                    or 0.0
                )

                widths.append({
                    "segment_index": index,
                    "start_mm": (
                        start * unit_scale
                    ),
                    "end_mm": (
                        end * unit_scale
                    ),
                })

    except Exception:

        return {}

    if not widths:

        return {}

    all_widths = [
        value
        for segment in widths
        for value in (
            segment["start_mm"],
            segment["end_mm"],
        )
    ]

    if not any(
        value > 0.0
        for value in all_widths
    ):

        return {}

    result = {
        "segment_widths_mm": widths,
    }

    first = all_widths[0]

    if (
        first > 0.0
        and all(
            math.isclose(
                value,
                first,
                rel_tol=1e-6,
                abs_tol=1e-8,
            )

            for value in all_widths
        )
    ):

        result.update({
            "line_width_mm": first,
            "width_source": (
                "uniform_segment_width"
            ),
        })

    else:

        result.update({
            "variable_width": True,
            "width_source": (
                "variable_segment_width"
            ),
        })

    return result


# =============================================================
# DXF text metadata
# =============================================================

def _extract_dxf_text_style(
    entity: Any,
    doc: Any,
    unit_scale: float,
) -> dict[str, Any]:

    kind = entity.dxftype()

    if kind not in ("TEXT", "MTEXT"):

        return {}

    result = {}

    height_attribute = (
        "char_height"
        if kind == "MTEXT"
        else "height"
    )

    height = _positive_number(
        _dxf_get(
            entity,
            height_attribute,
        )
    )

    if height is not None:

        result["text_height_mm"] = (
            height * unit_scale
        )

        result["text_height_kind"] = (
            "cad_character_height"
        )

    # Original rotation is measured in CAD's
    # +Y-up coordinate system.
    rotation = _finite_number(
        _dxf_get(
            entity,
            "rotation",
            0.0,
        ),
        default=0.0,
    )

    if kind == "MTEXT":

        try:

            rotation = float(
                entity.get_rotation()
            )

        except Exception:
            pass

    if math.isfinite(rotation):

        result["source_rotation_deg"] = (
            rotation
        )

        # Design-local coordinates preserve CAD's +Y-up
        # orientation during geometry normalization.
        result["rotation_deg"] = (
            rotation
        ) % 360.0

    style_name = str(
        _dxf_get(
            entity,
            "style",
            "Standard",
        )
    )

    result["text_style"] = style_name

    try:

        text_style = doc.styles.get(
            style_name
        )

        font = _dxf_get(
            text_style,
            "font",
        )

        if font:

            result["font"] = str(font)

        bigfont = _dxf_get(
            text_style,
            "bigfont",
        )

        if bigfont:

            result["bigfont"] = str(
                bigfont
            )

    except Exception:
        pass

    if kind == "TEXT":

        halign = int(
            _dxf_get(
                entity,
                "halign",
                0,
            )
        )

        valign = int(
            _dxf_get(
                entity,
                "valign",
                0,
            )
        )

        result["dxf_halign"] = halign
        result["dxf_valign"] = valign

        # Preserve nontrivial FIT/ALIGNED/MIDDLE
        # placement information for later resolution.
        result["alignment"] = {
            0: "left",
            1: "center",
            2: "right",
            3: "aligned",
            4: "middle",
            5: "fit",
        }.get(
            halign,
            "left",
        )

        result["vertical_alignment"] = {
            0: "baseline",
            1: "bottom",
            2: "middle",
            3: "top",
        }.get(
            valign,
            "baseline",
        )

        align_point = _point_xy(
            _dxf_get(
                entity,
                "align_point",
            ),
            unit_scale,
        )

        if (
            align_point is not None
            and (halign != 0 or valign != 0)
        ):

            # Original CAD position, before
            # design-local normalization.
            result[
                "source_alignment_point_mm"
            ] = align_point

        width_factor = _positive_number(
            _dxf_get(
                entity,
                "width",
            )
        )

        if width_factor is not None:

            result["width_factor"] = (
                width_factor
            )

        oblique = _finite_number(
            _dxf_get(
                entity,
                "oblique",
            )
        )

        if oblique is not None:

            result["oblique_deg"] = (
                oblique
            )

        result["text_generation_flags"] = int(
            _dxf_get(
                entity,
                "text_generation_flag",
                0,
            )
        )

    else:

        attachment = int(
            _dxf_get(
                entity,
                "attachment_point",
                1,
            )
        )

        result["dxf_attachment_point"] = (
            attachment
        )

        result["alignment"] = {
            0: "left",
            1: "center",
            2: "right",
        }.get(
            (attachment - 1) % 3,
            "left",
        )

        result["vertical_alignment"] = {
            0: "top",
            1: "middle",
            2: "bottom",
        }.get(
            (attachment - 1) // 3,
            "top",
        )

        box_width = _positive_number(
            _dxf_get(
                entity,
                "width",
            )
        )

        if box_width is not None:

            result["text_box_width_mm"] = (
                box_width * unit_scale
            )

    return result


# =============================================================
# Public DXF style extraction
# =============================================================

def extract_dxf_style(
    entity: Any,
    doc: Any,
    unit_scale: float,
    parent_style: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Extract source styling for one DXF entity.

    Parent styles can be supplied during virtual
    INSERT entity traversal for BYBLOCK resolution.

    This function does not modify the DXF entity.
    """

    kind = entity.dxftype()

    result = _new_style(
        source_format="dxf",
        entity_type=kind,
    )

    handle = _dxf_get(
        entity,
        "handle",
    )

    if handle:

        result["entity_handle"] = str(
            handle
        )

    source_layer = str(
        _dxf_get(
            entity,
            "layer",
            "0",
        )
        or "0"
    )

    effective_layer = source_layer

    # Geometry on block layer 0 inherits the
    # insertion layer for graphical properties.
    if (
        source_layer == "0"
        and parent_style is not None
    ):

        effective_layer = str(
            parent_style.get(
                "resolved_layer",
                source_layer,
            )
        )

    result["source_layer"] = source_layer
    result["resolved_layer"] = effective_layer

    layer = get_dxf_layer(
        doc,
        effective_layer,
    )

    try:

        color, color_source = (
            _resolve_dxf_color(
                entity,
                layer,
                parent_style,
            )
        )

        result["color_source"] = (
            color_source
        )

        if color is not None:

            result["color"] = color

    except Exception:
        pass

    try:

        weight, weight_source, original = (
            _resolve_dxf_lineweight(
                entity,
                layer,
                parent_style,
            )
        )

        result["dxf_lineweight"] = original

        result["lineweight_source"] = (
            weight_source
        )

        if weight is not None:

            result["cad_lineweight_mm"] = (
                weight
            )

    except Exception:
        pass

    try:

        linetype, linetype_source, original = (
            _resolve_dxf_linetype(
                entity,
                layer,
                parent_style,
            )
        )

        result["source_linetype"] = original

        result["linetype_source"] = (
            linetype_source
        )

        if linetype is not None:

            result["linetype"] = linetype

        entity_scale = (
            _positive_number(
                _dxf_get(
                    entity,
                    "ltscale",
                    1.0,
                )
            )
            or 1.0
        )

        global_scale = (
            _positive_number(
                doc.header.get(
                    "$LTSCALE",
                    1.0,
                )
            )
            or 1.0
        )

        result["linetype_scale"] = (
            entity_scale
        )

        result["global_linetype_scale"] = (
            global_scale
        )

        result.update(
            _extract_dxf_pattern(
                doc,
                linetype,
                scale_mm=(
                    unit_scale
                    * entity_scale
                    * global_scale
                ),
            )
        )

    except Exception:
        pass

    try:

        result.update(
            _extract_dxf_polyline_widths(
                entity,
                unit_scale,
            )
        )

    except Exception:
        pass

    try:

        result.update(
            _extract_dxf_text_style(
                entity,
                doc,
                unit_scale,
            )
        )

    except Exception:
        pass

    return result


def extract_dxf_layer_style(
    doc: Any,
    layer_name: str,
    unit_scale: float,
) -> dict[str, Any]:
    """
    Extract layer-level metadata separately from
    individual entity overrides.
    """

    result = _new_style(
        source_format="dxf",
        entity_type="LAYER",
    )

    result["source_layer"] = layer_name

    layer = get_dxf_layer(
        doc,
        layer_name,
    )

    if layer is None:

        return result

    color = _integer_rgb_to_hex(
        _dxf_get(
            layer,
            "true_color",
        )
    )

    if color is None:

        color = _aci_color(
            _dxf_get(
                layer,
                "color",
            )
        )

    if color is not None:

        result["color"] = color

    weight = _nonnegative_number(
        _dxf_get(
            layer,
            "lineweight",
        )
    )

    if weight is not None:

        result["cad_lineweight_mm"] = (
            weight / 100.0
        )

    name = str(
        _dxf_get(
            layer,
            "linetype",
            "CONTINUOUS",
        )
    )

    result["linetype"] = name

    global_scale = (
        _positive_number(
            doc.header.get(
                "$LTSCALE",
                1.0,
            )
        )
        or 1.0
    )

    result.update(
        _extract_dxf_pattern(
            doc,
            name,
            scale_mm=(
                unit_scale
                * global_scale
            ),
        )
    )

    try:

        result["source_visible"] = bool(
            layer.is_on()
            and not layer.is_frozen()
        )

    except Exception:
        pass

    return result


# =============================================================
# PDF vector path styles
# =============================================================

def _extract_pdf_dash_pattern(
    raw: Any,
    unit_scale: float = PT_TO_MM,
) -> dict[str, Any]:
    """
    Parse PyMuPDF's PDF dash representation.

    Typical examples:
        "[] 0"
        "[6 3] 0"
        "[1 4] 2"

    PDF dash values alternate drawn lengths and gaps.
    """

    if raw is None:

        return {}

    result = {
        "source_dash_pattern": str(raw),
    }

    match = re.fullmatch(
        r"\s*\[([^\]]*)\]\s*("
        + _NUMBER_PATTERN
        + r")\s*",
        str(raw),
    )

    if match is None:

        return result

    values = [
        float(token)

        for token in re.findall(
            _NUMBER_PATTERN,
            match.group(1),
        )
    ]

    phase = _finite_number(
        match.group(2),
        default=0.0,
    )

    result["dash_phase_mm"] = (
        phase * unit_scale
    )

    if not values:

        result["line_style"] = "solid"

        return result

    if (
        len(values) > MAX_PATTERN_ELEMENTS
        or not all(
            math.isfinite(v) and v >= 0.0
            for v in values
        )
        or sum(values) <= 0.0
    ):

        return result

    # PDF repeats odd-length dash arrays.
    if len(values) % 2:

        values = values + values

    result["source_dash_lengths_mm"] = [
        value * unit_scale
        for value in values
    ]

    signed = [
        (
            value
            if index % 2 == 0
            else -value
        ) * unit_scale

        for index, value in enumerate(
            values
        )
    ]

    result.update(
        _describe_signed_pattern(
            signed
        )
    )

    return result


def extract_pdf_drawing_style(
    drawing: dict[str, Any],
    unit_scale: float = PT_TO_MM,
) -> dict[str, Any]:

    result = _new_style(
        source_format="pdf",
        entity_type="VECTOR_PATH",
    )

    path_type = str(
        drawing.get("type", "")
    )

    result["pdf_path_type"] = path_type

    result["has_stroke"] = (
        "s" in path_type
        if path_type
        else drawing.get("color") is not None
    )

    result["has_fill"] = (
        "f" in path_type
        if path_type
        else drawing.get("fill") is not None
    )

    stroke_color = _rgb_to_hex(
        drawing.get("color"),
        normalized=True,
    )

    if stroke_color is not None:

        result["color"] = stroke_color

    width = _nonnegative_number(
        drawing.get("width")
    )

    if width is not None:

        result["pdf_stroke_width_pt"] = width

        if width > 0.0:

            result["line_width_mm"] = (
                width * unit_scale
            )

        else:

            # PDF zero-width strokes are hairlines,
            # not invisible strokes.
            result["hairline"] = True

    stroke_opacity = _opacity(
        drawing.get("stroke_opacity")
    )

    if stroke_opacity is not None:

        result["stroke_opacity"] = (
            stroke_opacity
        )

    result.update(
        _extract_pdf_dash_pattern(
            drawing.get("dashes"),
            unit_scale,
        )
    )

    fill_color = _rgb_to_hex(
        drawing.get("fill"),
        normalized=True,
    )

    if fill_color is not None:

        fill = {
            "type": "solid",
            "color": fill_color,
        }

        fill_opacity = _opacity(
            drawing.get("fill_opacity")
        )

        if fill_opacity is not None:

            fill["opacity"] = fill_opacity

        result["fill"] = fill

    if drawing.get("even_odd") is not None:

        result["fill_rule"] = (
            "even_odd"
            if drawing["even_odd"]
            else "nonzero"
        )

    caps = drawing.get("lineCap")

    if caps is not None:

        if isinstance(caps, (tuple, list)):

            result["line_cap"] = [
                int(value)
                for value in caps
            ]

        else:

            result["line_cap"] = int(
                caps
            )

    join = _finite_number(
        drawing.get("lineJoin")
    )

    if join is not None:

        result["line_join"] = join

    if drawing.get("seqno") is not None:

        result["source_sequence"] = int(
            drawing["seqno"]
        )

    if drawing.get("layer"):

        result["source_layer"] = str(
            drawing["layer"]
        )

    return result


# =============================================================
# PDF text styles
# =============================================================

def extract_pdf_text_records(
    page: Any,
    unit_scale: float = PT_TO_MM,
) -> list[dict[str, Any]]:
    """
    Extract PDF text spans and their source styling.

    Records are retained separately in design metadata.
    They are not automatically inserted into the
    currently projected labels collection.

    PDF font size is not the same as CAD cap height.
    Preserve font size in millimeters without claiming
    an exact physical glyph height.
    """

    records = []

    rect = page.rect
    matrix = page.rotation_matrix

    def to_design(x: float, y: float) -> list[float]:
        point = fitz.Point(x, y) * matrix

        return [
            (point.x - rect.x0) * unit_scale,
            (rect.y1 - point.y) * unit_scale,
        ]

    try:

        text_flags = int(
            getattr(
                fitz,
                "TEXTFLAGS_DICT",
                0,
            )
        )

        # Avoid extracting embedded image binaries.
        text_flags &= ~int(
            getattr(
                fitz,
                "TEXT_PRESERVE_IMAGES",
                0,
            )
        )

        text_data = page.get_text(
            "dict",
            flags=text_flags,
        )

    except Exception:

        LOGGER.warning(
            "Unable to extract PDF text styling."
        )

        return records

    for block in text_data.get(
        "blocks",
        [],
    ):

        if block.get("type") != 0:

            continue

        for line in block.get(
            "lines",
            [],
        ):

            direction = _point_xy(
                line.get("dir", (1.0, 0.0))
            )

            if direction is None:

                rotation = 0.0

            else:

                origin = to_design(0.0, 0.0)
                endpoint = to_design(
                    direction[0],
                    direction[1],
                )

                rotation = math.degrees(
                    math.atan2(
                        endpoint[1] - origin[1],
                        endpoint[0] - origin[0],
                    )
                ) % 360.0

            for span in line.get(
                "spans",
                [],
            ):

                text = str(
                    span.get("text", "")
                )

                if not text.strip():

                    continue

                position = _point_xy(
                    span.get("origin"),
                )

                if position is None:

                    continue

                position = to_design(*position)

                style = _new_style(
                    source_format="pdf",
                    entity_type="TEXT_SPAN",
                )

                font_size = _positive_number(
                    span.get("size")
                )

                if font_size is not None:

                    style["font_size_pt"] = (
                        font_size
                    )

                    style["font_size_mm"] = (
                        font_size * unit_scale
                    )

                    style["text_height_kind"] = (
                        "pdf_font_size"
                    )

                color = _integer_rgb_to_hex(
                    span.get("color")
                )

                if color is not None:

                    style["color"] = color

                font = span.get("font")

                if font:

                    style["font"] = str(font)

                style["rotation_deg"] = (
                    rotation
                )

                style["alignment"] = "left"

                style["vertical_alignment"] = (
                    "baseline"
                )

                for name in (
                    "ascender",
                    "descender",
                ):

                    value = _finite_number(
                        span.get(name)
                    )

                    if value is not None:

                        style[name] = value

                if span.get("flags") is not None:

                    style["font_flags"] = int(
                        span["flags"]
                    )

                alpha = _finite_number(
                    span.get("alpha")
                )

                if alpha is not None:

                    style["text_opacity"] = (
                        max(
                            0.0,
                            min(
                                1.0,
                                alpha / 255.0,
                            ),
                        )
                    )

                bbox = span.get("bbox")

                if (
                    bbox is not None
                    and len(bbox) == 4
                ):

                    values = [
                        _finite_number(value)
                        for value in bbox
                    ]

                    if all(
                        value is not None
                        for value in values
                    ):

                        x0, y0, x1, y1 = values
                        corners = [
                            to_design(x0, y0),
                            to_design(x1, y0),
                            to_design(x1, y1),
                            to_design(x0, y1),
                        ]

                        style["bbox_mm"] = [
                            min(p[0] for p in corners),
                            min(p[1] for p in corners),
                            max(p[0] for p in corners),
                            max(p[1] for p in corners),
                        ]

                records.append({
                    "id": (
                        f"PDF_TEXT_"
                        f"{len(records) + 1:05d}"
                    ),
                    "text": text,
                    "pos": position,
                    "layer": "PDF_Text",
                    "source_style": style,
                })

                if (
                    len(records)
                    >= MAX_PDF_TEXT_SPANS
                ):

                    LOGGER.warning(
                        "PDF text metadata "
                        "reached extraction limit."
                    )

                    return records

    return records


# =============================================================
# Raster source styling
# =============================================================

def extract_raster_source_style(
    image: Any,
    effective_dpi: float,
) -> dict[str, Any]:
    """
    Preserve available image metadata without
    inventing vector entities or CAD styles.
    """

    result = _new_style(
        source_format="image",
        entity_type="RASTER",
    )

    result["image_format"] = str(
        image.format or "unknown"
    )

    result["color_mode"] = str(
        image.mode
    )

    result["original_size_px"] = [
        int(image.width),
        int(image.height),
    ]

    result["has_alpha"] = bool(
        "A" in image.getbands()
        or "transparency" in image.info
    )

    result["has_embedded_color_profile"] = bool(
        image.info.get("icc_profile")
    )

    result["vector_style_available"] = False

    original_dpi = image.info.get(
        "dpi"
    )

    if isinstance(
        original_dpi,
        (tuple, list),
    ):

        dpi_x = (
            _positive_number(original_dpi[0])
            if len(original_dpi) >= 1
            else None
        )

        dpi_y = (
            _positive_number(original_dpi[1])
            if len(original_dpi) >= 2
            else None
        )

        if dpi_x is not None:

            result["source_dpi_x"] = dpi_x

        if dpi_y is not None:

            result["source_dpi_y"] = dpi_y

    effective = _positive_number(
        effective_dpi
    )

    if effective is not None:

        result["effective_dpi"] = effective

        result["effective_mm_per_pixel"] = (
            25.4 / effective
        )

        original_x = result.get(
            "source_dpi_x"
        )

        result["dpi_source"] = (
            "embedded"
            if (
                original_x is not None
                and 20.0 <= original_x <= 2400.0
                and math.isclose(
                    original_x,
                    effective,
                )
            )
            else "assumed"
        )

    return result


# =============================================================
# Generated geometry styling
# =============================================================

def make_generated_style(
    entity_type: str = "POLYLINE",
    generated_from: str = "raster",
    color: str | None = None,
    line_width_px: int | None = None,
    line_style: str = "solid",
) -> dict[str, Any]:
    """
    Mark styles assigned by eWoodX rather than
    extracted from original source objects.
    """

    result = _new_style(
        source_format="generated",
        entity_type=entity_type,
        origin="generated",
    )

    result["generated_from"] = (
        generated_from
    )

    result["line_style"] = (
        line_style
    )

    if color is not None:

        result["color"] = color

    if line_width_px is not None:

        result["line_width_px"] = int(
            line_width_px
        )

    return result