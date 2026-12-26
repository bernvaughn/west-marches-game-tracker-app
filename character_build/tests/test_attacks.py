import pytest

from character_build.attacks import attack_rows
from character_options.effects import normalize
from character_options.models import CharacterClass, OptionFeature, Species
from items.models import Enchantment, Item, ItemTag
from ledger.services import Line, record
from player_characters.models import CharacterAddedClass

pytestmark = [pytest.mark.story("U837"), pytest.mark.django_db]


def make(club, name, **fields):
    return Item.objects.create(club=club, name=name, **fields)


def give(character, item, n=1):
    record(character, "award", [Line(item=item, quantity=n)])


@pytest.fixture
def hero(character):
    character.level = 1
    character.strength = 16
    character.dexterity = 10
    character.save()
    return character


def longsword(club):
    return make(
        club,
        "Longsword",
        weapon_category="martial_melee",
        damage_dice="1d8",
        damage_type="slashing",
        versatile_dice="1d10",
    )


def test_longsword(club, hero):
    give(hero, longsword(club))
    (row,) = attack_rows(hero)
    assert row.bonus == 5
    assert row.bonus_text == "+5"
    assert row.damage == "1d8+3 slashing"
    assert row.versatile_damage == "1d10+3"
    assert row.ability == "str"
    assert row.working == "Strength +3, proficiency +2"
    assert row.as_dict()["name"] == "Longsword"


def test_finesse_picks_higher_dex(club, hero):
    hero.dexterity = 18
    hero.save()
    give(
        hero,
        make(
            club,
            "Rapier",
            weapon_category="martial_melee",
            damage_dice="1d8",
            damage_type="piercing",
            weapon_properties="finesse",
        ),
    )
    (row,) = attack_rows(hero)
    assert row.ability == "dex"
    assert row.bonus == 6


def test_ranged_uses_dex(club, hero):
    hero.dexterity = 14
    hero.save()
    give(
        hero,
        make(
            club,
            "Longbow",
            weapon_category="martial_ranged",
            damage_dice="1d8",
            damage_type="piercing",
        ),
    )
    (row,) = attack_rows(hero)
    assert row.ability == "dex"
    assert row.damage == "1d8+2 piercing"


def test_thrown_uses_strength(club, hero):
    hero.dexterity = 18
    hero.save()
    give(
        hero,
        make(
            club,
            "Handaxe",
            weapon_category="simple_melee",
            damage_dice="1d6",
            damage_type="slashing",
            weapon_properties="light,thrown",
            range_normal_ft=20,
            range_long_ft=60,
        ),
    )
    (row,) = attack_rows(hero)
    assert row.ability == "str"


def test_magic_tag_adds_to_both(club, hero):
    item = longsword(club)
    item.tags.add(ItemTag.objects.create(club=club, name="+1"))
    give(hero, item)
    (row,) = attack_rows(hero)
    assert row.bonus == 6
    assert row.damage == "1d8+4 slashing"
    assert row.working == "Strength +3, proficiency +2, magic +1"


def test_flat_damage(club, hero):
    hero.dexterity = 14
    hero.save()
    give(
        hero,
        make(
            club,
            "Blowgun",
            weapon_category="simple_ranged",
            damage_dice="1",
            damage_type="piercing",
        ),
    )
    (row,) = attack_rows(hero)
    assert row.damage == "1+2 piercing"


def test_negative_modifier(club, hero):
    hero.strength = 8
    hero.save()
    give(hero, longsword(club))
    (row,) = attack_rows(hero)
    assert row.damage == "1d8−1 slashing"


def test_net_has_no_damage(club, hero):
    give(hero, make(club, "Net", weapon_category="martial_ranged"))
    (row,) = attack_rows(hero)
    assert row.damage == ""
    assert row.versatile_damage == ""


def test_blank_score(club, hero):
    hero.strength = None
    hero.save()
    give(hero, longsword(club))
    (row,) = attack_rows(hero)
    assert row.bonus is None
    assert row.bonus_text == ""
    assert row.damage == "1d8 slashing"


def test_no_longer_owned(club, hero):
    item = longsword(club)
    give(hero, item)
    record(hero, "consumed", [Line(item=item, quantity=-1)])
    assert attack_rows(hero) == []


def test_non_weapon_gives_no_row(club, hero, item):
    give(hero, item)
    assert attack_rows(hero) == []


def test_2014_club_shows_no_mastery(club, hero):
    item = longsword(club)
    item.mastery = "sap"
    item.save()
    give(hero, item)
    hero.rules_edition = "2014"
    hero.save()
    (row,) = attack_rows(hero)
    assert "Mastery" not in row.properties
    hero.rules_edition = "2024"
    hero.save()
    (row,) = attack_rows(hero)
    assert "Mastery: Sap" in row.properties


def test_query_count_is_flat(club, hero, django_assert_max_num_queries):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    give(hero, longsword(club))
    with CaptureQueriesContext(connection) as one:
        attack_rows(hero)
    for name in ("Axe", "Mace"):
        item = make(club, name, weapon_category="simple_melee", damage_dice="1d6", damage_type="x")
        item.tags.add(ItemTag.objects.create(club=club, name=f"+1 {name}"))
        give(hero, item)
    with CaptureQueriesContext(connection) as three:
        rows = attack_rows(hero)
    assert len(rows) == 3
    assert len(three) <= len(one)


