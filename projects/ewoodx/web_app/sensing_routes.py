"""
eWoodX Web Application — Sensing Process Routes.

Connects FastAPI to the existing sensing entrypoint.

Python remains the source of truth.

This module:
    - Validates sensing startup configuration.
    - Builds existing sensing entrypoint CLI arguments.
    - Starts and stops the sensing subprocess.
    - Reports sensing process output.

It does NOT:
    - Implement camera acquisition.
    - Implement segmentation.
    - Manage workspaces or sensing entries directly.
    - Implement streaming protocols.
    - Create another sensing composer.

Windows is the primary target platform.
"""

from __future__ import annotations

import asyncio
import json
import os
import tempfile
import time

from pathlib import Path
from typing import Literal

from fastapi import (
    APIRouter,
    HTTPException,
    Query,
    Request,
    Response,
)

from pydantic import BaseModel, Field

import math

from framework.workspace import list_workspaces

from projects.ewoodx.config.workspace import (
    EWOODX_REPOSITORY_ROOT,
)

from projects.ewoodx.config.sensing import (
    THICKNESS_PLATES,
    ARDUCAM_CAMERA_HEIGHT_MM,
    ANGETUBE_CAMERA_HEIGHT_MM,
)


router = APIRouter(
    prefix="/api/system/sensing",
    tags=["Sensing Process"],
)

# =============================================================
# Browser preview configuration
# =============================================================

WEB_PREVIEW_FPS = 5.0
WEB_STATUS_MARKER = "[eWoodX][SENSING_STATUS] "
WEB_STATUS_MAX_AGE_SECONDS = 8.0

WEB_PREVIEW_MAX_AGE_SECONDS = 3.0


def get_sensing_preview_path() -> Path:
    """
    Return the preview file used by this web server.

    Each web-server process receives a distinct filename.

    This avoids collisions between separate web-app
    instances running on the same Windows computer.

    The sensing subprocess receives this exact path
    through its existing CLI argument.
    """

    return (
        Path(tempfile.gettempdir())
        / f"ewoodx_web_preview_{os.getpid()}.jpg"
    )


def get_sensing_preview_info(
    request: Request,
) -> dict:
    """
    Inspect the current preview without modifying it.

    A preview is available only when:
        - Sensing is running.
        - The JPEG exists.
        - The JPEG is recent.

    An old file must never be reported as a
    live sensing preview.
    """

    sensing = (
        request.app.state.process_manager.get(
            "sensing"
        )
    )

    process_running = sensing.is_running

    preview_path = (
        get_sensing_preview_path()
    )

    available = False
    age_seconds = None
    size_bytes = 0

    if process_running:

        try:

            stat = preview_path.stat()

            age_seconds = max(
                0.0,
                time.time() - stat.st_mtime,
            )

            size_bytes = stat.st_size

            available = (
                size_bytes > 0
                and age_seconds
                <= WEB_PREVIEW_MAX_AGE_SECONDS
            )

        except OSError:

            pass

    return {
        "enabled": True,
        "process_running": process_running,
        "available": available,
        "age_seconds": age_seconds,
        "size_bytes": size_bytes,
        "max_fps": WEB_PREVIEW_FPS,
    }

# =============================================================
# Startup configuration
# =============================================================

class SensingStartRequest(BaseModel):

    workspace_mode: Literal[
        "last",
        "existing",
        "new",
    ] = "last"

    workspace_name: str | None = None

    entry_mode: Literal[
        "latest",
        "existing",
        "new",
    ] = "latest"

    entry_name: str | None = None

    equipment: Literal[
        "arducam",
        "webcam",
    ] = "webcam"

    segmentation_mode: Literal[
        "single",
        "multi",
    ] = "multi"

    sensing_mode: Literal[
        "continuous",
        "snapshot",
    ] = "continuous"

    enable_handdraw: bool = False
    enable_streaming: bool = True
    enable_preview: bool = True
    enable_synchronization: bool = False
    enable_snapshot_blanking: bool = False

    intrinsic_file: str | None = None

    thickness_plate_values: dict[str, float] | None = None

