"""
eWoodX Web Application — Physical Projector Routes.

Application-level control of the existing
projector_entrypoint_stream.py.

The projector composer remains responsible for:
    - Runtime measurement monitoring
    - Stream reception
    - Grasshopper / Design geometry
    - Geometry source selection
    - Homography
    - OpenCV rendering
    - Physical projector window
    - Native runtime controls

This module only manages process startup,
shutdown, configuration, and monitoring.
"""

from __future__ import annotations

import asyncio
import math
import os
import tempfile
import time

from pathlib import Path

from fastapi import (
    APIRouter,
    HTTPException,
    Query,
    Request,
    Response,
)

from pydantic import (
    BaseModel,
    Field,
)


router = APIRouter(
    prefix="/api/system/projector",
    tags=["Physical Projector"],
)

# =============================================================
# Physical Projector Browser Preview
# =============================================================

WEB_PREVIEW_FPS = 5.0

WEB_PREVIEW_MAX_AGE_SECONDS = 3.0


def get_projector_preview_path() -> Path:
    """
    Return the projector preview path belonging to
    this web-server process.

    The existing projector entrypoint receives this
    path through --web-preview-path.

    Separate from the sensing preview file.
    """

    return (
        Path(tempfile.gettempdir())
        / f"ewoodx_projector_preview_{os.getpid()}.jpg"
    )


