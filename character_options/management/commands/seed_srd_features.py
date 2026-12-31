"""Add SRD 5.2.1 and SRD 5.1 (2014) features, subclasses and feats to a club's options.

The 2014 rows are used only under 2014 rules.

Dry run by default: nothing is written unless ``--apply`` is given. It matches
the club's classes, species and backgrounds by name (ignoring case) and only
adds what is missing. It never changes an existing entry, except to fill blank uses,
recharge and level tables, and blank effects, on SRD rows that the club did not edit.
It lists each edited SRD row it kept. A renamed SRD subclass, feature or feat, or a subclass
moved to the other edition, counts as kept: the seed adds no second copy.
It never creates a class or background.
It creates a species only from a short catch-up list (Goliath).
It fills a blank hit die on SRD classes. Safe to run twice.

Use ``--club <slug>`` for one club or ``--all`` for every club.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import Club
from character_options.srd_seed import seed_srd_features
from core.catch_up import record_catch_up


class Command(BaseCommand):
    help = (
        "Add missing SRD 5.2.1 and SRD 5.1 (2014) features, subclasses and feats to a club. "
        "2014 rows are used only under 2014 rules. "
        "Dry run by default; use --apply to write. Never changes an existing entry, "
        "except to fill blank uses, recharge and level tables, and blank effects, "
        "on unedited SRD rows. "
        "Lists the edited SRD rows it kept, including renamed or moved ones, and adds no copy. "
        "Fills a blank hit die on SRD classes. "
        "Creates a missing Goliath species."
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

        totals = {"features": 0, "options": 0, "subclasses": 0, "feats": 0}
        total_created_species = 0
        total_skipped = 0
        total_filled = 0
        total_marked_options = 0
        total_filled_effects = 0
        total_filled_hit_dice = 0
        total_filled_speeds = 0
        total_filled_sizes = 0
        total_filled_appearance = 0
        total_kept_edited = 0
        for club in clubs:
            self.stdout.write(f"Seeding SRD features for club '{club.name}' ({club.slug})")
            if not apply:
                self.stdout.write(self.style.WARNING("DRY RUN - changes will be rolled back"))
            with transaction.atomic():
                report = seed_srd_features(club, apply=apply)
                if apply:
                    record_catch_up(club, "seed_srd_features")
            for line in report.lines:
                self.stdout.write(line)
            self.stdout.write(self.style.SUCCESS("Done." if apply else "Dry run done."))
            for kind, count in report.added.items():
                self.stdout.write(f"  Added {kind}: {count}")
                totals[kind] += count
            self.stdout.write(f"  Filled numbers: {report.filled}")
            total_filled += report.filled
            self.stdout.write(f"  Filled effects: {report.filled_effects}")
            total_filled_effects += report.filled_effects
            self.stdout.write(f"  Marked SRD options: {report.marked_options}")
            total_marked_options += report.marked_options
            self.stdout.write(f"  Filled hit dice: {report.filled_hit_dice}")
            total_filled_hit_dice += report.filled_hit_dice
            self.stdout.write(f"  Filled speeds: {report.filled_speeds}")
            total_filled_speeds += report.filled_speeds
            self.stdout.write(f"  Filled sizes: {report.filled_sizes}")
            total_filled_sizes += report.filled_sizes
            self.stdout.write(f"  Filled usual height and weight: {report.filled_appearance}")
            total_filled_appearance += report.filled_appearance
            if report.created_species:
                names = ", ".join(report.created_species)
                self.stdout.write(f"  Created species: {len(report.created_species)} ({names})")
                total_created_species += len(report.created_species)
            self.stdout.write(f"  Kept edited SRD rows: {len(report.kept_edited)}")
            for label in report.kept_edited:
                self.stdout.write(f"    {label}")
            total_kept_edited += len(report.kept_edited)
            self.stdout.write(f"  Skipped (already there): {report.skipped}")
            total_skipped += report.skipped
            self.stdout.write(f"  No matching option: {len(report.no_match)}")
            for name in report.no_match:
                self.stdout.write(f"    {name}")
            if report.conflicts:
                self.stdout.write(f"  Conflicts: {len(report.conflicts)}")
                for conflict in report.conflicts:
                    self.stdout.write(f"    {conflict}")

        if options["all"]:
            self.stdout.write("")
            self.stdout.write(self.style.SUCCESS("All clubs done."))
            for kind, count in totals.items():
                self.stdout.write(f"  Added {kind}: {count}")
            self.stdout.write(f"  Filled numbers: {total_filled}")
            self.stdout.write(f"  Filled effects: {total_filled_effects}")
            self.stdout.write(f"  Marked SRD options: {total_marked_options}")
            self.stdout.write(f"  Filled hit dice: {total_filled_hit_dice}")
            self.stdout.write(f"  Filled speeds: {total_filled_speeds}")
            self.stdout.write(f"  Filled sizes: {total_filled_sizes}")
            self.stdout.write(f"  Filled usual height and weight: {total_filled_appearance}")
            self.stdout.write(f"  Created species: {total_created_species}")
            self.stdout.write(f"  Kept edited SRD rows: {total_kept_edited}")
            self.stdout.write(f"  Skipped (already there): {total_skipped}")