# =============================================================
# Runtime sensing command models
# =============================================================

class SensingThicknessRequest(BaseModel):
    thickness_mm: float = Field(
        ge=0.0,
        le=10000.0,
    )

# =============================================================
# Configuration validation
# =============================================================

def validate_sensing_configuration(
    config: SensingStartRequest,
) -> None:
    """
    Validate application-level startup requirements.

    The existing sensing entrypoint performs its
    own final validation and workspace resolution.
    """

    workspace_name = (
        config.workspace_name or ""
    ).strip()

    entry_name = (
        config.entry_name or ""
    ).strip()

    if config.workspace_mode in ("existing", "new"):

        if not workspace_name:

            raise HTTPException(
                status_code=400,
                detail=(
                    "Workspace name is required "
                    "for existing/new workspace mode."
                ),
            )

    elif workspace_name:

        raise HTTPException(
            status_code=400,
            detail=(
                "Workspace name requires "
                "existing or new workspace mode."
            ),
        )

    if config.workspace_mode == "new":

        if config.entry_mode != "new":

            raise HTTPException(
                status_code=400,
                detail=(
                    "A new workspace requires "
                    "a new sensing entry."
                ),
            )

    if config.entry_mode == "existing":

        if not entry_name:

            raise HTTPException(
                status_code=400,
                detail=(
                    "Entry name is required "
                    "for existing entry mode."
                ),
            )

    elif entry_name:

        raise HTTPException(
            status_code=400,
            detail=(
                "Entry name is only valid "
                "for existing entry mode."
            ),
        )

    if (
        config.enable_synchronization
        and not config.enable_streaming
    ):

        raise HTTPException(
            status_code=400,
            detail=(
                "Capture synchronization "
                "requires streaming."
            ),
        )

    if config.enable_snapshot_blanking:
        if config.sensing_mode != "snapshot":
            raise HTTPException(
                status_code=400,
                detail="Snapshot blanking requires snapshot mode.",
            )
        if not config.enable_streaming:
            raise HTTPException(
                status_code=400,
                detail="Snapshot blanking requires streaming.",
            )
        if config.enable_synchronization:
            raise HTTPException(
                status_code=400,
                detail="Snapshot blanking and per-frame synchronization are mutually exclusive.",
            )

    # Validate optional thickness plate overrides.

    if config.thickness_plate_values is not None:

        values = config.thickness_plate_values

        if set(values) != set(THICKNESS_PLATES):

            raise HTTPException(
                status_code=400,
                detail=(
                    "Thickness plate values must contain "
                    "all configured plate colors."
                ),
            )

        camera_height_mm = (
            ARDUCAM_CAMERA_HEIGHT_MM
            if config.equipment == "arducam"
            else ANGETUBE_CAMERA_HEIGHT_MM
        )

        for color_name, value in values.items():

            if (
                not math.isfinite(value)
                or value < 0
                or (
                    camera_height_mm > 0
                    and value >= camera_height_mm
                )
            ):

                raise HTTPException(
                    status_code=400,
                    detail=(
                        f"Invalid thickness for "
                        f"{color_name} plate."
                    ),
                )

    # Check existence through the generic framework.
    # Actual workspace resolution remains inside
    # the existing sensing entrypoint.

    if config.workspace_mode == "existing":

        existing_workspaces = list_workspaces(
            project_root=EWOODX_REPOSITORY_ROOT,
        )

        if workspace_name not in existing_workspaces:

            raise HTTPException(
                status_code=404,
                detail=(
                    f"Workspace not found: "
                    f"{workspace_name}"
                ),
            )

    if config.workspace_mode == "new":

        existing_workspaces = list_workspaces(
            project_root=EWOODX_REPOSITORY_ROOT,
        )

        if workspace_name in existing_workspaces:

            raise HTTPException(
                status_code=409,
                detail=(
                    f"Workspace already exists: "
                    f"{workspace_name}"
                ),
            )

    if config.intrinsic_file:

        intrinsic_path = Path(
            config.intrinsic_file
        )

        if not intrinsic_path.is_file():

            raise HTTPException(
                status_code=400,
                detail=(
                    "Intrinsic calibration file "
                    "does not exist."
                ),
            )


