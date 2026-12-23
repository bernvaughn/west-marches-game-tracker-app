"""Tests for multi-line choice options in starting equipment.

Covers:
- Grouping choice lines into options by choice_group + choice_option.
- Claiming all lines of a picked option.
- Line coins_cp adding to claim coins and preview.
- Old data with blank choice_option working unchanged.
- Story U881.
"""

import pytest

from accounts.models import Membership
from items.models import Item
from player_characters.models import Character
from starting_equipment.models import (
    StartingEquipmentClassEntry,
    StartingEquipmentClassLine,
)
from starting_equipment.services import (
    InvalidChoices,
    apply_starting_equipment,
    get_choice_groups,
    grant_preview,
)

pytestmark = [pytest.mark.django_db, pytest.mark.story("U881")]


def make_class_entry(template, *, class_option, coins_cp=0):
    return StartingEquipmentClassEntry.objects.create(
        template=template,
        class_option=class_option,
        min_level=1,
        max_level=20,
        coins_cp=coins_cp,
    )


def make_class_line(
    class_entry, item, *, is_choice=False, choice_group="", choice_option="", quantity=1, coins_cp=0
):
    return StartingEquipmentClassLine.objects.create(
        class_entry=class_entry,
        item=item,
        quantity=quantity,
        is_choice=is_choice,
        choice_group=choice_group,
        choice_option=choice_option,
        coins_cp=coins_cp,
    )


def make_character(club, player, class_option, bg_option):
    owner, _ = Membership.objects.get_or_create(user=player, club=club)
    return Character.objects.create(
        club=club,
        owner=owner,
        name="Test Character",
        char_class=class_option.name,
        class_option=class_option,
        background=bg_option.name,
        background_option=bg_option,
        level=1,
    )


# ---------------------------------------------------------------------------
# get_choice_groups grouping
# ---------------------------------------------------------------------------


class TestChoiceGrouping:
    def test_3_line_plus_1_line_option_gives_2_options(
        self, club, template, class_option_fighter, bg_option_acolyte, player
    ):
        chain_mail = Item.objects.create(club=club, name="Chain Mail", value_cp=7500)
        leather_armor = Item.objects.create(club=club, name="Leather Armor", value_cp=1000)
        longbow = Item.objects.create(club=club, name="Longbow", value_cp=750)
        arrow = Item.objects.create(club=club, name="Arrow", value_cp=5)

        class_entry = make_class_entry(template, class_option=class_option_fighter)
        # Option A: Chain Mail alone
        make_class_line(
            class_entry,
            chain_mail,
            is_choice=True,
            choice_group="armor",
            choice_option="A",
        )
        # Option B: Leather Armor + Longbow + 20 Arrows
        make_class_line(
            class_entry,
            leather_armor,
            is_choice=True,
            choice_group="armor",
            choice_option="B",
        )
        make_class_line(
            class_entry,
            longbow,
            is_choice=True,
            choice_group="armor",
            choice_option="B",
        )
        make_class_line(
            class_entry,
            arrow,
            is_choice=True,
            choice_group="armor",
            choice_option="B",
            quantity=20,
        )

        character = make_character(
            club,
            player,
            class_option_fighter,
            bg_option_acolyte,
        )

        groups = get_choice_groups(character, template)
        assert len(groups) == 1
        group = groups[0]
        assert group.key == "class:armor"
        assert len(group.options) == 2

        # Options ordered by lowest line id; first option is default.
        option_ids = [o.line_id for o in group.options]
        assert option_ids == sorted(option_ids)
        assert group.options[0].lines == ((chain_mail, 1),)
        assert group.options[0].coins_cp == 0
        assert len(group.options[1].lines) == 3
        assert group.options[1].lines[0][0].name == "Leather Armor"
        assert group.options[1].lines[0][1] == 1
        assert group.options[1].lines[1][0].name == "Longbow"
        assert group.options[1].lines[1][1] == 1
        assert group.options[1].lines[2][0].name == "Arrow"
        assert group.options[1].lines[2][1] == 20

    def test_blank_choice_option_line_stands_alone(
        self, club, template, class_option_fighter, bg_option_acolyte, player
    ):
        item_a = Item.objects.create(club=club, name="Item A", value_cp=100)
        item_b = Item.objects.create(club=club, name="Item B", value_cp=200)

        class_entry = make_class_entry(template, class_option=class_option_fighter)
        make_class_line(
            class_entry,
            item_a,
            is_choice=True,
            choice_group="armor",
            choice_option="",  # blank -> standalone option
        )
        make_class_line(
            class_entry,
            item_b,
            is_choice=True,
            choice_group="armor",
            choice_option="",  # blank -> standalone option
        )

        character = make_character(
            club,
            player,
            class_option_fighter,
            bg_option_acolyte,
        )

        groups = get_choice_groups(character, template)
        assert len(groups) == 1
        group = groups[0]
        assert len(group.options) == 2
        assert group.options[0].lines == ((item_a, 1),)
        assert group.options[1].lines == ((item_b, 1),)

    def test_item_in_two_options_of_one_group(
        self, club, template, class_option_fighter, bg_option_acolyte, player
    ):
        pack_a = Item.objects.create(club=club, name="Dungeoneer's Pack", value_cp=1200)
        pack_b = Item.objects.create(club=club, name="Dungeoneer's Pack", value_cp=1200)

        class_entry = make_class_entry(template, class_option=class_option_fighter)
        make_class_line(
            class_entry,
            pack_a,
            is_choice=True,
            choice_group="pack",
            choice_option="A",
        )
        make_class_line(
            class_entry,
            pack_b,
            is_choice=True,
            choice_group="pack",
            choice_option="B",
        )

        character = make_character(
            club,
            player,
            class_option_fighter,
            bg_option_acolyte,
        )

        groups = get_choice_groups(character, template)
        assert len(groups) == 1
        group = groups[0]
        assert len(group.options) == 2
        assert group.options[0].lines == ((pack_a, 1),)
        assert group.options[1].lines == ((pack_b, 1),)


