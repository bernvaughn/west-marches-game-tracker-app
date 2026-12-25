from datetime import UTC, datetime

import pytest
from django.template import Context, Template

from accounts.templatetags.club_time import club_datetime

pytestmark = [pytest.mark.django_db, pytest.mark.story("U933")]

LATE = datetime(2026, 12, 25, 2, 0, tzinfo=UTC)  # 24 Dec 21:00 in New York


@pytest.fixture
def eastern(club):
    club.timezone = "America/New_York"
    club.save()
    return club


def test_filter_uses_club_time(eastern):
    out = club_datetime(LATE, eastern)
    assert "24 Dec 2026" in out
    assert "9 p.m." in out or "21:00" in out


def test_filter_edge_cases(eastern):
    assert club_datetime(None, eastern) == ""
    assert club_datetime("", eastern) == ""
    assert club_datetime(LATE, None) == LATE
    naive = datetime(2026, 12, 25, 2, 0)
    assert club_datetime(naive, eastern) == naive


def test_last_used_default_never(eastern):
    tpl = Template('{% load club_time %}{{ v|club_datetime:club|default:"never" }}')
    assert tpl.render(Context({"v": None, "club": eastern})) == "never"


def test_date_spot_uses_club_day(eastern):
    tpl = Template('{% load club_time %}{{ v|club_date:club|date:"j M Y" }}')
    assert tpl.render(Context({"v": LATE, "club": eastern})) == "24 Dec 2026"
    end = datetime(2026, 12, 27, 4, 30, tzinfo=UTC)  # 23:30 on 26 Dec in New York
    assert tpl.render(Context({"v": end, "club": eastern})) == "26 Dec 2026"


# ---- Real pages --------------------------------------------------------------

from django.urls import reverse  # noqa: E402

from accounts.models import Membership  # noqa: E402
from agent_access.models import AgentConnection  # noqa: E402
from agent_access.tokens import create_token  # noqa: E402
from play_sessions.models import PlaySession, SessionAttendance, SessionWrapup  # noqa: E402
from play_sessions.wrapup import WrapupData, save_wrapup  # noqa: E402
from player_characters.models import Character  # noqa: E402

# 19:00 in New York on 26 Dec is 00:00 UTC on 27 Dec.
EVENING = datetime(2025, 12, 27, 0, 0, tzinfo=UTC)


def test_wrapup_page_shows_club_day(eastern, game_master, player, login):
    owner = Membership.objects.get(user=player, club=eastern)
    char = Character.objects.create(club=eastern, owner=owner, name="Aria")
    session = PlaySession.objects.create(club=eastern, title="Night", starts_at=EVENING)
    saved = save_wrapup(session, game_master, WrapupData(played={char: True}))
    SessionWrapup.objects.filter(pk=saved.pk).update(created=LATE)
    url = reverse("play_sessions:wrapup", args=[eastern.slug, session.pk])
    html = login(game_master).get(url).content.decode()
    assert "on 24 Dec 2026" in html


def test_connections_page_shows_club_day(eastern, game_master, login):
    conn, _ = create_token(game_master, eastern, "Bot")
    AgentConnection.objects.filter(pk=conn.pk).update(created=LATE, expires_at=LATE)
    html = login(game_master).get(reverse("agent_access:connections", args=[eastern.slug]))
    html = html.content.decode()
    assert html.count("24 Dec 2026") >= 2
    assert "25 Dec 2026" not in html
    assert "never" in html


@pytest.fixture
def played(eastern, player):
    owner = Membership.objects.get(user=player, club=eastern)
    char = Character.objects.create(club=eastern, owner=owner, name="Aria")
    session = PlaySession.objects.create(
        club=eastern, title="Night", starts_at=EVENING, ends_at=EVENING.replace(hour=3)
    )
    SessionAttendance.objects.create(session=session, character=char, played=True)
    return char


def test_member_list_last_played_club_day(eastern, played, club_admin, login):
    html = login(club_admin).get(reverse("accounts:index", args=[eastern.slug])).content.decode()
    assert "26 Dec 2025" in html
    assert "27 Dec 2025" not in html


def test_characters_list_last_played_club_day(eastern, played, game_master, login):
    html = login(game_master).get(reverse("characters:index", args=[eastern.slug])).content.decode()
    assert "26 Dec 2025" in html
    assert "27 Dec 2025" not in html


def test_rewards_page_club_day(eastern, played, player, login):
    url = reverse("rewards:character_rewards", args=[eastern.slug, played.pk])
    html = login(player).get(url).content.decode()
    assert "26 Dec 2025" in html
    assert "27 Dec 2025" not in html


def test_newsletter_reminder_card_club_day(eastern):
    from django.template.loader import render_to_string

    end = datetime(2026, 12, 27, 4, 30, tzinfo=UTC)  # 23:30 on 26 Dec in New York
    session = {"title": "Raid", "effective_end": end, "edit_url": "/e/"}
    html = render_to_string(
        "newsletter/_dashboard_reminder.html",
        {"club": eastern, "provider_context": {"session": session}},
    )
    assert "26 Dec 2026" in html
