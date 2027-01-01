"""The "What you got" section and the Last session haul line (U581)."""

from datetime import timedelta

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from ledger.services import Line
from play_sessions import haul
from play_sessions.models import PlayerRSVP, PlaySession
from play_sessions.wrapup import WrapupData, save_wrapup, undo_wrapup
from player_characters.models import Character

pytestmark = pytest.mark.story("U581")


@pytest.fixture
def session(club):
    return PlaySession.objects.create(
        club=club, title="Cellar", starts_at=timezone.now() - timedelta(days=1)
    )


@pytest.fixture
def borin(club, other_player):
    owner = Membership.objects.get(user=other_player, club=club)
    return Character.objects.create(club=club, owner=owner, name="Borin")


@pytest.fixture
def wrapup(session, game_master, character, borin, item, club, settings):
    from accounts.features import set_feature

    set_feature(club, "downtime", True)
    _rsvp(session, character, borin)
    data = WrapupData(
        played={character: True, borin: True},
        loot={
            character: [Line(coins=4000), Line(item=item, quantity=1), Line(item=item, quantity=2)],
            borin: [Line(coins=100)],
        },
        xp={character: 8000},
        points={character: 1, borin: 3},
    )
    return save_wrapup(session, game_master, data)


def _rsvp(session, *characters):
    for c in characters:
        PlayerRSVP.objects.get_or_create(
            session=session, member=c.owner, defaults={"answer": "yes"}
        )


def _url(club, session):
    return reverse("play_sessions:session_detail", args=[club.slug, session.pk])


@pytest.mark.django_db
def test_rows_sum_coins_items_xp_points(session, wrapup, character, borin):
    rows = haul.rows(session)
    assert [r["character"] for r in rows] == [character, borin]
    assert rows[0]["parts"] == ["40 gp", "3 × Rope", "8,000 XP", "1 downtime point"]
    assert rows[1]["parts"] == ["1 gp", "3 downtime points"]


@pytest.mark.django_db
def test_player_sees_only_own_character(club, session, wrapup, player, login):
    html = login(player).get(_url(club, session)).content.decode()
    assert "What you got" in html
    assert "8,000 XP" in html
    assert "<strong>Borin</strong>" not in html


@pytest.mark.django_db
def test_gm_and_admin_see_every_character(club, session, wrapup, game_master, club_admin, login):
    for user in (game_master, club_admin):
        html = login(user).get(_url(club, session)).content.decode()
        assert "What you got" in html
        assert "Aria" in html and "Borin" in html


@pytest.mark.django_db
def test_no_section_without_or_after_undone_wrapup(
    club, session, player, game_master, character, login
):
    assert "What you got" not in login(player).get(_url(club, session)).content.decode()
    _rsvp(session, character)
    w = save_wrapup(session, game_master, WrapupData(played={character: True}, xp={character: 5}))
    assert "What you got" in login(player).get(_url(club, session)).content.decode()
    undo_wrapup(w, game_master)
    assert "What you got" not in login(player).get(_url(club, session)).content.decode()


@pytest.mark.django_db
def test_dashboard_shows_haul_line(club, session, wrapup, player, character, login):
    response = login(player).get(reverse("accounts:player_dashboard", args=[club.slug]))
    html = response.content.decode()
    assert "Aria got 40 gp" in html
    assert f"{_url(club, session)}#section-haul" in html


@pytest.mark.django_db
def test_query_count_is_fixed(club, session, game_master, character, borin, club_admin, login):
    from accounts.features import set_feature

    set_feature(club, "downtime", True)
    owner = Membership.objects.get(user=club_admin, club=club)
    extra = [Character.objects.create(club=club, owner=owner, name=f"Extra {i}") for i in range(2)]
    client = login(game_master)

    def count():
        client.get(_url(club, session))  # warm caches
        with CaptureQueriesContext(connection) as ctx:
            client.get(_url(club, session))
        return len(ctx)

    _rsvp(session, character, borin, *extra)

    def save(chars):
        return save_wrapup(
            session,
            game_master,
            WrapupData(
                played=dict.fromkeys(chars, True),
                xp=dict.fromkeys(chars, 5),
                loot={c: [Line(coins=10)] for c in chars},
                points=dict.fromkeys(chars, 1),
            ),
        )

    w = save([character])
    one = count()
    undo_wrapup(w, game_master)
    save([character, borin, *extra])
    assert count() == one


