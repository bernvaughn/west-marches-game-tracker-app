"""Add the SRD 5.2.1 spells, with their full text and classes, to a club.

Dry run by default: nothing is written unless ``--apply`` is given. It adds only the spells
the club lacks. On an SRD spell the club did not edit, it fills blank fields and links classes
when the spell has none. It never overwrites a club's value. It lists each edited SRD spell it
kept. Safe to run twice.

Use ``--club <slug>`` for one club or ``--all`` for every club.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import Club
from core.catch_up import record_catch_up
from spells.srd_seed import seed_srd_spells


class Command(BaseCommand):
    help = (
        "Add missing SRD 5.2.1 spells to a club, with their full text and classes. "
        "Dry run by default; use --apply to write. Never overwrites a club's value. "
        "Fills blank fields on unedited SRD spells. Lists the edited SRD spells it kept."
    )

    def add_arguments(self, parser):
        group = parser.add_mutually_exclusive_group(required=True)
        group.add_argument("--club", type=str, help="Club slug to seed.")
        group.add_argument("--all", action="store_true", help="Seed every club.")
        parser.add_argument(
            "--apply",
            action="store_true",
            help="Write the changes (default is a dry run that rolls everything back).",
        )

    def handle(self, *args, **options):
        apply = options["apply"]
        if options["all"]:
            clubs = list(Club.objects.order_by("slug"))
            if not clubs:
                self.stdout.write("No clubs found.")
                return
        else:
            try:
                clubs = [Club.objects.get(slug=options["club"])]
            except Club.DoesNotExist as err:
                raise CommandError(f"Club with slug '{options['club']}' does not exist.") from err

        totals = {"added": 0, "filled": 0, "linked": 0}
        for club in clubs:
            self.stdout.write(f"Seeding SRD spells for club '{club.name}' ({club.slug})")
            if not apply:
                self.stdout.write(self.style.WARNING("DRY RUN - changes will be rolled back"))
            with transaction.atomic():
                report = seed_srd_spells(club, apply=apply)
                if apply:
                    record_catch_up(club, "seed_srd_spells")
            for line in report.lines:
                self.stdout.write(line)
            self.stdout.write(self.style.SUCCESS("Done." if apply else "Dry run done."))
            self.stdout.write(f"  Added spells: {report.added}")
            self.stdout.write(f"  Filled blank fields: {report.filled}")
            self.stdout.write(f"  Linked classes on spells: {report.linked}")
            self.stdout.write(f"  Kept edited SRD spells: {len(report.kept_edited)}")
            for name in report.kept_edited:
                self.stdout.write(f"    {name}")
            self.stdout.write(f"  Skipped (club's own spell): {len(report.skipped)}")
            for name in report.skipped:
                self.stdout.write(f"    {name}")
            totals["added"] += report.added
            totals["filled"] += report.filled
            totals["linked"] += report.linked

        if options["all"]:
            self.stdout.write("")
            self.stdout.write(self.style.SUCCESS("All clubs done."))
            self.stdout.write(f"  Added spells: {totals['added']}")
            self.stdout.write(f"  Filled blank fields: {totals['filled']}")
            self.stdout.write(f"  Linked classes on spells: {totals['linked']}")
