"""Weapon mastery picks use the club catalogue and appear on the character sheet."""

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse

from character_build.choices import allowed_values, record_pick
from character_options import rules
from character_options.models import CharacterClass, OptionFeature
from items.models import Enchantment, Item
from items.services import delete_or_retire

pytestmark = pytest.mark.django_db


@pytest.fixture
def mastery(club, character):
    fighter = CharacterClass.objects.create(club=club, name="Fighter")
    character.class_option = fighter
    character.level = 4
    character.save()
    return OptionFeature.objects.create(
        club=club,
        character_class=fighter,
        name="Weapon Mastery",
        level=1,
        choice_kind="mastery",
        choice_count_kind="table",
        level_table={
            "columns": ["Masteries"],
            "rows": [{"level": 1, "values": ["3"]}, {"level": 4, "values": ["4"]}],
        },
    )


def weapon(club, name, category="martial_melee", **fields):
    fields.setdefault("mastery", "sap")
    return Item.objects.create(club=club, name=name, weapon_category=category, **fields)


@pytest.mark.story("U854")
def test_catalogue_filters_orders_and_deduplicates(club, other_club, character, mastery):
    longsword = weapon(club, "Longsword")
    weapon(club, "longsword", "martial_ranged")
    mace = weapon(club, "Mace", "simple_melee")
    spear = weapon(club, "Spear", "simple_melee")
    dart = weapon(club, "Dart", "simple_ranged", mastery="vex")
    bow = weapon(club, "Longbow", "martial_ranged", mastery="slow")
    weapon(club, "Retired sword", retired=True)
    enchantment = Enchantment.objects.create(club=club, name_pattern="{base} +1")
    weapon(club, "Longsword +1", base_item=longsword, enchantment=enchantment)
    weapon(club, "Plain sword", mastery="")
    Item.objects.create(club=club, name="Rope")
    weapon(other_club, "Foreign sword")

    values = allowed_values(character, mastery, slot=0)
    assert [entry.value for entry in values] == [mace, spear, dart, longsword, bow]
    assert (values[3].key, values[3].label) == (str(longsword.pk), "Longsword (Sap)")

    mastery.choice_from = ["simple_melee"]
    assert [v.value for v in allowed_values(character, mastery, slot=0)] == [mace, spear]


@pytest.mark.story("U854")
def test_mastery_feature_accepts_weapon_categories():
    fields = {"name": "Weapon Mastery", "level": 1, "choice_kind": "mastery", "choice_count": 3}
    for categories in ([], ["simple_melee", "martial_ranged"]):
        assert rules.feature_field_errors(dict(fields, choice_from=categories)) == {}
    errors = rules.feature_field_errors(dict(fields, choice_from=["origin"]))
    assert "weapon categories" in errors["choice_from"]


@pytest.mark.story("U854")
@pytest.mark.story("U855")
def test_level_four_picks_render_on_the_sheet(club, character, mastery, login, player):
    longsword = weapon(club, "Longsword")
    duplicate = weapon(club, "longsword", "martial_ranged")
    mace = weapon(club, "Mace", "simple_melee")
    spear = weapon(club, "Spear", "simple_melee", mastery="slow")
    dart = weapon(club, "Dart", "simple_ranged", mastery="vex")
    spare = weapon(club, "Rapier", mastery="vex")

    for slot, item in enumerate((longsword, mace, spear, dart)):
        pick = record_pick(character, mastery, slot, item, "", None)
        pick.refresh_from_db()
        assert pick.weapon == item

    with pytest.raises(ValidationError, match="That slot does not exist"):
        record_pick(character, mastery, 4, spare, "", None)

    other_feature = OptionFeature.objects.create(
        club=club,
        character_class=mastery.character_class,
        level=1,
        name="Extra Weapon Mastery",
        choice_kind="mastery",
        choice_count=1,
    )
    assert duplicate not in [v.value for v in allowed_values(character, other_feature, slot=0)]
    with pytest.raises(ValidationError, match="longsword is already a weapon mastery pick"):
        record_pick(character, other_feature, 0, duplicate, "", None)

    assert delete_or_retire(longsword) is False
    longsword.refresh_from_db()
    assert longsword.retired

    url = reverse("characters:detail", args=[club.slug, character.pk])
    response = login(player).get(url)
    assert response.status_code == 200
    html = response.content.decode()
    for label in ("Longsword (Sap)", "Mace (Sap)", "Spear (Slow)", "Dart (Vex)"):
        assert label in html