@pytest.fixture
def next_session(club):
    return PlaySession.objects.create(
        club=club, title="Next Delve", starts_at=timezone.now() + timedelta(days=7)
    )


def _html(client, club, session):
    return client.get(_url(club, session)).content.decode()


@pytest.mark.django_db
@pytest.mark.story("U2454")
def test_player_sees_next_todo_box(club, session, wrapup, player, login):
    html = _html(login(player), club, session)
    assert "data-next-todo" in html
    assert "Next on your list" in html


@pytest.mark.django_db
@pytest.mark.story("U2454")
def test_unanswered_next_session_link_shows_once(
    club, session, wrapup, next_session, player, login
):
    html = _html(login(player), club, session)
    assert html.count("Answer the RSVP for Next Delve") == 1
    assert _url(club, next_session) in html


@pytest.mark.django_db
@pytest.mark.story("U2454")
def test_no_link_when_answered_or_canceled(club, session, wrapup, next_session, player, login):
    client = login(player)
    member = Membership.objects.get(user=player, club=club)
    PlayerRSVP.objects.create(session=next_session, member=member, answer="no")
    assert "Answer the RSVP for" not in _html(client, club, session)
    PlayerRSVP.objects.all().filter(session=next_session).delete()
    next_session.cancelled = True
    next_session.save()
    assert "Answer the RSVP for" not in _html(client, club, session)


@pytest.mark.django_db
@pytest.mark.story("U2454")
def test_gm_and_admin_get_no_box_or_link(
    club, session, wrapup, next_session, game_master, club_admin, login
):
    for user in (game_master, club_admin):
        html = _html(login(user), club, session)
        assert "What you got" in html
        assert "data-next-todo" not in html
        assert "Answer the RSVP for" not in html


def _player_wrapup(club, session, player, game_master, count):
    member = Membership.objects.get(user=player, club=club)
    chars = [
        Character.objects.create(club=club, owner=member, name=f"Hero {i}") for i in range(count)
    ]
    _rsvp(session, *chars)
    data = WrapupData(
        played=dict.fromkeys(chars, True),
        xp=dict.fromkeys(chars, 5),
        loot={c: [Line(coins=10)] for c in chars},
    )
    return save_wrapup(session, game_master, data)


@pytest.mark.django_db
@pytest.mark.story("U2454")
def test_two_characters_get_two_boxes(club, session, next_session, player, game_master, login):
    _player_wrapup(club, session, player, game_master, 2)
    html = _html(login(player), club, session)
    assert html.count("data-next-todo") == 2
    assert html.count("Answer the RSVP for Next Delve") == 1


@pytest.mark.django_db
@pytest.mark.story("U2454")
def test_player_query_count_does_not_grow_with_the_wrapup(
    club, session, next_session, player, game_master, other_player, login
):
    client = login(player)
    w = _player_wrapup(club, session, player, game_master, 1)
    other = Membership.objects.get(user=other_player, club=club)
    extras = [Character.objects.create(club=club, owner=other, name=f"Ex {i}") for i in range(3)]

    def count():
        _html(client, club, session)
        with CaptureQueriesContext(connection) as ctx:
            _html(client, club, session)
        return len(ctx)

    one = count()
    _rsvp(session, *extras)
    undo_wrapup(w, game_master)
    mine = list(Character.objects.filter(owner__user=player, club=club))
    everyone = [*mine, *extras]
    data = WrapupData(played=dict.fromkeys(everyone, True), xp=dict.fromkeys(everyone, 5))
    save_wrapup(session, game_master, data)
    assert count() <= one
