"""
eWoodX Web Application — Independent CIRCULOOS / RAMP routes.

The existing CIRCULOOS Composer remains responsible for entity
selection, measurement validation, mapping and publication.

This module owns only the web session, request validation and
explicit publication confirmation. No sensing or projector process
is started and no mapping is created by a selection refresh.
"""

from __future__ import annotations

from dataclasses import fields, MISSING
import hashlib
import ipaddress
import json
import threading
from typing import Any, Literal
import uuid

from fastapi import APIRouter, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, Field, StrictBool, StrictStr


router = APIRouter(
    prefix="/api/circuloos",
    tags=["CIRCULOOS / RAMP"],
)


# =============================================================
# Request models
# =============================================================

class CirculoosScopeRequest(BaseModel):
    expected_session_id: str | None = None
    workspace_mode: Literal["last", "existing"] = "last"
    workspace_name: str | None = None
    entry_mode: Literal["latest", "existing"] = "latest"
    entry_name: str | None = None
    include_thickness: StrictBool = False
    include_context: StrictBool = False
    tenant: str | None = None
    allow_live: StrictBool = False
    confirm_live: StrictBool = False


class CirculoosSessionRequest(BaseModel):
    session_id: StrictStr


class CirculoosEntityRequest(CirculoosSessionRequest):
    mode: Literal["latest", "existing"]
    entity_id: str | None = None


class CirculoosMaterialRequest(CirculoosSessionRequest):
    material_id: StrictStr


class CirculoosAdvertisementDetails(BaseModel):
    """The operator fields of the existing RampAdDetails model.

    Optional fields are omitted unless explicitly provided, so that
    Python adapter defaults remain authoritative.
    """

    title: StrictStr
    description: StrictStr
    material_type_l0: StrictStr
    material_type_l1: StrictStr
    material_to_sell_or_buy: StrictStr
    available_from: StrictStr
    price: float = Field(ge=0, allow_inf_nan=False, strict=True)
    image_url: StrictStr = ""
    owner_urn: StrictStr | None = None
    production_facility_urn: StrictStr | None = None
    country_code: StrictStr | None = None
    ad_type: StrictStr | None = None
    ad_status: StrictStr | None = None
    physical_form: StrictStr | None = None

    def to_adapter_details(self):
        from projects.ewoodx.operations.circuloos_adapter.ramp_mapper import (
            RampAdDetails,
        )

        # Support the same Pydantic versions as the existing web app.
        values = (
            self.model_dump(exclude_none=True)
            if hasattr(self, "model_dump")
            else self.dict(exclude_none=True)
        )
        return RampAdDetails(**values)


class CirculoosAdvertisementRequest(CirculoosMaterialRequest):
    details: CirculoosAdvertisementDetails
    sequence: int | None = Field(default=None, gt=0, strict=True)


class CirculoosPreviewRequest(CirculoosMaterialRequest):
    kind: Literal["wood", "advertisement"]
    sequence: int | None = Field(default=None, gt=0, strict=True)


class CirculoosPublishRequest(CirculoosPreviewRequest):
    confirm: StrictBool = False
    overwrite: StrictBool = False
    expected_urn: StrictStr
    expected_digest: StrictStr


# =============================================================
# One independent web session per application instance
# =============================================================

