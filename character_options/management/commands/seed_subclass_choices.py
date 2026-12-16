"""Add the "<Class> Subclass" feature to classes that have no subclass choice.

Dry run by default: nothing is written unless ``--apply`` is given. A class that has
any subclass choice, even a turned-off one, is left alone. A class with an SRD name is
left for ``seed_srd_features``. Safe to run twice.

Use ``--club <slug>`` for one club or ``--all`` for every club.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import Club
from character_options.models import CharacterClass
from character_options.services import ensure_subclass_choice
from character_options.srd_seed import _collect
from core.catch_up import record_catch_up


class _Rollback(Exception):
    pass


class Command(BaseCommand):
    help = (
        "Add the '<Class> Subclass' feature to classes with no subclass choice. "
        "Dry run by default; use --apply to write. Safe to run twice."
    )

    def add_arguments(self, parser):
        group = parser.add_mutually_exclusive_group(required=True)
        group.add_argument("--club", type=str, help="Club slug to fix.")
        group.add_argument("--all", action="store_true", help="Fix every club.")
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

        srd_names = {srd.name.lower() for srd, _ in _collect("CLASSES")}
        total = 0
        for club in clubs:
            self.stdout.write(f"Subclass choices for club '{club.name}' ({club.slug})")
            if not apply:
                self.stdout.write(self.style.WARNING("DRY RUN - changes will be rolled back"))
            try:
                with transaction.atomic():
                    total += self._fix_club(club, srd_names)
                    if not apply:
                        raise _Rollback
                    record_catch_up(club, "seed_subclass_choices")
            except _Rollback:
                pass
        verb = "Added" if apply else "Would add"
        self.stdout.write(self.style.SUCCESS(f"{verb} {total} subclass choice(s)."))

    def _fix_club(self, club, srd_names):
        added = 0
        for klass in CharacterClass.objects.for_club(club).order_by("sort_order", "name"):
            if klass.name.lower() in srd_names:
                self.stdout.write(f"  {klass.name}: left for seed_srd_features")
            elif ensure_subclass_choice(klass) is not None:
                self.stdout.write(f"  {klass.name}: added")
                added += 1
            else:
                self.stdout.write(f"  {klass.name}: already has one")
        return added
