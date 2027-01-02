import re

import pytest
from bs4 import BeautifulSoup
from django.urls import reverse

from character_ac.models import AcChange, WornItem
from character_ac.tests.factories import give, make_armor, make_shield, mark, set_method
from character_build import numbers
from items.models import Item

pytestmark = [pytest.mark.django_db, pytest.mark.story("U730")]
HX = {"HTTP_HX_REQUEST": "true"}


def url(club, character, item):
    return reverse("character_ac:worn", args=[club.slug, character.pk, item.pk])


@pytest.fixture
def chain(club, character):
    item = make_armor(club, "Chain Mail", 16, "none")
    give(character, item)
    return item


@pytest.fixture
def shield(club, character):
    item = make_shield(club)
    give(character, item)
    return item


def test_modal_roles(club, character, chain, shield, player, login):
    client = login(player)
    body = client.get(url(club, character, chain), **HX).content.decode()
    assert "modal-header" in body and 'value="armor"' in body and 'value="shield"' not in body
    body = client.get(url(club, character, shield), **HX).content.decode()
    shield_input = re.search(r'<input[^>]*value="shield"[^>]*>', body).group(0)
    assert "checked" in shield_input
    assert 'value="bonus"' in body and 'value="armor"' not in body


def test_full_page_without_htmx(club, character, chain, player, login):
    page = login(player).get(url(club, character, chain))
    assert page.status_code == 200 and "<html" in page.content.decode()


def test_post_redirects_to_inventory(club, character, chain, player, login):
    response = login(player).post(url(club, character, chain), {"role": "armor"})
    assert response.status_code == 302
    assert response["Location"].endswith("#sheet-inventory")
    assert WornItem.objects.get().role == "armor"


def test_other_player_refused(club, character, chain, other_player, login):
    response = login(other_player).post(url(club, character, chain), {"role": "armor"})
    assert response.status_code == 403
    assert not WornItem.objects.exists()


def test_gm_succeeds(club, character, chain, game_master, login):
    response = login(game_master).post(url(club, character, chain), {"role": "armor"})
    assert response.status_code == 302
    assert WornItem.objects.count() == 1


def test_torch_is_404(club, character, player, login):
    torch = Item.objects.create(club=club, name="Torch")
    give(character, torch)
    assert login(player).get(url(club, character, torch)).status_code == 404


def test_unheld_post_writes_nothing(club, character, player, login):
    plate = make_armor(club, "Plate", 18, "none")
    response = login(player).post(url(club, character, plate), {"role": "armor"}, **HX)
    assert response.status_code == 400
    assert "holds none" in response.content.decode()
    assert not WornItem.objects.exists()
    assert not AcChange.objects.exists()


def test_unheld_marked_shows_only_stop(club, character, player, login):
    plate = make_armor(club, "Plate", 18, "none")
    mark(character, plate, "armor")
    body = login(player).get(url(club, character, plate), **HX).content.decode()
    assert "Take off" in body and ">Apply<" not in body


def test_unheld_unmarked_get_404(club, character, player, login):
    plate = make_armor(club, "Plate", 18, "none")
    assert login(player).get(url(club, character, plate)).status_code == 404


@pytest.mark.story("U2511")
@pytest.mark.parametrize("headers", [{}, HX])
def test_worn_actions(club, character, chain, player, login, headers):
    mark(character, chain, "armor")
    response = login(player).get(url(club, character, chain), **headers)
    page = BeautifulSoup(response.content, "html.parser")
    assert "Take off or change" in page.get_text()
    assert page.select_one('button[value="clear"]').get_text(strip=True) == "Take off"
    assert page.find("button", string="Apply")


def test_clear_removes(club, character, chain, player, login):
    mark(character, chain, "armor")
    response = login(player).post(url(club, character, chain), {"action": "clear"})
    assert response.status_code == 302
    assert not WornItem.objects.exists()
    assert AcChange.objects.filter(kind="removed").count() == 1


def test_hand_mode_note_and_ac_unchanged(club, character, chain, player, login):
    character.armor_class = 12
    character.save()
    before = numbers.sheet_numbers(character)[("ac", "")].total
    client = login(player)
    body = client.get(url(club, character, chain), **HX).content.decode()
    assert "Your AC is entered by hand. This item counts once you work out your AC." in body
    assert "#sheet-armor-class" in body
    client.post(url(club, character, chain), {"role": "armor"})
    assert numbers.sheet_numbers(character)[("ac", "")].total == before


def test_worked_mode_has_no_hand_note(club, character, chain, player, login):
    set_method(character, "worked")
    body = login(player).get(url(club, character, chain), **HX).content.decode()
    assert "entered by hand" not in body
