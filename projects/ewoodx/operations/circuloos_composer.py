"""Independent eWoodX CIRCULOOS operation.

Responsibilities:
- Resolve an existing workspace and sensing entry.
- Query registered captures through the framework EntityManager.
- Discover complete local measurements and their material keys.
- Follow the latest finalized capture, or retain an explicit selection.
- Coordinate the existing mapping and publication services.

Selection and polling never prepare or publish entities. Every
mapping/publication operation receives an explicit material ID.
There is no dependency on sensing, projector runtime data, or
stream agents.
"""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import threading
from typing import Any

from framework.workspace import (
    DomainManager,
    EntityManager,
    EntityPaths,
    EntryManager,
    EntryPaths,
    WorkspacePaths,
    list_workspaces,
    load_workspace,
)
from framework.workspace.entity_manager import (
    ENTITY_DATABASE_FILE,
    INDEX_DIRECTORY,
)

from projects.ewoodx.config.entity import (
    TIMBER_ENTITY_INDEX,
    TIMBER_ENTITY_TYPE,
)
from projects.ewoodx.config.workspace import (
    EWOODX_REPOSITORY_ROOT,
    SENSING_DOMAIN,
)
from projects.ewoodx.operations.entry_allocator import (
    EWoodXEntryAllocator,
)
from projects.ewoodx.operations.circuloos_adapter.client import (
    CirculoosClient,
)
from projects.ewoodx.operations.circuloos_adapter.config import (
    CirculoosConfig,
    PARTNER_VARIABLES_FILE,
)
from projects.ewoodx.operations.circuloos_adapter.entity_registry import (
    CirculoosEntityRegistry,
    REGISTRY_FILE,
)
from projects.ewoodx.operations.circuloos_adapter.mapping_service import (
    CirculoosMappingService,
)
from projects.ewoodx.operations.circuloos_adapter.material_measurements import (
    MEASUREMENTS_FILE,
    load_capture_materials,
    validate_material_dimensions,
)
from projects.ewoodx.operations.circuloos_adapter.orion import OrionClient
from projects.ewoodx.operations.circuloos_adapter.publication_service import (
    CirculoosPublicationService,
    DEFAULT_TENANT,
)
from projects.ewoodx.operations.circuloos_adapter.ramp_mapper import RampAdDetails
from projects.ewoodx.operations.circuloos_adapter.urn_generator import (
    CirculoosURNGenerator,
)


# =============================================================
# Local workspace and entry selection
# =============================================================


def resolve_workspace(
    mode: str = "last",
    workspace_name: str | None = None,
    project_root: Path = EWOODX_REPOSITORY_ROOT,
) -> WorkspacePaths:
    """Resolve existing workspaces using the framework."""

    workspaces = list_workspaces(
        project_root=project_root,
    )

    if mode == "last":

        if not workspaces:
            raise FileNotFoundError(
                "No existing eWoodX workspaces found."
            )

        workspace = load_workspace(
            project_root=project_root,
        )

    elif mode == "existing":

        workspace_name = (workspace_name or "").strip()

        if workspace_name not in workspaces:
            raise FileNotFoundError(
                f"Workspace not found: {workspace_name}"
            )

        workspace = load_workspace(
            project_root=project_root,
            workspace_name=workspace_name,
        )

    else:

        raise ValueError(
            f"Unknown workspace mode: {mode}"
        )

    if workspace.workspace_name not in workspaces:
        raise ValueError(
            "Selected workspace is not a managed workspace."
        )

    return workspace


def get_sensing_entry_manager(
    workspace: WorkspacePaths,
) -> EntryManager:
    """Load the existing sensing domain without creating it."""

    domain_manager = DomainManager(
        workspace=workspace,
    )

    sensing_domain = domain_manager.load_domain(
        SENSING_DOMAIN,
    )

    return EntryManager(
        domain=sensing_domain,
    )


