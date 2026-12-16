"""Long-running mail worker: one mail cycle per minute until stopped."""

import logging
import signal
import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from mail.runner import run_mail_cycle

logger = logging.getLogger(__name__)


def seconds_to_next_minute(now):
    """Return the seconds from ``now`` (epoch seconds) to the next whole minute."""
    return 60 - (now % 60)


class Command(BaseCommand):
    help = "Run mail cycles once a minute until SIGTERM or SIGINT"

    def add_arguments(self, parser):
        parser.add_argument(
            "--max-cycles",
            type=int,
            default=0,
            help="Stop after this many cycles (0 means run until stopped)",
        )

    def _request_stop(self, signum, frame):
        self._stop = True

    def _sleep_until_next_minute(self):
        deadline = time.time() + seconds_to_next_minute(time.time())
        while not self._stop:
            remaining = deadline - time.time()
            if remaining <= 0:
                break
            time.sleep(min(1.0, remaining))

    def handle(self, *args, **options):
        max_cycles = options["max_cycles"]
        self._stop = False
        old_term = signal.signal(signal.SIGTERM, self._request_stop)
        old_int = signal.signal(signal.SIGINT, self._request_stop)
        self.stdout.write("Mail worker started")
        try:
            cycles = 0
            while True:
                try:
                    run_mail_cycle()
                except Exception:
                    logger.exception("Mail cycle failed")
                close_old_connections()
                cycles += 1
                if self._stop or (max_cycles and cycles >= max_cycles):
                    break
                self._sleep_until_next_minute()
                if self._stop:
                    break
        finally:
            signal.signal(signal.SIGTERM, old_term)
            signal.signal(signal.SIGINT, old_int)
        self.stdout.write("Mail worker stopped")
