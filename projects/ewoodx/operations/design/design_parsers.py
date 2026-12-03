"""
eWoodX design file parsers.

Supported inputs:
    - DXF: CAD geometry at locked physical 1:1 scale.
    - PDF: Vector paths and raster preview.
    - Images: PNG, JPG, BMP, WEBP, TIFF.
    - Raster contour vectorization through OpenCV.

DXF compatibility:
    - Standard ASCII DXF
    - Windows CRLF and legacy CR line endings
    - UTF-8 BOM and Latin-1 fallback
    - Binary DXF
    - ezdxf recovery for certain malformed exports
    - Rhino and AutoCAD drawing entities
    - ModelSpace and PaperSpace
    - LINE, LWPOLYLINE, POLYLINE, CIRCLE, ARC
    - ELLIPSE, SPLINE, INSERT, POINT, TEXT, MTEXT
    - 3DFACE, SOLID, TRACE, MESH

All resulting 2D coordinates use millimeters.
Design geometry is normalized to a bottom-left origin with +Y upward.

This module is project-specific and does not modify framework/.
"""

from __future__ import annotations

import io
import math
import os
import tempfile
import uuid

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import cv2
import ezdxf
import numpy as np
import pymupdf as fitz

from ezdxf import path as ezdxf_path
from ezdxf import recover as ezdxf_recover
from PIL import Image

from projects.ewoodx.operations.design.design_styles import (
    copy_source_style,
    extract_dxf_style,
    extract_dxf_layer_style,
    extract_pdf_drawing_style,
    extract_pdf_text_records,
    extract_raster_source_style,
    make_generated_style,
)


DXF_INSUNITS_MAP = {
    0: ("mm", 1.0),
    1: ("in", 25.4),
    2: ("ft", 304.8),
    4: ("mm", 1.0),
    5: ("cm", 10.0),
    6: ("m", 1000.0),
}

UNIT_TO_MM = {
    "mm": 1.0,
    "cm": 10.0,
    "m": 1000.0,
    "in": 25.4,
    "ft": 304.8,
}

PT_TO_MM = 25.4 / 72.0

IMAGE_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".bmp",
    ".webp", ".tif", ".tiff",
}

ACI_PALETTE = {
    1: "#FF3B30",
    2: "#FFD60A",
    3: "#30D158",
    4: "#00DCFF",
    5: "#0A84FF",
    6: "#FF2D92",
    7: "#FFFFFF",
    8: "#9E9E9E",
    9: "#C7C7CC",
    30: "#FF9F0A",
}


@dataclass
class ParsedDesign:
    """Normalized design representation."""

    design_id: str
    filename: str
    file_format: str
    scale_locked: bool
    needs_scale_prompt: bool
    source_units: str
    unit_to_mm: float
    base_width_mm: float
    base_height_mm: float

    layers: list[dict[str, Any]] = field(default_factory=list)
    polylines: list[dict[str, Any]] = field(default_factory=list)
    points: list[dict[str, Any]] = field(default_factory=list)
    labels: list[dict[str, Any]] = field(default_factory=list)

    has_raster: bool = False
    raster_width_px: int = 0
    raster_height_px: int = 0
    raster_png_bytes: bytes | None = None
    raw_bytes: bytes | None = None

    pdf_page_count: int = 0
    pdf_page_index: int = 0

    warnings: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_summary_dict(self) -> dict[str, Any]:
        return {
            "design_id": self.design_id,
            "filename": self.filename,
            "file_format": self.file_format,
            "scale_locked": self.scale_locked,
            "needs_scale_prompt": self.needs_scale_prompt,
            "source_units": self.source_units,
            "unit_to_mm": self.unit_to_mm,
            "base_width_mm": round(self.base_width_mm, 3),
            "base_height_mm": round(self.base_height_mm, 3),
            "layers": self.layers,
            "polyline_count": len(self.polylines),
            "point_count": len(self.points),
            "label_count": len(self.labels),
            "has_raster": self.has_raster,
            "raster_width_px": self.raster_width_px,
            "raster_height_px": self.raster_height_px,
            "pdf_page_count": self.pdf_page_count,
            "pdf_page_index": self.pdf_page_index,
            "warnings": self.warnings,
            "metadata": self.metadata,
        }

    def to_full_dict(self) -> dict[str, Any]:
        result = self.to_summary_dict()
        result["polylines"] = self.polylines
        result["points"] = self.points
        result["labels"] = self.labels
        return result