class CirculoosWebSession:
    """Serialize web requests independently of the Design Composer.

    The browser refreshes selection only while the CIRCULOOS tab is
    active. No additional polling thread or stream connection is
    needed. A session ID rejects stale actions after a scope change.
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._composer = None
        self._session_id = None

    def _require_session(self, session_id: str):
        if self._composer is None:
            raise HTTPException(409, "Open a CIRCULOOS session first.")
        if self._session_id != session_id:
            raise HTTPException(409, "CIRCULOOS session changed. Refresh the selection.")
        return self._composer

    def _snapshot(self, refresh: bool = False) -> dict[str, Any]:
        if self._composer is None:
            return {
                "session_id": None,
                "selection": None,
                "mapping": None,
                "mapping_error": None,
                "session_options": None,
            }

        selection = (
            self._composer.refresh_selection()
            if refresh
            else self._composer.get_status()
        )
        mapping = None
        mapping_error = None
        material_id = selection.get("selected_material_id")

        if material_id:
            try:
                mapping = self._composer.get_mapping(material_id)
            except (OSError, ValueError, TypeError, RuntimeError) as exc:
                # Preserve the selected capture even if its adapter
                # files are missing, malformed or conflicting.
                mapping_error = str(exc)

        return {
            "session_id": self._session_id,
            "selection": selection,
            "mapping": mapping,
            "mapping_error": mapping_error,
            "session_options": {
                "include_thickness": self._composer.include_thickness,
                "include_context": self._composer.include_context,
            },
        }

    def status(self, refresh: bool = True) -> dict[str, Any]:
        with self._lock:
            return self._snapshot(refresh=refresh)

    def open(self, req: CirculoosScopeRequest) -> dict[str, Any]:
        # Import on demand: merely opening the Design web application
        # must not initialize the adapter or read partner variables.
        from projects.ewoodx.operations.circuloos_composer import (
            EWoodXCirculoosComposer,
        )

        with self._lock:
            if req.expected_session_id != self._session_id:
                raise HTTPException(409, "CIRCULOOS session changed. Refresh before opening a new scope.")
            if req.allow_live and not req.confirm_live:
                raise PermissionError("Explicit live-mode confirmation is required.")
            if req.workspace_mode == "existing" and not req.workspace_name:
                raise ValueError("Select an existing workspace.")
            if req.entry_mode == "existing" and not req.entry_name:
                raise ValueError("Select an existing sensing entry.")

            options = {}
            if req.tenant is not None:
                options["tenant"] = req.tenant

            candidate = EWoodXCirculoosComposer(
                workspace_mode=req.workspace_mode,
                workspace_name=(req.workspace_name if req.workspace_mode == "existing" else None),
                entry_mode=req.entry_mode,
                entry_name=(req.entry_name if req.entry_mode == "existing" else None),
                entity_mode="latest",
                allow_live=req.allow_live,
                include_thickness=req.include_thickness,
                include_context=req.include_context,
                **options,
            )

            # Retain the old session if scope resolution fails.
            previous = self._composer
            if previous is not None:
                try:
                    previous.close()
                except Exception:
                    candidate.close()
                    raise

            self._composer = candidate
            self._session_id = uuid.uuid4().hex
            return self._snapshot()

    def select_entity(self, req: CirculoosEntityRequest) -> dict[str, Any]:
        with self._lock:
            composer = self._require_session(req.session_id)
            composer.set_entity_selection(req.mode, req.entity_id)
            return self._snapshot()

    def select_material(self, req: CirculoosMaterialRequest) -> dict[str, Any]:
        with self._lock:
            composer = self._require_session(req.session_id)
            composer.select_material(req.material_id)
            return self._snapshot()

    def get_mapping(self, req: CirculoosMaterialRequest) -> dict[str, Any] | None:
        """Inspect an explicit material without changing the followed selection."""
        with self._lock:
            composer = self._require_session(req.session_id)
            return composer.get_mapping(req.material_id)

    def prepare_wood(self, req: CirculoosMaterialRequest) -> dict[str, Any]:
        with self._lock:
            composer = self._require_session(req.session_id)
            return composer.prepare_wood(req.material_id)

    def save_advertisement(self, req: CirculoosAdvertisementRequest) -> dict[str, Any]:
        with self._lock:
            composer = self._require_session(req.session_id)
            details = req.details.to_adapter_details()
            if req.sequence is None:
                return composer.create_advertisement(req.material_id, details)
            return composer.update_advertisement(req.material_id, req.sequence, details)

    @staticmethod
    def _preview(composer, req: CirculoosPreviewRequest) -> dict[str, Any]:
        if req.kind == "wood":
            if req.sequence is not None:
                raise ValueError("Wood preview does not use an advertisement sequence.")
            result = composer.preview_wood(req.material_id)
        else:
            if req.sequence is None:
                raise ValueError("Select an advertisement sequence.")
            result = composer.preview_advertisement(req.material_id, req.sequence)

        # The digest binds publication confirmation to the saved payload
        # inspected by the operator, not to an unsaved browser draft.
        payload_bytes = json.dumps(
            result["payload"],
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
        return {
            **result,
            "payload_digest": hashlib.sha256(payload_bytes).hexdigest(),
        }

    def preview(self, req: CirculoosPreviewRequest) -> dict[str, Any]:
        with self._lock:
            composer = self._require_session(req.session_id)
            return self._preview(composer, req)

    def publish(self, req: CirculoosPublishRequest) -> dict[str, Any]:
        with self._lock:
            composer = self._require_session(req.session_id)
            if not req.confirm:
                raise PermissionError("Explicit publication confirmation is required.")
            if not composer.allow_live:
                raise PermissionError("Live CIRCULOOS operations are disabled.")

            preview = self._preview(composer, req)
            if (
                preview["urn"] != req.expected_urn
                or preview["payload_digest"] != req.expected_digest
            ):
                raise HTTPException(409, "Saved payload changed. Preview it again before publishing.")

            if req.kind == "wood":
                return composer.publish_wood(req.material_id, overwrite=req.overwrite)
            return composer.publish_advertisement(
                req.material_id,
                req.sequence,
                overwrite=req.overwrite,
            )

    def close(self, session_id: str | None = None) -> None:
        with self._lock:
            if session_id is not None:
                self._require_session(session_id)
            if self._composer is not None:
                self._composer.close()
            self._composer = None
            self._session_id = None


# =============================================================
# Route helpers
# =============================================================

def _session(request: Request) -> CirculoosWebSession:
    return request.app.state.circuloos_session


def _local_live_request(request: Request) -> None:
    """Live actions are restricted to the local operator computer.

    The workshop web app has no user authentication. Do not expose
    live publication to arbitrary clients if it is bound to the LAN.
    """
    host = request.client.host if request.client else ""
    try:
        local = ipaddress.ip_address(host).is_loopback
    except ValueError:
        local = host == "localhost"
    if not local:
        raise HTTPException(403, "Live publication requires the local operator browser.")


def _response(operation, *args, live: bool = False):
    try:
        return jsonable_encoder(operation(*args))
    except HTTPException:
        raise
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from exc
    except FileExistsError as exc:
        raise HTTPException(409, str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    except (ValueError, TypeError) as exc:
        if not live:
            raise HTTPException(400, str(exc)) from exc
        # Do not expose remote response bodies or authentication data.
        raise HTTPException(400, "Publication validation failed. Check the saved payload and platform configuration.") from exc
    except Exception as exc:
        if live:
            status = getattr(exc, "status_code", None)
            code = f" (HTTP {status})" if isinstance(status, int) else ""
            raise HTTPException(502, f"CIRCULOOS publication failed{code}. Verify remote state before retrying.") from exc
        raise HTTPException(400, str(exc)) from exc


# =============================================================
# Local selection and mapping
# =============================================================

@router.get("/defaults")
def get_circuloos_defaults() -> dict:
    from projects.ewoodx.operations.circuloos_adapter.ramp_mapper import (
        RampAdDetails,
    )
    from projects.ewoodx.operations.circuloos_adapter.publication_service import (
        DEFAULT_TENANT,
    )

    return {
        "advertisement": {
            field.name: field.default
            for field in fields(RampAdDetails)
            if field.default is not MISSING
        },
        "tenant": DEFAULT_TENANT,
    }


@router.get("/status")
def get_circuloos_status(request: Request, refresh: bool = True):
    return _response(_session(request).status, refresh)


@router.post("/session/open")
def open_circuloos_session(req: CirculoosScopeRequest, request: Request):
    if req.allow_live:
        _local_live_request(request)
    return _response(_session(request).open, req)


@router.post("/session/close")
def close_circuloos_session(req: CirculoosSessionRequest, request: Request):
    session = _session(request)
    _response(session.close, req.session_id)
    return _response(session.status, False)


@router.post("/selection/entity")
def select_circuloos_entity(req: CirculoosEntityRequest, request: Request):
    return _response(_session(request).select_entity, req)


@router.post("/selection/material")
def select_circuloos_material(req: CirculoosMaterialRequest, request: Request):
    return _response(_session(request).select_material, req)


@router.post("/mapping")
def get_circuloos_mapping(req: CirculoosMaterialRequest, request: Request):
    return _response(_session(request).get_mapping, req)


@router.post("/wood/prepare")
def prepare_circuloos_wood(req: CirculoosMaterialRequest, request: Request):
    return _response(_session(request).prepare_wood, req)


@router.post("/advertisement/save")
def save_circuloos_advertisement(req: CirculoosAdvertisementRequest, request: Request):
    return _response(_session(request).save_advertisement, req)


@router.post("/preview")
def preview_circuloos_payload(req: CirculoosPreviewRequest, request: Request):
    return _response(_session(request).preview, req)


@router.post("/publish")
def publish_circuloos_payload(req: CirculoosPublishRequest, request: Request):
    _local_live_request(request)
    return _response(_session(request).publish, req, live=True)
