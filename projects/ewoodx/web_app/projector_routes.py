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

from pathlib import Path

from fastapi import (
    APIRouter,
    HTTPException,
    Query,
    Request,
)

from pydantic import (
    BaseModel,
    Field,
)


router = APIRouter(
    prefix="/api/system/projector",
    tags=["Physical Projector"],
)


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