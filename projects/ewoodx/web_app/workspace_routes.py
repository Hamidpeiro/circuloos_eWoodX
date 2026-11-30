"""
eWoodX Web Application — Workspace Discovery Routes.

Exposes existing framework workspace and entry information
through the web application's API.

The framework remains responsible for:
    - Workspace discovery
    - Workspace loading
    - Domain management
    - Entry discovery

eWoodX remains responsible for:
    - Sensing domain selection
    - Latest entry naming semantics

This module does not create workspaces, domains, or entries.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from framework.workspace import (
    list_workspaces,
    load_workspace,
    DomainManager,
    EntryManager,
)

from projects.ewoodx.config.workspace import (
    EWOODX_REPOSITORY_ROOT,
    SENSING_DOMAIN,
)

from projects.ewoodx.operations.entry_allocator import (
    EWoodXEntryAllocator,
)


router = APIRouter(
    prefix="/api/system",
    tags=["Workspace Discovery"],
)


# =============================================================
# Workspace discovery
# =============================================================

@router.get("/workspaces")
def get_workspaces() -> dict:
    """
    List existing eWoodX workspaces.

    Resolve the last workspace using the existing
    framework implementation.

    No new workspace is created.
    """

    workspaces = list_workspaces(
        project_root=EWOODX_REPOSITORY_ROOT,
    )

    last_workspace = None

    if workspaces:

        try:

            workspace = load_workspace(
                project_root=EWOODX_REPOSITORY_ROOT,
            )

            if workspace.workspace_name in workspaces:

                last_workspace = (
                    workspace.workspace_name
                )

        except (
            FileNotFoundError,
            OSError,
            ValueError,
            KeyError,
        ):

            last_workspace = None

    return {
        "workspaces": workspaces,
        "last_workspace": last_workspace,
        "total": len(workspaces),
    }


# =============================================================
# Sensing entry discovery
# =============================================================

@router.get(
    "/workspaces/{workspace_name}/sensing-entries"
)
def get_sensing_entries(
    workspace_name: str,
) -> dict:
    """
    List existing sensing entries for one workspace.

    This endpoint never creates a new sensing domain
    or sensing entry.
    """

    # Use the framework's managed-workspace listing
    # to validate the requested workspace name.

    available_workspaces = list_workspaces(
        project_root=EWOODX_REPOSITORY_ROOT,
    )

    if workspace_name not in available_workspaces:

        raise HTTPException(
            status_code=404,
            detail=(
                f"Workspace not found: "
                f"{workspace_name}"
            ),
        )

    try:

        workspace = load_workspace(
            project_root=EWOODX_REPOSITORY_ROOT,
            workspace_name=workspace_name,
        )

        domain_manager = DomainManager(
            workspace=workspace,
        )

        # A workspace may exist without a sensing domain.
        # Do not create the domain during discovery.

        if not domain_manager.exists(
            SENSING_DOMAIN
        ):

            return {
                "workspace_name": workspace.workspace_name,
                "sensing_domain_exists": False,
                "entries": [],
                "latest_entry": None,
                "total": 0,
            }

        sensing_domain = domain_manager.load_domain(
            SENSING_DOMAIN
        )

        entry_manager = EntryManager(
            domain=sensing_domain,
        )

        entries = entry_manager.list_entries()

        # Use the existing project-specific allocator
        # for latest-entry resolution.

        entry_allocator = EWoodXEntryAllocator(
            entry_manager=entry_manager,
        )

        latest_entry = entry_allocator.latest_entry()

        return {
            "workspace_name": workspace.workspace_name,
            "sensing_domain_exists": True,
            "entries": [
                entry.entry_name
                for entry in entries
            ],
            "latest_entry": (
                latest_entry.entry_name
                if latest_entry is not None
                else None
            ),
            "total": len(entries),
        }

    except (
        FileNotFoundError,
        OSError,
        ValueError,
        KeyError,
    ) as exc:

        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc