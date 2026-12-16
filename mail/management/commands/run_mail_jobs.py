"""Management command to run all mail jobs including sending queued emails."""

from django.core.management.base import BaseCommand

from mail.runner import run_mail_cycle


class Command(BaseCommand):
    help = "Run queued email sending and all registered mail jobs once"

    def handle(self, *args, **options):
        run_mail_cycle(stdout=self.stdout, stderr=self.stderr)
        self.stdout.write("Mail jobs completed")