def resolve_entry(
    workspace: WorkspacePaths,
    mode: str = "latest",
    entry_name: str | None = None,
) -> EntryPaths:
    """Use the same latest-entry semantics as sensing."""

    entry_manager = get_sensing_entry_manager(
        workspace,
    )

    if mode == "latest":

        entry_allocator = EWoodXEntryAllocator(
            entry_manager=entry_manager,
        )

        entry = entry_allocator.latest_entry()

        if entry is None:
            raise FileNotFoundError(
                "No managed sensing entries found."
            )

        return entry

    if mode == "existing":

        entry_name = (entry_name or "").strip()

        available = {
            entry.entry_name
            for entry in entry_manager.list_entries()
        }

        if entry_name not in available:
            raise FileNotFoundError(
                f"Sensing entry not found: {entry_name}"
            )

        return entry_manager.load_entry(
            entry_name,
        )

    raise ValueError(
        f"Unknown entry mode: {mode}"
    )


# =============================================================
# CIRCULOOS COMPOSER
# =============================================================

class EWoodXCirculoosComposer:
    """Coordinate one independent, scoped publication session.

    Workspace and entry are resolved at initialization and
    remain fixed until a new composer is created. Latest mode
    follows successfully saved captures in that entry.

    All adapter mutations target explicit material IDs, never
    an implicit current selection. The polling thread cannot
    redirect a publication to a different capture.
    """

    def __init__(
        self,
        workspace_mode: str = "last",
        workspace_name: str | None = None,
        entry_mode: str = "latest",
        entry_name: str | None = None,
        entity_mode: str = "latest",
        entity_id: str | None = None,
        *,
        project_root: Path = EWOODX_REPOSITORY_ROOT,
        tenant: str = DEFAULT_TENANT,
        allow_live: bool = False,
        partner_file: Path = PARTNER_VARIABLES_FILE,
        include_thickness: bool = False,
        include_context: bool = False,
        orion: OrionClient | None = None,
    ) -> None:

        if not isinstance(allow_live, bool):
            raise TypeError(
                "allow_live must be a boolean."
            )

        if not isinstance(tenant, str) or not tenant.strip():
            raise ValueError(
                "tenant must be a non-empty string."
            )

        if orion is not None and not isinstance(orion, OrionClient):
            raise TypeError(
                "orion must be an OrionClient."
            )

        self._validate_entity_selection(
            entity_mode,
            entity_id,
        )

        self.workspace = resolve_workspace(
            mode=workspace_mode,
            workspace_name=workspace_name,
            project_root=project_root,
        )

        self.entry = resolve_entry(
            workspace=self.workspace,
            mode=entry_mode,
            entry_name=entry_name,
        )

        self.tenant = tenant.strip()
        self.allow_live = allow_live
        self.partner_file = Path(partner_file)
        self.include_thickness = include_thickness
        self.include_context = include_context

        self._orion = orion
        self._owned_client = None

        self.entity_manager = None
        self.registry = None
        self.mapping_service = None
        self.publication_service = None

        self._entity_mode = entity_mode
        self._requested_entity_id = (
            CirculoosURNGenerator.validate_timber_id(entity_id)
            if entity_mode == "existing"
            else None
        )
        self._selected_entity_id = None
        self._selected_material_id = None
        self._captures: list[dict[str, Any]] = []
        self._skipped_entities: list[dict[str, str]] = []
        self._capture_cache: dict[str, tuple[Any, dict]] = {}
        self._last_refresh_error = None

        self._lock = threading.RLock()
        self._operation_lock = threading.RLock()
        self._stop_event = threading.Event()
        self._follow_thread = None
        self._closed = False

        self.refresh_selection()

        if (
            entity_mode == "existing"
            and self._selected_entity_id is None
        ):
            raise FileNotFoundError(
                f"Finalized entity not found in selected entry: "
                f"{self._requested_entity_id}"
            )

    # ----------------------------------------------------------
    # Framework initialization
    # ----------------------------------------------------------

    def _ensure_services_locked(self) -> bool:
        """Open an existing framework index when available.

        An empty entry may have no database yet. In that case
        wait for sensing to create its own index rather than
        creating a workspace database from the adapter.
        """

        database_path = (
            self.workspace.root
            / INDEX_DIRECTORY
            / ENTITY_DATABASE_FILE
        )

        if not database_path.is_file():
            return False

        if self.entity_manager is not None:
            return True

        manager = EntityManager(
            workspace=self.workspace,
            entry=self.entry,
            index_schema=TIMBER_ENTITY_INDEX,
        )

        registry = CirculoosEntityRegistry(
            entity_manager=manager,
        )

        mapping = CirculoosMappingService(
            entity_manager=manager,
            registry=registry,
            include_thickness=self.include_thickness,
            include_context=self.include_context,
        )

        publication = CirculoosPublicationService(
            entity_manager=manager,
            registry=registry,
            orion=self._orion,
            tenant=self.tenant,
            allow_live=self.allow_live,
        )

        self.entity_manager = manager
        self.registry = registry
        self.mapping_service = mapping
        self.publication_service = publication

        return True

    # ----------------------------------------------------------
    # Finalized local entity discovery
    # ----------------------------------------------------------

    def _entity_in_entry(
        self,
        entity: EntityPaths,
    ) -> bool:
        """EntityManager queries the entire workspace index."""

        return (
            entity.root.resolve().parent
            == self.entry.root.resolve()
            and entity.root.name == entity.entity_id
        )

    @staticmethod
    def _file_signature(path: Path) -> tuple[int, int] | None:
        """Return a lightweight cache key for an existing artifact."""

        if not path.is_file():
            return None

        stat = path.stat()

        if stat.st_size <= 0:
            return None

        return stat.st_mtime_ns, stat.st_size

    def _capture_signature(
        self,
        entity: EntityPaths,
    ) -> tuple:

        return (
            self._file_signature(entity.manifest),
            self._file_signature(entity.root / MEASUREMENTS_FILE),
            self._file_signature(entity.root / "image.jpg"),
            self._file_signature(entity.root / "mask.png"),
            self._file_signature(entity.root / "overlay.jpg"),
        )

    def _read_capture(
        self,
        entity: EntityPaths,
        signature: tuple,
    ) -> dict[str, Any]:
        """Validate complete local artifacts without editing them."""

        if not self._entity_in_entry(entity):
            raise ValueError(
                "Entity is outside the selected sensing entry."
            )

        capture_id = CirculoosURNGenerator.validate_timber_id(
            entity.entity_id
        )

        # The current sensing composer writes measurements.json
        # atomically after the image, mask and overlay. Legacy
        # sensing also wrote measurements last, but its mask was
        # optional. A registered directory alone is not enough.
        if any(signature[index] is None for index in (0, 1, 2, 4)):
            raise ValueError(
                "Capture is not finalized: required measurement "
                "or image artifacts are missing or empty."
            )

        manifest = json.loads(
            entity.manifest.read_text(encoding="utf-8")
        )

        if (
            not isinstance(manifest, dict)
            or manifest.get("entity_id") != capture_id
            or manifest.get("entity_type") != TIMBER_ENTITY_TYPE
        ):
            raise ValueError(
                "Invalid timber entity manifest."
            )

        measurements, materials = load_capture_materials(
            entity.root,
            capture_id,
        )

        if "timbers" in measurements and signature[3] is None:
            raise ValueError(
                "Capture is not finalized: mask.png is missing."
            )

        summaries = []

        for material_id, timber in materials.items():

            validate_material_dimensions(timber)

            color = timber.get("color_hex")
            thickness = timber.get("timber_thickness_mm")

            if (
                isinstance(thickness, bool)
                or not isinstance(thickness, (int, float))
                or not math.isfinite(thickness)
                or thickness < 0
            ):
                thickness = None

            summaries.append({
                "material_id": material_id,
                "timber_id": timber.get("timber_id"),
                "length_mm": timber["length_mm"],
                "width_mm": timber["width_mm"],
                "surface_area_mm2": timber["surface_area_mm2"],
                "quantity_m2": timber["surface_area_mm2"] / 1_000_000.0,
                "thickness_mm": thickness,
                "color_hex": color if isinstance(color, str) else None,
            })

        if self._capture_signature(entity) != signature:
            raise ValueError(
                "Capture files changed during discovery. Retry the query."
            )

        measurement_mtime_ns = signature[1][0]

        return {
            "entity_id": capture_id,
            "entity_path": str(entity.root),
            "measurement_path": str(entity.root / MEASUREMENTS_FILE),
            "measurement_mtime_ns": measurement_mtime_ns,
            "measurement_written_at": datetime.fromtimestamp(
                measurement_mtime_ns / 1_000_000_000,
                tz=timezone.utc,
            ).isoformat(timespec="milliseconds"),
            "created_at": manifest.get("created_at"),
            "availability_status": manifest.get("availability_status"),
            "claimed_by": manifest.get("claimed_by"),
            "segmentation_mode": measurements.get("segmentation_mode"),
            "timber_count": len(summaries),
            "materials": summaries,
            "legacy_mapping_conflict": (
                len(summaries) > 1
                and (entity.root / REGISTRY_FILE).exists()
            ),
        }

    def _query_captures_locked(self) -> None:
        """Reuse the framework query, then apply eWoodX scope."""

        if not self._ensure_services_locked():
            self._captures = []
            self._skipped_entities = []
            self._capture_cache.clear()
            return

        entities = self.entity_manager.query_entities(
            filters={
                "entity_type": TIMBER_ENTITY_TYPE,
            },
        )

        captures = []
        skipped = []
        cache = {}

        for entity in entities:

            if not self._entity_in_entry(entity):
                continue

            try:

                signature = self._capture_signature(entity)
                previous = self._capture_cache.get(entity.entity_id)

                if previous is not None and previous[0] == signature:
                    capture = dict(previous[1])
                    # Mapping can be created independently of
                    # measurements. Keep this warning current.
                    capture["legacy_mapping_conflict"] = (
                        capture["timber_count"] > 1
                        and (entity.root / REGISTRY_FILE).exists()
                    )
                else:
                    capture = self._read_capture(
                        entity,
                        signature,
                    )

                captures.append(capture)
                cache[entity.entity_id] = (signature, capture)

            except (OSError, ValueError, TypeError, OverflowError) as exc:

                skipped.append({
                    "entity_id": entity.entity_id,
                    "reason": str(exc),
                })

        # The framework's entity creation time precedes the
        # artifact writes. The measurement file is the last
        # persistent artifact, so use its modification time.
        # Numeric sequence provides deterministic tie-breaking.
        captures.sort(
            key=lambda item: (
                item["measurement_mtime_ns"],
                int(item["entity_id"].split("-")[1]),
                item["entity_id"],
            ),
            reverse=True,
        )

        self._captures = captures
        self._skipped_entities = skipped
        self._capture_cache = cache

    # ----------------------------------------------------------
    # Selection and monitoring
    # ----------------------------------------------------------

    @staticmethod
    def _validate_entity_selection(
        mode: str,
        entity_id: str | None,
    ) -> None:

        if mode not in ("latest", "existing"):
            raise ValueError(
                f"Unknown entity mode: {mode}"
            )

        if mode == "existing":
            CirculoosURNGenerator.validate_timber_id(entity_id)

        elif entity_id is not None:
            raise ValueError(
                "entity_id is only used in existing mode."
            )

    def _update_selection_locked(self) -> None:

        if self._entity_mode == "latest":
            selected = self._captures[0] if self._captures else None
        else:
            selected = next(
                (
                    capture
                    for capture in self._captures
                    if capture["entity_id"] == self._requested_entity_id
                ),
                None,
            )

        self._selected_entity_id = (
            selected["entity_id"] if selected is not None else None
        )

        material_ids = (
            [item["material_id"] for item in selected["materials"]]
            if selected is not None
            else []
        )

        if self._selected_material_id not in material_ids:

            # A single material can be selected automatically.
            # Never guess which timber in a multi-timber capture
            # the operator intends to publish.
            self._selected_material_id = (
                material_ids[0] if len(material_ids) == 1 else None
            )

    def refresh_selection(self) -> dict[str, Any]:
        """Refresh local selection only; no mapping or network I/O."""

        with self._lock:

            if self._closed:
                raise RuntimeError("CIRCULOOS composer is closed.")

            try:
                self._query_captures_locked()
                self._update_selection_locked()
                self._last_refresh_error = None
            except Exception as exc:
                self._last_refresh_error = str(exc)
                raise

            return self.get_status()

    def set_entity_selection(
        self,
        mode: str,
        entity_id: str | None = None,
    ) -> dict[str, Any]:
        """Switch between a fixed capture and latest-follow mode."""

        self._validate_entity_selection(mode, entity_id)

        with self._lock:

            self.refresh_selection()

            if mode == "existing":

                entity_id = CirculoosURNGenerator.validate_timber_id(
                    entity_id
                )

                if not any(
                    item["entity_id"] == entity_id
                    for item in self._captures
                ):
                    raise FileNotFoundError(
                        f"Finalized entity not found: {entity_id}"
                    )

            self._entity_mode = mode
            self._requested_entity_id = entity_id
            self._update_selection_locked()

            return self.get_status()

    def select_material(
        self,
        material_id: str,
    ) -> dict[str, Any]:
        """Select a material within the currently selected capture."""

        material_id = CirculoosURNGenerator.validate_material_id(
            material_id
        )

        with self._lock:

            selected = next(
                (
                    item
                    for item in self._captures
                    if item["entity_id"] == self._selected_entity_id
                ),
                None,
            )

            if selected is None or material_id not in {
                item["material_id"] for item in selected["materials"]
            }:
                raise ValueError(
                    "Material is not in the currently selected capture."
                )

            self._selected_material_id = material_id

            return self.get_status()

    def get_status(self) -> dict[str, Any]:
        """Return a consistent, JSON-serializable selection snapshot."""

        with self._lock:

            return deepcopy({
                "workspace_name": self.workspace.workspace_name,
                "entry_name": self.entry.entry_name,
                "entity_mode": self._entity_mode,
                "requested_entity_id": self._requested_entity_id,
                "selected_entity_id": self._selected_entity_id,
                "selected_material_id": self._selected_material_id,
                "captures": self._captures,
                "skipped_entities": self._skipped_entities,
                "last_refresh_error": self._last_refresh_error,
                "following": (
                    self._follow_thread is not None
                    and self._follow_thread.is_alive()
                ),
                "allow_live": self.allow_live,
                "tenant": self.tenant,
            })

    def _follow_selection(self, poll_interval: float) -> None:
        """Monitor local finalized data, never invoke publication."""

        while not self._stop_event.wait(poll_interval):

            try:
                self.refresh_selection()
            except Exception as exc:
                # Preserve the last successful selection; a future
                # poll may succeed after a temporary database lock.
                with self._lock:
                    self._last_refresh_error = str(exc)

    def start_following(
        self,
        poll_interval: float = 1.0,
    ) -> None:

        if (
            isinstance(poll_interval, bool)
            or not isinstance(poll_interval, (int, float))
            or not math.isfinite(poll_interval)
            or poll_interval <= 0
        ):
            raise ValueError(
                "poll_interval must be finite and positive."
            )

        with self._lock:

            if self._closed:
                raise RuntimeError("CIRCULOOS composer is closed.")

            if self._follow_thread is not None:
                if self._follow_thread.is_alive():
                    return

            self._stop_event.clear()
            self._follow_thread = threading.Thread(
                target=self._follow_selection,
                args=(poll_interval,),
                name="eWoodX-CIRCULOOS-selection",
                daemon=True,
            )
            self._follow_thread.start()

    def stop_following(self) -> None:

        with self._lock:
            self._stop_event.set()
            thread = self._follow_thread

        if thread is not None and thread is not threading.current_thread():
            thread.join()

        with self._lock:
            if self._follow_thread is thread:
                self._follow_thread = None

    # ----------------------------------------------------------
    # Explicit material operations
    # ----------------------------------------------------------

    def _require_material(self, material_id: str) -> str:
        """Revalidate the requested material against the selected entry.

        Do not depend on the mutable latest selection. An operator
        reviewing an older capture may explicitly finish that action
        even if the polling thread has selected a newer capture.
        """

        material_id = CirculoosURNGenerator.validate_material_id(
            material_id
        )
        capture_id, _ = CirculoosURNGenerator.split_material_id(
            material_id
        )

        with self._lock:

            if self._closed:
                raise RuntimeError("CIRCULOOS composer is closed.")

            if not self._ensure_services_locked():
                raise FileNotFoundError(
                    "No entity index exists in the selected workspace."
                )

            entity = self.entity_manager.load_entity(capture_id)

            capture = self._read_capture(
                entity,
                self._capture_signature(entity),
            )

            if material_id not in {
                item["material_id"] for item in capture["materials"]
            }:
                raise ValueError(
                    "Select an individual material in this capture."
                )

            if capture["legacy_mapping_conflict"]:
                raise ValueError(
                    "Multi-timber capture has an existing capture-level "
                    "CIRCULOOS registry. Reconcile it before mapping "
                    "individual materials."
                )

        return material_id

    def get_mapping(self, material_id: str) -> dict[str, Any] | None:

        with self._operation_lock:
            material_id = self._require_material(material_id)
            return self.mapping_service.get_mapping(material_id)

    def prepare_wood(self, material_id: str) -> dict[str, Any]:

        with self._operation_lock:
            material_id = self._require_material(material_id)
            return self.mapping_service.prepare_wood(material_id)

    def create_advertisement(
        self,
        material_id: str,
        details: RampAdDetails,
    ) -> dict[str, Any]:

        with self._operation_lock:
            material_id = self._require_material(material_id)
            return self.mapping_service.create_advertisement(
                timber_id=material_id,
                details=details,
            )

    def update_advertisement(
        self,
        material_id: str,
        sequence: int,
        details: RampAdDetails,
    ) -> dict[str, Any]:

        with self._operation_lock:
            material_id = self._require_material(material_id)
            return self.mapping_service.update_advertisement(
                timber_id=material_id,
                sequence=sequence,
                details=details,
            )

    def preview_wood(self, material_id: str) -> dict[str, Any]:

        with self._operation_lock:
            material_id = self._require_material(material_id)
            return self.publication_service.preview_wood(material_id)

    def preview_advertisement(
        self,
        material_id: str,
        sequence: int,
    ) -> dict[str, Any]:

        with self._operation_lock:
            material_id = self._require_material(material_id)
            return self.publication_service.preview_advertisement(
                material_id,
                sequence,
            )

    # ----------------------------------------------------------
    # Explicit live publication
    # ----------------------------------------------------------

    def _enable_publication(self) -> None:
        """Initialize authentication lazily, only for live actions."""

        if not self.allow_live:
            raise PermissionError(
                "Live CIRCULOOS operations are disabled."
            )

        if self._orion is None:

            config = CirculoosConfig.from_partner_file(
                self.partner_file,
            )

            self._owned_client = CirculoosClient(config)
            self._orion = OrionClient(self._owned_client)

        self.publication_service.orion = self._orion

    def publish_wood(
        self,
        material_id: str,
        *,
        overwrite: bool = False,
    ) -> dict[str, Any]:
        """Publish an explicitly identified, prepared Wood entity."""

        if not isinstance(overwrite, bool):
            raise TypeError("overwrite must be a boolean.")

        with self._operation_lock:

            material_id = self._require_material(material_id)
            self._enable_publication()

            return self.publication_service.publish_wood(
                material_id,
                overwrite=overwrite,
            )

    def publish_advertisement(
        self,
        material_id: str,
        sequence: int,
        *,
        overwrite: bool = False,
    ) -> dict[str, Any]:
        """Publish an explicit advertisement, independent of Wood."""

        if not isinstance(overwrite, bool):
            raise TypeError("overwrite must be a boolean.")

        with self._operation_lock:

            material_id = self._require_material(material_id)
            self._enable_publication()

            return self.publication_service.publish_advertisement(
                material_id,
                sequence,
                overwrite=overwrite,
            )

    # ----------------------------------------------------------
    # Lifecycle
    # ----------------------------------------------------------

    def close(self) -> None:

        with self._lock:
            self._closed = True

        self.stop_following()

        with self._operation_lock:

            if self._owned_client is not None:
                self._owned_client.close()
                self._owned_client = None

    def __enter__(self) -> EWoodXCirculoosComposer:
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.close()
