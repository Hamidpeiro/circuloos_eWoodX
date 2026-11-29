"""
eWoodX magnetic design snapping.

Project-specific CAD alignment utilities.

All calculations use world coordinates in millimeters.

Supports:
    - Board-edge snapping
    - Board-center snapping
    - Rotated board coordinate systems
    - Previous-region alignment
    - Design rotation snapping
    - Configurable margins and thresholds

This module contains no UI, streaming, or framework changes.
"""

from __future__ import annotations

import math

from dataclasses import dataclass
from typing import Any

from projects.ewoodx.operations.design.mosaic_engine import (
    extract_board_oriented_box,
)


@dataclass
class SnapConfig:
    """Magnetic snapping configuration."""

    enabled: bool = True

    snap_edges: bool = True
    snap_center: bool = True
    snap_prior_boards: bool = True
    snap_angle: bool = True

    threshold_mm: float = 18.0
    margin_mm: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "snap_edges": self.snap_edges,
            "snap_center": self.snap_center,
            "snap_prior_boards": self.snap_prior_boards,
            "snap_angle": self.snap_angle,
            "threshold_mm": round(self.threshold_mm, 2),
            "margin_mm": round(self.margin_mm, 2),
        }


def _project_points(
    points: list[list[float]],
    origin: tuple[float, float],
    axis: tuple[float, float],
) -> tuple[float, float, float]:
    """
    Project points onto an axis.

    Returns minimum, maximum, and midpoint.
    """

    ox, oy = origin
    ax, ay = axis

    values = [
        (p[0] - ox) * ax + (p[1] - oy) * ay
        for p in points
    ]

    minimum = min(values)
    maximum = max(values)

    return (
        minimum,
        maximum,
        (minimum + maximum) * 0.5,
    )


def _make_guide(
    origin: tuple[float, float],
    fixed_axis: tuple[float, float],
    span_axis: tuple[float, float],
    fixed_value: float,
    span_min: float,
    span_max: float,
    padding: float = 45.0,
) -> list[list[float]]:
    """Create a guide line in world coordinates."""

    ox, oy = origin
    ux, uy = fixed_axis
    vx, vy = span_axis

    def point(span: float) -> list[float]:
        return [
            round(
                ox + fixed_value * ux + span * vx,
                2,
            ),
            round(
                oy + fixed_value * uy + span * vy,
                2,
            ),
        ]

    return [
        point(span_min - padding),
        point(span_max + padding),
    ]


def _board_points(
    contours: list[list[list[float]]] | None,
    bounds: tuple[float, float, float, float],
) -> list[list[float]]:
    """Resolve the primary timber contour or bounding rectangle."""

    if contours and len(contours[0]) >= 3:
        return contours[0]

    x0, y0, x1, y1 = bounds

    return [
        [x0, y0],
        [x1, y0],
        [x1, y1],
        [x0, y1],
    ]


def _empty_result(
    dx: float,
    dy: float,
) -> dict[str, Any]:
    return {
        "dx_mm": float(dx),
        "dy_mm": float(dy),
        "snapped": False,
        "snapped_u": False,
        "snapped_v": False,
        "guides": [],
        "summary": "",
    }


