"""Open-work counts for the Features confirm step (U227).

Provides club-scoped counts of open work per feature, used when an admin
tries to turn a feature off. Pure read queries, no writes.
"""

from django.utils import timezone


def open_work_counts(club, key: str) -> list[tuple[str, int]]:
    """Return a list of (label, count) pairs for open work of a feature.

    Args:
        club: Club instance.
        key: Feature key (one of the FEATURES keys).

    Returns:
        List of (label, count) tuples. Always returns at least one entry
        so the admin sees the full picture; for features with no open work
        concept, returns [("No open work", 0)].
    """
    if key == "shops":
        return _shops_open_work(club)
    elif key == "quests":
        return _quests_open_work(club)
    elif key == "downtime":
        return _downtime_open_work(club)
    elif key == "map":
        return _map_open_work(club)
    elif key == "sessions":
        return _sessions_open_work(club)
    elif key == "stats":
        return [("No open work", 0)]
    elif key == "newsletter":
        return _newsletter_open_work(club)
    elif key == "pets":
        return [("No open work", 0)]
    elif key == "graveyard":
        return [("No open work", 0)]
    elif key == "multiclassing":
        return _multiclassing_open_work(club)
    elif key == "goals":
        return _goals_open_work(club)
    else:
        return [("Unknown feature", 0)]


def open_work_for(club, keys: list[str]) -> dict[str, list[tuple[str, int]]]:
    """Return open work counts for multiple features.

    Args:
        club: Club instance.
        keys: List of feature keys.

    Returns:
        Dict mapping feature key to list of (label, count) tuples.
    """
    return {key: open_work_counts(club, key) for key in keys}


# --- Per-feature count functions ---


def _shops_open_work(club) -> list[tuple[str, int]]:
    """Open shops and pending stock requests."""

    from accounts.models import Message
    from shops.services._core import open_shops

    today = timezone.localdate()
    open_shops_qs = open_shops(club, today)
    open_shops_count = open_shops_qs.count()

    stock_requests_count = (
        Message.objects.for_club(club)
        .filter(
            kind=Message.Kind.STOCK_REQUEST,
            status=Message.Status.OPEN,
        )
        .count()
    )

    return [
        ("Open shops", open_shops_count),
        ("Pending stock requests", stock_requests_count),
    ]


def _quests_open_work(club) -> list[tuple[str, int]]:
    """Open (live) quests."""
    from quests.models import Quest

    today = timezone.localdate()
    live_quests_count = Quest.objects.for_club(club).live_on(today).count()

    return [
        ("Open quests", live_quests_count),
    ]


def _downtime_open_work(club) -> list[tuple[str, int]]:
    """Pending downtime point requests."""
    from downtime.models import DowntimePointRequest

    pending_count = (
        DowntimePointRequest.objects.for_club(club)
        .filter(
            status=DowntimePointRequest.Status.PENDING,
        )
        .count()
    )

    return [
        ("Pending downtime requests", pending_count),
    ]


def _goals_open_work(club) -> list[tuple[str, int]]:
    """Goals still taking gifts."""
    from goals.models import ClubGoal

    return [("Open goals", ClubGoal.objects.for_club(club).filter(status="open").count())]


def _map_open_work(club) -> list[tuple[str, int]]:
    """Pending map requests."""
    from map.models import MapRequest

    requested_count = (
        MapRequest.objects.for_club(club)
        .filter(
            status=MapRequest.Status.REQUESTED,
        )
        .count()
    )

    return [
        ("Pending map requests", requested_count),
    ]


def _newsletter_open_work(club) -> list[tuple[str, int]]:
    """Draft issues and published issues (a published issue awaits nothing)."""
    from newsletter.models import NewsletterIssue

    issues = NewsletterIssue.objects.for_club(club)
    draft_count = issues.filter(status=NewsletterIssue.Status.DRAFT).count()
    published_count = issues.filter(status=NewsletterIssue.Status.PUBLISHED).count()

    if draft_count == 0 and published_count == 0:
        return [("No open work", 0)]
    return [
        ("Draft issues", draft_count),
        ("Published issues", published_count),
    ]


def _sessions_open_work(club) -> list[tuple[str, int]]:
    """Future (not cancelled) sessions."""
    from django.utils import timezone as dj_timezone

    from play_sessions.models import PlaySession

    now = dj_timezone.now()
    future_count = (
        PlaySession.objects.for_club(club)
        .filter(
            starts_at__gt=now,
            cancelled=False,
        )
        .count()
    )

    return [
        ("Future sessions", future_count),
    ]


def _multiclassing_open_work(club) -> list[tuple[str, int]]:
    from player_characters.models import CharacterAddedClass

    count = (
        CharacterAddedClass.objects.filter(character__club=club)
        .values("character")
        .distinct()
        .count()
    )
    return [("Characters with more than one class keep them", count)]
