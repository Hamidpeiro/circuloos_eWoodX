"""Offline regression tests for the independent CIRCULOOS workflow.

Uses the real framework EntityManager and a temporary project
workspace. A fake Orion client exercises publication/readback
without credentials or network requests. No existing workspace
or partner files are accessed or modified.

Run from the repository root:

    python -m projects.ewoodx.operations.circuloos_adapter.tests.test_independent_composer
"""

from __future__ import annotations

from copy import deepcopy
import gc
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import requests

REPOSITORY_ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(REPOSITORY_ROOT))

from framework.workspace import (
    DomainManager,
    EntityManager,
    EntryManager,
    init_workspace,
)

from projects.ewoodx.config.entity import (
    TIMBER_ENTITY_INDEX,
    TIMBER_ENTITY_TYPE,
)
from projects.ewoodx.config.workspace import (
    EWOODX_WORKSPACE_LAYOUT,
    SENSING_DOMAIN,
)
from projects.ewoodx.entrypoints.circuloos_entrypoint import (
    parse_arguments,
    run,
)
from projects.ewoodx.operations.circuloos_adapter.client import (
    CirculoosHTTPError,
)
from projects.ewoodx.operations.circuloos_adapter.entity_registry import (
    CirculoosEntityRegistry,
    REGISTRY_FILE,
)
from projects.ewoodx.operations.circuloos_adapter.mapping_service import (
    CirculoosMappingService,
)
from projects.ewoodx.operations.circuloos_adapter.orion import OrionClient
from projects.ewoodx.operations.circuloos_adapter.publication_service import (
    CirculoosPublicationService,
)
from projects.ewoodx.operations.circuloos_adapter.ramp_mapper import RampAdDetails
from projects.ewoodx.operations.circuloos_adapter.urn_generator import (
    CirculoosURNGenerator,
)
from projects.ewoodx.operations.circuloos_composer import (
    EWoodXCirculoosComposer,
)


# =============================================================
# Test data
# =============================================================

LEGACY_ID = "T-0001-WAR"
SINGLE_ID = "T-0002-WAR"
MULTI_ID = "T-0003-WAR"
FIRST = f"{MULTI_ID}-001"
SECOND = f"{MULTI_ID}-002"
OTHER_ENTRY_ID = "T-0004-WAR"
INCOMPLETE_ID = "T-0005-WAR"
NEW_ID = "T-0006-WAR"


def _measurement(timber_id, length=500, width=200, area=90000):

    return {
        "timber_id": timber_id,
        "length_mm": length,
        "width_mm": width,
        "surface_area_mm2": area,
        "timber_thickness_mm": 19.0,
        "color_hex": "#AABBCC",
    }


def _capture(capture_id, timbers):

    return {
        "capture_id": capture_id,
        "segmentation_mode": "multi" if len(timbers) > 1 else "single",
        "timber_count": len(timbers),
        "timbers": timbers,
    }


def _details(title="Offline test"):

    return RampAdDetails(
        title=title,
        description="Offline reclaimed timber test.",
        material_type_l0="TEST-L0",
        material_type_l1="TEST-L1",
        material_to_sell_or_buy="TEST-MATERIAL",
        available_from="2026-12-01",
        price=0.0,
    )


class FakeOrionClient(OrionClient):
    """In-memory Orion test double; no transport is initialized."""

    def __init__(self):
        self.entities = {}
        self.upserts = []
        self.reads = []

    def get_entity(self, entity_id, *, tenant, context=None):
        self.reads.append((tenant, entity_id))
        key = (tenant, entity_id)
        if key not in self.entities:
            response = requests.Response()
            response.status_code = 404
            response._content = b"not found"
            raise CirculoosHTTPError(response)
        return deepcopy(self.entities[key])

    def upsert_entities(self, entities, *, tenant, context=None):
        for entity in entities:
            self.entities[(tenant, entity["id"])] = deepcopy(entity)
            self.upserts.append((tenant, entity["id"]))