def compute_board_snap(
    raw_dx_mm: float,
    raw_dy_mm: float,
    design_corners_world: list[list[float]],
    board_contours_mm: list[list[list[float]]] | None,
    board_bounds: tuple[float, float, float, float],
    snap_cfg: SnapConfig,
    completed_regions_world: list[dict[str, Any]] | None = None,
    overlap_mm: float = 0.0,
) -> dict[str, Any]:
    """
    Calculate magnetic snapping for a design translation.

    Parameters
    ----------
    raw_dx_mm, raw_dy_mm:
        Requested design translation in world coordinates.

    design_corners_world:
        Current design boundary corners before translation.

    board_contours_mm:
        Detected timber contours.

    board_bounds:
        Timber bounding box (min_x, min_y, max_x, max_y).

    snap_cfg:
        Snapping settings.

    completed_regions_world:
        Optional previously completed design regions.

    overlap_mm:
        Desired overlap when aligning adjacent regions.

    Returns
    -------
    dict:
        Corrected translation and optional snapping guides.
    """

    if not snap_cfg.enabled:
        return _empty_result(raw_dx_mm, raw_dy_mm)

    if len(design_corners_world) < 2:
        return _empty_result(raw_dx_mm, raw_dy_mm)

    threshold = max(0.0, float(snap_cfg.threshold_mm))
    margin = max(0.0, float(snap_cfg.margin_mm))

    # ---------------------------------------------------------
    # Board orientation
    # ---------------------------------------------------------

    cx, cy, _, _, angle_deg = (
        extract_board_oriented_box(
            board_contours_mm,
            board_bounds,
        )
    )

    angle = math.radians(angle_deg)

    # Local board axes.
    u = (
        math.cos(angle),
        math.sin(angle),
    )

    v = (
        -math.sin(angle),
        math.cos(angle),
    )

    origin = (cx, cy)

    # ---------------------------------------------------------
    # Timber extents in local coordinates
    # ---------------------------------------------------------

    timber = _board_points(
        board_contours_mm,
        board_bounds,
    )

    bu0, bu1, buc = _project_points(
        timber,
        origin,
        u,
    )

    bv0, bv1, bvc = _project_points(
        timber,
        origin,
        v,
    )

    margin_u = min(
        margin,
        (bu1 - bu0) * 0.45,
    )

    margin_v = min(
        margin,
        (bv1 - bv0) * 0.45,
    )

    # ---------------------------------------------------------
    # Design position after requested translation
    # ---------------------------------------------------------

    moved_design = [
        [
            p[0] + raw_dx_mm,
            p[1] + raw_dy_mm,
        ]
        for p in design_corners_world
    ]

    du0, du1, duc = _project_points(
        moved_design,
        origin,
        u,
    )

    dv0, dv1, dvc = _project_points(
        moved_design,
        origin,
        v,
    )

    # Each candidate contains:
    # (distance, correction, guide_position, kind, label)

    u_candidates = []
    v_candidates = []

    def candidate(
        target: float,
        current: float,
        kind: str,
        label: str,
    ) -> tuple[float, float, float, str, str]:

        correction = target - current

        return (
            abs(correction),
            correction,
            target,
            kind,
            label,
        )

    # ---------------------------------------------------------
    # Edge snapping
    # ---------------------------------------------------------

    if snap_cfg.snap_edges:

        u_left = bu0 + margin_u
        u_right = bu1 - margin_u

        v_bottom = bv0 + margin_v
        v_top = bv1 - margin_v

        u_candidates.extend([
            candidate(u_left, du0, "edge", "LEFT EDGE"),
            candidate(u_right, du1, "edge", "RIGHT EDGE"),

            # Opposite-edge alignment is useful for
            # designs larger than the current timber.
            candidate(u_right, du0, "edge", "RIGHT EDGE"),
            candidate(u_left, du1, "edge", "LEFT EDGE"),
        ])

        v_candidates.extend([
            candidate(v_bottom, dv0, "edge", "BOTTOM EDGE"),
            candidate(v_top, dv1, "edge", "TOP EDGE"),
            candidate(v_top, dv0, "edge", "TOP EDGE"),
            candidate(v_bottom, dv1, "edge", "BOTTOM EDGE"),
        ])

    # ---------------------------------------------------------
    # Centerline snapping
    # ---------------------------------------------------------

    if snap_cfg.snap_center:

        u_candidates.append(
            candidate(
                buc,
                duc,
                "center",
                "CENTER X",
            )
        )

        v_candidates.append(
            candidate(
                bvc,
                dvc,
                "center",
                "CENTER Y",
            )
        )

    # ---------------------------------------------------------
    # Previously completed regions
    # ---------------------------------------------------------

    if (
        snap_cfg.snap_prior_boards
        and completed_regions_world
    ):

        for region in completed_regions_world:

            polygon = region.get("polygon_mm") or []

            if len(polygon) < 3:
                continue

            index = region.get("index", "?")

            moved_polygon = [
                [
                    p[0] + raw_dx_mm,
                    p[1] + raw_dy_mm,
                ]
                for p in polygon
            ]

            ru0, ru1, _ = _project_points(
                moved_polygon,
                origin,
                u,
            )

            rv0, rv1, _ = _project_points(
                moved_polygon,
                origin,
                v,
            )

            u_candidates.extend([
                candidate(
                    bu0 + overlap_mm,
                    ru1,
                    "prior",
                    f"JOIN #{index}",
                ),
                candidate(
                    bu1 - overlap_mm,
                    ru0,
                    "prior",
                    f"JOIN #{index}",
                ),
            ])

            v_candidates.extend([
                candidate(
                    bv0 + overlap_mm,
                    rv1,
                    "prior",
                    f"JOIN #{index}",
                ),
                candidate(
                    bv1 - overlap_mm,
                    rv0,
                    "prior",
                    f"JOIN #{index}",
                ),
            ])

    # ---------------------------------------------------------
    # Choose nearest eligible snap on each axis
    # ---------------------------------------------------------

    eligible_u = [
        item
        for item in u_candidates
        if item[0] <= threshold
    ]

    eligible_v = [
        item
        for item in v_candidates
        if item[0] <= threshold
    ]

    best_u = (
        min(eligible_u, key=lambda x: x[0])
        if eligible_u
        else None
    )

    best_v = (
        min(eligible_v, key=lambda x: x[0])
        if eligible_v
        else None
    )

    correction_u = (
        best_u[1]
        if best_u is not None
        else 0.0
    )

    correction_v = (
        best_v[1]
        if best_v is not None
        else 0.0
    )

    # ---------------------------------------------------------
    # Transform corrections back into world coordinates
    # ---------------------------------------------------------

    final_dx = (
        raw_dx_mm
        + correction_u * u[0]
        + correction_v * v[0]
    )

    final_dy = (
        raw_dy_mm
        + correction_u * u[1]
        + correction_v * v[1]
    )

    # ---------------------------------------------------------
    # Generate visualization guides
    # ---------------------------------------------------------

    guides = []
    labels = []

    span_u0 = min(bu0, du0 + correction_u)
    span_u1 = max(bu1, du1 + correction_u)

    span_v0 = min(bv0, dv0 + correction_v)
    span_v1 = max(bv1, dv1 + correction_v)

    if best_u is not None:

        _, _, position, kind, label = best_u

        guides.append({
            "points": _make_guide(
                origin,
                u,
                v,
                position,
                span_v0,
                span_v1,
            ),
            "kind": kind,
            "label": label,
        })

        labels.append(label)

    if best_v is not None:

        _, _, position, kind, label = best_v

        guides.append({
            "points": _make_guide(
                origin,
                v,
                u,
                position,
                span_u0,
                span_u1,
            ),
            "kind": kind,
            "label": label,
        })

        labels.append(label)

    summary = (
        "SNAP · " + " + ".join(labels)
        if labels
        else ""
    )

    return {
        "dx_mm": round(final_dx, 2),
        "dy_mm": round(final_dy, 2),
        "snapped": best_u is not None or best_v is not None,
        "snapped_u": best_u is not None,
        "snapped_v": best_v is not None,
        "guides": guides,
        "summary": summary,
    }


