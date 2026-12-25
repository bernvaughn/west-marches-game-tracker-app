"""SRD weapon stats on seeded items and the catch-up command."""

from io import StringIO

import pytest
from django.core.management import call_command

from accounts.club_seeding import seed_new_club
from core.models import ClubCatchUp
from items import weapons
from items.models import Item
from items.srd_weapons import _FIELDS, SRD_WEAPONS_2024, seed_srd_weapons, srd_weapons
from items.tests.factories import make_enchantment, make_generated_item

pytestmark = [pytest.mark.django_db, pytest.mark.story("U836")]

SEEDED = [
    "Battleaxe", "Club", "Dagger", "Dart", "Flail", "Greataxe", "Greatsword", "Handaxe",
    "Javelin", "Light Crossbow", "Longbow", "Longsword", "Mace", "Net", "Quarterstaff",
    "Rapier", "Scimitar", "Shortbow", "Shortsword", "Sickle", "Spear", "Warhammer",
]  # fmt: skip


def _get(club, name):
    item = Item.objects.get(club=club, name=name)
    return (
        item.weapon_category,
        item.damage_dice,
        item.damage_type,
        item.weapon_properties,
        item.range_normal_ft,
        item.range_long_ft,
        item.versatile_dice,
        item.mastery,
    )


def _blank_all(club):
    """Make the rows look as the previous release left them."""
    Item.objects.filter(club=club).update(
        weapon_category="",
        damage_dice="",
        damage_type="",
        versatile_dice="",
        weapon_properties="",
        range_normal_ft=None,
        range_long_ft=None,
        mastery="",
    )


def _club(club, edition):
    club.rules_edition = edition
    club.save()
    return club


def _old_club(club, edition="2024"):
    _club(club, edition)
    seed_new_club(club)
    _blank_all(club)
    return club


@pytest.mark.parametrize("edition", ["2014", "2024"])
def test_every_row_is_valid(edition):
    for name, w in srd_weapons(edition).items():
        assert (
            weapons.weapon_errors(
                w.category,
                w.damage_dice,
                w.damage_type,
                w.versatile_dice,
                w.properties,
                w.range_normal_ft,
                w.range_long_ft,
                w.mastery,
            )
            == {}
        ), name


def test_2024_rows_match_the_srd(club):
    _old_club(club)
    result = seed_srd_weapons(club)
    assert "Net" not in result.filled and "Net" not in result.kept
    assert _get(club, "Longsword") == (
        "martial_melee", "1d8", "slashing", "", None, None, "1d10", "sap",
    )  # fmt: skip
    assert _get(club, "Dagger") == (
        "simple_melee", "1d4", "piercing", "finesse,light,thrown", 20, 60, "", "nick",
    )  # fmt: skip
    assert _get(club, "Longbow") == (
        "martial_ranged", "1d8", "piercing", "ammunition,heavy,two_handed", 150, 600, "", "slow",
    )  # fmt: skip
    assert Item.objects.get(club=club, name="Net").weapon_category == ""


def test_blowgun_matches_the_srd(club):
    _club(club, "2024")
    Item.objects.create(club=club, name="Blowgun", value_cp=1000)
    seed_srd_weapons(club)
    assert _get(club, "Blowgun") == (
        "martial_ranged", "1", "piercing", "ammunition,loading", 25, 100, "", "vex",
    )  # fmt: skip


def test_2014_differs_for_trident_and_lance(club):
    _old_club(club, "2014")
    Item.objects.filter(club=club, name__in=["Trident", "Lance"]).delete()
    Item.objects.create(club=club, name="Trident", value_cp=500)
    Item.objects.create(club=club, name="Lance", value_cp=1000)
    seed_srd_weapons(club)
    assert _get(club, "Trident") == (
        "martial_melee", "1d6", "piercing", "thrown", 20, 60, "1d8", "",
    )  # fmt: skip
    assert _get(club, "Lance") == (
        "martial_melee", "1d12", "piercing", "reach,special", None, None, "", "",
    )  # fmt: skip


def test_net_is_filled_in_2014(club):
    _old_club(club, "2014")
    seed_srd_weapons(club)
    assert _get(club, "Net") == ("martial_ranged", "", "", "special,thrown", 5, 15, "", "")


def test_2014_mastery_is_blank(club):
    _old_club(club, "2014")
    seed_srd_weapons(club)
    assert _get(club, "Longsword")[-1] == ""
    assert _get(club, "Longsword")[6] == "1d10"


def test_club_set_row_is_kept(club):
    _old_club(club)
    Item.objects.filter(club=club, name="Longsword").update(
        weapon_category="martial_melee", damage_dice="1d12", damage_type="slashing"
    )
    result = seed_srd_weapons(club)
    assert "Longsword" in result.kept
    assert _get(club, "Longsword")[1] == "1d12"
    assert _get(club, "Longsword")[6] == ""


def test_enchanted_copy_gets_data_through_sync(club):
    _old_club(club)
    base = Item.objects.get(club=club, name="Longsword")
    ench = make_enchantment(club, name_pattern="Keen {base}", flat_cp=100, rarity="uncommon")
    generated = make_generated_item(base, ench)
    assert generated.weapon_category == ""
    seed_srd_weapons(club)
    generated.refresh_from_db()
    assert generated.weapon_category == "martial_melee"
    assert generated.damage_dice == "1d8"
    assert generated.mastery == "sap"


def test_second_run_fills_nothing(club):
    _old_club(club)
    assert seed_srd_weapons(club).filled
    again = seed_srd_weapons(club)
    assert again.filled == []
    assert again.kept


def test_seed_new_club_fills_every_weapon_2014(club):
    _club(club, "2014")
    seed_new_club(club)
    for name in SEEDED:
        assert _get(club, name)[0], name
    assert Item.objects.filter(club=club).exclude(weapon_category="").count() == 39


def test_seed_new_club_fills_38_weapons_2024(club):
    _club(club, "2024")
    seed_new_club(club)
    assert Item.objects.filter(club=club).exclude(weapon_category="").count() == 38
    assert Item.objects.get(club=club, name="Net").weapon_category == ""
    for name in SEEDED:
        if name != "Net":
            assert name in SRD_WEAPONS_2024
            assert _get(club, name)[0], name


def _run(*args):
    out = StringIO()
    call_command("seed_item_weapons", *args, stdout=out)
    return out.getvalue()


def test_dry_run_writes_nothing(club):
    _old_club(club)
    text = _run("--club", club.slug)
    assert '"Longsword": filled' in text
    assert _get(club, "Longsword") == ("", "", "", "", None, None, "", "")
    assert not ClubCatchUp.objects.filter(club=club, key="srd_item_weapons").exists()


def test_apply_fills_and_records(club):
    _old_club(club)
    text = _run("--club", club.slug, "--apply")
    assert '"Longsword": filled' in text
    assert _get(club, "Longsword")[0] == "martial_melee"
    assert ClubCatchUp.objects.filter(club=club, key="srd_item_weapons").exists()
    assert len(_FIELDS) == 8
