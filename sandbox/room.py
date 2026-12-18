"""Ask the demo site whether it has a free sandbox (story U588)."""

import httpx
from django.conf import settings
from django.core.cache import cache

from sandbox import conf

TIMEOUT_SECONDS = 1.5
CACHE_SECONDS = 60
CACHE_KEY = "sandbox:demo_has_room"
ROOM_PATH = "/demo/room.json"


def _fetch():
    base = settings.DEMO_SITE_URL.rstrip("/")
    if not base:
        return False
    try:
        response = httpx.get(base + ROOM_PATH, timeout=TIMEOUT_SECONDS)
        response.raise_for_status()
        data = response.json()
    except (httpx.HTTPError, ValueError):
        return False
    return isinstance(data, dict) and data.get("has_room") is True


def demo_has_room():
    if conf.demo_mode():
        return False
    cached = cache.get(CACHE_KEY)
    if cached is not None:
        return cached
    has_room = _fetch()
    cache.set(CACHE_KEY, has_room, CACHE_SECONDS)
    return has_room