# ---------------------------------------------------------------------------
# apply_starting_equipment
# ---------------------------------------------------------------------------


class TestClaimGrantsAllLines:
    def test_pick_first_option_grants_all_3_lines(
        self, club, template, class_option_fighter, bg_option_acolyte, player
    ):
        chain_mail = Item.objects.create(club=club, name="Chain Mail", value_cp=7500)
        leather_armor = Item.objects.create(club=club, name="Leather Armor", value_cp=1000)
        longbow = Item.objects.create(club=club, name="Longbow", value_cp=750)
        arrow = Item.objects.create(club=club, name="Arrow", value_cp=5)

        class_entry = make_class_entry(template, class_option=class_option_fighter)
        line_a = make_class_line(
            class_entry,
            chain_mail,
            is_choice=True,
            choice_group="armor",
            choice_option="A",
        )
        make_class_line(
            class_entry,
            leather_armor,
            is_choice=True,
            choice_group="armor",
            choice_option="B",
        )
        make_class_line(
            class_entry,
            longbow,
            is_choice=True,
            choice_group="armor",
            choice_option="B",
        )
        make_class_line(
            class_entry,
            arrow,
            is_choice=True,
            choice_group="armor",
            choice_option="B",
            quantity=20,
        )

        character = make_character(
            club,
            player,
            class_option_fighter,
            bg_option_acolyte,
        )

        # Pick option A (first option, line_id = line_a.id)
        result = apply_starting_equipment(
            character,
            template,
            None,
            picks={"class:armor": line_a.id},
        )
        entry = result.entry
        assert entry is not None
        item_lines = entry.lines.select_related("item").filter(item__isnull=False)
        names = {(line.item.name, line.quantity) for line in item_lines}
        assert ("Chain Mail", 1) in names
        assert ("Leather Armor", 1) not in names
        assert ("Longbow", 1) not in names
        assert ("Arrow", 20) not in names

    def test_pick_second_option_grants_all_3_lines(
        self, club, template, class_option_fighter, bg_option_acolyte, player
    ):
        chain_mail = Item.objects.create(club=club, name="Chain Mail", value_cp=7500)
        leather_armor = Item.objects.create(club=club, name="Leather Armor", value_cp=1000)
        longbow = Item.objects.create(club=club, name="Longbow", value_cp=750)
        arrow = Item.objects.create(club=club, name="Arrow", value_cp=5)

        class_entry = make_class_entry(template, class_option=class_option_fighter)
        make_class_line(
            class_entry,
            chain_mail,
            is_choice=True,
            choice_group="armor",
            choice_option="A",
        )
        line_b1 = make_class_line(
            class_entry,
            leather_armor,
            is_choice=True,
            choice_group="armor",
            choice_option="B",
        )
        make_class_line(
            class_entry,
            longbow,
            is_choice=True,
            choice_group="armor",
            choice_option="B",
        )
        make_class_line(
            class_entry,
            arrow,
            is_choice=True,
            choice_group="armor",
            choice_option="B",
            quantity=20,
        )

        character = make_character(
            club,
            player,
            class_option_fighter,
            bg_option_acolyte,
        )

        # Pick option B. The option id is line_b1.id (lowest id among option B's lines).
        result = apply_starting_equipment(
            character,
            template,
            None,
            picks={"class:armor": line_b1.id},
        )
        entry = result.entry
        assert entry is not None
        item_lines = entry.lines.select_related("item").filter(item__isnull=False)
        names = {(line.item.name, line.quantity) for line in item_lines}
        assert ("Leather Armor", 1) in names
        assert ("Longbow", 1) in names
        assert ("Arrow", 20) in names
        assert ("Chain Mail", 1) not in names

    def test_non_lowest_line_id_refused(
        self, club, template, class_option_fighter, bg_option_acolyte, player
    ):
        chain_mail = Item.objects.create(club=club, name="Chain Mail", value_cp=7500)
        leather_armor = Item.objects.create(club=club, name="Leather Armor", value_cp=1000)
        longbow = Item.objects.create(club=club, name="Longbow", value_cp=750)

        class_entry = make_class_entry(template, class_option=class_option_fighter)
        make_class_line(
            class_entry,
            chain_mail,
            is_choice=True,
            choice_group="armor",
            choice_option="A",
        )
        make_class_line(
            class_entry,
            leather_armor,
            is_choice=True,
            choice_group="armor",
            choice_option="B",
        )
        line_b2 = make_class_line(
            class_entry,
            longbow,
            is_choice=True,
            choice_group="armor",
            choice_option="B",
        )

        character = make_character(
            club,
            player,
            class_option_fighter,
            bg_option_acolyte,
        )

        # Pick line_b2.id which is NOT the option id (option id = line_b1.id).
        with pytest.raises(InvalidChoices):
            apply_starting_equipment(
                character,
                template,
                None,
                picks={"class:armor": line_b2.id},
            )


