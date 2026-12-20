"""Magic step page: house look and the guided setup branch."""

import re

import pytest
from django.urls import reverse

from player_characters import setup
from starting_equipment.magic import ensure_slots, pick_item_for_slot
from starting_equipment.models import MagicStartingSlot

pytestmark = [pytest.mark.django_db, pytest.mark.story("U806")]


def step_url(club, character):
    return reverse("starting_equipment:magic_step", args=[club.slug, character.pk])


@pytest.fixture
def claimed(character_with_class_bg, magic_template):
    character = character_with_class_bg
    character.level = 5
    character.starting_equipment_claimed = True
    character.save()
    return character


def get(login, user, club, character):
    r = login(user).get(step_url(club, character))
    assert r.status_code == 200
    return r, r.content.decode()


def test_house_look_outside_setup(login, club, player, claimed):
    _, html = get(login, player, club, claimed)
    assert html.count("<h1") == 1
    assert "wm-sheet" not in html
    assert "min-width-150" not in html
    assert "wm-card" in html
    assert len(re.findall(r'class="[^"]*\bbtn-primary\b', html)) <= 1
    assert "wm-setup-progress" not in html
    assert "wm-setup-actions" not in html
    assert "Skip for now" not in html


def test_empty_state_without_slots(login, club, player, character_with_class_bg, empty_template):
    _, html = get(login, player, club, character_with_class_bg)
    assert "wm-empty" in html


def test_setup_open_slots_show_strip_and_skip(login, club, player, claimed):
    claimed.setup_open = True
    claimed.save()
    _, html = get(login, player, club, claimed)
    assert "wm-setup-progress" in html
    assert "Skip for now" in html
    assert "Continue" not in html
    following = setup.step_after(claimed, "magic")
    expected = following.url if following else setup.hub_url(claimed)
    assert f'href="{expected}">Skip for now' in html


def test_setup_all_picked_shows_continue(
    login, club, player, claimed, make_magic_item, game_master_user
):
    claimed.setup_open = True
    claimed.save()
    for slot in ensure_slots(claimed, _template(club)):
        pick_item_for_slot(slot, make_magic_item(rarity=slot.rarity), game_master_user)
    _, html = get(login, player, club, claimed)
    following = setup.step_after(claimed, "magic")
    expected = following.url if following else setup.hub_url(claimed)
    assert re.search(rf'class="btn btn-primary" href="{re.escape(expected)}">Continue', html)
    assert len(re.findall(r'class="[^"]*\bbtn-primary\b', html)) == 1


def _template(club):
    from starting_equipment.models import StartingEquipmentTemplate

    return StartingEquipmentTemplate.objects.filter(club=club, is_active=True).first()


def test_setup_locked_shows_reason_on_page(
    login, club, player, character_with_class_bg, template, class_entry, bg_entry
):
    character_with_class_bg.level = 5
    character_with_class_bg.setup_open = True
    character_with_class_bg.starting_equipment_claimed = False
    character_with_class_bg.save()
    _, html = get(login, player, club, character_with_class_bg)
    assert "Claim your starting gear first." in html
    assert not MagicStartingSlot.objects.filter(character=character_with_class_bg).exists()
    assert (
        reverse("starting_equipment:choices", args=[club.slug, character_with_class_bg.pk]) in html
    )
    assert "Go to starting gear" in html


def test_setup_pick_still_refreshes(login, club, player, claimed, make_magic_item):
    claimed.setup_open = True
    claimed.save()
    slot = ensure_slots(claimed, _template(club))[0]
    item = make_magic_item(rarity=slot.rarity)
    client = login(player)
    r = client.post(
        reverse("starting_equipment:magic_pick", args=[club.slug, claimed.pk, slot.pk]),
        {"item": item.pk},
        HTTP_HX_REQUEST="true",
    )
    assert r.status_code == 204 or "HX-Refresh" in r.headers
    slot.refresh_from_db()
    assert slot.state == "picked"