def get_projector_preview_info(
    request: Request,
) -> dict:
    """
    Inspect projector-preview availability.

    The physical projector process remains
    responsible for producing the image.
    """

    projector = (
        request.app.state.process_manager.get(
            "projector"
        )
    )

    process_running = projector.is_running

    preview_path = (
        get_projector_preview_path()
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

class ProjectorStartRequest(BaseModel):

    fullscreen: bool = False

    enable_streaming: bool = True

    homography_file: str | None = None

    frame_delay_ms: int = Field(
        default=16,
        ge=1,
        le=1000,
    )

    file_poll_interval: float = Field(
        default=0.5,
        gt=0.0,
        le=60.0,
    )

    gh_timeout: float = Field(
        default=0.0,
        ge=0.0,
        le=3600.0,
    )


def build_projector_arguments(
    config: ProjectorStartRequest,
) -> list[str]:

    arguments = [
        "--app-mode",

        (
            "--fullscreen"
            if config.fullscreen
            else "--windowed"
        ),

        (
            "--enable-streaming"
            if config.enable_streaming
            else "--disable-streaming"
        ),

        "--frame-delay-ms",
        str(config.frame_delay_ms),

        "--file-poll-interval",
        str(config.file_poll_interval),

        "--gh-timeout",
        str(config.gh_timeout),
    ]

    if config.homography_file is not None:

        path = config.homography_file.strip()

        if not path:

            raise HTTPException(
                status_code=400,
                detail="Homography path cannot be empty.",
            )

        if not Path(path).is_file():

            raise HTTPException(
                status_code=400,
                detail="Homography file not found.",
            )

        arguments.extend([
            "--homography-file",
            path,
        ])

    return arguments


@router.post("/start")
async def start_projector(
    config: ProjectorStartRequest,
    request: Request,
) -> dict:

    manager = request.app.state.process_manager

    async with request.app.state.operational_lock:

        projector = manager.get("projector")

        if projector.is_running:

            raise HTTPException(
                status_code=409,
                detail="Projector is already running.",
            )

        if not (
            math.isfinite(config.file_poll_interval)
            and math.isfinite(config.gh_timeout)
        ):

            raise HTTPException(
                status_code=400,
                detail="Projector timing must be finite.",
            )

        arguments = build_projector_arguments(
            config
        )

        # -------------------------------------------------
        # Browser preview transport
        # -------------------------------------------------

        preview_path = (
            get_projector_preview_path()
        )

        # Remove a stale preview from any previous run.
        # The running-process check has already passed.

        try:

            preview_path.unlink(
                missing_ok=True
            )

        except OSError as exc:

            raise HTTPException(
                status_code=500,
                detail=(
                    "Cannot initialize projector preview: "
                    f"{exc}"
                ),
            ) from exc

        # Use the preview publisher already provided
        # by projector_entrypoint_stream.py.

        arguments.extend([
            "--web-preview-path",
            str(preview_path),

            "--web-preview-fps",
            str(WEB_PREVIEW_FPS),
        ])

        # The existing projector can operate locally
        # without a Stream Host. Preserve that behavior.
        #
        # For live Design or GH geometry, start the
        # Stream Host first.

        started = await asyncio.to_thread(
            manager.start,
            "projector",
            arguments,
        )

        if not started:

            raise HTTPException(
                status_code=500,
                detail={
                    "message": "Projector failed to launch.",
                    "status": projector.get_status(),
                },
            )

        request.app.state.projector_streaming = (
            config.enable_streaming
        )

        return {
            "started": True,
            "process": projector.get_status(),
            "configuration": config.model_dump(),
        }


@router.post("/stop")
async def stop_projector(
    request: Request,
) -> dict:

    manager = request.app.state.process_manager

    async with request.app.state.operational_lock:

        projector = manager.get("projector")

        if not projector.is_running:

            raise HTTPException(
                status_code=409,
                detail="Projector is not running.",
            )

        stopped = await asyncio.to_thread(
            manager.stop,
            "projector",
        )

        if not stopped:

            raise HTTPException(
                status_code=500,
                detail="Projector shutdown failed.",
            )

        request.app.state.projector_streaming = False

        return {
            "stopped": True,
            "process": projector.get_status(),
        }


@router.get("/status")
async def get_projector_status(
    request: Request,
) -> dict:

    projector = (
        request.app.state.process_manager.get(
            "projector"
        )
    )

    return {
        "process_id": "projector",
        "status": projector.get_status(),
        "streaming_configured": (
            request.app.state.projector_streaming
        ),
    }


@router.get("/output")
async def get_projector_output(
    request: Request,
    limit: int = Query(
        default=100,
        ge=1,
        le=500,
    ),
) -> dict:

    projector = (
        request.app.state.process_manager.get(
            "projector"
        )
    )

    return {
        "process_id": "projector",
        "status": projector.get_status(),
        "output": projector.get_output(limit),
    }

# =============================================================
# Physical Projector Preview Status
# =============================================================

@router.get("/preview/status")
async def get_projector_preview_status(
    request: Request,
) -> dict:
    """
    Return availability of the actual rendered
    projector image.

    Does not start or modify the projector.
    """

    return get_projector_preview_info(
        request
    )

# =============================================================
# Physical Projector Preview Frame
# =============================================================

@router.get("/preview")
async def get_projector_preview(
    request: Request,
) -> Response:
    """
    Return the latest rendered OpenCV projector frame.

    This is the image produced by ProjectorRenderer,
    not an independently rendered browser projection.
    """

    preview_info = (
        get_projector_preview_info(
            request
        )
    )

    if not preview_info["process_running"]:

        raise HTTPException(
            status_code=409,
            detail=(
                "Physical projector is not running."
            ),
        )

    if not preview_info["available"]:

        raise HTTPException(
            status_code=503,
            detail=(
                "Projector preview is not available."
            ),
        )

    preview_path = (
        get_projector_preview_path()
    )

    try:

        # Read the complete JPEG into memory.
        #
        # Do not retain a file handle while the
        # projector subprocess replaces the image.

        image_bytes = await asyncio.to_thread(
            preview_path.read_bytes
        )

    except OSError:

        raise HTTPException(
            status_code=503,
            detail=(
                "Projector preview is temporarily "
                "unavailable."
            ),
        )

    if not image_bytes:

        raise HTTPException(
            status_code=503,
            detail="Projector preview is empty.",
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