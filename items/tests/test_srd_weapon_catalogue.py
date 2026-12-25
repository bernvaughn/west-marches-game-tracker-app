"""A club holds every SRD weapon, and the catch-up adds the missing ones."""

import pytest
from django.core.management import call_command

from accounts.club_seeding import seed_new_club
from character_build.choices import allowed_values
from character_options.models import CharacterClass, OptionFeature
from core.catch_up import KEYS
from items.models import Item
from items.srd_weapons import MISSING_WEAPON_PRICES, srd_weapons

pytestmark = pytest.mark.django_db

_FIELDS = (
    "weapon_category",
    "damage_dice",
    "damage_type",
    "versatile_dice",
    "weapon_properties",
    "range_normal_ft",
    "range_long_ft",
    "mastery",
)


_ATTR = {"weapon_category": "category", "weapon_properties": "properties"}


def _snapshot(club):
    return {
        i.pk: Item.objects.filter(pk=i.pk).values().get() for i in Item.objects.filter(club=club)
    }


def _old_club(club):
    seed_new_club(club)
    Item.objects.filter(club=club, name__in=MISSING_WEAPON_PRICES).delete()
    club.catch_ups.all().delete()


@pytest.mark.story("U1099")
@pytest.mark.parametrize("edition", ["2024", "2014"])
def test_new_club_holds_every_srd_weapon(club, edition):
    club.rules_edition = edition
    club.save(update_fields=["rules_edition"])
    seed_new_club(club)
    table = srd_weapons(edition)
    for name, weapon in table.items():
        items = Item.objects.filter(club=club, name=name)
        assert items.count() == 1, name
        for field in _FIELDS:
            expected = getattr(weapon, _ATTR.get(field, field))
            assert getattr(items.get(), field) == expected, (name, field)
    glaive = Item.objects.get(club=club, name="Glaive")
    assert (glaive.value_cp, glaive.weight_hundredth_lb, glaive.is_srd) == (2000, 600, True)
    assert glaive.rarity == "fine"
    assert set(glaive.tags.values_list("name", flat=True)) == {"weapon", "martial", "metal"}
    assert Item.objects.get(club=club, name="Sling").weight_hundredth_lb is None
    assert Item.objects.get(club=club, name="Musket").value_cp == 50000
    assert Item.objects.get(club=club, name="Club").weapon_properties == "light"
    if edition == "2014":
        assert Item.objects.get(club=club, name="Glaive").mastery == ""
        assert Item.objects.get(club=club, name="Lance").weapon_properties == "reach,special"


@pytest.mark.story("U1100")
def test_fighter_mastery_offers_new_weapons(club, character):
    club.rules_edition = "2024"
    club.save(update_fields=["rules_edition"])
    seed_new_club(club)
    character.class_option = CharacterClass.objects.get(club=club, name="Fighter")
    character.level = 4
    character.rules_edition = "2024"
    character.save()
    feature = OptionFeature.objects.get(
        club=club, character_class=character.class_option, name="Weapon Mastery"
    )
    labels = {v.label.split(" (")[0] for v in allowed_values(character, feature, slot=0)}
    assert {"Glaive", "Halberd", "Maul"} <= labels


@pytest.mark.story("U1101")
def test_catch_up_dry_run_then_apply(club):
    _old_club(club)
    call_command("seed_item_weapons", club=club.slug)
    assert not Item.objects.filter(club=club, name="Glaive").exists()
    assert not club.catch_ups.filter(key="srd_weapon_catalogue").exists()
    call_command("seed_item_weapons", club=club.slug, apply=True)
    assert Item.objects.filter(club=club, name__in=MISSING_WEAPON_PRICES).count() == 17
    assert Item.objects.get(club=club, name="Maul").tags.filter(name="martial").exists()
    assert club.catch_ups.filter(key="srd_weapon_catalogue").exists()
    count = Item.objects.filter(club=club).count()
    call_command("seed_item_weapons", club=club.slug, apply=True)
    assert Item.objects.filter(club=club).count() == count


@pytest.mark.story("U1101")
def test_catch_up_keeps_existing_items(club):
    _old_club(club)
    Item.objects.create(
        club=club, name="glaive", value_cp=1, weapon_category="martial_melee", damage_dice="1d6"
    )
    Item.objects.create(
        club=club, name="Maul", retired=True, weapon_category="martial_melee", damage_dice="1d6"
    )
    Item.objects.filter(club=club, name="Longsword").update(damage_dice="2d6")
    before = _snapshot(club)
    call_command("seed_item_weapons", club=club.slug, apply=True)
    after = _snapshot(club)
    for pk, row in before.items():
        assert after[pk] == row
    assert Item.objects.filter(club=club, name__iexact="glaive").count() == 1
    assert Item.objects.filter(club=club, name__iexact="maul").count() == 1


@pytest.mark.story("U1101")
def test_catch_up_key_is_registered():
    assert "srd_weapon_catalogue" in KEYS