def _classify_layer_role(name: str) -> tuple[str, str]:
    lower = name.lower()

    if any(s in lower for s in (
        "mill", "pocket", "engrave", "fres",
        "grab", "rabbet", "dado",
    )):
        return "mill", "#00DCFF"

    if any(s in lower for s in (
        "drill", "point", "hole", "taladr",
        "pin", "dowel",
    )):
        return "points", "#30D158"

    if any(s in lower for s in (
        "ref", "guide", "grid", "dim",
        "cota", "aux", "text",
    )):
        return "reference", "#FFD60A"

    return "cut", "#FF453A"


def _aci_to_hex(index: int | None, fallback: str) -> str:
    if index is None or index in (0, 256):
        return fallback

    if index in ACI_PALETTE:
        return ACI_PALETTE[index]

    try:
        rgb = ezdxf.colors.aci2rgb(index)
        return f"#{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}"
    except Exception:
        return fallback


def _add_polyline(
    target: list[dict[str, Any]],
    points: list[list[float]],
    closed: bool,
    layer: str,
    role: str,
    color: str,
    source_style: dict[str, Any] | None = None,
) -> None:
    """
    Append a valid polyline, closing it when required.

    Optionally preserve source styling independently
    of the current fabrication role and display color.
    """

    if len(points) < 2:
        return

    clean = [
        [float(p[0]), float(p[1])]
        for p in points
    ]

    if closed and len(clean) >= 3:

        if math.dist(
            clean[0],
            clean[-1],
        ) > 1e-3:

            clean.append(
                clean[0][:]
            )

    item = {
        "points": clean,
        "closed": bool(closed),
        "layer": layer,
        "role": role,
        "color": color,
    }

    # Optional additive styling metadata.
    if source_style is not None:

        item["source_style"] = (
            copy_source_style(
                source_style
            )
        )

    target.append(item)


def _sample_arc(
    cx: float,
    cy: float,
    radius: float,
    start_rad: float,
    end_rad: float,
    steps: int,
) -> list[list[float]]:
    if radius <= 0:
        return []

    steps = max(2, int(steps))

    return [
        [
            cx + radius * math.cos(
                start_rad + (end_rad - start_rad) * i / steps
            ),
            cy + radius * math.sin(
                start_rad + (end_rad - start_rad) * i / steps
            ),
        ]
        for i in range(steps + 1)
    ]


