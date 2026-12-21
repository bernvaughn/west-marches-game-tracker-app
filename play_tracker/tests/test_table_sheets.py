"""Tests for the GM table sheets: picker, print page, stamps and links."""

from pathlib import Path

import pytest
from django.conf import settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership, User
from play_sessions.models import AttendanceHint, PlayerRSVP, PlaySession, SessionAttendance
from player_characters.models import Character
from tests.html_utils import strip_tokens

pytestmark = [pytest.mark.story("U761"), pytest.mark.django_db]


def _make(club, user, name):
    owner = Membership.objects.get(user=user, club=club)
    return Character.objects.create(club=club, owner=owner, name=name)


@pytest.fixture
def mine(club, player):
    return _make(club, player, "Brannoc")


@pytest.fixture
def theirs(club, other_player):
    return _make(club, other_player, "Borin")


@pytest.fixture
def gms(club, game_master):
    return _make(club, game_master, "Zora")


@pytest.fixture
def foreign(other_club):
    user = User.objects.create_user("foreign@example.com", password="pw", display_name="F")
    Membership.objects.create(user=user, club=other_club)
    return _make(other_club, user, "Fenn")


@pytest.fixture
def play_session(club):
    return PlaySession.objects.create(club=club, title="Night", starts_at=timezone.now())


def picker(club):
    return reverse("play_tracker:table_sheets", args=[club.slug])


def printurl(club, *chars, extra=""):
    q = "&".join(f"characters={c.pk}" for c in chars)
    return reverse("play_tracker:table_sheets_print", args=[club.slug]) + "?" + q + extra


def test_gm_and_admin_see_every_club_character(
    login, club, game_master, club_admin, mine, theirs, gms, foreign
):
    for user in (game_master, club_admin):
        body = login(user).get(picker(club)).content.decode()
        for c in (mine, theirs, gms):
            assert c.name in body
        assert foreign.name not in body


def test_player_sees_only_own(login, club, player, mine, theirs, gms):
    body = strip_tokens(login(player).get(picker(club)))
    assert mine.name in body
    assert theirs.name not in body and gms.name not in body


def test_foreign_and_other_player_ids_are_rejected(login, club, player, mine, theirs, foreign):
    client = login(player)
    for bad in (foreign, theirs):
        body = client.get(printurl(club, mine, bad)).content.decode()
        assert "not available" in body
        assert "wm-table-sheet" not in body


def test_sheets_print_in_name_order_on_pages(login, club, game_master, mine, theirs, gms):
    body = login(game_master).get(printurl(club, mine, theirs, gms)).content.decode()
    assert body.count('class="wm-ts-page"') == 3
    assert body.count("wm-table-sheet") >= 3
    order = [body.rindex(n) for n in ("Borin", "Brannoc", "Zora")]
    assert order == sorted(order)
    css = Path(settings.BASE_DIR, "static/css/areas/table-sheet.css").read_text()
    assert "break-before: page" in css


def test_post_stamps_only_chosen(login, club, game_master, mine, theirs):
    client = login(game_master)
    assert client.get(printurl(club, mine)).status_code == 200
    mine.refresh_from_db()
    assert mine.last_printed_at is None
    assert client.post(printurl(club, mine)).status_code == 204
    mine.refresh_from_db()
    theirs.refresh_from_db()
    assert mine.last_printed_at is not None
    assert theirs.last_printed_at is None


def test_post_with_foreign_id_is_400(login, club, game_master, mine, foreign):
    response = login(game_master).post(printurl(club, mine, foreign))
    assert response.status_code == 400
    mine.refresh_from_db()
    assert mine.last_printed_at is None


def test_session_ticks_played_attendees_first(
    login, club, game_master, mine, theirs, gms, play_session
):
    SessionAttendance.objects.create(session=play_session, character=theirs, played=True)
    SessionAttendance.objects.create(session=play_session, character=mine, played=False)
    url = picker(club) + f"?session={play_session.pk}"
    body = login(game_master).get(url).content.decode()
    assert f'id="ts-{theirs.pk}"' in body
    ids = [f'id="ts-{c.pk}"' for c in (theirs, mine, gms)]
    assert [body.index(i) for i in ids] == sorted(body.index(i) for i in ids)
    assert f'id="ts-{theirs.pk}" aria-label="Print table sheet for Borin" checked' in body
    assert f'id="ts-{mine.pk}" aria-label="Print table sheet for Brannoc" checked' not in body
    assert f'name="session" value="{play_session.pk}"' in body


def test_session_falls_back_to_hints_and_rsvps(
    login, club, game_master, mine, theirs, gms, play_session
):
    AttendanceHint.objects.create(session=play_session, character=mine)
    member = Membership.objects.get(user=theirs.owner.user, club=club)
    PlayerRSVP.objects.create(session=play_session, member=member, answer="yes")
    body = login(game_master).get(picker(club) + f"?session={play_session.pk}").content.decode()
    assert 'Print table sheet for Brannoc" checked' in body
    assert 'Print table sheet for Borin" checked' in body
    assert 'Print table sheet for Zora" checked' not in body


def test_session_page_section(login, club, game_master, player, play_session):
    url = reverse("play_sessions:session_detail", args=[club.slug, play_session.pk])
    body = login(game_master).get(url).content.decode()
    assert f"{picker(club)}?session={play_session.pk}" in body
    assert f"{picker(club)}?session=" not in login(player).get(url).content.decode()
    play_session.cancelled = True
    play_session.save()
    assert f"{picker(club)}?session=" not in login(game_master).get(url).content.decode()


def test_slips_page_links_to_picker(login, club, game_master):
    body = login(game_master).get(reverse("characters:slips", args=[club.slug])).content.decode()
    assert picker(club) in body


@pytest.mark.story("U761")
def test_empty_print_shows_tick_character_message(login, club, game_master):
    response = login(game_master).get(reverse("play_tracker:table_sheets_print", args=[club.slug]))
    assert response.status_code == 200
    assert "Tick at least one character." in response.content.decode()


@pytest.mark.story("U761")
def test_picker_without_errors_hides_message(login, club, game_master):
    body = login(game_master).get(picker(club)).content.decode()
    assert "Tick at least one character." not in body


@pytest.mark.story("U761")
def test_empty_print_with_session_keeps_session_input(login, club, game_master, play_session, gms):
    response = login(game_master).get(
        reverse("play_tracker:table_sheets_print", args=[club.slug]) + f"?session={play_session.pk}"
    )
    assert response.status_code == 200
    body = response.content.decode()
    assert "Tick at least one character." in body
    assert f'name="session" value="{play_session.pk}"' in body
