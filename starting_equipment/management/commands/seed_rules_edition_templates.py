"""Catch-up command: give existing clubs the 2024 and 2014 starting equipment templates.

Dry run by default: one transaction per club, rolled back unless ``--apply`` is
given. Running it twice changes nothing more.

Use ``--club <slug>`` for one club or ``--all`` for every club.

Per club:
- If "2014 D&D Default" does not exist and "2024 D&D Default" still has the old
  seeded description, rename it to "2014 D&D Default", make it inactive, add a new
  "2024 D&D Default" with the SRD 5.2.1 kits, and copy entries whose class or
  background has no 2024 kit (for example Pugilist) unchanged.
- If both exist, add only the missing 2024 entries. Never change which template
  is active and never overwrite an entry.
- Otherwise skip the club and write nothing.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import Club
from core.catch_up import record_catch_up
from starting_equipment.edition_templates import catch_up_club
from starting_equipment.seeding import StartingEquipmentSeedError


class _DryRun(Exception):
    """Raised to roll back a club's transaction on a dry run."""


class Command(BaseCommand):
    help = (
        "Give existing clubs the '2024 D&D Default' (active) and '2014 D&D Default' "
        "(inactive) starting equipment templates. Dry run by default; use --apply to write."
    )

    def add_arguments(self, parser):
        group = parser.add_mutually_exclusive_group(required=True)
        group.add_argument("--club", type=str, help="Club slug to catch up.")
        group.add_argument("--all", action="store_true", help="Catch up every club.")
        parser.add_argument(
            "--apply",
            action="store_true",
            help="Apply changes (default is a dry run that rolls everything back).",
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

        for club in clubs:
            self.stdout.write(f"Club '{club.name}' ({club.slug})")
            report = None
            try:
                with transaction.atomic():
                    report = catch_up_club(club)
                    if apply:
                        record_catch_up(club, "seed_rules_edition_templates")
                    else:
                        raise _DryRun
            except _DryRun:
                pass
            except StartingEquipmentSeedError as err:
                self.stdout.write(self.style.ERROR(f"  failed: {err}"))
                continue
            self._print_report(report)

        self.stdout.write("")
        if apply:
            self.stdout.write(self.style.SUCCESS("Applied."))
        else:
            self.stdout.write(self.style.WARNING("Dry run, nothing written."))

    def _print_report(self, report):
        if report.status == "skipped":
            self.stdout.write(f"  skipped: {report.reason}")
            return
        s = report.summary
        verb = (
            "renamed to '2014 D&D Default' (inactive) and created '2024 D&D Default'"
            if report.status == "renamed"
            else "added missing 2024 entries"
        )
        self.stdout.write(f"  {report.status}: {verb}")
        if report.status == "renamed":
            state = (
                "active" if report.new_template_active else "inactive (a custom template is active)"
            )
            self.stdout.write(f"  2024 template is {state}")
        self.stdout.write(
            f"  class entries: {s.class_entries_created}, "
            f"background entries: {s.background_entries_created}, "
            f"level coins: {s.level_coins_created}, "
            f"magic entitlements: {s.magic_entitlements_created}"
        )
        if report.copied:
            self.stdout.write(f"  copied unchanged: {', '.join(report.copied)}")
        if report.magic_options_copied:
            self.stdout.write(f"  magic item options copied: {report.magic_options_copied}")
        if report.missing_options:
            self.stdout.write(f"  club lacks options, skipped: {', '.join(report.missing_options)}")
