"""Club admins edit weapon data on the item form; enchanted copies keep it."""

import pytest
from django.urls import reverse

from items.enchanting import sync_generated_items
from items.models import Item
from items.tests.factories import make_enchantment, make_generated_item

pytestmark = pytest.mark.django_db


def form_data(**kw):
    data = {"name": "Longsword", "value": "15", "weight_units": "1", "value_units": "1"}
    data.update(kw)
    return data


def make_sword(club, **kw):
    fields = {
        "weapon_category": "martial_melee",
        "damage_dice": "1d8",
        "damage_type": "slashing",
        "versatile_dice": "1d10",
        "mastery": "sap",
    }
    fields.update(kw)
    return Item.objects.create(club=club, name="Longsword", value_cp=1500, **fields)


@pytest.mark.story("U835")
def test_create_and_edit_a_weapon(club, club_admin_client):
    r = club_admin_client.post(
        reverse("items:create", args=[club.slug]),
        form_data(
            weapon_category="martial_ranged",
            damage_dice="1d8",
            damage_type="piercing",
            weapon_properties=["two_handed", "ammunition", "heavy"],
            range_normal_ft="150",
            range_long_ft="600",
            mastery="slow",
        ),
    )
    assert r.status_code == 302, r.context["form"].errors if r.context else r
    item = Item.objects.get(club=club, name="Longsword")
    assert item.weapon_properties == "ammunition,heavy,two_handed"
    assert (item.range_normal_ft, item.range_long_ft, item.mastery) == (150, 600, "slow")
    r = club_admin_client.post(
        reverse("items:edit", args=[club.slug, item.pk]),
        form_data(weapon_category="simple_melee", damage_dice="2d6", damage_type="slashing"),
    )
    assert r.status_code == 302
    item.refresh_from_db()
    assert (item.weapon_category, item.damage_dice, item.weapon_properties) == (
        "simple_melee",
        "2d6",
        "",
    )
    assert item.range_normal_ft is None


@pytest.mark.story("U835")
def test_edit_page_ticks_saved_properties(club, club_admin_client):
    item = make_sword(club, weapon_properties="finesse,light")
    html = club_admin_client.get(reverse("items:edit", args=[club.slug, item.pk])).content.decode()
    assert html.count(" checked") >= 2
    assert "ammunition" in html


@pytest.mark.story("U835")
def test_bad_range_and_dice_show_field_errors(club, club_admin_client):
    r = club_admin_client.post(
        reverse("items:create", args=[club.slug]),
        form_data(
            weapon_category="martial_ranged",
            damage_dice="9x9",
            range_normal_ft="100",
            range_long_ft="50",
        ),
    )
    assert r.status_code == 200
    errors = r.context["form"].errors
    assert "damage_dice" in errors
    assert "range_long_ft" in errors or "range_normal_ft" in errors
    assert "data-item-weapon open" in r.content.decode()
    assert not Item.objects.filter(club=club, name="Longsword").exists()


@pytest.mark.story("U835")
def test_weapon_block_closed_for_plain_item_open_for_weapon(club, club_admin_client):
    plain = Item.objects.create(club=club, name="Rope", value_cp=1)
    html = club_admin_client.get(reverse("items:edit", args=[club.slug, plain.pk])).content.decode()
    assert "data-item-weapon>" in html
    sword = make_sword(club)
    html = club_admin_client.get(reverse("items:edit", args=[club.slug, sword.pk])).content.decode()
    assert "data-item-weapon open>" in html


@pytest.mark.story("U835")
def test_enchanted_copy_carries_and_syncs_weapon_data(club):
    sword = make_sword(club, weapon_properties="finesse")
    ench = make_enchantment(club)
    copy = make_generated_item(sword, ench)
    assert (copy.weapon_category, copy.damage_dice, copy.mastery) == ("martial_melee", "1d8", "sap")
    sword.damage_dice = "1d12"
    sword.save()
    sync_generated_items(base=sword)
    copy.refresh_from_db()
    assert copy.damage_dice == "1d12"