# =============================================================
# Build existing CLI arguments
# =============================================================

def build_sensing_arguments(
    config: SensingStartRequest,
) -> list[str]:
    """
    Build arguments for sensing_entrypoint_stream.py.

    No new sensing configuration mechanism is created.
    """

    arguments = [
        "--workspace-mode",
        config.workspace_mode,

        "--entry-mode",
        config.entry_mode,

        "--equipment",
        config.equipment,

        "--segmentation-mode",
        config.segmentation_mode,

        "--sensing-mode",
        config.sensing_mode,
    ]

    if config.workspace_mode in ("existing", "new"):

        arguments.extend([
            "--workspace-name",
            config.workspace_name.strip(),
        ])

    if config.entry_mode == "existing":

        arguments.extend([
            "--entry-name",
            config.entry_name.strip(),
        ])

    boolean_options = [
        (
            "handdraw",
            config.enable_handdraw,
        ),
        (
            "streaming",
            config.enable_streaming,
        ),
        (
            "preview",
            config.enable_preview,
        ),
        (
            "synchronization",
            config.enable_synchronization,
        ),
        (
            "snapshot-blanking",
            config.enable_snapshot_blanking,
        ),
    ]

    for option_name, enabled in boolean_options:

        arguments.append(
            f"--{'enable' if enabled else 'disable'}-{option_name}"
        )

    if config.intrinsic_file:

        arguments.extend([
            "--intrinsic-file",
            config.intrinsic_file,
        ])

    if config.thickness_plate_values is not None:

        arguments.extend([
            "--thickness-plate-values",
            json.dumps(
                config.thickness_plate_values,
                separators=(",", ":"),
            ),
        ])

    return arguments


# =============================================================
# Start sensing
# =============================================================

@router.post("/start")
async def start_sensing(
    config: SensingStartRequest,
    request: Request,
) -> dict:

    manager = request.app.state.process_manager

    sensing = manager.get("sensing")
    host = manager.get("stream_host")

    async with request.app.state.operational_lock:

        if sensing.is_running:

            raise HTTPException(
                status_code=409,
                detail="Sensing is already running.",
            )

        validate_sensing_configuration(config)

        # Existing Host readiness is authoritative.
        if config.enable_streaming:

            if not host.is_ready:

                raise HTTPException(
                    status_code=409,
                    detail=(
                        "Stream Host must be Ready "
                        "before starting streaming sensing."
                    ),
                )

        arguments = build_sensing_arguments(
            config
        )

        # -------------------------------------------------
        # Browser preview
        # -------------------------------------------------

        # Use the preview transport already implemented
        # by sensing_entrypoint_stream.py.
        #
        # This does not change native OpenCV preview behavior.

        preview_path = (
            get_sensing_preview_path()
        )

        # Remove a stale file from any previous run.
        # This is performed only after confirming sensing
        # is not already running.

        try:

            preview_path.unlink(
                missing_ok=True
            )

        except OSError as exc:

            raise HTTPException(
                status_code=500,
                detail=(
                    "Cannot initialize sensing preview: "
                    f"{exc}"
                ),
            ) from exc

        arguments.append("--enable-web-status")

        arguments.extend([
            "--web-preview-path",
            str(preview_path),

            "--web-preview-fps",
            str(WEB_PREVIEW_FPS),
        ])

        # -------------------------------------------------
        # Existing sensing process startup
        # -------------------------------------------------

        started = await asyncio.to_thread(
            manager.start,
            "sensing",
            arguments,
        )

        if not started:

            raise HTTPException(
                status_code=500,
                detail={
                    "message": (
                        "Failed to launch sensing."
                    ),
                    "status": sensing.get_status(),
                },
            )

        request.app.state.sensing_streaming = (
            config.enable_streaming
        )

        return {
            "started": True,
            "process": sensing.get_status(),
            "configuration": config.model_dump(),
        }


# =============================================================
# Stop sensing
# =============================================================

