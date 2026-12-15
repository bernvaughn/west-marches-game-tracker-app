"""Demo knobs, read from settings at call time so tests can override them."""

from django.conf import settings

MAX_SLOTS = 10


def demo_mode():
    return bool(getattr(settings, "DEMO_MODE", False))


def max_sandboxes():
    return min(settings.DEMO_MAX_SANDBOXES, MAX_SLOTS)


def spare_sandboxes():
    return settings.DEMO_SPARE_SANDBOXES


def idle_minutes():
    return settings.DEMO_IDLE_MINUTES


def max_hours():
    return settings.DEMO_MAX_HOURS


def claims_per_ip_per_day():
    return settings.DEMO_CLAIMS_PER_IP_PER_DAY


def requests_per_minute():
    return settings.DEMO_REQUESTS_PER_MINUTE


def posts_per_minute():
    return settings.DEMO_POSTS_PER_MINUTE


def writes_per_sandbox():
    return settings.DEMO_WRITES_PER_SANDBOX


def max_body_bytes():
    return settings.DEMO_MAX_BODY_BYTES


def daily_bytes():
    return settings.DEMO_DAILY_BYTES


def max_db_mb():
    return settings.DEMO_MAX_DB_MB
