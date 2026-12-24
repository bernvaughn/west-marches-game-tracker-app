"""Tests for the wear-it and not-wearing-it endpoints, the sheet notice and the dashboard row."""

import pytest
from django.urls import reverse

from accounts.tests.test_dashboard_ready import _ready_result
from character_ac.models import UnwornGearDismissal, WornItem
from character_ac.tests.factories import give, make_armor, make_shield, set_method
from character_build import numbers

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1130")]
NOTICE = "You have Chain Mail but are not wearing it or your Shield."


@pytest.fixture(autouse=True)
def gear(club, character):
    set_method(character, "worked")
    give(character, make_armor(club, "Chain Mail", 16, "none"))
    give(character, make_shield(club))


def wear_url(club, character):
    return reverse("character_ac:wear_suggested", args=[club.slug, character.pk])


def dismiss_url(club, character):
    return reverse("character_ac:dismiss_unworn", args=[club.slug, character.pk])


def sheet(club, character):
    return reverse("characters:detail", args=[club.slug, character.pk])


def test_owner_wears_both_in_one_post_and_ac_changes(club, character, player, login):
    client = login(player)
    before = numbers.sheet_numbers(character)[("ac", "")].total
    response = client.post(wear_url(club, character))
    assert response.status_code == 302
    assert set(WornItem.objects.values_list("role", flat=True)) == {"armor", "shield"}
    assert numbers.sheet_numbers(character)[("ac", "")].total != before


def test_stranger_is_refused_and_get_is_not_allowed(club, character, player, other_player, login):
    assert login(other_player).post(wear_url(club, character)).status_code == 403
    assert login(other_player).post(dismiss_url(club, character)).status_code == 403
    assert not WornItem.objects.exists()
    assert login(player).get(wear_url(club, character)).status_code == 405
    assert login(player).get(dismiss_url(club, character)).status_code == 405


def test_sheet_shows_the_notice_to_the_owner_only(club, character, player, other_player, login):
    assert NOTICE in login(player).get(sheet(club, character)).content.decode()
    assert NOTICE not in login(other_player).get(sheet(club, character)).content.decode()


def test_sheet_notice_is_gone_after_wearing(club, character, player, login):
    client = login(player)
    client.post(wear_url(club, character))
    assert "sheet-notice-unworn-gear" not in client.get(sheet(club, character)).content.decode()


def test_dismiss_hides_the_notice_and_a_new_armour_shows_it(club, character, player, login):
    client = login(player)
    assert client.post(dismiss_url(club, character)).status_code == 302
    assert UnwornGearDismissal.objects.count() == 2
    assert "sheet-notice-unworn-gear" not in client.get(sheet(club, character)).content.decode()
    give(character, make_armor(club, "Plate", 18, "none"))
    assert "You have Plate but are not wearing armour." in (
        client.get(sheet(club, character)).content.decode()
    )


def test_dashboard_row_links_to_the_sheet_notice(club, player, character):
    result = _ready_result(club, player, character)
    row = next((r for r in result["rows"] if r["key"] == "unworn_gear"), None)
    assert row is not None
    assert row["label"] == "Wear your Chain Mail and Shield"
    assert row["detail"] == NOTICE
    assert row["url"].endswith("#sheet-notice-unworn-gear")


def test_dashboard_row_is_gone_after_dismissal(club, player, character, login):
    login(player).post(dismiss_url(club, character))
    result = _ready_result(club, player, character)
    assert "unworn_gear" not in {r["key"] for r in result["rows"]}