class IndependentComposerTests(unittest.TestCase):

    def setUp(self):

        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        # The existing framework's SQLite connection context
        # manager commits/rolls back but does not close the handle.
        # Collect released handles before deleting test files on Windows.
        self.addCleanup(gc.collect)
        self.project_root = Path(self.temporary.name)

        self.workspace = init_workspace(
            project_root=self.project_root,
            workspace_name="test_workspace",
            layout=EWOODX_WORKSPACE_LAYOUT,
        )

        domain = DomainManager(
            workspace=self.workspace,
        ).ensure_domain(SENSING_DOMAIN)

        self.entry_manager = EntryManager(domain=domain)
        self.entry = self.entry_manager.ensure_entry("day_1_20261201")
        self.other_entry = self.entry_manager.ensure_entry("day_2_20261202")

        self.manager = EntityManager(
            workspace=self.workspace,
            entry=self.entry,
            index_schema=TIMBER_ENTITY_INDEX,
        )

        self.other_manager = EntityManager(
            workspace=self.workspace,
            entry=self.other_entry,
            index_schema=TIMBER_ENTITY_INDEX,
        )

        self._clock = time.time_ns() - 10_000_000_000

        self.legacy = self._save(
            LEGACY_ID,
            _measurement(LEGACY_ID),
        )

        self.single = self._save(
            SINGLE_ID,
            _capture(SINGLE_ID, [_measurement(1)]),
        )

        self.multi = self._save(
            MULTI_ID,
            _capture(MULTI_ID, [
                _measurement(2, 700, 300, 180000),
                _measurement(1, 500, 200, 90000),
            ]),
        )

        self._save(
            OTHER_ENTRY_ID,
            _capture(OTHER_ENTRY_ID, [_measurement(1)]),
            manager=self.other_manager,
        )

        self.incomplete = self.manager.create_entity(
            entity_id=INCOMPLETE_ID,
            entity_type=TIMBER_ENTITY_TYPE,
        )

    def _save(self, capture_id, data, manager=None):

        manager = manager or self.manager

        entity = manager.create_entity(
            entity_id=capture_id,
            entity_type=TIMBER_ENTITY_TYPE,
        )

        self._finish(entity, data)

        return entity

    def _finish(self, entity, data):

        # The composer checks completion artifacts, not image
        # contents. These fixtures never enter the sensing path.
        for name in ("image.jpg", "mask.png", "overlay.jpg"):
            (entity.root / name).write_bytes(b"offline artifact")

        path = entity.root / "measurements.json"
        temporary = path.with_suffix(".json.tmp")
        temporary.write_text(json.dumps(data), encoding="utf-8")
        temporary.replace(path)

        self._clock += 1_000_000
        os.utime(path, ns=(self._clock, self._clock))

    def _composer(self, **kwargs):

        composer = EWoodXCirculoosComposer(
            workspace_mode="existing",
            workspace_name=self.workspace.workspace_name,
            entry_mode="existing",
            entry_name=self.entry.entry_name,
            project_root=self.project_root,
            **kwargs,
        )
        self.addCleanup(composer.close)
        return composer

    # ----------------------------------------------------------
    # Identity and legacy compatibility
    # ----------------------------------------------------------

    def test_legacy_and_single_preserve_original_identity(self):

        service = CirculoosMappingService(self.manager)
        generator = CirculoosURNGenerator()

        for capture_id, entity in (
            (LEGACY_ID, self.legacy),
            (SINGLE_ID, self.single),
        ):
            self.assertEqual(service.list_material_ids(capture_id), [capture_id])
            original = (entity.root / "measurements.json").read_bytes()
            first = service.prepare_wood(capture_id)
            second = service.prepare_wood(capture_id)
            self.assertEqual(first, second)
            self.assertEqual(first["wood_urn"], generator.wood_urn(capture_id))
            self.assertEqual(first["payload_path"], entity.root / "circuloos_wood.json")
            self.assertTrue((entity.root / REGISTRY_FILE).is_file())
            self.assertEqual((entity.root / "measurements.json").read_bytes(), original)
            self.assertFalse((entity.root / "circuloos_materials").exists())

        self.assertEqual(
            generator.wood_urn(LEGACY_ID),
            "urn:ngsi-ld:wood:ewoodx-T-0001-WAR",
        )
        self.assertEqual(
            generator.advertisement_urn(LEGACY_ID, 1),
            "urn:ngsi-ld:others:ewoodx-T-0001-WAR-AD-001",
        )

    def test_multi_material_mapping_and_advertisement_isolation(self):

        service = CirculoosMappingService(
            self.manager,
            include_thickness=True,
        )
        publication = CirculoosPublicationService(
            self.manager,
            registry=service.registry,
        )

        original = (self.multi.root / "measurements.json").read_bytes()
        before = self.manager.list_entities()
        self.assertEqual(service.list_material_ids(MULTI_ID), [FIRST, SECOND])
        self.assertFalse((self.multi.root / "circuloos_materials").exists())

        for key, index, quantity in ((FIRST, 1, 0.09), (SECOND, 2, 0.18)):
            prepared = service.prepare_wood(key)
            expected_root = self.multi.root / "circuloos_materials" / f"{index:03d}"
            self.assertEqual(prepared["payload_path"], expected_root / "circuloos_wood.json")
            wood = publication.preview_wood(key)
            self.assertEqual(wood["urn"], f"urn:ngsi-ld:wood:ewoodx-{key}")
            self.assertAlmostEqual(wood["payload"][0]["quantity"]["value"], quantity)
            self.assertEqual(wood["payload"][0]["quantity"]["unitCode"], "MTK")
            self.assertEqual(wood["payload"][0]["thickness"]["value"], 19.0)
            ad = service.create_advertisement(key, _details())
            self.assertEqual(ad["sequence"], 1)
            self.assertEqual(ad["advertisement_urn"], f"urn:ngsi-ld:others:ewoodx-{key}-AD-001")
            preview = publication.preview_advertisement(key, 1)
            self.assertEqual(preview["wood_urn"], wood["urn"])
            self.assertEqual(preview["payload"][0]["refMaterial"]["object"], wood["urn"])
            self.assertAlmostEqual(preview["payload"][0]["materialQuantity"]["value"], quantity)
            updated = service.update_advertisement(key, 1, _details("Updated"))
            self.assertEqual(updated["advertisement_urn"], ad["advertisement_urn"])
            self.assertEqual(service.get_mapping(key)["advertisements"][0]["sequence"], 1)

        self.assertEqual(service.create_advertisement(FIRST, _details())["sequence"], 2)
        self.assertEqual(len(service.get_mapping(SECOND)["advertisements"]), 1)
        self.assertEqual(self.manager.list_entities(), before)
        self.assertEqual((self.multi.root / "measurements.json").read_bytes(), original)
        self.assertFalse((self.multi.root / REGISTRY_FILE).exists())

    def test_invalid_material_identifiers_do_not_allocate(self):

        service = CirculoosMappingService(self.manager)
        generator = CirculoosURNGenerator()

        for invalid in (f"{MULTI_ID}-000", f"{MULTI_ID}-0001", f"{MULTI_ID}-XYZ"):
            with self.assertRaises(ValueError):
                generator.validate_material_id(invalid)

        with self.assertRaises(ValueError):
            generator.validate_timber_id(FIRST)
        with self.assertRaises(ValueError):
            service.prepare_wood(MULTI_ID)
        with self.assertRaises(ValueError):
            service.prepare_wood(f"{MULTI_ID}-003")
        with self.assertRaises(ValueError):
            service.prepare_wood(f"{SINGLE_ID}-001")
        self.assertFalse((self.multi.root / "circuloos_materials").exists())
        self.assertFalse((self.multi.root / REGISTRY_FILE).exists())
        self.assertFalse((self.single.root / REGISTRY_FILE).exists())

    def test_invalid_capture_records_are_rejected(self):

        service = CirculoosMappingService(self.manager)
        cases = [
            {**_capture(MULTI_ID, [_measurement(1), _measurement(2)]), "timber_count": 1},
            _capture(MULTI_ID, [_measurement(1), _measurement(1)]),
            _capture(MULTI_ID, [_measurement(True)]),
            _capture(MULTI_ID, [_measurement(1, area=0)]),
            _capture("T-9999-XYZ", [_measurement(1)]),
            {"capture_id": MULTI_ID, "timber_count": 2},
        ]
        for payload in cases:
            (self.multi.root / "measurements.json").write_text(json.dumps(payload), encoding="utf-8")
            with self.assertRaises(ValueError):
                service.prepare_wood(FIRST)
        self.assertFalse((self.multi.root / REGISTRY_FILE).exists())
        self.assertFalse((self.multi.root / "circuloos_materials").exists())

    def test_ambiguous_previous_capture_mapping_is_not_replaced(self):

        registry = CirculoosEntityRegistry(self.manager)
        path = self.multi.root / "measurements.json"
        original = path.read_bytes()
        path.unlink()
        registry.ensure(MULTI_ID)  # Simulate a pre-existing capture-level registry.
        old_registry = (self.multi.root / REGISTRY_FILE).read_bytes()
        path.write_bytes(original)

        composer = self._composer()
        capture = next(c for c in composer.get_status()["captures"] if c["entity_id"] == MULTI_ID)
        self.assertTrue(capture["legacy_mapping_conflict"])
        with self.assertRaises(ValueError):
            composer.prepare_wood(FIRST)
        self.assertEqual((self.multi.root / REGISTRY_FILE).read_bytes(), old_registry)
        self.assertFalse((self.multi.root / "circuloos_materials").exists())

    # ----------------------------------------------------------
    # Scope and latest selection
    # ----------------------------------------------------------

    def test_query_is_entry_scoped_and_skips_partial_capture(self):

        composer = self._composer()
        status = composer.get_status()
        self.assertEqual(
            [item["entity_id"] for item in status["captures"]],
            [MULTI_ID, SINGLE_ID, LEGACY_ID],
        )
        self.assertEqual(status["selected_entity_id"], MULTI_ID)
        self.assertIsNone(status["selected_material_id"])
        self.assertEqual(status["skipped_entities"][0]["entity_id"], INCOMPLETE_ID)
        self.assertIsNone(composer.get_mapping(FIRST))
        self.assertFalse((self.multi.root / "circuloos_materials").exists())
        with self.assertRaises(ValueError):
            composer.prepare_wood(OTHER_ENTRY_ID)
        with self.assertRaises(ValueError):
            composer.prepare_wood(INCOMPLETE_ID)
        with self.assertRaises(FileNotFoundError):
            composer.set_entity_selection("existing", OTHER_ENTRY_ID)

    def test_follow_latest_and_pin_explicit_material_operation(self):

        composer = self._composer()
        composer.select_material(FIRST)
        composer.start_following(poll_interval=0.02)

        self._finish(
            self.incomplete,
            _capture(INCOMPLETE_ID, [_measurement(1, area=110000)]),
        )

        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:
            if composer.get_status()["selected_entity_id"] == INCOMPLETE_ID:
                break
            time.sleep(0.02)

        self.assertEqual(composer.get_status()["selected_material_id"], INCOMPLETE_ID)
        self.assertFalse((self.incomplete.root / REGISTRY_FILE).exists())
        self.assertFalse((self.multi.root / "circuloos_materials").exists())
        # The operator's older, explicit target is still safe.
        self.assertEqual(composer.prepare_wood(FIRST)["wood_urn"], f"urn:ngsi-ld:wood:ewoodx-{FIRST}")
        self.assertFalse((self.incomplete.root / REGISTRY_FILE).exists())

        composer.set_entity_selection("existing", LEGACY_ID)
        self._save(NEW_ID, _capture(NEW_ID, [_measurement(1)]))
        composer.refresh_selection()
        self.assertEqual(composer.get_status()["selected_entity_id"], LEGACY_ID)
        self.assertEqual(composer.get_status()["selected_material_id"], LEGACY_ID)
        composer.set_entity_selection("latest")
        self.assertEqual(composer.get_status()["selected_material_id"], NEW_ID)
        composer.stop_following()
        self.assertFalse(composer.get_status()["following"])

    def test_latest_uses_completed_measurement_write_time(self):

        composer = self._composer()
        self._finish(self.legacy, _measurement(LEGACY_ID))
        self.assertEqual(composer.refresh_selection()["selected_entity_id"], LEGACY_ID)

    def test_missing_database_does_not_create_new_index(self):

        empty = init_workspace(
            project_root=self.project_root,
            workspace_name="empty_workspace",
            layout=EWOODX_WORKSPACE_LAYOUT,
        )
        domain = DomainManager(workspace=empty).ensure_domain(SENSING_DOMAIN)
        entry = EntryManager(domain=domain).ensure_entry("day_1_20261201")
        database = empty.root / "index" / "entities.db"
        self.assertFalse(database.exists())
        with EWoodXCirculoosComposer(
            workspace_mode="existing",
            workspace_name=empty.workspace_name,
            project_root=self.project_root,
        ) as composer:
            self.assertIsNone(composer.get_status()["selected_entity_id"])
            self.assertFalse(database.exists())
            manager = EntityManager(workspace=empty, entry=entry, index_schema=TIMBER_ENTITY_INDEX)
            self._save(LEGACY_ID, _capture(LEGACY_ID, [_measurement(1)]), manager=manager)
            self.assertEqual(composer.refresh_selection()["selected_material_id"], LEGACY_ID)

    def test_current_capture_requires_mask_legacy_mask_optional(self):

        (self.multi.root / "mask.png").unlink()
        (self.legacy.root / "mask.png").unlink()
        composer = self._composer()
        status = composer.get_status()
        self.assertEqual(status["selected_entity_id"], SINGLE_ID)
        self.assertEqual(
            [item["entity_id"] for item in status["captures"]],
            [SINGLE_ID, LEGACY_ID],
        )

    # ----------------------------------------------------------
    # Publication decisions
    # ----------------------------------------------------------

    def test_offline_preview_and_publication_gate(self):

        orion = FakeOrionClient()
        composer = self._composer(orion=orion)
        composer.prepare_wood(FIRST)
        composer.create_advertisement(FIRST, _details())
        registry_path = composer.registry.registry_path(FIRST)
        before = registry_path.read_bytes()
        composer.preview_wood(FIRST)
        composer.preview_advertisement(FIRST, 1)
        with self.assertRaises(PermissionError):
            composer.publish_wood(FIRST)
        with self.assertRaises(PermissionError):
            composer.publish_advertisement(FIRST, 1)
        self.assertEqual(orion.upserts, [])
        self.assertEqual(orion.reads, [])
        self.assertEqual(registry_path.read_bytes(), before)
        self.assertIsNone(composer._owned_client)

    def test_explicit_live_commands_fake_orion(self):

        orion = FakeOrionClient()
        composer = self._composer(orion=orion, allow_live=True)
        composer.prepare_wood(FIRST)
        composer.create_advertisement(FIRST, _details())
        composer.prepare_wood(SECOND)
        composer.refresh_selection()
        self.assertEqual(orion.upserts, [])
        self.assertEqual(orion.reads, [])

        with self.assertRaises(FileNotFoundError):
            composer.publish_advertisement(FIRST, 1)
        self.assertEqual(orion.upserts, [])

        result = composer.publish_wood(FIRST)
        self.assertTrue(result["verified"])
        self.assertEqual(composer.get_mapping(FIRST)["wood"]["status"], "published")
        self.assertEqual(composer.get_mapping(SECOND)["wood"]["status"], "local_only")
        with self.assertRaises(FileExistsError):
            composer.publish_wood(FIRST)
        self.assertEqual(len(orion.upserts), 1)
        self.assertTrue(composer.publish_wood(FIRST, overwrite=True)["verified"])
        self.assertTrue(composer.publish_advertisement(FIRST, 1)["verified"])
        self.assertEqual(composer.get_mapping(FIRST)["advertisements"][0]["status"], "published")
        self.assertEqual(len(orion.upserts), 3)

    def test_cli_flags_and_cancelled_publication(self):

        args = parse_arguments([
            "--workspace-mode", "last", "--entry-mode", "latest",
            "--entity-mode", "latest", "--poll-interval", "0.5",
        ])
        self.assertFalse(args.allow_live)
        self.assertEqual(args.poll_interval, 0.5)

        orion = FakeOrionClient()
        composer = self._composer(orion=orion, allow_live=True)
        composer.select_material(FIRST)
        composer.prepare_wood(FIRST)

        # Choose publish; decline overwrite and confirmation.
        with patch("builtins.input", side_effect=["11", "", "", "0"]):
            with patch("builtins.print"):
                run(composer)

        self.assertEqual(orion.upserts, [])
        self.assertEqual(orion.reads, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
