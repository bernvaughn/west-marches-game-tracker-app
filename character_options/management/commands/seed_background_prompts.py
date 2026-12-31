"""Fill blank prompt lists on a club's default backgrounds."""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import Club
from character_options.background_prompts import BACKGROUND_PROMPTS, prompt_text
from character_options.models import PROMPT_FIELDS, Background
from core.catch_up import record_catch_up

DEFAULT_NAMES = {name.casefold(): name for name in BACKGROUND_PROMPTS}


class Command(BaseCommand):
    help = "Fill blank background prompt lists. Preview changes unless you pass --apply."

    def add_arguments(self, parser):
        group = parser.add_mutually_exclusive_group(required=True)
        group.add_argument("--club", help="Club slug.")
        group.add_argument("--all", action="store_true", help="Include every club.")
        parser.add_argument("--apply", action="store_true", help="Save the prompts.")

    def handle(self, *args, **options):
        clubs = Club.objects.order_by("slug")
        if not options["all"]:
            clubs = clubs.filter(slug=options["club"])
            if not clubs.exists():
                raise CommandError(f"Club with slug '{options['club']}' does not exist.")

        apply = options["apply"]
        if not apply:
            self.stdout.write("DRY RUN - use --apply to save changes.")
        for club in clubs:
            self.stdout.write(f"Background prompts for {club.slug}")
            with transaction.atomic():
                backgrounds = Background.objects.for_club(club)
                if apply:
                    backgrounds = backgrounds.select_for_update()
                for background in backgrounds:
                    self._fill(background, apply)
                if apply:
                    record_catch_up(club, "seed_background_prompts")

    def _fill(self, background, apply):
        name = DEFAULT_NAMES.get(background.name.casefold())
        if name is None:
            self.stdout.write(f"  {background.name}: custom background, skipped")
            return

        changes = {
            column: prompt_text(name, field)
            for field, column in PROMPT_FIELDS.items()
            if not getattr(background, column).strip()
        }
        if changes:
            if apply:
                Background.objects.filter(pk=background.pk).update(**changes)
            verb = "filled" if apply else "would fill"
            status = f"{verb} {', '.join(changes)}"
        else:
            status = "already has prompts"
        self.stdout.write(f"  {background.name}: {status}")
