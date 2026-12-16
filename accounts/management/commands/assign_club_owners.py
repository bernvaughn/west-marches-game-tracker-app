from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import Club, User
from core.catch_up import record_catch_up


class Command(BaseCommand):
    help = "Set the owner on every real club that has none. Dry run unless --apply."

    def add_arguments(self, parser):
        parser.add_argument("--owner", required=True, help="Email of the owner account.")
        parser.add_argument("--apply", action="store_true", help="Write the change.")

    def handle(self, *args, owner, apply, **options):
        user = User.objects.filter(email__iexact=owner.strip()).first()
        if user is None:
            raise CommandError(f"No account uses the email {owner}.")
        clubs = list(
            Club.objects.filter(owner__isnull=True, demo_sandbox__isnull=True).order_by("name")
        )
        if not clubs:
            self.stdout.write("No clubs without an owner.")
            return
        for club in clubs:
            self.stdout.write(f"{club.slug}: {club.name}")
        if not apply:
            self.stdout.write(
                f"Dry run. {len(clubs)} clubs would get owner {user.email}. Run again with --apply."
            )
            return
        with transaction.atomic():
            Club.objects.filter(pk__in=[c.pk for c in clubs], owner__isnull=True).update(owner=user)
            for club in clubs:
                record_catch_up(club, "assign_club_owners")
        self.stdout.write(f"Set owner {user.email} on {len(clubs)} clubs.")
