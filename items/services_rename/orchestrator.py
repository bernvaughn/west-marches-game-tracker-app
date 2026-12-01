"""Orchestrator for the rename service - run_rename entry point."""

from collections.abc import Callable

from django.db import transaction

from accounts.models import Club
from items.services_rename.report import RenameReport
from items.services_rename.steps.diplomats_pack import _update_diplomats_pack_slots
from items.services_rename.steps.merge_step import _merge_step
from items.services_rename.steps.rename_step import _rename_step
from items.services_rename.steps.split_step import _split_map_case_step


def run_rename(
    club: Club, apply: bool = False, log: Callable[[str], None] | None = None
) -> RenameReport:
    """Run the full rename_seeded_items process for a club.

    Args:
        club: The club to process.
        apply: If False, runs in a transaction that is rolled back (dry run).
        log: Optional callback for progress lines.

    Returns:
        RenameReport with all actions taken.
    """
    log = log or (lambda _: None)
    report = RenameReport()

    log(f"Renaming seeded items for club '{club.name}' ({club.slug})")
    if not apply:
        log("DRY RUN - changes will be rolled back")

    with transaction.atomic():
        # Step 1: Rename in place
        log("Step 1: Renaming items in place...")
        renames, left_alone = _rename_step(club, log)
        report.renames.extend(renames)
        report.left_alone.extend(left_alone)

        # Step 2: Merge duplicates
        log("Step 2: Merging duplicate items...")
        merges = _merge_step(club, log)
        report.merges.extend(merges)

        # Step 3: Split map case
        log("Step 3: Splitting map case...")
        splits = _split_map_case_step(club, log)
        report.splits.extend(splits)

        # Step 4: Update Diplomat's Pack slots
        log("Step 4: Updating Diplomat's Pack slots...")
        pack_updates = _update_diplomats_pack_slots(club, log)
        report.left_alone.extend(pack_updates)  # Pack updates reported as left_alone style

        # Check if nothing was done
        if not (report.renames or report.merges or report.splits or report.left_alone):
            report.nothing_to_do = True
            log("Nothing to do.")

        if not apply:
            transaction.set_rollback(True)
            log("Dry run complete - rolled back")

    return report
