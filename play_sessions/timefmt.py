"""Time formatting helpers for play sessions.

Provides format_session_time() which formats a datetime with the zone's short name
for that specific date (e.g. "7:00 PM EDT", "7:00 PM EST").
"""

from datetime import UTC, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .core import club_zone


def to_club_local(club, dt):
    """Convert an aware UTC datetime to the club's local time.

    Treats naive datetime as UTC.
    """
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(club_zone(club))


def _offset_to_str(offset):
    """Convert a timedelta offset to 'UTC±H:MM' or 'UTC±H' string."""
    total_seconds = int(offset.total_seconds())
    sign = "+" if total_seconds >= 0 else "-"
    total_seconds = abs(total_seconds)
    hours = total_seconds // 3600
    minutes = (total_seconds % 3600) // 60
    if minutes == 0:
        return f"UTC{sign}{hours}"
    return f"UTC{sign}{hours}:{minutes:02d}"


def _short_zone_name(dt):
    """Return the short zone name for an aware datetime, or offset fallback."""
    tzname = dt.tzname()
    if tzname and not tzname.startswith(("+", "-")):
        return tzname
    # Offset-like or empty: fall back to UTC±H:MM style
    offset = dt.utcoffset()
    if offset is not None:
        return _offset_to_str(offset)
    return "UTC"


def format_session_time(moment, club):
    """Format a session time with the zone's short name for that date.

    Args:
        moment: datetime (aware or naive). Naive is treated as UTC.
        club: Club instance with a timezone field.

    Returns:
        String like "7:00 PM EDT" or "7:00 PM EST" or "7:00 PM UTC+5:30".
    """
    local = to_club_local(club, moment)
    zone_name = _short_zone_name(local)
    # Format as "7:00 PM EDT" (hour without leading zero on Linux)
    time_str = local.strftime("%-I:%M %p")
    return f"{time_str} {zone_name}"


COMMON_ZONES = [
    ("Pacific/Honolulu", "Hawaii Time (Honolulu)"),
    ("America/Anchorage", "Alaska Time (Anchorage)"),
    ("America/Los_Angeles", "Pacific Time (Los Angeles)"),
    ("America/Vancouver", "Pacific Time (Vancouver)"),
    ("America/Phoenix", "Mountain Time, no daylight saving (Phoenix)"),
    ("America/Denver", "Mountain Time (Denver)"),
    ("America/Edmonton", "Mountain Time (Edmonton)"),
    ("America/Regina", "Central Time, no daylight saving (Saskatchewan)"),
    ("America/Chicago", "Central Time (Chicago)"),
    ("America/Winnipeg", "Central Time (Winnipeg)"),
    ("America/New_York", "Eastern Time (New York)"),
    ("America/Toronto", "Eastern Time (Toronto)"),
    ("America/Halifax", "Atlantic Time (Halifax)"),
    ("America/St_Johns", "Newfoundland Time (St. John's)"),
    ("Europe/London", "Greenwich Mean Time (London)"),
    ("Europe/Dublin", "Greenwich Mean Time (Dublin)"),
    ("Europe/Lisbon", "Western European Time (Lisbon)"),
    ("Europe/Paris", "Central European Time (Paris)"),
    ("Europe/Berlin", "Central European Time (Berlin)"),
    ("Europe/Madrid", "Central European Time (Madrid)"),
    ("Europe/Rome", "Central European Time (Rome)"),
    ("Europe/Amsterdam", "Central European Time (Amsterdam)"),
    ("Europe/Stockholm", "Central European Time (Stockholm)"),
    ("Europe/Warsaw", "Central European Time (Warsaw)"),
    ("Europe/Athens", "Eastern European Time (Athens)"),
    ("Europe/Helsinki", "Eastern European Time (Helsinki)"),
    ("Europe/Kyiv", "Eastern European Time (Kyiv)"),
    ("Australia/Perth", "Australian Western Time (Perth)"),
    ("Australia/Adelaide", "Australian Central Time (Adelaide)"),
    ("Australia/Brisbane", "Australian Eastern Time, no daylight saving (Brisbane)"),
    ("Australia/Sydney", "Australian Eastern Time (Sydney)"),
    ("Australia/Melbourne", "Australian Eastern Time (Melbourne)"),
    ("Pacific/Auckland", "New Zealand Time (Auckland)"),
    ("Asia/Tokyo", "Japan Standard Time (Tokyo)"),
    ("UTC", "Coordinated Universal Time (UTC)"),
]


def timezone_label(iana_name):
    """Return a friendly label for an IANA timezone name.

    Args:
        iana_name: IANA timezone identifier (e.g., "America/New_York").

    Returns:
        Friendly label like "Eastern Time (New York), now EDT".
        Falls back to the IANA name if not in the curated table.
    """
    friendly = dict(COMMON_ZONES).get(iana_name)
    if friendly is None:
        return iana_name

    # Get current short name for this zone
    try:
        zone = ZoneInfo(iana_name)
    except ZoneInfoNotFoundError:
        return iana_name

    # Use current time to determine DST status
    now = datetime.now(UTC)
    local_now = now.astimezone(zone)
    short_name = _short_zone_name(local_now)

    return f"{friendly}, now {short_name}"


def listed_zone(name):
    """Return True when a zone name belongs in the "All time zones" list."""
    if name in ("Factory", "localtime"):
        return False
    return "/" in name or name == "UTC"


def timezone_choices(extra=None):
    """Return grouped (iana, label) choices: "Common" first, then "All time zones".

    The stored value (first element) remains the IANA name.
    ``extra`` is a saved zone that stays selectable even when it is not listed.
    """
    from zoneinfo import available_timezones

    available = available_timezones()
    common = [(name, timezone_label(name)) for name, _friendly in COMMON_ZONES if name in available]
    offered = {name for name, _label in common}
    names = {name for name in available if listed_zone(name)} - offered
    if extra and extra not in offered:
        names.add(extra)
    rest = [(name, timezone_label(name)) for name in sorted(names)]
    return [("Common", common), ("All time zones", rest)]
