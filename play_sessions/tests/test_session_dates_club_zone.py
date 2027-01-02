"""Session dates show the club's day, not the UTC day (U1134)."""

import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from django.apps import apps
from django.conf import settings
from django.template import Context, Template
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format

from accounts.models import Club, Membership
from mail.builders_sessions import OldSession, build_cancelled, build_changed, build_reminder
from mail.tokens import issue
from play_sessions.models import PlaySession

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1134")]


def _local(zone, days_ahead, hour, minute=0):
    """Aware datetime at the given wall time in ``zone``, ``days_ahead`` days from today."""
    day = (timezone.now().astimezone(ZoneInfo(zone)) + timedelta(days=days_ahead)).date()
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=ZoneInfo(zone))


def _headline(local):
    return date_format(local, "l, j M Y")


def _zone(club, zone):
    club.timezone = zone
    club.save()
    return club


def _get(client, user, name, club, **kwargs):
    client.force_login(user)
    url = reverse(name, kwargs={"club_slug": club.slug, **kwargs})
    response = client.get(url)
    assert response.status_code == 200, url
    return response.content.decode()


# 20:00 New York is 00:00 UTC the next day under EDT and 01:00 UTC under EST,
# so the guard assert below holds all year (19:00 EDT is 23:00 UTC, same day).
# The case still sits just past the UTC midnight boundary.
@pytest.mark.parametrize(("hour", "minute"), [(20, 0), (23, 30)])
def test_new_york_evening_session_shows_local_day(
    client, club, game_master, player, character, hour, minute
):
    _zone(club, "America/New_York")
    gm_membership = Membership.objects.get(user=game_master, club=club)
    local = _local("America/New_York", 30, hour, minute)
    session = PlaySession.objects.create(club=club, title="Evening", starts_at=local)
    assert local.astimezone(UTC).date() != local.date()  # the UTC day is the next day
    wrong = _headline(local + timedelta(days=1))
    right = _headline(local)
    pages = [
        (game_master, "play_sessions:session_detail", {"pk": session.pk}),
        (game_master, "play_sessions:calendar", {}),
        (game_master, "club_home", {}),
        (player, "accounts:player_dashboard", {}),
    ]
    for user, name, kwargs in pages:
        content = _get(client, user, name, club, **kwargs)
        assert right in content, name
        assert wrong not in content, name

    token = issue(
        purpose="rsvp",
        user=game_master,
        club=club,
        ttl=timedelta(days=40),
        extra={"session_id": session.pk, "member_id": gm_membership.pk, "answer": "yes"},
    )
    client.logout()
    page = client.get(reverse("mail_public:email_rsvp", kwargs={"token": token})).content.decode()
    assert right in page
    assert wrong not in page

    old_start = session.starts_at - timedelta(days=7)
    emails = [
        build_reminder(club, session, 1, gm_membership),
        build_cancelled(club, session),
        build_changed(club, session, OldSession(old_start, session.ends_at, session.location)),
    ]
    for _subject, text, html in emails:
        assert right in text + html
        assert wrong not in text + html


def test_auckland_morning_session_shows_local_day(client, club, game_master, player, character):
    _zone(club, "Pacific/Auckland")
    local = _local("Pacific/Auckland", 30, 9, 0)
    assert local.astimezone(UTC).date() != local.date()  # the UTC day is the day before
    session = PlaySession.objects.create(club=club, title="Morning", starts_at=local)
    wrong = _headline(local - timedelta(days=1))
    for user, name, kwargs in (
        (game_master, "play_sessions:session_detail", {"pk": session.pk}),
        (player, "accounts:player_dashboard", {}),
    ):
        content = _get(client, user, name, club, **kwargs)
        assert _headline(local) in content, name
        assert wrong not in content, name


def test_session_detail_spaces_time_range(client, club, game_master):
    start = _local(club.timezone, 3, 19)
    session = PlaySession.objects.create(
        club=club, title="Evening", starts_at=start, ends_at=start + timedelta(hours=3)
    )
    html = _get(client, game_master, "play_sessions:session_detail", club, pk=session.pk)
    assert "</time> – <time" in html


def test_last_session_card_shows_local_day(client, club, player, character):
    _zone(club, "America/New_York")
    local = _local("America/New_York", -5, 20, 0)
    PlaySession.objects.create(
        club=club, title="Done", starts_at=local, ends_at=local + timedelta(hours=3)
    )
    content = _get(client, player, "accounts:player_dashboard", club)
    assert _headline(local) in content
    assert _headline(local + timedelta(days=1)) not in content


def test_session_when_filter():
    club = Club(name="Zone Club", timezone="America/New_York")
    moment = datetime(2026, 12, 27, 0, 0, tzinfo=UTC)
    out = Template("{% load play_sessions_tags %}{{ m|session_when:c }}|{{ n|session_date:c }}")
    text = out.render(Context({"m": moment, "c": club, "n": None}))
    assert text.startswith("Saturday, 26 Dec 2026 at <time")
    assert "7:00 PM EST" in text
    assert text.endswith("|")


SESSION_MOMENT_DATE = re.compile(
    r"\b(starts_at|ends_at|local_start|starts_local|local_end|local_new_start|local_old_start"
    r"|effective_end|last_played|last_played_at|answered_at)\s*\|\s*(date|time)\b"
)


def test_no_template_formats_a_session_moment_with_date_or_time():
    """Use the club-zone filters: the built-in |date and |time use the UTC active zone."""
    roots = [Path(settings.BASE_DIR) / "templates"]
    roots += [Path(config.path) / "templates" for config in apps.get_app_configs()]
    bad = []
    for root in roots:
        if not root.is_dir():
            continue
        for path in [*root.rglob("*.html"), *root.rglob("*.txt")]:
            for number, line in enumerate(path.read_text().splitlines(), 1):
                if SESSION_MOMENT_DATE.search(line):
                    bad.append(f"{path}:{number}: {line.strip()}")
    assert not bad, "Use session_date, session_time or club_datetime:\n" + "\n".join(bad)
