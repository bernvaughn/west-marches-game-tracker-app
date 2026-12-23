"""Full SRD kit options on the 2014 martial and caster kits and the 2024 Fighter (U881)."""

from collections import Counter
from io import StringIO

import pytest
from django.core.management import call_command

from accounts.club_seeding import seed_new_club
from accounts.models import Membership
from character_options.models import Background, CharacterClass
from core.catch_up import KEYS
from core.models import ClubCatchUp
from items.models import Item
from ledger.models import LedgerLine
from player_characters.models import Character
from starting_equipment.kits_2024_classes import CLASS_EQUIPMENT_2024
from starting_equipment.management.commands.fix_srd_kit_options import (
    OLD_2014,
    OLD_2024_FIGHTER,
)
from starting_equipment.models import (
    StartingEquipmentClassEntry,
    StartingEquipmentClassLine,
    StartingEquipmentTemplate,
)
from starting_equipment.seeding import (
    CLASS_EQUIPMENT,
    DEFAULT_TEMPLATE_NAME,
    LEGACY_TEMPLATE_NAME,
    kit_line_tuples,
)
from starting_equipment.services import apply_starting_equipment, get_choice_groups

pytestmark = [pytest.mark.django_db, pytest.mark.story("U881")]

KEY = "srd_kit_options"


def _run(club, *flags):
    out = StringIO()
    call_command("fix_srd_kit_options", "--club", club.slug, *flags, stdout=out)
    return out.getvalue()


def _entry(club, name, template=LEGACY_TEMPLATE_NAME):
    return StartingEquipmentClassEntry.objects.get(
        template__club=club, template__name=template, class_option__name=name
    )


def _rows(entry):
    return [
        (ln.item.name, ln.quantity, ln.is_choice, ln.choice_group, ln.choice_option, ln.coins_cp)
        for ln in entry.lines.select_related("item").order_by("id")
    ]


def _set_rows(club, entry, rows):
    entry.lines.all().delete()
    for name, qty, is_choice, group, option, coins in rows:
        StartingEquipmentClassLine.objects.create(
            class_entry=entry,
            item=Item.objects.get(club=club, name=name),
            quantity=qty,
            is_choice=is_choice,
            choice_group=group,
            choice_option=option,
            coins_cp=coins,
        )


@pytest.fixture
def seeded(club):
    seed_new_club(club)
    return club


@pytest.fixture
def old_club(seeded):
    for name, rows in OLD_2014.items():
        _set_rows(seeded, _entry(seeded, name), rows)
    fighter = _entry(seeded, "Fighter", DEFAULT_TEMPLATE_NAME)
    _set_rows(seeded, fighter, OLD_2024_FIGHTER)
    fighter.coins_cp = 400
    fighter.save()
    ClubCatchUp.objects.filter(club=seeded, key=KEY).delete()
    return seeded


def _lines_of(club, name, group):
    return [r for r in _rows(_entry(club, name)) if r[3] == group]


def test_new_club_2014_fighter_options(seeded):
    rows = _rows(_entry(seeded, "Fighter"))
    assert not [r for r in rows if not r[2]]
    armor = [r for r in rows if r[3] == "armor"]
    assert [(r[0], r[1], r[4]) for r in armor] == [
        ("Chain Mail", 1, ""),
        ("Leather Armor", 1, "leather"),
        ("Longbow", 1, "leather"),
        ("Arrows", 20, "leather"),
    ]
    assert [r[0] for r in rows if r[3] == "shield_or_weapon"] == [
        "Shield",
        "Longsword",
        "Battleaxe",
        "Warhammer",
        "Greatsword",
    ]
    ranged = [(r[0], r[1], r[4]) for r in rows if r[3] == "ranged"]
    assert ranged == [
        ("Light Crossbow", 1, "crossbow"),
        ("Crossbow Bolts", 20, "crossbow"),
        ("Handaxe", 2, ""),
    ]


def test_new_club_2014_paladin_cleric_sorcerer_warlock_rogue_options(seeded):
    assert "Shield" not in [r[0] for r in _rows(_entry(seeded, "Paladin")) if not r[2]]
    assert _lines_of(seeded, "Paladin", "shield_or_weapon")[0][0] == "Shield"
    for name in ("Cleric", "Sorcerer", "Warlock"):
        rows = _rows(_entry(seeded, name))
        assert "Crossbow Bolts" not in [r[0] for r in rows if not r[2]]
        crossbow = [r for r in rows if r[3] == "ranged" and r[4] == "crossbow"]
        assert [(r[0], r[1]) for r in crossbow] == [("Light Crossbow", 1), ("Crossbow Bolts", 20)]
    rogue = _rows(_entry(seeded, "Rogue"))
    assert "Arrows" not in [r[0] for r in rogue if not r[2]]
    assert "Quiver" not in [r[0] for r in rogue if not r[2]]
    assert [(r[0], r[1]) for r in rogue if r[3] == "ranged" and r[4] == "shortbow"] == [
        ("Shortbow", 1),
        ("Quiver", 1),
        ("Arrows", 20),
    ]


def _character(club, player, class_name):
    return Character.objects.create(
        club=club,
        owner=Membership.objects.get(user=player, club=club),
        name=f"{class_name} test",
        char_class=class_name,
        class_option=CharacterClass.objects.get(club=club, name=class_name),
        background="Acolyte",
        background_option=Background.objects.get(club=club, name="Acolyte"),
        level=1,
    )


