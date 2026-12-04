"""Read legacy and capture-level eWoodX material measurements.

This module does not allocate local entities, change the
original measurements, create registries, or access CIRCULOOS.
The saved timber_id in a multi-timber capture determines the
material identity; array ordering does not determine identity.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from .urn_generator import CirculoosURNGenerator


MEASUREMENTS_FILE = "measurements.json"


def load_capture_materials(
    capture_root: Path,
    capture_id: str,
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    """Return the original measurement and its individual records.

    Legacy and single-timber captures retain the capture ID.
    Multiple timbers use capture ID plus the saved timber index.
    """

    capture_id = CirculoosURNGenerator.validate_timber_id(
        capture_id
    )

    path = capture_root / MEASUREMENTS_FILE

    with path.open(
        "r",
        encoding="utf-8",
    ) as file:
        measurements = json.load(file)

    if not isinstance(measurements, dict):
        raise ValueError(
            "measurements.json must contain a JSON object."
        )

    if "timbers" not in measurements:

        if (
            "capture_id" in measurements
            or "timber_count" in measurements
        ):
            raise ValueError(
                "Capture measurements are missing the timbers array."
            )

        # Preserve the original flat measurement format.
        measured_id = measurements.get("timber_id")

        if (
            measured_id is not None
            and measured_id != capture_id
        ):
            raise ValueError(
                "Measurement timber ID does not match "
                "the requested entity."
            )

        return measurements, {
            capture_id: measurements,
        }

    if measurements.get("capture_id") != capture_id:
        raise ValueError(
            "Measurement capture ID does not match "
            "the registered entity."
        )

    timbers = measurements["timbers"]
    timber_count = measurements.get("timber_count")

    if (
        not isinstance(timbers, list)
        or not timbers
        or isinstance(timber_count, bool)
        or not isinstance(timber_count, int)
        or timber_count != len(timbers)
    ):
        raise ValueError(
            "Capture timber_count does not match a non-empty "
            "timbers array."
        )

    indexed = {}

    for timber in timbers:

        if not isinstance(timber, dict):
            raise ValueError(
                "Each timber measurement must be an object."
            )

        index = timber.get("timber_id")

        # Validate before building an identity or registry.
        if (
            isinstance(index, bool)
            or not isinstance(index, int)
            or not 1 <= index <= 999999
        ):
            raise ValueError(
                "Each timber must have a positive integer timber_id."
            )

        if index in indexed:
            raise ValueError(
                f"Duplicate timber_id in capture: {index}"
            )

        validate_material_dimensions(timber)
        indexed[index] = timber

    materials = {
        CirculoosURNGenerator.material_id(
            capture_id,
            index if timber_count > 1 else None,
        ): indexed[index]
        for index in sorted(indexed)
    }

    return measurements, materials


def validate_material_dimensions(
    measurements: dict[str, Any],
) -> None:
    """Validate the required physical material measurements."""

    for field in (
        "length_mm",
        "width_mm",
        "surface_area_mm2",
    ):

        value = measurements.get(field)

        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or value <= 0
        ):
            raise ValueError(
                f"Measurement '{field}' must be "
                "finite and greater than zero."
            )


def select_material_measurement(
    capture_root: Path,
    material_id: str,
) -> dict[str, Any]:
    """Select a material without implicitly taking the first timber."""

    material_id = CirculoosURNGenerator.validate_material_id(
        material_id
    )
    capture_id, _ = CirculoosURNGenerator.split_material_id(
        material_id
    )

    _, materials = load_capture_materials(
        capture_root,
        capture_id,
    )

    if material_id not in materials:
        raise ValueError(
            f"Material {material_id} is not present in the capture. "
            f"Select one of: {', '.join(materials)}"
        )

    return materials[material_id]
