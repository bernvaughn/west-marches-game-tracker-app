import pytest
from django.urls import reverse

from items.models import Item

pytestmark = [pytest.mark.story("U1038"), pytest.mark.django_db]


def test_loot_cards_show_weapon_and_armour(login, club, game_master):
    sword = Item.objects.create(
        club=club,
        name="Longsword",
        weapon_category="martial_melee",
        damage_dice="1d8",
        damage_type="slashing",
        versatile_dice="1d10",
        mastery="sap",
    )
    shield = Item.objects.create(club=club, name="Shield", ac_bonus=2)
    url = reverse("items:loot_cards_print", args=[club.slug])
    html = login(game_master).get(f"{url}?qty_{sword.pk}=1&qty_{shield.pk}=1").content.decode()
    assert "1d8 slashing" in html
    assert "Versatile (1d10)" in html
    assert "Mastery: Sap" in html
    assert "+2 AC" in html
    assert "to hit" not in html
