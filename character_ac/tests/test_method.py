from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from character_ac import method
from character_ac.models import AcChange, CharacterAc
from character_ac.tests.factories import give, make_armor, mark, set_method
from character_build import numbers

pytestmark = [pytest.mark.django_db, pytest.mark.story("U729")]


def url(club, character, to=None):
    base = reverse("character_ac:method", args=[club.slug, character.pk])
    return f"{base}?to={to}" if to else base


def membership(user, club):
    return user.memberships.get(club=club)


@pytest.fixture
def armored(club, character):
    character.armor_class = 12
    character.dexterity = 10
    character.save()
    chain = make_armor(club, "Chain Mail", 16, "none")
    give(character, chain)
    mark(character, chain, "armor")
    return character


def ac_total(character):
    return numbers.sheet_numbers(character)[("ac", "")].total


def test_existing_character_keeps_ac_until_switch(armored, club, player):
    assert ac_total(armored) == 12
    method.switch(armored, "worked", membership(player, club))
    assert ac_total(armored) == 16
    assert AcChange.objects.filter(character=armored, kind="worked").count() == 1


def test_switch_refuses_a_repeat(armored, club, player):
    method.switch(armored, "worked", membership(player, club))
    with pytest.raises(Exception, match="already"):
        method.switch(armored, "worked", membership(player, club))
    assert AcChange.objects.count() == 1


def test_preview_before_and_after(armored):
    change = method.preview(armored, "worked")
    assert (change.before, change.after) == (12, 16)


def test_owner_goes_back_within_24_hours_only(armored, club, player):
    method.switch(armored, "worked", membership(player, club))
    now = timezone.now()
    assert method.can_go_back(player, armored, now=now + timedelta(hours=23))
    assert not method.can_go_back(player, armored, now=now + timedelta(hours=25))


def test_gm_and_admin_go_back_any_time(armored, club, player, game_master, club_admin):
    method.switch(armored, "worked", membership(player, club))
    row = CharacterAc.objects.get(character=armored)
    CharacterAc.objects.filter(pk=row.pk).update(at=timezone.now() - timedelta(days=30))
    assert method.can_go_back(game_master, armored)
    assert method.can_go_back(club_admin, armored)
    assert not method.can_go_back(player, armored)


def test_get_without_javascript_then_post(armored, club, player, login):
    client = login(player)
    page = client.get(url(club, armored, "worked"))
    assert page.status_code == 200
    assert "Armor class after" in page.content.decode()
    assert "<html" in page.content.decode()
    response = client.post(url(club, armored), {"to": "worked"})
    assert response.status_code == 302
    assert CharacterAc.objects.get(character=armored).method == "worked"
    assert AcChange.objects.get(character=armored).by == membership(player, club)


def test_get_as_htmx_is_a_fragment(armored, club, player, login):
    client = login(player)
    page = client.get(url(club, armored, "worked"), HTTP_HX_REQUEST="true")
    body = page.content.decode()
    assert "modal-header" in body and "<html" not in body


def test_go_back_by_post(armored, club, player, login):
    set_method(armored, "worked")
    response = login(player).post(url(club, armored), {"to": "hand"})
    assert response.status_code == 302
    assert CharacterAc.objects.get(character=armored).method == "hand"
    assert AcChange.objects.get(character=armored).kind == "hand"


def test_other_player_and_retired_owner_get_403(armored, club, other_player, player, login):
    assert login(other_player).get(url(club, armored, "worked")).status_code == 403
    armored.archived_at = timezone.now()
    armored.save()
    assert login(player).post(url(club, armored), {"to": "worked"}).status_code == 403


def test_bad_target_is_404(armored, club, player, login):
    assert login(player).get(url(club, armored, "nope")).status_code == 404
    assert login(player).get(url(club, armored)).status_code == 404
