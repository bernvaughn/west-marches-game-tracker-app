"""Tests for generated item details page and modal (U212)."""

import pytest
from django.urls import reverse

from items.models import Item
from items.tests.factories import make_enchantment, make_generated_item

pytestmark = [pytest.mark.django_db]


def _detail_url(club, pk):
    return reverse("items:detail", args=[club.slug, pk])


def _modal_url(club, pk):
    return reverse("items:details_modal", args=[club.slug, pk])


def _base_item_link(club, base_pk):
    """Return the expected href for a base item link."""
    return f'href="/c/{club.slug}/items/{base_pk}/"'


def test_generated_item_detail_page_shows_base_link_enchantment_choice(
    login, club, game_master, other_club
):
    """Details page shows base item link, enchantment pattern, and choice."""
    base = Item.objects.create(club=club, name="Longsword", value_cp=1500)
    enchantment = make_enchantment(
        club,
        name_pattern="{base} +1",
        flat_cp=100,
        choice_label="Resistance type",
        choices=["Fire", "Cold"],
    )
    gen = make_generated_item(base, enchantment, choice="Fire")
    assert gen.base_item == base
    assert gen.enchantment == enchantment
    assert gen.enchantment_choice == "Fire"

    resp = login(game_master).get(_detail_url(club, gen.pk))
    assert resp.status_code == 200
    content = resp.content.decode()
    # Base item link
    assert _base_item_link(club, base.pk) in content
    assert "Longsword" in content
    # Enchantment pattern
    assert "{base} +1" in content or "Longsword +1" in content
    assert "Enchantment" in content
    # Choice
    assert "Resistance type" in content
    assert "Fire" in content


def test_generated_item_modal_shows_base_link_enchantment_choice(login, club, game_master):
    """Details modal shows base item link, enchantment pattern, and choice."""
    base = Item.objects.create(club=club, name="Armor", value_cp=1000)
    enchantment = make_enchantment(
        club,
        name_pattern="Mithral {base}",
        flat_cp=500,
        choices=["Fire", "Cold"],
    )
    gen = make_generated_item(base, enchantment, choice="Cold")

    resp = login(game_master).get(_modal_url(club, gen.pk), HTTP_HX_REQUEST="true")
    assert resp.status_code == 200
    content = resp.content.decode()
    # Base item link
    assert _base_item_link(club, base.pk) in content
    assert "Armor" in content
    # Enchantment pattern
    assert "Mithral {base}" in content
    # Choice
    assert "Choice" in content or "Resistance type" in content
    assert "Cold" in content


def test_plain_item_detail_shows_no_enchantment_fields(login, club, game_master):
    """Plain (non-generated) item does not show base/enchantment/choice."""
    item = Item.objects.create(club=club, name="Rope", value_cp=100)

    resp = login(game_master).get(_detail_url(club, item.pk))
    assert resp.status_code == 200
    content = resp.content.decode()
    assert "Base item" not in content
    assert "Enchantment" not in content
    assert "Choice" not in content


def test_generated_item_gm_details_hidden_for_player(login, club, player):
    """GM-only details from base+enchantment are hidden from players."""
    base = Item.objects.create(club=club, name="Sword", value_cp=100, gm_details="Base secret")
    enchantment = make_enchantment(club, gm_details="Enchant secret")
    gen = make_generated_item(base, enchantment)

    resp = login(player).get(_detail_url(club, gen.pk))
    assert resp.status_code == 200
    content = resp.content.decode()
    assert "Base secret" not in content
    assert "Enchant secret" not in content
    assert "GM-only" not in content


def test_generated_item_gm_details_shown_for_gm(login, club, game_master):
    """GM-only details from base+enchantment are shown for GM."""
    base = Item.objects.create(club=club, name="Sword", value_cp=100, gm_details="Base secret")
    enchantment = make_enchantment(club, gm_details="Enchant secret")
    gen = make_generated_item(base, enchantment)

    resp = login(game_master).get(_detail_url(club, gen.pk))
    assert resp.status_code == 200
    content = resp.content.decode()
    assert "GM-only" in content
    assert "Base secret" in content
    assert "Enchant secret" in content


def test_retired_base_not_linked_for_player(login, club, player, character):
    """Retired base item is not linked for players who hold the generated item."""
    # Create generated item first, then retire the base
    base = Item.objects.create(club=club, name="Old Sword", value_cp=100)
    enchantment = make_enchantment(club)
    gen = make_generated_item(base, enchantment)
    # Now retire the base (cascade retires the generated item)
    base.retired = True
    base.save()
    # Player holds the generated item
    from ledger.services import Line, record

    record(character, "award", [Line(item=gen, quantity=1)])

    resp = login(player).get(_detail_url(club, gen.pk))
    assert resp.status_code == 200
    content = resp.content.decode()
    # Base name shown but not linked
    assert "Old Sword" in content
    assert _base_item_link(club, base.pk) not in content


def test_retired_base_not_held_404_for_player(login, club, player):
    """Retired generated item is 404 for players who do not hold it."""
    base = Item.objects.create(club=club, name="Old Sword", value_cp=100)
    enchantment = make_enchantment(club)
    gen = make_generated_item(base, enchantment)
    base.retired = True
    base.save()

    resp = login(player).get(_detail_url(club, gen.pk))
    assert resp.status_code == 404


def test_retired_base_linked_for_admin(login, club, club_admin):
    """Retired base item is linked for admin (admin can see retired)."""
    # Create generated item first, then retire the base
    base = Item.objects.create(club=club, name="Old Sword", value_cp=100)
    enchantment = make_enchantment(club)
    gen = make_generated_item(base, enchantment)
    # Now retire the base
    base.retired = True
    base.save()

    resp = login(club_admin).get(_detail_url(club, gen.pk))
    assert resp.status_code == 200
    content = resp.content.decode()
    assert "Old Sword" in content
    assert _base_item_link(club, base.pk) in content


def test_second_club_cannot_access_generated_item(login, club, game_master, other_club):
    """Generated item from other club is not accessible."""
    base = Item.objects.create(club=other_club, name="Other Sword", value_cp=100)
    enchantment = make_enchantment(other_club)
    gen = make_generated_item(base, enchantment)

    resp = login(game_master).get(_detail_url(club, gen.pk))
    assert resp.status_code == 404