@router.post("/stop")
async def stop_sensing(
    request: Request,
) -> dict:

    manager = request.app.state.process_manager
    sensing = manager.get("sensing")

    async with request.app.state.operational_lock:

        if not sensing.is_running:

            raise HTTPException(
                status_code=409,
                detail="Sensing is not running.",
            )

        stopped = await asyncio.to_thread(
            manager.stop,
            "sensing",
        )

        request.app.state.sensing_streaming = False

        if not stopped:

            raise HTTPException(
                status_code=500,
                detail="Sensing shutdown failed.",
            )

        return {
            "stopped": True,
            "process": sensing.get_status(),
        }


# =============================================================
# Sensing output
# =============================================================

@router.get("/output")
async def get_sensing_output(
    request: Request,
    limit: int = Query(
        default=100,
        ge=1,
        le=500,
    ),
) -> dict:

    sensing = request.app.state.process_manager.get(
        "sensing"
    )

    return {
        "process_id": "sensing",
        "status": sensing.get_status(),
        "output": sensing.get_output(limit),
    }

# =============================================================
# Composer-owned operational status, transported through stdout
# =============================================================

@router.get("/operational-status")
async def get_sensing_operational_status(request: Request) -> dict:
    """Return the latest live composer status without creating another state model."""

    sensing = request.app.state.process_manager.get("sensing")
    process = sensing.get_status()
    if not sensing.is_running:
        return {"available": False, "process": process, "status": None}

    for line in reversed(sensing.get_output(500)):
        # input() prints a prompt without a trailing newline; a status
        # message may therefore share the same stdout line as that prompt.
        marker_index = line.find(WEB_STATUS_MARKER)
        if marker_index < 0:
            continue
        try:
            status = json.loads(line[marker_index + len(WEB_STATUS_MARKER):])
            reported_at = float(status.get("reported_at", 0))
        except (ValueError, TypeError, json.JSONDecodeError):
            continue
        status_age = time.time() - reported_at
        if 0 <= status_age <= WEB_STATUS_MAX_AGE_SECONDS:
            return {
                "available": True,
                "process": process,
                "status": status,
                "status_age_ms": status_age * 1000.0,
            }
        break

    return {"available": False, "process": process, "status": None}


# =============================================================
# Browser Preview Status
# =============================================================

@router.get("/preview/status")
async def get_sensing_preview_status(
    request: Request,
) -> dict:
    """
    Return browser-preview availability.

    No camera or sensing operation is started here.
    """

    return get_sensing_preview_info(
        request
    )

# =============================================================
# Browser Preview Frame
# =============================================================

@router.get("/preview")
async def get_sensing_preview(
    request: Request,
) -> Response:
    """
    Return the most recent annotated sensing frame.

    The image is produced by the existing
    sensing composer and preview publisher.

    This endpoint:
        - Does not acquire camera frames.
        - Does not execute segmentation.
        - Does not modify sensing state.
        - Does not create a sensing composer.
    """

    preview_info = (
        get_sensing_preview_info(
            request
        )
    )

    if not preview_info["process_running"]:

        raise HTTPException(
            status_code=409,
            detail="Sensing is not running.",
        )

    if not preview_info["available"]:

        raise HTTPException(
            status_code=503,
            detail=(
                "Sensing preview is not available."
            ),
        )

    preview_path = (
        get_sensing_preview_path()
    )

    try:

        # Read the JPEG into memory before sending it.
        #
        # This avoids keeping the file open while
        # the sensing subprocess replaces it.

        image_bytes = await asyncio.to_thread(
            preview_path.read_bytes
        )

    except OSError:

        raise HTTPException(
            status_code=503,
            detail=(
                "Sensing preview is temporarily "
                "unavailable."
            ),
        )

    if not image_bytes:

        raise HTTPException(
            status_code=503,
            detail="Sensing preview is empty.",
        )

    return Response(
        content=image_bytes,
        media_type="image/jpeg",
        headers={
            "Cache-Control": (
                "no-store, no-cache, "
                "must-revalidate, max-age=0"
            ),
            "Pragma": "no-cache",
            "X-Content-Type-Options": "nosniff",
        },
    )

