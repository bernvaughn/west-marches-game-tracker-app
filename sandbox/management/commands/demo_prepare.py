import time

from django.core.management.base import BaseCommand, CommandError

from sandbox import conf
from sandbox.models import DemoSandbox
from sandbox.seeding import prepare_spare


class Command(BaseCommand):
    help = "Prepare spare demo sandboxes until the spare pool is full."

    def handle(self, *args, **options):
        if not conf.demo_mode():
            raise CommandError("Demo mode is off.")
        while (
            DemoSandbox.objects.filter(claimed_at__isnull=True, ended_at__isnull=True).count()
            < conf.spare_sandboxes()
        ):
            start = time.monotonic()
            sandbox = prepare_spare()
            if sandbox is None:
                self.stdout.write("No free slot.")
                return
            self.stdout.write(f"Prepared slot {sandbox.slot} in {time.monotonic() - start:.2f} s")
