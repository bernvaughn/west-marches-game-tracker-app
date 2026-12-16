"""Remove every two-factor device of one account so the owner can set up again."""

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django_otp import devices_for_user


class Command(BaseCommand):
    help = "Remove every two-factor device of the account with this email."

    def add_arguments(self, parser):
        parser.add_argument("email")

    def handle(self, *args, **options):
        email = options["email"]
        user = get_user_model().objects.filter(email__iexact=email).first()
        if user is None:
            raise CommandError("No account with that email.")
        devices = list(devices_for_user(user, confirmed=None))
        for device in devices:
            device.delete()
        self.stdout.write(
            f"Removed {len(devices)} two-factor devices for {email}. "
            "They set up an app at their next sign-in."
        )