def _claim_fighter(club, player, option_key=None, take_gold=frozenset()):
    template = StartingEquipmentTemplate.objects.get(club=club, name=DEFAULT_TEMPLATE_NAME)
    character = _character(club, player, "Fighter")
    picks = None
    if option_key is not None:
        picks = {}
        for group in get_choice_groups(character, template):
            if group.slug == "kit":
                wanted = 0 if option_key == "a" else 1
                picks[group.key] = group.options[wanted].line_id
            else:
                picks[group.key] = group.options[0].line_id
    result = apply_starting_equipment(character, template, None, picks, take_gold)
    items = Counter()
    coins = 0
    for ln in LedgerLine.objects.filter(entry=result.entry):
        if ln.item_id:
            items[ln.item.name] += ln.quantity
        coins += ln.coins
    return items, coins


def _background_coins(club, player):
    """Coins that the background gives: kit A coins minus the 4 GP of kit A."""
    _items, coins = _claim_fighter(club, player, "a")
    return coins - 400


def test_2024_fighter_kit_a_gives_four_gold(seeded, player):
    items, coins = _claim_fighter(seeded, player, "a")
    assert items["Chain Mail"] == 1 and items["Javelin"] == 8 and "Scimitar" not in items
    assert _entry(seeded, "Fighter", DEFAULT_TEMPLATE_NAME).coins_cp == 0
    assert coins >= 400


def test_2024_fighter_kit_b_gives_seven_items_and_eleven_gold(seeded, player):
    base = _background_coins(seeded, player)
    items, coins = _claim_fighter(seeded, player, "b")
    assert items["Studded Leather Armor"] == 1
    assert items["Scimitar"] == 1 and items["Shortsword"] == 1 and items["Longbow"] == 1
    assert items["Arrows"] == 20 and items["Quiver"] == 1
    assert items["Dungeoneer's Pack"] == 1
    assert "Chain Mail" not in items
    assert coins == base + 1100


def test_2024_fighter_gold_instead_gives_155_gp(seeded, player):
    base = _background_coins(seeded, player)
    items, coins = _claim_fighter(seeded, player, None, frozenset({"class"}))
    assert "Chain Mail" not in items and "Scimitar" not in items
    assert coins == base + 15500


def test_dry_run_writes_nothing(old_club):
    out = _run(old_club)
    assert "Kits rewritten: 7" in out
    assert _rows(_entry(old_club, "Fighter")) == OLD_2014["Fighter"]
    assert _entry(old_club, "Fighter", DEFAULT_TEMPLATE_NAME).coins_cp == 400
    assert not ClubCatchUp.objects.filter(club=old_club, key=KEY).exists()


def test_apply_records_key_moves_coins_and_is_idempotent(old_club):
    out = _run(old_club, "--apply")
    assert "Kits rewritten: 7" in out
    fighter24 = _entry(old_club, "Fighter", DEFAULT_TEMPLATE_NAME)
    assert fighter24.coins_cp == 0
    rows = _rows(fighter24)
    assert [r[5] for r in rows if r[5]] == [400, 1100]
    assert {r[3] for r in rows} == {"kit"} and {r[4] for r in rows} == {"a", "b"}
    out = _run(old_club, "--apply")
    assert "Kits rewritten: 0" in out and "already done" in out
    assert KEY in KEYS
    assert ClubCatchUp.objects.filter(club=old_club, key=KEY).exists()


def test_apply_equals_a_fresh_club(old_club):
    _run(old_club, "--apply")
    for name in OLD_2014:
        assert _rows(_entry(old_club, name)) == _fresh_rows(name, LEGACY_TEMPLATE_NAME)
    assert _rows(_entry(old_club, "Fighter", DEFAULT_TEMPLATE_NAME)) == _fresh_rows(
        "Fighter", DEFAULT_TEMPLATE_NAME
    )


def _fresh_rows(name, template):
    data = (CLASS_EQUIPMENT if template == LEGACY_TEMPLATE_NAME else CLASS_EQUIPMENT_2024)[name]
    return kit_line_tuples(data)


def test_edited_entry_is_kept_and_others_fixed(old_club):
    entry = _entry(old_club, "Paladin")
    entry.lines.order_by("id").first().delete()
    out = _run(old_club, "--apply")
    assert "Paladin: lines kept (club edit)" in out
    assert "Kits kept (club edit): 1" in out
    assert _rows(_entry(old_club, "Fighter")) == _fresh_rows("Fighter", LEGACY_TEMPLATE_NAME)


def test_2024_fighter_with_edited_coins_is_kept(old_club):
    fighter = _entry(old_club, "Fighter", DEFAULT_TEMPLATE_NAME)
    fighter.coins_cp = 500
    fighter.save()
    out = _run(old_club, "--apply")
    assert "2024 D&D Default / Fighter: lines kept (club edit)" in out
    assert _rows(fighter) == OLD_2024_FIGHTER


def test_new_club_changes_nothing(seeded):
    out = _run(seeded, "--apply")
    assert "Kits rewritten: 0" in out
    assert "Kits kept (club edit): 0" in out