def _extract_dxf_entity(
    entity: Any,
    doc: Any,
    unit_scale: float,
    out_polylines: list[dict[str, Any]],
    out_points: list[dict[str, Any]],
    out_labels: list[dict[str, Any]],
    depth: int = 0,
    parent_style: dict[str, Any] | None = None,
) -> None:
    """Extract 2D geometry from one DXF entity."""

    if depth > 6:
        return

    kind = entity.dxftype()

    original_layer = str(
        getattr(entity.dxf, "layer", "0") or "0"
    )

    layer = original_layer.strip() or "0"
    role, color = _classify_layer_role(layer)

    # Preserve original source styling separately
    # from existing eWoodX display properties.
    source_style = extract_dxf_style(
        entity=entity,
        doc=doc,
        unit_scale=unit_scale,
        parent_style=parent_style,
    )

    try:
        aci = int(getattr(entity.dxf, "color", 256))

        if aci == 256 and doc.layers.has_entry(original_layer):
            aci = int(
                doc.layers.get(original_layer).dxf.color
            )

        color = _aci_to_hex(aci, color)
    except Exception:
        pass

    def append(
        pts: list[list[float]],
        closed: bool = False,
    ) -> None:

        _add_polyline(
            out_polylines,
            pts,
            closed,
            layer,
            role,
            color,
            source_style=source_style,
        )

    # Blocks and proxy entities.
    if kind in ("INSERT", "ACAD_PROXY_ENTITY"):
        try:
            for child in entity.virtual_entities():
                _extract_dxf_entity(
                    child,
                    doc,
                    unit_scale,
                    out_polylines,
                    out_points,
                    out_labels,
                    depth + 1,
                    parent_style=source_style,
                )
        except Exception:
            pass
        return

    # Individual point.
    if kind == "POINT":
        pos = entity.dxf.location

        out_points.append({
            "pos": [
                float(pos.x) * unit_scale,
                float(pos.y) * unit_scale,
            ],
            "layer": layer,
            "color": color,
            "source_style": copy_source_style(
                source_style
            ),
        })
        return

    # Text annotations.
    if kind in ("TEXT", "MTEXT"):
        try:
            value = (
                entity.plain_text()
                if kind == "MTEXT"
                else str(entity.dxf.text)
            ).strip()

            position = entity.dxf.insert

            if value:
                out_labels.append({
                    "text": value[:80],
                    "pos": [
                        float(position.x) * unit_scale,
                        float(position.y) * unit_scale,
                    ],
                    "layer": layer,
                    "color": color,

                    "source_style": (
                        copy_source_style(
                            source_style
                        )
                    ),
                })
        except Exception:
            pass
        return

    # Straight line.
    if kind == "LINE":
        p0 = entity.dxf.start
        p1 = entity.dxf.end

        append([
            [p0.x * unit_scale, p0.y * unit_scale],
            [p1.x * unit_scale, p1.y * unit_scale],
        ])
        return

    # Planar faces and solids.
    if kind in ("3DFACE", "SOLID", "TRACE"):
        try:
            vertices = [
                entity.dxf.get(f"vtx{i}", None)
                for i in range(4)
            ]

            points = []

            for vertex in vertices:
                if vertex is None:
                    continue

                pt = [
                    float(vertex.x) * unit_scale,
                    float(vertex.y) * unit_scale,
                ]

                if (
                    not points
                    or math.dist(points[-1], pt) > 1e-4
                ):
                    points.append(pt)

            if len(points) >= 3:
                append(points, closed=True)
        except Exception:
            pass

        return

    # Explicit DXF mesh.
    if kind == "MESH":
        try:
            with entity.edit_data() as mesh:
                vertices = list(mesh.vertices)

                for face in mesh.faces:
                    points = []

                    for index in face:
                        if 0 <= index < len(vertices):
                            vertex = vertices[index]
                            points.append([
                                float(vertex[0]) * unit_scale,
                                float(vertex[1]) * unit_scale,
                            ])

                    if len(points) >= 3:
                        append(points, closed=True)
        except Exception:
            pass

        return

    # Legacy polygon/polyface meshes.
    if kind == "POLYLINE" and (
        getattr(entity, "is_poly_face_mesh", False)
        or getattr(entity, "is_polygon_mesh", False)
    ):
        try:
            for child in entity.virtual_entities():
                _extract_dxf_entity(
                    child,
                    doc,
                    unit_scale,
                    out_polylines,
                    out_points,
                    out_labels,
                    depth + 1,
                    parent_style=source_style,
                )
        except Exception:
            pass

        return

    supported_curves = {
        "LWPOLYLINE",
        "POLYLINE",
        "CIRCLE",
        "ARC",
        "ELLIPSE",
        "SPLINE",
    }

    if kind not in supported_curves:
        return

    # First attempt: ezdxf's general path converter.
    chord_tolerance = max(
        0.05,
        0.5 / max(unit_scale, 1e-6),
    )

    try:
        path = ezdxf_path.make_path(entity)

        vertices = list(
            path.flattening(distance=chord_tolerance)
        )

        if len(vertices) >= 2:
            points = [
                [
                    float(v.x) * unit_scale,
                    float(v.y) * unit_scale,
                ]
                for v in vertices
            ]

            closed = bool(
                kind == "CIRCLE"
                or getattr(entity, "closed", False)
                or getattr(entity, "is_closed", False)
            )

            append(points, closed=closed)
            return

    except Exception:
        pass

    # Fallbacks for non-standard CAD exports.
    try:
        if kind == "LWPOLYLINE":
            points = [
                [
                    float(x) * unit_scale,
                    float(y) * unit_scale,
                ]
                for x, y in entity.get_points("xy")
            ]

            append(
                points,
                closed=bool(getattr(entity, "closed", False)),
            )

        elif kind == "POLYLINE":
            points = [
                [
                    float(v[0]) * unit_scale,
                    float(v[1]) * unit_scale,
                ]
                for v in entity.points()
            ]

            append(
                points,
                closed=bool(getattr(entity, "is_closed", False)),
            )

        elif kind == "CIRCLE":
            center = entity.dxf.center
            radius = float(entity.dxf.radius) * unit_scale

            points = _sample_arc(
                float(center.x) * unit_scale,
                float(center.y) * unit_scale,
                radius,
                0.0,
                2.0 * math.pi,
                64,
            )

            append(points, closed=True)

        elif kind == "ARC":
            center = entity.dxf.center
            radius = float(entity.dxf.radius) * unit_scale

            start = math.radians(
                float(entity.dxf.start_angle)
            )

            end = math.radians(
                float(entity.dxf.end_angle)
            )

            if end <= start:
                end += 2.0 * math.pi

            steps = max(
                12,
                math.ceil((end - start) / (math.pi / 24)),
            )

            points = _sample_arc(
                float(center.x) * unit_scale,
                float(center.y) * unit_scale,
                radius,
                start,
                end,
                steps,
            )

            append(points)

        elif kind == "SPLINE":
            try:
                vertices = list(
                    entity.flattening(
                        distance=chord_tolerance
                    )
                )
            except Exception:
                vertices = []

            if len(vertices) < 2:
                vertices = list(entity.control_points)

            points = [
                [
                    float(v[0]) * unit_scale,
                    float(v[1]) * unit_scale,
                ]
                for v in vertices
            ]

            append(
                points,
                closed=bool(getattr(entity, "closed", False)),
            )

        elif kind == "ELLIPSE":
            vertices = list(
                entity.flattening(
                    distance=chord_tolerance
                )
            )

            points = [
                [
                    float(v.x) * unit_scale,
                    float(v.y) * unit_scale,
                ]
                for v in vertices
            ]

            closed = (
                len(points) >= 3
                and math.dist(points[0], points[-1]) < 1e-2
            )

            append(points, closed=closed)

    except Exception:
        pass


