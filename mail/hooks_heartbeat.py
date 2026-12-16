"""Optional mail heartbeat: ping an uptime service each mail cycle."""

import logging
from urllib.parse import urlsplit

import httpx
from django.conf import settings

from mail.jobs import register_job

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 5.0


def ping_heartbeat():
    """Send a plain GET to MAIL_HEARTBEAT_URL. Do nothing when unset. Never raise."""
    url = getattr(settings, "MAIL_HEARTBEAT_URL", "")
    if not url:
        return
    try:
        httpx.get(url, timeout=TIMEOUT_SECONDS).raise_for_status()
    except httpx.HTTPError as exc:
        # The URL holds a secret, so log the host only.
        host = urlsplit(url).hostname or "unknown host"
        logger.warning("Mail heartbeat ping failed: %s (host %s)", type(exc).__name__, host)


def register():
    register_job("mail_heartbeat", ping_heartbeat)
