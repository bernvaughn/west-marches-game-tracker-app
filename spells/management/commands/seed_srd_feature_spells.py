"""Add the SRD 5.2.1 spell grants of species and subclass features to a club.

Dry run by default: nothing is written unless ``--apply`` is given. A slot is one feature with
no option, or one option. The command adds grants only to a slot that has none. It never
changes or removes a grant a club has. It also adds the four land choices of Circle of the
Land Spells when the club lacks them.

A club that already has its catch-up row is skipped, because a re-run would bring back a slot
the club emptied. Use ``--force`` to run it anyway.

Use ``--club <slug>`` for one club or ``--all`` for every club.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import Club
from core.catch_up import record_catch_up
from core.models import ClubCatchUp
from spells.srd_seed import seed_srd_feature_spells

KEY = "srd_feature_spells"


class Command(BaseCommand):
    help = (
        "Add the SRD 5.2.1 spell grants of species and subclass features to a club. "
        "Dry run by default; use --apply to write. Adds grants only to a slot with none. "
        "Skips a club that already has its catch-up row unless --force is given."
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
        parser.add_argument(
            "--force",
            action="store_true",
            help="Run for a club that already has its catch-up row.",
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

        totals = {"added": 0, "kept": 0, "choices": 0, "skipped": 0}
        for club in clubs:
            self.stdout.write(f"Seeding SRD feature spells for club '{club.name}' ({club.slug})")
            if not options["force"] and ClubCatchUp.objects.filter(club=club, key=KEY).exists():
                self.stdout.write("  Skipped: the club already has this catch-up. Use --force.")
                totals["skipped"] += 1
                continue
            if not apply:
                self.stdout.write(self.style.WARNING("DRY RUN - changes will be rolled back"))
            with transaction.atomic():
                report = seed_srd_feature_spells(club, apply=apply)
                if apply:
                    record_catch_up(club, "seed_srd_feature_spells")
            for line in report.lines:
                self.stdout.write(f"  {line}")
            self.stdout.write(self.style.SUCCESS("Done." if apply else "Dry run done."))
            self.stdout.write(f"  Added grants: {report.added}")
            self.stdout.write(f"  Kept slots (club has grants): {report.kept_slots}")
            self.stdout.write(f"  Filled choices: {report.filled_choices}")
            totals["added"] += report.added
            totals["kept"] += report.kept_slots
            totals["choices"] += report.filled_choices

        if options["all"]:
            self.stdout.write("")
            self.stdout.write(self.style.SUCCESS("All clubs done."))
            self.stdout.write(f"  Added grants: {totals['added']}")
            self.stdout.write(f"  Kept slots (club has grants): {totals['kept']}")
            self.stdout.write(f"  Filled choices: {totals['choices']}")
            self.stdout.write(f"  Clubs skipped: {totals['skipped']}")