def snap_rotation_to_board(
    angle_deg: float,
    board_angle_deg: float,
    snap_cfg: SnapConfig,
    threshold_deg: float = 3.5,
) -> tuple[float, bool]:
    """
    Snap design rotation to the nearest board-relative
    multiple of 90 degrees.
    """

    angle = float(angle_deg) % 360.0

    if not snap_cfg.enabled or not snap_cfg.snap_angle:
        return angle, False

    threshold = max(0.0, float(threshold_deg))

    candidates = [
        (board_angle_deg + k * 90.0) % 360.0
        for k in range(4)
    ]

    def angular_distance(target: float) -> float:
        return abs(
            (angle - target + 180.0) % 360.0 - 180.0
        )

    nearest = min(
        candidates,
        key=angular_distance,
    )

    if angular_distance(nearest) <= threshold:
        return round(nearest, 2), True

    return angle, False


def compute_board_margin_polygon(
    board_contours_mm: list[list[list[float]]] | None,
    board_bounds: tuple[float, float, float, float],
    margin_mm: float,
) -> list[list[float]]:
    """
    Calculate an inset rectangle for visualizing
    the snapping safety margin.
    """

    if margin_mm <= 0.1:
        return []

    cx, cy, length, width, angle_deg = (
        extract_board_oriented_box(
            board_contours_mm,
            board_bounds,
        )
    )

    half_length = length * 0.5 - margin_mm
    half_width = width * 0.5 - margin_mm

    if half_length <= 0 or half_width <= 0:
        return []

    angle = math.radians(angle_deg)

    cos_a = math.cos(angle)
    sin_a = math.sin(angle)

    corners = [
        (-half_length, -half_width),
        (half_length, -half_width),
        (half_length, half_width),
        (-half_length, half_width),
    ]

    return [
        [
            round(
                cx + x * cos_a - y * sin_a,
                2,
            ),
            round(
                cy + x * sin_a + y * cos_a,
                2,
            ),
        ]
        for x, y in corners
    ]