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

from pathlib import Path
from typing import Literal

from fastapi import (
    APIRouter,
    HTTPException,
    Query,
    Request,
)

from pydantic import BaseModel, Field

import math

from framework.workspace import list_workspaces

from projects.ewoodx.config.workspace import (
    EWOODX_REPOSITORY_ROOT,
)


router = APIRouter(
    prefix="/api/system/sensing",
    tags=["Sensing Process"],
)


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

    enable_handdraw: bool = False
    enable_streaming: bool = True
    enable_preview: bool = True
    enable_synchronization: bool = False

    intrinsic_file: str | None = None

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

        arguments = build_sensing_arguments(config)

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