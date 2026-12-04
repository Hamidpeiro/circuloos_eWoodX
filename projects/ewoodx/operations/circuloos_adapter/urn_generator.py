"""CIRCULOOS NGSI-LD URN generation for eWoodX.

This module converts existing eWoodX timber identifiers into
CIRCULOOS entity identifiers.

It does not:
- Allocate local timber IDs.
- Modify the generic EntityManager.
- Create or update entity files.
- Communicate with Orion-LD.
- Track publication status.

Persistent allocation and reuse will be handled separately
by entity_registry.py.
"""

from __future__ import annotations

import re

from projects.ewoodx.config.entity import (
    TIMBER_ID_PREFIX,
)


# -------------------------------------------------------------
# CIRCULOOS identity configuration
# -------------------------------------------------------------

URN_PREFIX = "urn:ngsi-ld"

EWOODX_NAMESPACE = "ewoodx"

WOOD_URN_TYPE = "wood"

# Current RAMP advertisement entity type used in our tests.
RAMP_AD_URN_TYPE = "others"

ADVERTISEMENT_PREFIX = "AD"
ADVERTISEMENT_SEQUENCE_WIDTH = 3
ADVERTISEMENT_SEQUENCE_MAX = 999999


# -------------------------------------------------------------
# Validation
# -------------------------------------------------------------

_TIMBER_ID_PATTERN = re.compile(
    rf"^{re.escape(TIMBER_ID_PREFIX)}-[0-9]{{4,6}}-[A-Z0-9]{{3}}$"
)


class CirculoosURNGenerator:
    """Generate eWoodX-specific NGSI-LD entity identifiers."""

    def __init__(
        self,
        namespace: str = EWOODX_NAMESPACE,
    ) -> None:

        if not isinstance(namespace, str):
            raise TypeError(
                "namespace must be a string."
            )

        namespace = namespace.strip()

        if not re.fullmatch(
            r"[A-Za-z0-9][A-Za-z0-9_-]*",
            namespace,
        ):
            raise ValueError(
                "Invalid CIRCULOOS namespace."
            )

        self.namespace = namespace

    @staticmethod
    def validate_timber_id(
        timber_id: str,
    ) -> str:
        """Validate an existing eWoodX timber identifier."""

        if not isinstance(timber_id, str):
            raise TypeError(
                "timber_id must be a string."
            )

        timber_id = timber_id.strip()

        if not _TIMBER_ID_PATTERN.fullmatch(timber_id):
            raise ValueError(
                f"Invalid eWoodX timber ID: {timber_id}"
            )

        return timber_id

    @classmethod
    def split_material_id(
        cls,
        material_id: str,
    ) -> tuple[str, int | None]:
        """Resolve a material key to its capture ID and timber index.

        The original unsuffixed key remains valid for legacy
        and single-timber captures. A multi-timber key uses
        the positive integer timber_id stored in measurements.
        """

        if not isinstance(material_id, str):
            raise TypeError(
                "material_id must be a string."
            )

        material_id = material_id.strip()

        if _TIMBER_ID_PATTERN.fullmatch(material_id):
            return material_id, None

        capture_id, separator, suffix = (
            material_id.rpartition("-")
        )

        if (
            not separator
            or not re.fullmatch(r"[0-9]{3,6}", suffix)
        ):
            raise ValueError(
                f"Invalid eWoodX material ID: {material_id}"
            )

        capture_id = cls.validate_timber_id(capture_id)
        timber_index = int(suffix)

        if (
            not 1 <= timber_index <= 999999
            or suffix != f"{timber_index:03d}"
        ):
            raise ValueError(
                f"Invalid timber index: {suffix}"
            )

        return capture_id, timber_index

    @classmethod
    def material_id(
        cls,
        capture_id: str,
        timber_index: int | None = None,
    ) -> str:
        """Build a stable key without allocating a local entity."""

        capture_id = cls.validate_timber_id(capture_id)

        if timber_index is None:
            return capture_id

        if (
            isinstance(timber_index, bool)
            or not isinstance(timber_index, int)
            or not 1 <= timber_index <= 999999
        ):
            raise ValueError(
                "Timber index must be an integer from 1 to 999999."
            )

        return f"{capture_id}-{timber_index:03d}"

    @classmethod
    def validate_material_id(
        cls,
        material_id: str,
    ) -> str:
        capture_id, timber_index = cls.split_material_id(
            material_id
        )

        return cls.material_id(
            capture_id,
            timber_index,
        )

    @staticmethod
    def validate_ad_sequence(
        sequence: int,
    ) -> int:
        """Validate an advertisement sequence number."""

        if (
            not isinstance(sequence, int)
            or isinstance(sequence, bool)
        ):
            raise TypeError(
                "Advertisement sequence must be an integer."
            )

        if not (
            1 <= sequence <= ADVERTISEMENT_SEQUENCE_MAX
        ):
            raise ValueError(
                "Advertisement sequence is out of range."
            )

        return sequence

    def wood_urn(
        self,
        timber_id: str,
    ) -> str:
        """Generate the Wood URN for an existing timber ID."""

        timber_id = self.validate_material_id(
            timber_id
        )

        return (
            f"{URN_PREFIX}:"
            f"{WOOD_URN_TYPE}:"
            f"{self.namespace}-{timber_id}"
        )

    def advertisement_urn(
        self,
        timber_id: str,
        sequence: int = 1,
    ) -> str:
        """Generate a RAMP advertisement URN.

        Sequence allocation is the registry's responsibility.
        This method only formats an explicitly supplied number.
        """

        timber_id = self.validate_material_id(
            timber_id
        )

        sequence = self.validate_ad_sequence(
            sequence
        )

        advertisement_id = (
            f"{ADVERTISEMENT_PREFIX}-"
            f"{sequence:0{ADVERTISEMENT_SEQUENCE_WIDTH}d}"
        )

        return (
            f"{URN_PREFIX}:"
            f"{RAMP_AD_URN_TYPE}:"
            f"{self.namespace}-{timber_id}-{advertisement_id}"
        )
