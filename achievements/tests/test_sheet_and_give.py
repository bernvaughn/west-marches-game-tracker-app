from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from achievements import services
from achievements.models import CharacterAchievement
from player_characters.models import Character
from player_items.models import PlayerNotice


def _sheet(club, character):
    return reverse("characters:detail", kwargs={"club_slug": club.slug, "pk": character.pk})


def _give_url(club, character):
    return reverse("achievements:give", kwargs={"club_slug": club.slug, "pk": character.pk})


def _remove_url(club, character, row):
    return reverse(
        "achievements:remove",
        kwargs={"club_slug": club.slug, "pk": character.pk, "achievement_pk": row.pk},
    )


def _membership(club, user):
    return Membership.objects.get(user=user, club=club)


def _gm_row(club, character, gm, title="Hero"):
    return services.give(character, title, "Survived at 1 HP", _membership(club, gm))


@pytest.mark.story("U536")
def test_sheet_says_plainly_when_empty(club, player, character, login):
    html = login(player).get(_sheet(club, character)).content.decode()
    assert "Achievements" in html
    assert "No achievements yet" in html
    assert "Give an achievement" not in html


@pytest.mark.story("U536")
def test_sheet_shows_groups_and_gm_note(club, player, game_master, character, login):
    from play_sessions.models import PlaySession, SessionAttendance

    start = timezone.now() - timedelta(days=5)
    s = PlaySession.objects.create(
        club=club, title="S", starts_at=start, ends_at=start + timedelta(hours=3)
    )
    SessionAttendance.objects.create(session=s, character=character, played=True)
    services.sync(character, notify=False)
    row = _gm_row(club, character, game_master, "Iron nerves")
    owner_html = login(player).get(_sheet(club, character)).content.decode()
    assert "Sessions" in owner_html
    assert "First steps" in owner_html
    assert "Given by a game master" in owner_html
    assert "Iron nerves" in owner_html
    assert "Survived at 1 HP" in owner_html
    assert "Give an achievement" not in owner_html
    assert _remove_url(club, character, row) not in owner_html
    gm_html = login(game_master).get(_sheet(club, character)).content.decode()
    assert "Give an achievement" in gm_html
    assert _remove_url(club, character, row) in gm_html
    assert gm_html.count("/remove/") == 1


@pytest.mark.story("U537")
def test_gm_gives_and_owner_is_told(club, player, game_master, character, login):
    resp = login(game_master).post(
        _give_url(club, character), {"title": "Hero", "note": "Survived at 1 HP"}
    )
    assert resp.status_code == 302
    assert resp.url == _sheet(club, character)
    row = CharacterAchievement.objects.get(character=character, key="")
    assert row.given_by == _membership(club, game_master)
    assert PlayerNotice.objects.count() == 1


@pytest.mark.story("U537")
def test_admin_gives(club, club_admin, character, login):
    resp = login(club_admin).post(_give_url(club, character), {"title": "T", "note": "N"})
    assert resp.status_code == 302
    assert character.achievements.filter(key="").count() == 1


@pytest.mark.story("U537")
def test_gm_gives_to_own_character(club, game_master, login):
    mine = Character.objects.create(club=club, owner=_membership(club, game_master), name="Mine")
    login(game_master).post(_give_url(club, mine), {"title": "T", "note": "N"})
    assert mine.achievements.filter(key="").count() == 1


@pytest.mark.story("U537")
def test_player_cannot_give(club, player, character, login):
    client = login(player)
    assert client.get(_give_url(club, character)).status_code == 403
    assert client.post(_give_url(club, character), {"title": "T", "note": "N"}).status_code == 403
    assert not CharacterAchievement.objects.exists()


@pytest.mark.story("U537")
@pytest.mark.parametrize(
    "data",
    [
        {"title": "x" * 61, "note": "N"},
        {"title": "T", "note": "x" * 201},
        {"title": "T", "note": ""},
        {"title": "", "note": "N"},
        {"title": "T", "note": "N", "earned_on": "2999-01-01"},
    ],
)
def test_bad_give_makes_no_row(club, game_master, character, login, data):
    resp = login(game_master).post(_give_url(club, character), data)
    assert resp.status_code == 200
    assert not CharacterAchievement.objects.exists()


@pytest.mark.story("U537")
def test_blank_date_is_today_in_club_zone(club, game_master, character, login):
    from achievements.rules import club_today

    login(game_master).post(_give_url(club, character), {"title": "T", "note": "N"})
    assert character.achievements.get().earned_on == club_today(club)


@pytest.mark.story("U537")
def test_remove_confirm_and_delete(club, game_master, character, login):
    row = _gm_row(club, character, game_master)
    client = login(game_master)
    assert client.get(_remove_url(club, character, row)).status_code == 200
    assert CharacterAchievement.objects.filter(pk=row.pk).exists()
    resp = client.post(_remove_url(club, character, row))
    assert resp.status_code == 302
    assert not CharacterAchievement.objects.filter(pk=row.pk).exists()


@pytest.mark.story("U537")
def test_rule_row_cannot_be_removed(club, game_master, player, character, login):
    rule_row = CharacterAchievement.objects.create(
        club=club, character=character, key="sessions_1", earned_on=timezone.now().date()
    )
    assert login(game_master).post(_remove_url(club, character, rule_row)).status_code == 404
    assert CharacterAchievement.objects.filter(pk=rule_row.pk).exists()
    gm_row = _gm_row(club, character, game_master)
    assert login(player).post(_remove_url(club, character, gm_row)).status_code == 403
    assert CharacterAchievement.objects.filter(pk=gm_row.pk).exists()


@pytest.mark.story("U537")
def test_other_club_and_other_character_are_404(
    club, other_club, game_master, other_player, character, login
):
    foreign = Character.objects.create(
        club=other_club,
        owner=Membership.objects.create(user=other_player, club=other_club),
        name="Far",
    )
    client = login(game_master)
    assert client.get(_give_url(club, foreign)).status_code == 404
    foreign_row = CharacterAchievement.objects.create(
        club=other_club, character=foreign, title="T", note="N", earned_on=timezone.now().date()
    )
    assert client.post(_remove_url(club, foreign, foreign_row)).status_code == 404
    # A row of another character, under this character's URL
    assert client.post(_remove_url(club, character, foreign_row)).status_code == 404
    assert CharacterAchievement.objects.filter(pk=foreign_row.pk).exists()