def _trainer(club, hero, effects, **kw):
    fighter = CharacterClass.objects.create(club=club, name="Trainer")
    OptionFeature.objects.create(
        club=club,
        character_class=fighter,
        name=kw.pop("name", "Weapon training"),
        level=1,
        effects=normalize(effects),
    )
    hero.class_option = fighter
    hero.save()
    return fighter


def _weapon(club, name, category, properties="", **fields):
    return make(
        club,
        name,
        weapon_category=category,
        damage_dice="1d8",
        damage_type="slashing",
        weapon_properties=properties,
        **fields,
    )


def test_attack_effect_adds_to_ranged_rows_only(club, hero):
    _trainer(club, hero, [{"target": "attack", "key": "ranged", "amount": "fixed", "value": 2}])
    hero.dexterity = 16
    hero.save()
    give(hero, _weapon(club, "Longbow", "martial_ranged", "ammunition"))
    give(hero, longsword(club))
    rows = {row.name: row for row in attack_rows(hero)}
    assert rows["Longbow"].bonus == 3 + 2 + 2
    assert rows["Longbow"].working == "Dexterity +3, proficiency +2, Weapon training +2"
    assert rows["Longsword"].bonus == 5


def test_untrained_weapon_has_no_proficiency(club, hero):
    _trainer(club, hero, [{"target": "weapon_training", "key": "simple", "amount": "proficient"}])
    give(hero, longsword(club))
    give(hero, _weapon(club, "Club", "simple_melee"))
    rows = {row.name: row for row in attack_rows(hero)}
    assert rows["Longsword"].bonus == 3
    assert rows["Longsword"].working == "Strength +3, not proficient"
    assert rows["Club"].bonus == 5


def test_finesse_or_light_key(club, hero):
    _trainer(
        club,
        hero,
        [{"target": "weapon_training", "key": "martial_finesse_or_light", "amount": "proficient"}],
    )
    give(hero, _weapon(club, "Rapier", "martial_melee", "finesse"))
    give(hero, longsword(club))
    rows = {row.name: row for row in attack_rows(hero)}
    assert "proficiency +2" in rows["Rapier"].working
    assert rows["Longsword"].working.endswith("not proficient")


def test_name_key_covers_an_enchanted_item(club, hero):
    _trainer(
        club, hero, [{"target": "weapon_training", "key": "longsword", "amount": "proficient"}]
    )
    base = longsword(club)
    enchantment = Enchantment.objects.create(club=club, name_pattern="Flame {base}")
    magic = _weapon(
        club, "Flame Longsword", "martial_melee", base_item=base, enchantment=enchantment
    )
    give(hero, magic)
    (row,) = attack_rows(hero)
    assert "proficiency +2" in row.working


def test_no_class_training_keeps_old_rule(club, hero):
    fighter = CharacterClass.objects.create(club=club, name="Custom")
    hero.class_option = fighter
    hero.save()
    OptionFeature.objects.create(
        club=club,
        character_class=fighter,
        name="Other",
        level=1,
        effects=normalize([{"target": "attack", "key": "melee", "amount": "fixed", "value": 1}]),
    )
    give(hero, longsword(club))
    (row,) = attack_rows(hero)
    assert row.working == "Strength +3, proficiency +2, Other +1"


def test_species_training_does_not_switch_off_proficiency(club, hero):
    species = Species.objects.create(club=club, name="Elf")
    OptionFeature.objects.create(
        club=club,
        species=species,
        name="Elf Weapon Training",
        level=1,
        effects=normalize(
            [{"target": "weapon_training", "key": "longsword", "amount": "proficient"}]
        ),
    )
    hero.species_option = species
    hero.save()
    give(hero, _weapon(club, "Club", "simple_melee"))
    (row,) = attack_rows(hero)
    assert row.working == "Strength +3, proficiency +2"


def test_species_key_counts_once_class_trains(club, hero):
    _trainer(club, hero, [{"target": "weapon_training", "key": "simple", "amount": "proficient"}])
    species = Species.objects.create(club=club, name="Elf")
    OptionFeature.objects.create(
        club=club,
        species=species,
        name="Elf Weapon Training",
        level=1,
        effects=normalize(
            [{"target": "weapon_training", "key": "longsword", "amount": "proficient"}]
        ),
    )
    hero.species_option = species
    hero.save()
    give(hero, longsword(club))
    (row,) = attack_rows(hero)
    assert row.working == "Strength +3, proficiency +2"


def test_added_class_key_counts_once_class_trains(club, hero):
    _trainer(club, hero, [{"target": "weapon_training", "key": "simple", "amount": "proficient"}])
    other = CharacterClass.objects.create(club=club, name="Added")
    OptionFeature.objects.create(
        club=club,
        character_class=other,
        name="Multiclass Added Traits",
        level=1,
        class_role="added",
        effects=normalize(
            [{"target": "weapon_training", "key": "martial", "amount": "proficient"}]
        ),
    )
    CharacterAddedClass.objects.create(character=hero, character_class=other, levels=1, position=1)
    give(hero, longsword(club))
    (row,) = attack_rows(hero)
    assert row.working == "Strength +3, proficiency +2"


def test_rows_say_whether_the_character_is_trained(club, hero):
    _trainer(club, hero, [{"target": "weapon_training", "key": "simple", "amount": "proficient"}])
    give(hero, longsword(club))
    give(hero, _weapon(club, "Club", "simple_melee"))
    rows = {row.name: row for row in attack_rows(hero)}
    assert rows["Longsword"].trained is False
    assert rows["Club"].trained is True