# =============================================================
# Thickness plate defaults
# =============================================================

@router.get("/thickness-plate-defaults")
async def get_thickness_plate_defaults() -> dict:
    """
    Expose the configured thickness values only.

    Color detection parameters remain in Python.
    """

    return {
        "thickness_plate_values": {
            color_name: float(plate["thickness_mm"])
            for color_name, plate in THICKNESS_PLATES.items()
        }
    }

# =============================================================
# Runtime Sensing Commands
# =============================================================

async def _send_sensing_command(
    request: Request,
    command: str,
    description: str,
) -> dict:
    """
    Send an existing stdin command to the active
    sensing entrypoint.

    The sensing composer remains responsible for
    command execution and state changes.

    This function confirms command delivery only.
    """

    manager = request.app.state.process_manager

    sensing = manager.get("sensing")

    async with request.app.state.operational_lock:

        if not sensing.is_running:

            raise HTTPException(
                status_code=409,
                detail="Sensing is not running.",
            )

        if sensing.is_stopping:

            raise HTTPException(
                status_code=409,
                detail="Sensing is stopping.",
            )

        if not sensing.is_ready:

            raise HTTPException(
                status_code=409,
                detail=(
                    "Sensing composer is not ready."
                ),
            )

        sent = await asyncio.to_thread(
            sensing.send_input,
            command,
        )

        if not sent:

            raise HTTPException(
                status_code=500,
                detail=(
                    f"Failed to send {description} "
                    "command to sensing."
                ),
            )

        return {
            "accepted": True,
            "command": description,
            "process": sensing.get_status(),
        }


# =============================================================
# Save sensing capture
# =============================================================

@router.post("/command/save")
async def save_sensing_capture(
    request: Request,
) -> dict:
    """
    Request finalization of the current sensing capture.

    The existing sensing composer handles:
        - Capture finalization
        - Entity creation
        - Persistence
        - Runtime state transitions

    No entity logic is implemented here.
    """

    return await _send_sensing_command(
        request=request,
        command="s",
        description="save",
    )


# =============================================================
# Capture snapshot sensing result
# =============================================================

@router.post("/command/capture-snapshot")
async def capture_sensing_snapshot(
    request: Request,
) -> dict:
    """Request a snapshot capture through the existing sensing stdin command.

    The sensing composer performs frame selection, saving, and publication.
    A successful HTTP response confirms delivery, not persistence.
    """

    return await _send_sensing_command(
        request=request,
        command="c",
        description="capture_snapshot",
    )


@router.post("/command/cancel-snapshot")
async def cancel_sensing_snapshot(request: Request) -> dict:
    """Deliver cancellation to Python; completion is reported by operational status."""
    return await _send_sensing_command(
        request=request,
        command="x",
        description="cancel_snapshot",
    )


# =============================================================
# Pause / Resume sensing
# =============================================================

@router.post("/command/pause-toggle")
async def toggle_sensing_pause(
    request: Request,
) -> dict:
    """
    Toggle sensing pause state.

    The existing terminal command 'p' determines
    whether to pause or resume.

    The HTTP response does not claim that the
    resulting pause state has been verified.
    """

    return await _send_sensing_command(
        request=request,
        command="p",
        description="pause_toggle",
    )


# =============================================================
# Set sensing thickness
# =============================================================

@router.post("/command/thickness")
async def set_sensing_thickness(
    config: SensingThicknessRequest,
    request: Request,
) -> dict:
    """
    Set manual timber thickness using the existing
    sensing entrypoint's interactive command format.

    Existing stdin protocol:

        t
        thickness_value

    The sensing composer performs final validation.
    """

    thickness = float(
        config.thickness_mm
    )

    if not math.isfinite(thickness):

        raise HTTPException(
            status_code=400,
            detail="Thickness must be a finite number.",
        )

    # Send both lines in one serialized stdin write.
    # ManagedPythonProcess.send_input() adds the
    # final newline automatically.

    command = f"t\n{thickness}"

    result = await _send_sensing_command(
        request=request,
        command=command,
        description="set_thickness",
    )

    result["requested_thickness_mm"] = thickness

    return result