def _load_dxf_document(
    raw_bytes: bytes,
) -> tuple[Any, str]:
    """
    Open a DXF document, returning its loading method.

    Uses a temporary file only for binary DXF input.
    """

    if not raw_bytes:
        raise ValueError("DXF file is empty.")

    # Binary DXF.
    if raw_bytes.startswith(b"AutoCAD Binary DXF"):
        temporary_path = None

        try:
            with tempfile.NamedTemporaryFile(
                suffix=".dxf",
                delete=False,
            ) as temp:
                temp.write(raw_bytes)
                temporary_path = temp.name

            try:
                doc = ezdxf.readfile(temporary_path)

                if len(list(doc.modelspace())) > 0:
                    return doc, "binary_readfile"
            except Exception:
                pass

            doc, _auditor = ezdxf_recover.readfile(
                temporary_path
            )

            return doc, "binary_recover"

        finally:
            if temporary_path is not None:
                try:
                    os.unlink(temporary_path)
                except OSError:
                    pass

    # ASCII DXF.
    cleaned = raw_bytes.removeprefix(b"\xef\xbb\xbf")

    try:
        text = cleaned.decode("utf-8")
    except UnicodeDecodeError:
        text = cleaned.decode(
            "latin-1",
            errors="replace",
        )

    text = text.replace("\r\n", "\n").replace("\r", "\n")

    primary = None

    try:
        primary = ezdxf.read(io.StringIO(text))

        if len(list(primary.modelspace())) > 0:
            return primary, "standard"
    except Exception:
        primary = None

    # Recovery attempt.
    try:
        recovered, _auditor = ezdxf_recover.read(
            io.BytesIO(cleaned)
        )

        if (
            len(list(recovered.modelspace())) > 0
            or primary is None
        ):
            return recovered, "recover"

    except Exception:
        if primary is not None:
            return primary, "standard"

        raise

    if primary is None:
        raise ValueError("Unable to load DXF document.")

    return primary, "standard"


