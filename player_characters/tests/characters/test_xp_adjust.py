from datetime import timedelta

import pytest
from django.contrib.messages import get_messages
from django.urls import reverse
from django.utils import timezone

from play_sessions.models import PlaySession, SessionAttendance
from player_characters.models import Character
from rewards.models import SelfXP

pytestmark = [pytest.mark.django_db, pytest.mark.story("U862")]


@pytest.fixture
def xp_url(club, character):
    detail = reverse("characters:detail", args=[club.slug, character.pk])
    return f"{detail}xp/adjust/"


@pytest.fixture
def played_session(club, character):
    for days_ago in (2, 1):
        session = PlaySession.objects.create(
            club=club,
            title=f"Session {days_ago}",
            starts_at=timezone.now() - timedelta(days=days_ago),
        )
        SessionAttendance.objects.create(session=session, character=character, played=True)
    return session


@pytest.mark.parametrize(
    "current,action,amount,total,delta,message",
    [
        (1000, "subtract", 100, 900, -100, "Took off 100 XP. Total: 900."),
        (1000, "add", 500, 1500, 500, "Added 500 XP. Total: 1,500."),
        (1000, "set", 400, 400, -600, "Set XP to 400."),
        (1000, "set", 2500, 2500, 1500, "Set XP to 2,500."),
        (1000, "subtract", 1000, 0, -1000, "Took off 1,000 XP. Total: 0."),
        (9_999_999, "add", 1, 10_000_000, 1, "Added 1 XP. Total: 10,000,000."),
        (None, "set", 50, 50, 50, "Set XP to 50."),
        (None, "set", 0, 0, 0, "Set XP to 0."),
    ],
)
def test_owner_adjusts_xp(
    login, player, character, xp_url, played_session, current, action, amount, total, delta, message
):
    Character.objects.filter(pk=character.pk).update(xp=current, level=2)
    response = login(player).post(xp_url, {"action": action, "amount": amount, "next": "/safe/"})
    assert response.status_code == 302
    assert response.url == "/safe/"
    assert [str(message) for message in get_messages(response.wsgi_request)] == [message]
    character.refresh_from_db()
    assert (character.xp, character.level) == (total, 2)
    row = SelfXP.objects.get(character=character)
    assert row.amount == delta
    assert row.added_by == player
    assert row.kind == ("added" if action == "add" else "corrected")
    assert row.session == (played_session if action == "add" else None)


@pytest.mark.parametrize(
    "current,action,amount,error",
    [
        (1000, "subtract", 1001, "XP cannot go below 0."),
        (10_000_000, "add", 1, "Total XP would exceed 10,000,000."),
        (1000, "set", 10_000_001, "Enter a whole number between 0 and 10,000,000."),
        (1000, "set", -1, "Enter a whole number between 0 and 10,000,000."),
        (1000, "set", 1000, "XP is already 1,000."),
        (1000, "add", 0, "Enter a whole number between 1 and 1,000,000."),
        (1000, "subtract", 1_000_001, "Enter a whole number between 1 and 1,000,000."),
        (None, "add", 1, "This character has no XP yet. Set a total first."),
        (None, "subtract", 1, "This character has no XP yet. Set a total first."),
        (1000, "add", "1.5", "Enter a whole number."),
        (1000, "multiply", 2, "Choose whether to add, subtract or set XP."),
    ],
)
def test_invalid_adjustment_keeps_xp(
    login, player, character, xp_url, current, action, amount, error
):
    Character.objects.filter(pk=character.pk).update(xp=current, level=2)
    response = login(player).post(xp_url, {"action": action, "amount": amount})
    assert response.status_code == 302
    assert [str(message) for message in get_messages(response.wsgi_request)] == [error]
    character.refresh_from_db()
    assert (character.xp, character.level) == (current, 2)
    assert not SelfXP.objects.filter(character=character).exists()


@pytest.mark.parametrize(
    "actor,state",
    [
        ("other_player", {}),
        ("player", {"died_on": "2026-01-01"}),
        ("player", {"archived_at": timezone.now()}),
    ],
)
def test_adjustment_requires_living_unarchived_owner(
    login, character, xp_url, request, actor, state
):
    Character.objects.filter(pk=character.pk).update(xp=1000, **state)
    response = login(request.getfixturevalue(actor)).post(xp_url, {"action": "set", "amount": 500})
    assert response.status_code == 403
    character.refresh_from_db()
    assert character.xp == 1000
    assert not SelfXP.objects.filter(character=character).exists()


def test_plain_adjustment_get_redirects_to_sheet(club, login, player, character, xp_url):
    assert reverse("characters:xp_adjust", args=[club.slug, character.pk]) == xp_url
    response = login(player).get(xp_url)
    assert response.status_code == 302
    assert response.url == reverse("characters:detail", args=[club.slug, character.pk])


def test_legacy_add_records_session_xp(club, login, player, character, played_session):
    Character.objects.filter(pk=character.pk).update(xp=1000, level=2)
    response = login(player).post(
        reverse("characters:xp_add", args=[club.slug, character.pk]),
        {
            "xp": 100,
        },
    )
    assert response.status_code == 302
    character.refresh_from_db()
    assert (character.xp, character.level) == (1100, 2)
    row = SelfXP.objects.get(character=character)
    assert (row.kind, row.amount, row.session) == ("added", 100, played_session)


@pytest.mark.story("U1133")
@pytest.mark.parametrize("actor", ["game_master", "club_admin"])
@pytest.mark.parametrize(
    "action,amount,total",
    [("add", 200, 1200), ("subtract", 50, 950), ("set", 400, 400)],
)
def test_staff_adjusts_xp_with_note(
    login, request, character, xp_url, actor, action, amount, total
):
    from player_items.models import PlayerNotice

    staff = request.getfixturevalue(actor)
    Character.objects.filter(pk=character.pk).update(xp=1000, level=2)
    response = login(staff).post(xp_url, {"action": action, "amount": amount, "note": " Fixed "})
    assert response.status_code == 302
    character.refresh_from_db()
    assert character.xp == total
    row = SelfXP.objects.get(character=character)
    assert (row.kind, row.session, row.added_by, row.note) == ("corrected", None, staff, "Fixed")
    notice = PlayerNotice.objects.get(character=character)
    assert "Note: Fixed" in notice.text


@pytest.mark.story("U1133")
@pytest.mark.parametrize("actor", ["game_master", "club_admin"])
def test_staff_blank_note_refused(login, request, character, xp_url, actor):
    Character.objects.filter(pk=character.pk).update(xp=1000, level=2)
    response = login(request.getfixturevalue(actor)).post(
        xp_url, {"action": "set", "amount": 5, "note": "  "}
    )
    assert response.status_code == 302
    character.refresh_from_db()
    assert character.xp == 1000
    assert not SelfXP.objects.filter(character=character).exists()


@pytest.mark.story("U1133")
def test_staff_denied_for_dead_character(login, game_master, character, xp_url):
    Character.objects.filter(pk=character.pk).update(xp=1000, died_on="2026-01-01")
    response = login(game_master).post(xp_url, {"action": "set", "amount": 5, "note": "x"})
    assert response.status_code == 403


@pytest.mark.story("U1133")
def test_owner_note_is_stored_without_notice(login, player, character, xp_url):
    from player_items.models import PlayerNotice

    Character.objects.filter(pk=character.pk).update(xp=1000, level=2)
    login(player).post(xp_url, {"action": "set", "amount": 5, "note": "typo"})
    assert SelfXP.objects.get(character=character).note == "typo"
    assert not PlayerNotice.objects.filter(character=character).exists()
