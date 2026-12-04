"""Independent eWoodX CIRCULOOS entrypoint.

Example (offline):

    python -m projects.ewoodx.entrypoints.circuloos_entrypoint

Example (explicit workspace and latest entity selection):

    python -m projects.ewoodx.entrypoints.circuloos_entrypoint \
        --workspace-mode existing --workspace-name test_0923 \
        --entry-mode latest --entity-mode latest

Use --allow-live only when the operator intends to publish.
Even in that mode, every publication requires an explicit
operator command and confirmation. No automatic publication
is performed when the latest capture changes.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from framework.workspace import list_workspaces

from projects.ewoodx.config.workspace import (
    EWOODX_REPOSITORY_ROOT,
)
from projects.ewoodx.operations.circuloos_adapter.config import (
    PARTNER_VARIABLES_FILE,
)
from projects.ewoodx.operations.circuloos_adapter.publication_service import (
    DEFAULT_TENANT,
)
from projects.ewoodx.operations.circuloos_adapter.ramp_mapper import RampAdDetails
from projects.ewoodx.operations.circuloos_composer import (
    EWoodXCirculoosComposer,
    get_sensing_entry_manager,
    resolve_entry,
    resolve_workspace,
)


# =============================================================
# ENTRYPOINT CONFIGURATION
# =============================================================

ALLOW_LIVE = False
POLL_INTERVAL = 1.0
INCLUDE_THICKNESS = False
INCLUDE_CONTEXT = False


# =============================================================
# ARGUMENTS
# =============================================================


def parse_arguments(
    argv: list[str] | None = None,
) -> argparse.Namespace:

    parser = argparse.ArgumentParser(
        description=(
            "eWoodX independent CIRCULOOS material publication."
        ),
    )

    parser.add_argument(
        "--workspace-mode",
        choices=("last", "existing"),
        default=None,
    )

    parser.add_argument(
        "--workspace-name",
        default=None,
    )

    parser.add_argument(
        "--entry-mode",
        choices=("latest", "existing"),
        default=None,
    )

    parser.add_argument(
        "--entry-name",
        default=None,
    )

    parser.add_argument(
        "--entity-mode",
        choices=("latest", "existing"),
        default="latest",
    )

    parser.add_argument(
        "--entity-id",
        default=None,
    )

    parser.add_argument(
        "--poll-interval",
        type=float,
        default=POLL_INTERVAL,
    )

    parser.add_argument(
        "--allow-live",
        action=argparse.BooleanOptionalAction,
        default=ALLOW_LIVE,
        help="Allow explicit publication commands, not automatic publication.",
    )

    parser.add_argument(
        "--tenant",
        default=DEFAULT_TENANT,
    )

    parser.add_argument(
        "--partner-file",
        type=Path,
        default=PARTNER_VARIABLES_FILE,
    )

    parser.add_argument(
        "--include-thickness",
        action=argparse.BooleanOptionalAction,
        default=INCLUDE_THICKNESS,
    )

    parser.add_argument(
        "--include-context",
        action=argparse.BooleanOptionalAction,
        default=INCLUDE_CONTEXT,
    )

    args = parser.parse_args(argv)

    for mode_name, value_name in (
        ("workspace_mode", "workspace_name"),
        ("entry_mode", "entry_name"),
        ("entity_mode", "entity_id"),
    ):

        mode = getattr(args, mode_name)
        value = getattr(args, value_name)

        if mode == "existing" and not value:
            parser.error(
                f"--{value_name.replace('_', '-')} is required "
                f"with --{mode_name.replace('_', '-')} existing."
            )

        if value is not None and mode != "existing":
            parser.error(
                f"--{value_name.replace('_', '-')} requires "
                f"--{mode_name.replace('_', '-')} existing."
            )

    if (
        not math.isfinite(args.poll_interval)
        or args.poll_interval <= 0
    ):
        parser.error(
            "--poll-interval must be finite and positive."
        )

    return args


# =============================================================
# INTERACTIVE SCOPE SELECTION
# =============================================================


def _choose_name(
    names: list[str],
    prompt: str,
) -> str:

    if not names:
        raise FileNotFoundError(
            "No existing selections available."
        )

    for index, name in enumerate(names, start=1):
        print(f"[{index}] {name}")

    choice = input(prompt).strip()

    if choice in names:
        return choice

    if choice.isdigit() and 1 <= int(choice) <= len(names):
        return names[int(choice) - 1]

    raise ValueError(
        "Invalid selection."
    )


def _resolve_scope(
    args: argparse.Namespace,
) -> tuple[str, str]:
    """Use existing framework discovery; never create a scope."""

    if args.workspace_mode is None:

        print("\nWorkspace:")
        print("[1] Use last workspace")
        print("[2] Select existing workspace")
        print("[0] Exit")

        choice = input("Select [1]: ").strip() or "1"

        if choice == "0":
            raise SystemExit(0)

        if choice == "1":
            args.workspace_mode = "last"
        elif choice == "2":
            args.workspace_mode = "existing"
            args.workspace_name = _choose_name(
                list_workspaces(
                    project_root=EWOODX_REPOSITORY_ROOT,
                ),
                "Workspace: ",
            )
        else:
            raise ValueError("Invalid workspace selection.")

    workspace = resolve_workspace(
        mode=args.workspace_mode,
        workspace_name=args.workspace_name,
    )

    if args.entry_mode is None:

        print("\nSensing entry:")
        print("[1] Use latest entry")
        print("[2] Select existing entry")
        print("[0] Exit")

        choice = input("Select [1]: ").strip() or "1"

        if choice == "0":
            raise SystemExit(0)

        if choice == "1":
            args.entry_mode = "latest"
        elif choice == "2":
            args.entry_mode = "existing"
            entry_manager = get_sensing_entry_manager(workspace)
            args.entry_name = _choose_name(
                [
                    entry.entry_name
                    for entry in entry_manager.list_entries()
                ],
                "Entry: ",
            )
        else:
            raise ValueError("Invalid entry selection.")

    entry = resolve_entry(
        workspace=workspace,
        mode=args.entry_mode,
        entry_name=args.entry_name,
    )

    # Pin the resolved scope. Following latest captures must
    # not redirect a pending publication to another workspace
    # or entry if their latest pointers change.
    return workspace.workspace_name, entry.entry_name


# =============================================================
# OPERATOR INPUT
# =============================================================


def _print_json(data) -> None:

    print(json.dumps(
        data,
        ensure_ascii=False,
        indent=2,
        default=str,
    ))


def _read_advertisement_details() -> RampAdDetails:
    """Use the existing advertisement data model and validation."""

    path_text = input(
        "Advertisement details JSON file (Enter to input manually): "
    ).strip()

    if path_text:

        details = json.loads(
            Path(path_text).read_text(encoding="utf-8")
        )

        if not isinstance(details, dict):
            raise ValueError(
                "Advertisement details must be a JSON object."
            )

        return RampAdDetails(**details)

    return RampAdDetails(
        title=input("Title: ").strip(),
        description=input("Description: ").strip(),
        material_type_l0=input("Material type L0: ").strip(),
        material_type_l1=input("Material type L1: ").strip(),
        material_to_sell_or_buy=input("Material category: ").strip(),
        available_from=input("Available from (YYYY-MM-DD): ").strip(),
        price=float(input("Price: ").strip()),
        image_url=input("Image URL (optional): ").strip(),
    )


def _selected_capture(status: dict) -> dict | None:

    return next(
        (
            capture
            for capture in status["captures"]
            if capture["entity_id"] == status["selected_entity_id"]
        ),
        None,
    )


def _print_selection(status: dict) -> None:

    print("\n----------------------------------------")
    print("Workspace:", status["workspace_name"])
    print("Entry:", status["entry_name"])
    print("Finalized captures:", len(status["captures"]))
    print("Selection mode:", status["entity_mode"])
    print("Selected capture:", status["selected_entity_id"])
    print("Selected material:", status["selected_material_id"])
    print("Tenant:", status["tenant"])
    print(
        "Publication:",
        "Explicit live commands enabled"
        if status["allow_live"]
        else "OFFLINE",
    )

    capture = _selected_capture(status)

    if capture is not None:

        print("Availability:", capture["availability_status"])
        print("Timber count:", capture["timber_count"])
        print("Measurement written:", capture["measurement_written_at"])

        for timber in capture["materials"]:
            print(
                f"  {timber['material_id']} | "
                f"{timber['length_mm']:.2f} x "
                f"{timber['width_mm']:.2f} mm | "
                f"{timber['quantity_m2']:.6f} m2"
            )

        if capture["legacy_mapping_conflict"]:
            print(
                "[eWoodX] Existing capture-level CIRCULOOS mapping "
                "requires reconciliation before per-timber mapping."
            )

    if status["skipped_entities"]:
        print(
            "Skipped incomplete or invalid captures:",
            len(status["skipped_entities"]),
        )

    if status["last_refresh_error"]:
        print("Last query error:", status["last_refresh_error"])

    print(
        "Latest selection refreshes in memory; Enter refreshes "
        "this display. Publication always uses the displayed material ID."
    )


def _confirm_publication(
    preview: dict,
) -> tuple[bool, bool]:
    """Require a deliberate publication decision for one URN."""

    _print_json(preview)

    overwrite = (
        input("Allow overwrite of an existing remote entity? [y/N]: ")
        .strip().lower() == "y"
    )

    print("Publication target:", preview["urn"])
    print("Tenant:", preview["tenant"])

    if overwrite:
        print("WARNING: Existing remote content may be updated.")

    confirmed = (
        input("Type PUBLISH to confirm: ").strip() == "PUBLISH"
    )

    return confirmed, overwrite


# =============================================================
# INDEPENDENT OPERATOR LOOP
# =============================================================


def run(composer: EWoodXCirculoosComposer) -> None:

    while True:

        # Show a stable selection snapshot. The background query
        # may update the latest selection while input is waiting;
        # every command below uses the displayed material ID.
        status = composer.get_status()
        material_id = status["selected_material_id"]
        capture = _selected_capture(status)

        _print_selection(status)

        print("\n[1] Refresh local entities")
        print("[2] Follow latest finalized capture")
        print("[3] Select existing capture")
        print("[4] Select material in capture")
        print("[5] Inspect local mapping")
        print("[6] Prepare Wood payload")
        print("[7] Preview Wood payload")
        print("[8] Create advertisement")
        print("[9] Update advertisement")
        print("[10] Preview advertisement")
        print("[11] Publish Wood")
        print("[12] Publish advertisement")
        print("[13] Show skipped entities")
        print("[0] Exit")

        choice = input("Select: ").strip()

        try:

            if choice == "0":
                return

            if choice in ("", "1"):
                composer.refresh_selection()
                continue

            if choice == "2":
                composer.set_entity_selection("latest")
                continue

            if choice == "3":
                entity_id = _choose_name(
                    [item["entity_id"] for item in status["captures"]],
                    "Capture: ",
                )
                composer.set_entity_selection("existing", entity_id)
                continue

            if choice == "4":

                if capture is None:
                    raise ValueError("No finalized capture selected.")

                selected = _choose_name(
                    [item["material_id"] for item in capture["materials"]],
                    "Material: ",
                )
                composer.select_material(selected)
                continue

            if choice == "13":
                _print_json(status["skipped_entities"])
                continue

            if choice not in {
                "5", "6", "7", "8", "9", "10", "11", "12",
            }:
                raise ValueError("Invalid selection.")

            if material_id is None:
                raise ValueError("Select an individual material first.")

            print("[eWoodX] Operation target:", material_id)

            if choice == "5":
                _print_json(composer.get_mapping(material_id))

            elif choice == "6":
                _print_json(composer.prepare_wood(material_id))

            elif choice == "7":
                _print_json(composer.preview_wood(material_id))

            elif choice == "8":
                details = _read_advertisement_details()
                _print_json(composer.create_advertisement(
                    material_id,
                    details,
                ))

            elif choice == "9":
                sequence = int(input("Advertisement sequence: "))
                details = _read_advertisement_details()
                _print_json(composer.update_advertisement(
                    material_id,
                    sequence,
                    details,
                ))

            elif choice == "10":
                sequence = int(input("Advertisement sequence: "))
                _print_json(composer.preview_advertisement(
                    material_id,
                    sequence,
                ))

            elif choice == "11":

                if not status["allow_live"]:
                    raise PermissionError(
                        "Live publication is disabled. Start with --allow-live."
                    )

                preview = composer.preview_wood(material_id)
                confirmed, overwrite = _confirm_publication(preview)

                if confirmed:
                    _print_json(composer.publish_wood(
                        material_id,
                        overwrite=overwrite,
                    ))
                else:
                    print("[eWoodX] Publication cancelled.")

            elif choice == "12":

                if not status["allow_live"]:
                    raise PermissionError(
                        "Live publication is disabled. Start with --allow-live."
                    )

                sequence = int(input("Advertisement sequence: "))
                preview = composer.preview_advertisement(
                    material_id,
                    sequence,
                )
                confirmed, overwrite = _confirm_publication(preview)

                if confirmed:
                    _print_json(composer.publish_advertisement(
                        material_id,
                        sequence,
                        overwrite=overwrite,
                    ))
                else:
                    print("[eWoodX] Publication cancelled.")

        except Exception as exc:
            print("[eWoodX] CIRCULOOS operation error:", exc)


# =============================================================
# MAIN
# =============================================================


def main(argv: list[str] | None = None) -> None:

    args = parse_arguments(argv)

    print("\n========================================")
    print("eWoodX CIRCULOOS")
    print("INDEPENDENT PUBLICATION SERVICE")
    print("========================================")

    try:

        workspace_name, entry_name = _resolve_scope(args)

        with EWoodXCirculoosComposer(
            workspace_mode="existing",
            workspace_name=workspace_name,
            entry_mode="existing",
            entry_name=entry_name,
            entity_mode=args.entity_mode,
            entity_id=args.entity_id,
            tenant=args.tenant,
            allow_live=args.allow_live,
            partner_file=args.partner_file,
            include_thickness=args.include_thickness,
            include_context=args.include_context,
        ) as composer:

            composer.start_following(
                poll_interval=args.poll_interval,
            )

            run(composer)

    except (KeyboardInterrupt, EOFError):
        pass

    except Exception as exc:
        print("[eWoodX] CIRCULOOS startup error:", exc)
        raise SystemExit(1) from exc

    print("[eWoodX] CIRCULOOS service stopped.")


if __name__ == "__main__":
    main()