def parse_dxf_bytes(
    raw_bytes: bytes,
    filename: str,
    unit_override: str | None = None,
) -> ParsedDesign:
    """Parse DXF geometry at physical 1:1 scale."""

    warnings: list[str] = []

    doc, loader_method = _load_dxf_document(raw_bytes)

    insunits = int(
        doc.header.get("$INSUNITS", 0)
    )

    detected_unit, detected_scale = (
        DXF_INSUNITS_MAP.get(
            insunits,
            ("mm", 1.0),
        )
    )

    if unit_override is not None:
        if unit_override not in UNIT_TO_MM:
            raise ValueError(
                f"Unsupported DXF unit: {unit_override}"
            )

        source_unit = unit_override
        unit_scale = UNIT_TO_MM[unit_override]

    else:
        source_unit = detected_unit
        unit_scale = detected_scale

        if insunits == 0:
            warnings.append(
                "DXF units are unspecified. "
                "Millimeters have been assumed."
            )

    raw_polylines = []
    raw_points = []
    raw_labels = []

    # ModelSpace.
    for entity in doc.modelspace():
        _extract_dxf_entity(
            entity,
            doc,
            unit_scale,
            raw_polylines,
            raw_points,
            raw_labels,
        )

    # PaperSpace fallback.
    if not (
        raw_polylines
        or raw_points
        or raw_labels
    ):
        for layout in doc.layouts:
            if layout.is_modelspace:
                continue

            for entity in layout:
                _extract_dxf_entity(
                    entity,
                    doc,
                    unit_scale,
                    raw_polylines,
                    raw_points,
                    raw_labels,
                )

            if (
                raw_polylines
                or raw_points
                or raw_labels
            ):
                warnings.append(
                    f"Imported PaperSpace layout: {layout.name}"
                )
                break

    coordinates = []

    for item in raw_polylines:
        coordinates.extend(item["points"])

    for item in raw_points:
        coordinates.append(item["pos"])

    for item in raw_labels:
        coordinates.append(item["pos"])

    if not coordinates:
        raise ValueError(
            "No supported 2D geometry was found in this DXF. "
            "For Rhino solids, try Make2D or DupBorder "
            "before exporting."
        )

    min_x = min(p[0] for p in coordinates)
    max_x = max(p[0] for p in coordinates)

    min_y = min(p[1] for p in coordinates)
    max_y = max(p[1] for p in coordinates)

    width = max(1.0, max_x - min_x)
    height = max(1.0, max_y - min_y)

    def normalize(point: list[float]) -> list[float]:
        return [
            round(point[0] - min_x, 3),
            round(point[1] - min_y, 3),
        ]

    layers: dict[str, dict[str, Any]] = {}

    def register_layer(
        name: str,
        role: str,
        color: str,
    ) -> None:

        if name not in layers:

            layers[name] = {
                "name": name,
                "role": role,
                "color": color,
                "visible": True,
                "entity_count": 0,

                # Preserve the source layer properties
                # independently of editable layer values.
                "source_style": (
                    extract_dxf_layer_style(
                        doc=doc,
                        layer_name=name,
                        unit_scale=unit_scale,
                    )
                ),
            }

        layers[name]["entity_count"] += 1

    polylines = []

    for item in raw_polylines:
        converted = {
            **item,
            "points": [
                normalize(p)
                for p in item["points"]
            ],
        }

        polylines.append(converted)

        register_layer(
            item["layer"],
            item["role"],
            item["color"],
        )

    points = []

    for item in raw_points:
        points.append({
            **item,
            "pos": normalize(item["pos"]),
        })

        register_layer(
            item["layer"],
            "points",
            item["color"],
        )

    labels = []

    for item in raw_labels:
        labels.append({
            **item,
            "pos": normalize(item["pos"]),
        })

        register_layer(
            item["layer"],
            "reference",
            item["color"],
        )

    return ParsedDesign(
        design_id=str(uuid.uuid4())[:8],
        filename=filename,
        file_format="dxf",
        scale_locked=True,
        needs_scale_prompt=False,
        source_units=source_unit,
        unit_to_mm=unit_scale,
        base_width_mm=width,
        base_height_mm=height,
        layers=list(layers.values()),
        polylines=polylines,
        points=points,
        labels=labels,
        has_raster=False,
        raw_bytes=raw_bytes,
        warnings=warnings,
        metadata={
            "source_style_schema_version": 1,

            "dxf_version": doc.dxfversion,
            "dxf_loader": loader_method,
            "insunits": insunits,
            "cad_bbox_mm": [
                round(min_x, 2),
                round(min_y, 2),
                round(max_x, 2),
                round(max_y, 2),
            ],
        },
    )


def _sample_cubic_bezier(
    p0: tuple[float, float],
    p1: tuple[float, float],
    p2: tuple[float, float],
    p3: tuple[float, float],
    steps: int = 16,
) -> list[list[float]]:
    """Approximate a cubic Bézier curve."""

    result = []

    for i in range(steps + 1):
        t = i / steps
        u = 1.0 - t

        x = (
            u**3 * p0[0]
            + 3 * u**2 * t * p1[0]
            + 3 * u * t**2 * p2[0]
            + t**3 * p3[0]
        )

        y = (
            u**3 * p0[1]
            + 3 * u**2 * t * p1[1]
            + 3 * u * t**2 * p2[1]
            + t**3 * p3[1]
        )

        result.append([
            round(x, 3),
            round(y, 3),
        ])

    return result


def parse_pdf_bytes(
    raw_bytes: bytes,
    filename: str,
    page_index: int = 0,
) -> ParsedDesign:
    """Extract PDF vector geometry and a raster preview."""

    doc = fitz.open(
        stream=raw_bytes,
        filetype="pdf",
    )

    try:
        page_count = len(doc)

        if page_count == 0:
            raise ValueError("PDF contains no pages.")

        index = max(
            0,
            min(int(page_index), page_count - 1),
        )

        page = doc[index]
        rect = page.rect
        source_rect = rect * page.derotation_matrix

        width_mm = max(
            1.0,
            float(rect.width) * PT_TO_MM,
        )

        height_mm = max(
            1.0,
            float(rect.height) * PT_TO_MM,
        )

        polylines = []

        for drawing in page.get_drawings():

            source_style = (
                extract_pdf_drawing_style(
                    drawing,
                    unit_scale=PT_TO_MM,
                )
            )

            stroke = drawing.get("color")

            if stroke and len(stroke) >= 3:
                rgb = [
                    round(max(0, min(1, c)) * 255)
                    for c in stroke[:3]
                ]

                if max(rgb) < 40:
                    color = "#FF453A"
                else:
                    color = (
                        f"#{rgb[0]:02X}"
                        f"{rgb[1]:02X}"
                        f"{rgb[2]:02X}"
                    )
            else:
                color = "#FF453A"

            current = []

            def flush(closed: bool = False) -> None:
                nonlocal current

                if len(current) >= 2:
                    _add_polyline(
                        polylines,
                        current,
                        closed,
                        "PDF_Vectors",
                        "cut",
                        color,
                        source_style=source_style,
                    )

                current = []

            for item in drawing.get("items", []):
                kind = item[0]

                if kind == "l":
                    a = [
                        item[1].x * PT_TO_MM,
                        item[1].y * PT_TO_MM,
                    ]

                    b = [
                        item[2].x * PT_TO_MM,
                        item[2].y * PT_TO_MM,
                    ]

                    if (
                        current
                        and math.dist(current[-1], a) < 0.2
                    ):
                        current.append(b)
                    else:
                        flush()
                        current = [a, b]

                elif kind == "c":
                    curve = _sample_cubic_bezier(
                        (
                            item[1].x * PT_TO_MM,
                            item[1].y * PT_TO_MM,
                        ),
                        (
                            item[2].x * PT_TO_MM,
                            item[2].y * PT_TO_MM,
                        ),
                        (
                            item[3].x * PT_TO_MM,
                            item[3].y * PT_TO_MM,
                        ),
                        (
                            item[4].x * PT_TO_MM,
                            item[4].y * PT_TO_MM,
                        ),
                    )

                    if (
                        current
                        and math.dist(
                            current[-1],
                            curve[0],
                        ) < 0.2
                    ):
                        current.extend(curve[1:])
                    else:
                        flush()
                        current = curve

                elif kind == "re":
                    flush()

                    r = item[1]

                    x0 = r.x0 * PT_TO_MM
                    y0 = r.y0 * PT_TO_MM
                    x1 = r.x1 * PT_TO_MM
                    y1 = r.y1 * PT_TO_MM

                    # Skip a full-page background rectangle.
                    if (
                        not stroke
                        and abs((x1 - x0) - source_rect.width * PT_TO_MM) < 1
                        and abs((y1 - y0) - source_rect.height * PT_TO_MM) < 1
                    ):
                        continue

                    _add_polyline(
                        polylines,
                        [
                            [x0, y0],
                            [x1, y0],
                            [x1, y1],
                            [x0, y1],
                        ],
                        True,
                        "PDF_Vectors",
                        "cut",
                        color,
                        source_style=source_style,
                    )

                elif kind == "qu":
                    flush()

                    q = item[1]

                    _add_polyline(
                        polylines,
                        [
                            [
                                q.ul.x * PT_TO_MM,
                                q.ul.y * PT_TO_MM,
                            ],
                            [
                                q.ur.x * PT_TO_MM,
                                q.ur.y * PT_TO_MM,
                            ],
                            [
                                q.lr.x * PT_TO_MM,
                                q.lr.y * PT_TO_MM,
                            ],
                            [
                                q.ll.x * PT_TO_MM,
                                q.ll.y * PT_TO_MM,
                            ],
                        ],
                        True,
                        "PDF_Vectors",
                        "cut",
                        color,
                        source_style=source_style,
                    )

            flush(
                closed=bool(
                    drawing.get("closePath", False)
                )
            )

        # PyMuPDF drawings use unrotated page coordinates, while
        # the raster preview uses the displayed page orientation.
        # Normalize both to the same bottom-left design frame.
        for polyline in polylines:
            points = []

            for x, y in polyline["points"]:
                point = (
                    fitz.Point(x / PT_TO_MM, y / PT_TO_MM)
                    * page.rotation_matrix
                )

                points.append([
                    round((point.x - rect.x0) * PT_TO_MM, 3),
                    round((rect.y1 - point.y) * PT_TO_MM, 3),
                ])

            polyline["points"] = points

        # Preserve PDF text and styling without
        # changing existing projected label behavior.
        pdf_text_records = extract_pdf_text_records(
            page,
            unit_scale=PT_TO_MM,
        )

        # Raster preview, limited to 2600 pixels.
        longest = max(
            float(rect.width),
            float(rect.height),
            1.0,
        )

        zoom = min(
            200.0 / 72.0,
            2600.0 / longest,
        )

        pix = page.get_pixmap(
            matrix=fitz.Matrix(zoom, zoom),
            alpha=False,
        )

        png = pix.tobytes("png")

        layers = []

        if polylines:
            layers.append({
                "name": "PDF_Vectors",
                "role": "cut",
                "color": "#FF453A",
                "visible": True,
                "entity_count": len(polylines),
            })

        warnings = []

        if not polylines:
            warnings.append(
                "No vector geometry detected. "
                "The PDF may be a scanned image."
            )

        return ParsedDesign(
            design_id=str(uuid.uuid4())[:8],
            filename=filename,
            file_format="pdf",
            scale_locked=False,
            needs_scale_prompt=True,
            source_units="mm",
            unit_to_mm=1.0,
            base_width_mm=width_mm,
            base_height_mm=height_mm,
            layers=layers,
            polylines=polylines,
            has_raster=True,
            raster_width_px=pix.width,
            raster_height_px=pix.height,
            raster_png_bytes=png,
            raw_bytes=raw_bytes,
            pdf_page_count=page_count,
            pdf_page_index=index,
            warnings=warnings,
            metadata={
                "source_style_schema_version": 1,

                "page_size_mm": [
                    round(width_mm, 2),
                    round(height_mm, 2),
                ],

                "has_vectors": bool(polylines),

                "page_rotation_deg": int(
                    page.rotation
                ),

                # Source PDF text remains separate
                # from active projected labels.
                "source_text_count": len(
                    pdf_text_records
                ),

                "source_text_records": (
                    pdf_text_records
                ),
            },
        )

    finally:
        doc.close()