# ---------------------------------------------------------------------------
# Line coins_cp
# ---------------------------------------------------------------------------


class TestLineCoins:
    def test_line_coins_add_to_claim(
        self, club, template, class_option_fighter, bg_option_acolyte, player
    ):
        leather_armor = Item.objects.create(club=club, name="Leather Armor", value_cp=1000)

        class_entry = make_class_entry(template, class_option=class_option_fighter)
        make_class_line(
            class_entry,
            leather_armor,
            is_choice=True,
            choice_group="armor",
            choice_option="A",
            coins_cp=500,
        )

        character = make_character(
            club,
            player,
            class_option_fighter,
            bg_option_acolyte,
        )

        line_id = StartingEquipmentClassLine.objects.get(item=leather_armor).id
        result = apply_starting_equipment(
            character,
            template,
            None,
            picks={"class:armor": line_id},
        )
        entry = result.entry
        assert entry is not None
        coin_line = entry.lines.filter(item__isnull=True).first()
        assert coin_line is not None
        assert coin_line.coins == 500

    def test_line_coins_add_to_grant_preview(
        self, club, template, class_option_fighter, bg_option_acolyte, player
    ):
        leather_armor = Item.objects.create(club=club, name="Leather Armor", value_cp=1000)

        class_entry = make_class_entry(template, class_option=class_option_fighter)
        make_class_line(
            class_entry,
            leather_armor,
            is_choice=True,
            choice_group="armor",
            choice_option="A",
            coins_cp=500,
        )

        character = make_character(
            club,
            player,
            class_option_fighter,
            bg_option_acolyte,
        )

        items, coins = grant_preview(character, template)
        assert coins == 500

    def test_gold_instead_of_kit_adds_no_line_coins(
        self, club, template, class_option_fighter, bg_option_acolyte, player
    ):
        leather_armor = Item.objects.create(club=club, name="Leather Armor", value_cp=1000)

        class_entry = make_class_entry(
            template,
            class_option=class_option_fighter,
            coins_cp=0,
        )
        make_class_line(
            class_entry,
            leather_armor,
            is_choice=True,
            choice_group="armor",
            choice_option="A",
            coins_cp=500,
        )
        class_entry.gold_option_cp = 15500  # 155 GP
        class_entry.save()

        character = make_character(
            club,
            player,
            class_option_fighter,
            bg_option_acolyte,
        )

        result = apply_starting_equipment(
            character,
            template,
            None,
            take_gold=frozenset({"class"}),
        )
        entry = result.entry
        assert entry is not None
        # No line coins should be added when taking gold.
        coin_lines = entry.lines.filter(item__isnull=True)
        assert coin_lines.count() == 1
        assert coin_lines.first().coins == 15500  # only gold option, no line coins


# ---------------------------------------------------------------------------
# Old data backward compatibility
# ---------------------------------------------------------------------------


class TestBackwardCompatibility:
    def test_blank_choice_option_old_data_works(
        self, club, template, class_option_fighter, bg_option_acolyte, player
    ):
        longsword = Item.objects.create(club=club, name="Longsword", value_cp=1500)
        battleaxe = Item.objects.create(club=club, name="Battleaxe", value_cp=1000)

        class_entry = make_class_entry(template, class_option=class_option_fighter)
        # Old-style: blank choice_option, each line is its own option
        make_class_line(
            class_entry,
            longsword,
            is_choice=True,
            choice_group="weapon",
            choice_option="",
        )
        make_class_line(
            class_entry,
            battleaxe,
            is_choice=True,
            choice_group="weapon",
            choice_option="",
        )

        character = make_character(
            club,
            player,
            class_option_fighter,
            bg_option_acolyte,
        )

        groups = get_choice_groups(character, template)
        assert len(groups) == 1
        assert len(groups[0].options) == 2

        # Picking one line grants only that line
        longsword_id = StartingEquipmentClassLine.objects.get(item=longsword).id
        result = apply_starting_equipment(
            character,
            template,
            None,
            picks={"class:weapon": longsword_id},
        )
        entry = result.entry
        assert entry is not None
        item_lines = entry.lines.select_related("item").filter(item__isnull=False)
        names = {(line.item.name, line.quantity) for line in item_lines}
        assert ("Longsword", 1) in names
        assert ("Battleaxe", 1) not in names
