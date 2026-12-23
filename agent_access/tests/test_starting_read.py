"""Tests for the starting equipment read MCP tool list_starting_equipment (A42)."""

import pytest

from agent_access.tests.test_mcp_endpoint import rpc
from agent_access.tokens import create_token
from character_options.models import Background, CharacterClass
from items.models import Item
from starting_equipment.models import (
    MagicEntitlement,
    StartingEquipmentBackgroundEntry,
    StartingEquipmentBackgroundLine,
    StartingEquipmentClassEntry,
    StartingEquipmentClassLine,
    StartingEquipmentLevelCoins,
    StartingEquipmentTemplate,
)

pytestmark = [pytest.mark.story("A42"), pytest.mark.django_db]


@pytest.fixture
def se_secret(se_club, se_connection):
    _, secret = create_token(se_connection.user, se_club, "SE MCP read")
    return secret


def _add_class_entry(template, class_option, items, *, min_level=1, max_level=5, coins_cp=500):
    """Create a class entry with one fixed line and one choice group."""
    entry = StartingEquipmentClassEntry.objects.create(
        template=template,
        class_option=class_option,
        min_level=min_level,
        max_level=max_level,
        coins_cp=coins_cp,
    )
    fixed, choice_a, choice_b = items
    StartingEquipmentClassLine.objects.create(class_entry=entry, item=fixed, quantity=1)
    StartingEquipmentClassLine.objects.create(
        class_entry=entry, item=choice_a, quantity=1, is_choice=True, choice_group="armor"
    )
    StartingEquipmentClassLine.objects.create(
        class_entry=entry, item=choice_b, quantity=2, is_choice=True, choice_group="armor"
    )
    return entry


def _add_background_entry(template, background_option, item, *, coins_cp=100):
    entry = StartingEquipmentBackgroundEntry.objects.create(
        template=template, background_option=background_option, coins_cp=coins_cp
    )
    StartingEquipmentBackgroundLine.objects.create(background_entry=entry, item=item, quantity=2)
    return entry


def _seed_level_rows(template, bag=None):
    """Levels 2-4 at 500 cp, level 5 at 1000 cp with a bag, gap at 6, 7-8 at 2500 cp."""
    for level, coins_cp in ((2, 500), (3, 500), (4, 500), (5, 1000), (7, 2500), (8, 2500)):
        StartingEquipmentLevelCoins.objects.create(
            template=template,
            level=level,
            coins_cp=coins_cp,
            coin_bag=bag if level == 5 else None,
        )


def _seed_magic_rows(template):
    MagicEntitlement.objects.create(
        template=template, min_level=2, max_level=4, rarity="common", count=1
    )
    MagicEntitlement.objects.create(
        template=template, min_level=5, max_level=10, rarity="uncommon", count=1
    )
    MagicEntitlement.objects.create(
        template=template, min_level=5, max_level=10, rarity="common", count=1
    )
    MagicEntitlement.objects.create(
        template=template, min_level=17, max_level=20, rarity="very_rare", count=1
    )
    MagicEntitlement.objects.create(
        template=template, min_level=17, max_level=20, rarity="rare", count=3
    )


def _content(result):
    return result["structuredContent"]


# --- selection ----------------------------------------------------------------