def parse_image_bytes(
    raw_bytes: bytes,
    filename: str,
) -> ParsedDesign:
    """Load an image while retaining its physical scaling metadata."""

    with Image.open(io.BytesIO(raw_bytes)) as original:
        dpi_info = original.info.get("dpi")
        dpi = 96.0

        if (
            isinstance(dpi_info, (tuple, list))
            and dpi_info
        ):
            try:
                candidate = float(dpi_info[0])

                if 20 <= candidate <= 2400:
                    dpi = candidate
            except (TypeError, ValueError):
                pass

        width_px, height_px = original.size

        if width_px <= 0 or height_px <= 0:
            raise ValueError("Invalid image dimensions.")

        # Capture available source metadata before
        # converting or resizing the original image.
        raster_source_style = (
            extract_raster_source_style(
                image=original,
                effective_dpi=dpi,
            )
        )

        image = original.convert("RGBA")

        width_mm = width_px * 25.4 / dpi
        height_mm = height_px * 25.4 / dpi

        longest = max(width_px, height_px)

        if longest > 2600:
            ratio = 2600 / longest

            image = image.resize(
                (
                    max(1, round(width_px * ratio)),
                    max(1, round(height_px * ratio)),
                ),
                Image.Resampling.LANCZOS,
            )

        buffer = io.BytesIO()
        image.save(buffer, format="PNG")

    return ParsedDesign(
        design_id=str(uuid.uuid4())[:8],
        filename=filename,
        file_format="image",
        scale_locked=False,
        needs_scale_prompt=True,
        source_units="px",
        unit_to_mm=25.4 / dpi,
        base_width_mm=width_mm,
        base_height_mm=height_mm,
        layers=[],
        polylines=[],
        has_raster=True,
        raster_width_px=width_px,
        raster_height_px=height_px,
        raster_png_bytes=buffer.getvalue(),
        raw_bytes=raw_bytes,
        warnings=[
            "Set the physical image dimensions "
            "before projecting at 1:1 scale."
        ],
        metadata={
            "source_style_schema_version": 1,

            "original_size_px": [
                width_px,
                height_px,
            ],

            "detected_dpi": round(dpi, 1),

            "source_style": raster_source_style,
        },
    )


