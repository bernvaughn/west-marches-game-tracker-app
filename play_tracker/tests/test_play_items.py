"""The open play copy reads inventory live and keeps its saved attacks."""

import pytest
from django.urls import reverse

from accounts.models import Membership
from items.models import ClubWeightSettings, Item
from ledger.services import Line, record
from play_tracker.tests import factories

pytestmark = [pytest.mark.django_db, pytest.mark.story("U858")]


def test_inventory_updates_but_attacks_stay_as_saved(club, player, login):
    hero = factories.wizard(club, Membership.objects.get(user=player, club=club))
    hero.strength = 16
    hero.save(update_fields=["strength"])
    sword = Item.objects.create(
        club=club,
        name="Longsword",
        description="A blade with a silver hilt.",
        weight_hundredth_lb=300,
        weapon_category="martial_melee",
        damage_dice="1d8",
        damage_type="slashing",
        versatile_dice="1d10",
    )
    ClubWeightSettings.objects.update_or_create(club=club, defaults={"count_coin_weight": True})
    record(hero, "award", [Line(item=sword, quantity=1), Line(coins=500)])
    copy = factories.make_play_copy(hero)
    client = login(player)
    url = reverse("play_tracker:play_copy", args=[club.slug, copy.pk])

    items = client.get(url, {"tab": "items"})
    assert items.context["active_tab"] == "items"
    for text in (
        "5 gp",
        "Longsword",
        "×1",
        "A blade with a silver hilt.",
        "Versatile (1d10)",
        "Carrying 3.1 lb of 240 lb",
    ):
        assert text in items.content.decode()

    sword.description = "A blade with a brass hilt."
    sword.versatile_dice = "1d12"
    sword.save(update_fields=["description", "versatile_dice"])
    record(hero, "award", [Line(coins=100)])
    updated = client.get(url, {"tab": "items"}).content.decode()
    for text in ("6 gp", "A blade with a brass hilt.", "Versatile (1d12)", "Carrying 3.12 lb"):
        assert text in updated

    stats = client.get(url, {"tab": "stats"})
    assert stats.context["active_tab"] == "stats"
    for text in ("+6 to hit", "1d8+3 slashing damage", "1d10+3 damage with two hands"):
        assert text in stats.content.decode()

    del copy.snapshot["attacks"]
    copy.save(update_fields=["snapshot"])
    old = client.get(url, {"tab": "items"})
    assert old.status_code == 200
    assert "A blade with a brass hilt." in old.content.decode()
    assert 'id="pc-attacks-title"' not in old.content.decode()