def test_default_returns_active_template_with_all_tables(
    se_club,
    se_secret,
    se_active_template,
    se_inactive_template,
    se_class_fighter,
    se_bg_acolyte,
    se_item_sword,
    se_item_armor,
    se_coin_bag,
    call,
):
    entry = _add_class_entry(
        se_active_template, se_class_fighter, (se_item_sword, se_item_armor, se_item_sword)
    )
    bg_entry = _add_background_entry(se_active_template, se_bg_acolyte, se_item_sword)
    _seed_level_rows(se_active_template, bag=se_coin_bag)
    _seed_magic_rows(se_active_template)

    err, result = call(se_secret, "list_starting_equipment")
    assert not err
    content = _content(result)

    assert content["template"] == {
        "template_id": se_active_template.pk,
        "name": "Active Template",
        "is_active": True,
        "description": "Active template",
    }
    assert content["templates"] == ["Active Template", "Inactive Template"]

    assert content["class_entries"] == [
        {
            "entry_id": entry.pk,
            "class": "Fighter",
            "min_level": 1,
            "max_level": 5,
            "coins_cp": 500,
            "gold_option_cp": None,
            "lines": [
                {
                    "item_id": se_item_sword.pk,
                    "item_name": "Longsword",
                    "quantity": 1,
                    "choice_group": "",
                    "choice_option": "",
                    "coins_cp": 0,
                },
                {
                    "item_id": se_item_armor.pk,
                    "item_name": "Chain Mail",
                    "quantity": 1,
                    "choice_group": "armor",
                    "choice_option": "",
                    "coins_cp": 0,
                },
                {
                    "item_id": se_item_sword.pk,
                    "item_name": "Longsword",
                    "quantity": 2,
                    "choice_group": "armor",
                    "choice_option": "",
                    "coins_cp": 0,
                },
            ],
        }
    ]

    assert content["background_entries"] == [
        {
            "entry_id": bg_entry.pk,
            "background": "Acolyte",
            "coins_cp": 100,
            "gold_option_cp": None,
            "lines": [
                {
                    "item_id": se_item_sword.pk,
                    "item_name": "Longsword",
                    "quantity": 2,
                    "choice_group": "",
                    "choice_option": "",
                    "coins_cp": 0,
                }
            ],
        }
    ]

    assert content["level_grants"] == [
        {
            "min_level": 2,
            "max_level": 4,
            "coins_cp": 500,
            "coin_bag_id": None,
            "coin_bag_name": None,
        },
        {
            "min_level": 5,
            "max_level": 5,
            "coins_cp": 1000,
            "coin_bag_id": se_coin_bag.pk,
            "coin_bag_name": "Coin Bag",
        },
        {
            "min_level": 7,
            "max_level": 8,
            "coins_cp": 2500,
            "coin_bag_id": None,
            "coin_bag_name": None,
        },
    ]

    assert content["magic_entitlements"] == [
        {"min_level": 2, "max_level": 4, "rarities": {"common": 1}},
        {"min_level": 5, "max_level": 10, "rarities": {"common": 1, "uncommon": 1}},
        {"min_level": 17, "max_level": 20, "rarities": {"rare": 3, "very_rare": 1}},
    ]

    assert "Fighter" in content["active_classes"]
    assert "Wizard" in content["active_classes"]
    assert "Acolyte" in content["active_backgrounds"]
    assert "Sage" in content["active_backgrounds"]
    assert content["active_classes"] == sorted(content["active_classes"])
    assert content["active_backgrounds"] == sorted(content["active_backgrounds"])


def test_named_inactive_template_is_matched_case_insensitively(
    se_club,
    se_secret,
    se_active_template,
    se_inactive_template,
    se_class_wizard,
    se_item_sword,
    call,
):
    entry = _add_class_entry(
        se_inactive_template,
        se_class_wizard,
        (se_item_sword, se_item_sword, se_item_sword),
        min_level=6,
        max_level=10,
        coins_cp=250,
    )

    err, result = call(se_secret, "list_starting_equipment", template="  INACTIVE template ")
    assert not err
    content = _content(result)

    assert content["template"]["template_id"] == se_inactive_template.pk
    assert content["template"]["name"] == "Inactive Template"
    assert content["template"]["is_active"] is False
    assert [e["entry_id"] for e in content["class_entries"]] == [entry.pk]
    assert content["class_entries"][0]["class"] == "Wizard"
    assert content["class_entries"][0]["min_level"] == 6
    assert content["class_entries"][0]["coins_cp"] == 250
    # The active template's tables are not included.
    assert content["level_grants"] == []
    assert content["magic_entitlements"] == []


def test_unknown_template_is_refused_with_the_clubs_template_names(
    se_club, se_secret, se_active_template, se_inactive_template, call
):
    err, result = call(se_secret, "list_starting_equipment", template="Bogus")
    assert err
    text = result["content"][0]["text"]
    assert 'Unknown starting equipment template "Bogus"' in text
    assert "Active Template" in text
    assert "Inactive Template" in text