def vectorize_raster_contours(
    png_bytes: bytes,
    base_width_mm: float,
    base_height_mm: float,
    threshold: int = 160,
    invert: bool = True,
    simplify_mm: float = 1.2,
    min_contour_points: int = 4,
) -> list[dict[str, Any]]:
    """Convert raster contours into eWoodX vector polylines."""

    data = np.frombuffer(
        png_bytes,
        dtype=np.uint8,
    )

    image = cv2.imdecode(
        data,
        cv2.IMREAD_GRAYSCALE,
    )

    if image is None:
        raise ValueError(
            "Unable to decode image for vectorization."
        )

    height_px, width_px = image.shape[:2]

    mode = (
        cv2.THRESH_BINARY_INV
        if invert
        else cv2.THRESH_BINARY
    )

    _, binary = cv2.threshold(
        image,
        int(threshold),
        255,
        mode,
    )

    contours, _ = cv2.findContours(
        binary,
        cv2.RETR_LIST,
        cv2.CHAIN_APPROX_SIMPLE,
    )

    scale_x = base_width_mm / max(width_px, 1)
    scale_y = base_height_mm / max(height_px, 1)

    epsilon = max(
        1.0,
        simplify_mm / max(
            min(scale_x, scale_y),
            1e-6,
        ),
    )

    polylines = []

    for contour in contours:
        if cv2.contourArea(contour) < 25:
            continue

        approx = cv2.approxPolyDP(
            contour,
            epsilon,
            closed=True,
        )

        if len(approx) < min_contour_points:
            continue

        points = [
            [
                round(float(p[0][0]) * scale_x, 2),
                round(base_height_mm - float(p[0][1]) * scale_y, 2),
            ]
            for p in approx
        ]

        xs = [p[0] for p in points]
        ys = [p[1] for p in points]

        # Ignore an almost full-image border.
        if (
            max(xs) - min(xs) > base_width_mm * 0.98
            and max(ys) - min(ys) > base_height_mm * 0.98
        ):
            continue

        _add_polyline(
            polylines,
            points,
            True,
            "Vectorized_Contours",
            "cut",
            "#00DCFF",

            source_style=make_generated_style(
                entity_type="POLYLINE",
                generated_from="raster",
                color="#00DCFF",
                line_style="solid",
            ),
        )

    polylines.sort(
        key=lambda p: len(p["points"]),
        reverse=True,
    )

    return polylines[:600]


def parse_design_file(
    raw_bytes: bytes,
    filename: str,
    unit_override: str | None = None,
    pdf_page_index: int = 0,
) -> ParsedDesign:
    """Dispatch an imported design to the appropriate parser."""

    extension = Path(filename).suffix.lower()

    if extension == ".dxf":
        return parse_dxf_bytes(
            raw_bytes,
            filename,
            unit_override=unit_override,
        )

    if extension == ".pdf":
        return parse_pdf_bytes(
            raw_bytes,
            filename,
            page_index=pdf_page_index,
        )

    if extension in IMAGE_EXTENSIONS:
        return parse_image_bytes(
            raw_bytes,
            filename,
        )

    raise ValueError(
        f"Unsupported design format: {extension}. "
        "Supported formats: DXF, PDF, PNG, JPG, "
        "BMP, WEBP, TIFF."
    )