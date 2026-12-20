"""Portraits on session pages and character slips."""

import re

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from play_sessions.models import PlayerRSVP, PlaySession
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U609")]

ART = "dwarf_1.svg#art"


@pytest.fixture
def session(club):
    return PlaySession.objects.create(
        club=club, title="S", starts_at=timezone.now() + timezone.timedelta(days=1)
    )


@pytest.fixture(params=["dwarf_1", pytest.param("dwarf_fighter", marks=pytest.mark.story("U813"))])
def cast(club, player, other_player, session, request):
    owner = Membership.objects.get(user=player, club=club)
    other = Membership.objects.get(user=other_player, club=club)
    PlayerRSVP.objects.create(
        session=session, member=owner, answer=PlayerRSVP.Answer.YES, answered_by=player
    )
    set_char = Character.objects.create(
        club=club, owner=owner, name="Aria", portrait=request.param, portrait_color="forest"
    )
    plain = Character.objects.create(club=club, owner=owner, name="Wren")
    waiting = Character.objects.create(club=club, owner=other, name="Pip")
    return set_char, plain, waiting


def _detail(club, session):
    return reverse(
        "play_sessions:session_detail", kwargs={"club_slug": club.slug, "pk": session.pk}
    )


def _attendance(club, session):
    return reverse("play_sessions:attendance", kwargs={"club_slug": club.slug, "pk": session.pk})


def _html(client, url):
    response = client.get(url)
    assert response.status_code == 200
    return response.content.decode()


def test_likely_party_shows_portraits(club, session, cast, login, player):
    html = _html(login(player), _detail(club, session))
    assert "wm-portrait--md wm-portrait--forest" in html
    assert ART in html
    assert "wm-portrait--md wm-portrait--crimson wm-portrait--initial" in html


def test_who_is_coming_shows_portraits_answered_and_not(club, session, cast, login, player):
    html = _html(login(player), _detail(club, session))
    start = html.index('id="section-who_is_coming"')
    who = html[start : html.index("</section>", start)]
    assert who.count("wm-portrait--sm") == 3
    assert ART in who


def test_gm_answers_card_shows_portraits(club, session, cast, login, game_master):
    html = _html(login(game_master), _detail(club, session))
    start = html.index('id="rsvp-section"')
    card = html[start : html.index("</section>", start)]
    assert "wm-portrait--sm" in card
    assert ART in card


def test_attendance_shows_portraits(club, session, cast, login, game_master):
    html = _html(login(game_master), _attendance(club, session))
    assert html.count("wm-portrait--md") == 2
    assert ART in html


def test_slips_print_shows_portraits(club, cast, login, player):
    q = "&".join(f"characters={c.pk}" for c in cast[:2])
    url = reverse("characters:slips_print", args=[club.slug]) + "?" + q
    html = _html(login(player), url)
    slips = html.split('class="wm-slip-sheet"', 1)[1]
    assert slips.count("wm-portrait--sm") == 2
    assert ART in slips
    assert not re.search(r'<span class="wm-portrait[^>]*style=', html)


def _count(client, url):
    client.get(url)  # warm
    with CaptureQueriesContext(connection) as ctx:
        assert client.get(url).status_code == 200
    return len(ctx)


def test_portraits_add_no_queries(club, session, cast, login, player, game_master):
    ids = "&".join(f"characters={c.pk}" for c in cast[:2])
    slips = reverse("characters:slips_print", args=[club.slug]) + "?" + ids
    cases = [
        (login(player), _detail(club, session)),
        (login(game_master), _detail(club, session)),
        (login(game_master), _attendance(club, session)),
        (login(player), slips),
    ]
    before = [_count(c, u) for c, u in cases]
    Character.objects.filter(pk__in=[c.pk for c in cast]).update(
        portrait="dwarf_1", portrait_color="plum"
    )
    assert [_count(c, u) for c, u in cases] == before
