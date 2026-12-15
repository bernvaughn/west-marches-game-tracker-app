import importlib
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q
from django.utils import timezone

from sandbox import conf
from sandbox.models import DemoIpClaim, DemoSandbox
from sandbox.purge import purge_sandbox


class Command(BaseCommand):
    help = "Purge ended and expired demo sandboxes, old IP claims and expired sessions."

    def handle(self, *args, **options):
        if not conf.demo_mode():
            raise CommandError("Demo mode is off.")
        now = timezone.now()
        targets = [
            sandbox
            for sandbox in DemoSandbox.objects.filter(
                Q(ended_at__isnull=False) | Q(claimed_at__isnull=False)
            )
            if sandbox.ended_at is not None or sandbox.is_expired(now)
        ]
        purged = rows = failed = 0
        for sandbox in targets:
            try:
                rows += purge_sandbox(sandbox)
                purged += 1
            except Exception as exc:
                failed += 1
                self.stderr.write(f"Could not purge slot {sandbox.slot}: {exc}")
        claims, _ = DemoIpClaim.objects.filter(created_at__lt=now - timedelta(hours=48)).delete()
        engine = importlib.import_module(settings.SESSION_ENGINE)
        engine.SessionStore.clear_expired()
        self.stdout.write(f"Purged {purged} sandboxes, {rows} rows, {claims} IP claims.")
        if failed:
            raise CommandError(f"{failed} sandboxes could not be purged.")