def test_missing_active_template_is_refused_with_template_names(
    se_club, se_secret, se_inactive_template, call
):
    err, result = call(se_secret, "list_starting_equipment")
    assert err
    text = result["content"][0]["text"]
    assert "no active starting equipment template" in text
    assert "Inactive Template" in text


# --- options and isolation ------------------------------------------------------


def test_archived_options_are_excluded_from_active_lists(
    se_club, se_secret, se_active_template, call
):
    # Use names not in the seeded defaults to avoid unique constraint conflict
    CharacterClass.objects.create(club=se_club, name="CustomClass", is_active=False)
    Background.objects.create(club=se_club, name="CustomBackground", is_active=False)

    err, result = call(se_secret, "list_starting_equipment")
    assert not err
    content = _content(result)
    assert "CustomClass" not in content["active_classes"]
    assert "CustomBackground" not in content["active_backgrounds"]
    assert "Fighter" in content["active_classes"]
    assert "Acolyte" in content["active_backgrounds"]


def test_club_isolation_in_payloads_and_errors(
    se_club,
    se_other_club,
    se_secret,
    se_other_club_gm_connection,
    se_active_template,
    se_class_fighter,
    se_item_sword,
    se_item_armor,
    call,
):
    # A distinct template and entry in each club.
    own_entry = _add_class_entry(
        se_active_template, se_class_fighter, (se_item_sword, se_item_armor, se_item_sword)
    )
    other_template = StartingEquipmentTemplate.objects.create(
        club=se_other_club, name="Other Active", is_active=True
    )
    other_class = CharacterClass.objects.get(club=se_other_club, name="Fighter")
    other_item = Item.objects.create(club=se_other_club, name="Other Blade", value_cp=100)
    other_entry = StartingEquipmentClassEntry.objects.create(
        template=other_template, class_option=other_class, min_level=1, max_level=3, coins_cp=50
    )
    StartingEquipmentClassLine.objects.create(class_entry=other_entry, item=other_item, quantity=1)
    other_sage = Background.objects.get(club=se_other_club, name="Sage")
    StartingEquipmentBackgroundEntry.objects.create(
        template=other_template, background_option=other_sage, coins_cp=75
    )

    _other_conn, other_secret = se_other_club_gm_connection

    # The other club sees only its own template and entry.
    err, result = call(other_secret, "list_starting_equipment")
    assert not err
    content = _content(result)
    assert content["templates"] == ["Other Active"]
    assert content["template"]["name"] == "Other Active"
    assert [e["entry_id"] for e in content["class_entries"]] == [other_entry.pk]
    assert content["class_entries"][0]["lines"][0]["item_name"] == "Other Blade"
    assert len(content["background_entries"]) == 1
    assert content["background_entries"][0]["background"] == "Sage"

    # Unknown names in the other club list only that club's templates.
    err, result = call(other_secret, "list_starting_equipment", template="Active Template")
    assert err
    text = result["content"][0]["text"]
    assert 'Unknown starting equipment template "Active Template"' in text
    assert "Other Active" in text
    assert "Inactive" not in text

    # The first club does not see the other club's entry.
    err, result = call(se_secret, "list_starting_equipment")
    assert not err
    content = _content(result)
    assert [e["entry_id"] for e in content["class_entries"]] == [own_entry.pk]
    assert content["templates"] == ["Active Template"]


# --- annotations ----------------------------------------------------------------


def test_tools_list_advertises_read_only_hint(se_secret, mcp_raw):
    response = mcp_raw(se_secret, rpc("tools/list"))
    assert response.status_code == 200
    tools = response.json()["result"]["tools"]
    tool = next((t for t in tools if t["name"] == "list_starting_equipment"), None)
    assert tool is not None, "list_starting_equipment missing from tools/list"
    assert tool["annotations"]["readOnlyHint"] is True
    assert tool["annotations"]["destructiveHint"] is False
