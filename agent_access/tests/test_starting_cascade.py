"""Cascade tests for the eight starting equipment change kinds (A51).


Covers: validate returns errors, warnings and a diff for each kind; the
non-active template warning; the demo seed (eight pending proposals, idempotent
re-run); and the change summaries (background line pluralisation, level grant
with no database query).
"""

import pytest

from accounts.models import Membership, User
from agent_access.models import ProposedChange
from agent_access.services.validate import validate_proposal
from agent_access.summary import change_summary
from character_options.models import Background, CharacterClass
from character_options.services import seed_default_options
from items.models import Item
from player_characters.models import Character
from shops.models import Shop
from starting_equipment.models import (
    MagicEntitlement,
    StartingEquipmentBackgroundEntry,
    StartingEquipmentClassEntry,
    StartingEquipmentClassLine,
    StartingEquipmentLevelCoins,
    StartingEquipmentTemplate,
)

pytestmark = [pytest.mark.story("A51"), pytest.mark.django_db]

ALL_KINDS = [
    "starting_class_entry",
    "starting_class_entry_remove",
    "starting_background_entry",
    "starting_background_entry_remove",
    "starting_level_grant",
    "starting_level_remove",
    "starting_magic_entitlement",
    "starting_magic_remove",
]


def _item(club, name, value_cp=100, *, coin_bag=False):
    """Create an item, optionally a coin bag (container with a coin range)."""
    specs = {
        "club": club,
        "name": name,
        "value_cp": value_cp,
    }
    if coin_bag:
        specs.update(
            {
                "is_container": True,
                "coins_min_cp": 500,
                "coins_max_cp": 5000,
                "coins_round_cp": 500,
            }
        )
    return Item.objects.create(**specs)


@pytest.fixture
def se_template(se_club, se_active_template):
    """Active template with a full set of seeded entries plus torch, healing
    potion, longsword and coin purse items."""
    template = se_active_template
    seed_default_options(se_club)
    barbarian = CharacterClass.objects.for_club(se_club).get(name="Barbarian")
    wizard = CharacterClass.objects.for_club(se_club).get(name="Wizard")
    acolyte = Background.objects.for_club(se_club).get(name="Acolyte")
    sage = Background.objects.for_club(se_club).get(name="Sage")

    torch = _item(se_club, "Torch", 1)
    healing = _item(se_club, "Healing potion", 500)
    longsword = _item(se_club, "Longsword", 1500)
    purse = _item(se_club, "Coin purse", 0, coin_bag=True)

    barb_entry = StartingEquipmentClassEntry.objects.create(
        template=template,
        class_option=barbarian,
        min_level=1,
        max_level=20,
        coins_cp=200,
    )
    StartingEquipmentClassLine.objects.create(
        class_entry=barb_entry, item_id=longsword.pk, quantity=1
    )
    StartingEquipmentClassEntry.objects.create(
        template=template, class_option=wizard, min_level=1, max_level=20, coins_cp=200
    )
    StartingEquipmentBackgroundEntry.objects.create(
        template=template, background_option=acolyte, coins_cp=1500
    )
    sage_entry = StartingEquipmentBackgroundEntry.objects.create(
        template=template, background_option=sage, coins_cp=1000
    )

    # Level bands: 2-4 (0 cp), 5-10 (1000 cp), 11-20 (0 cp), all with the purse.
    for level in range(2, 21):
        band_coins = 1000 if 5 <= level <= 10 else 0
        StartingEquipmentLevelCoins.objects.create(
            template=template, level=level, coins_cp=band_coins, coin_bag=purse
        )

    MagicEntitlement.objects.create(
        template=template, min_level=5, max_level=10, rarity="common", count=2
    )
    MagicEntitlement.objects.create(
        template=template, min_level=5, max_level=10, rarity="uncommon", count=1
    )
    MagicEntitlement.objects.create(
        template=template, min_level=17, max_level=20, rarity="common", count=2
    )

    return {
        "template": template,
        "torch": torch,
        "healing": healing,
        "longsword": longsword,
        "purse": purse,
        "barbarian": barbarian,
        "wizard": wizard,
        "acolyte": acolyte,
        "sage": sage,
        "barb_entry": barb_entry,
        "sage_entry": sage_entry,
    }


def _valid_payload(kind, fx):
    """A valid validate payload for *kind* built on the seeded template."""
    template = fx["template"]
    if kind == "starting_class_entry":
        return {
            "entry_id": fx["barb_entry"].pk,
            "template": template.name,
            "class_name": "Barbarian",
            "min_level": 1,
            "max_level": 20,
            "coins_cp": 500,
            "lines": [{"item_id": fx["torch"].pk, "quantity": 5}],
        }
    if kind == "starting_class_entry_remove":
        wizard_entry = StartingEquipmentClassEntry.objects.get(
            template=template, class_option__name__iexact="Wizard"
        )
        return {"entry_id": wizard_entry.pk}
    if kind == "starting_background_entry":
        return {
            "template": template.name,
            "background": "Acolyte",
            "coins_cp": 15000,
            "lines": [
                {"item_id": fx["torch"].pk, "quantity": 1},
                {"item_id": fx["healing"].pk, "quantity": 1},
            ],
        }
    if kind == "starting_background_entry_remove":
        return {"entry_id": fx["sage_entry"].pk}
    if kind == "starting_level_grant":
        return {
            "template": template.name,
            "min_level": 2,
            "max_level": 4,
            "coins_cp": 5000,
            "coin_bag_item_id": fx["purse"].pk,
        }
    if kind == "starting_level_remove":
        return {"template": template.name, "min_level": 2, "max_level": 4}
    if kind == "starting_magic_entitlement":
        return {
            "template": template.name,
            "min_level": 5,
            "max_level": 10,
            "rarities": [
                {"rarity": "common", "count": 2},
                {"rarity": "uncommon", "count": 1},
            ],
        }
    if kind == "starting_magic_remove":
        return {"template": template.name, "min_level": 17, "max_level": 20}
    raise AssertionError(f"unknown kind {kind}")


def _bad_payload(kind, fx):
    """An invalid validate payload for *kind* that yields a plain error."""
    template = fx["template"]
    if kind == "starting_class_entry":
        return {
            "template": template.name,
            "class_name": "No Such Class",
            "min_level": 1,
            "max_level": 5,
            "coins_cp": 500,
            "lines": [{"item_id": fx["torch"].pk, "quantity": 1}],
        }
    if kind == "starting_class_entry_remove":
        return {"entry_id": 99999}
    if kind == "starting_background_entry":
        return {
            "template": template.name,
            "background": "No Such Background",
            "coins_cp": 15000,
            "lines": [{"item_id": fx["torch"].pk, "quantity": 1}],
        }
    if kind == "starting_background_entry_remove":
        return {"entry_id": 99999}
    if kind == "starting_level_grant":
        return {"template": template.name, "min_level": 2, "max_level": 4, "coins_cp": 0}
    if kind == "starting_level_remove":
        return {"template": template.name, "min_level": 5, "max_level": 6}
    if kind == "starting_magic_entitlement":
        return {"template": template.name, "min_level": 3, "max_level": 7, "rarities": []}
    if kind == "starting_magic_remove":
        return {"template": template.name, "min_level": 2, "max_level": 4}
    raise AssertionError(f"unknown kind {kind}")


# --- validate: one test per kind ---


@pytest.mark.parametrize("kind", ALL_KINDS, ids=lambda k: k)
def test_validate_valid_per_kind(se_template, se_connection, kind):
    """A valid payload validates with no errors, a non-empty diff, and a
    cleaned payload that names the template."""
    result = validate_proposal(se_connection, kind, _valid_payload(kind, se_template))

    assert result["valid"] is True, f"Errors: {result['errors']}"
    assert result["errors"] == []
    assert result["diff"], "expected a non-empty diff"
    assert se_template["template"].name in result["cleaned"]["template_name"]


@pytest.mark.parametrize("kind", ALL_KINDS, ids=lambda k: k)
def test_validate_bad_per_kind(se_template, se_connection, kind):
    """A bad payload yields a plain error and an empty diff."""
    result = validate_proposal(se_connection, kind, _bad_payload(kind, se_template))

    assert result["valid"] is False
    assert result["errors"], "expected a plain error"
    assert result["diff"] == []


# --- non-active template warning ---


def test_validate_named_inactive_template_warns(se_club, se_connection):
    """A proposal for a non-active template is valid but warns it is not live."""
    seed_default_options(se_club)
    barbarian = CharacterClass.objects.for_club(se_club).get(name="Barbarian")
    item = _item(se_club, "Longsword", 1500)
    StartingEquipmentTemplate.objects.create(club=se_club, name="Live", is_active=True)
    inactive = StartingEquipmentTemplate.objects.create(club=se_club, name="Draft", is_active=False)
    StartingEquipmentClassEntry.objects.create(
        template=inactive, class_option=barbarian, min_level=1, max_level=5, coins_cp=100
    )

    result = validate_proposal(
        se_connection,
        "starting_class_entry",
        {
            "template": "Draft",
            "class_name": "Barbarian",
            "min_level": 1,
            "max_level": 5,
            "coins_cp": 100,
            "lines": [{"item_id": item.pk, "quantity": 1}],
        },
    )

    assert result["valid"] is True, result["errors"]
    assert "This is not the active template. It is not live." in result["warnings"]


def test_validate_active_template_no_warning(se_club, se_connection):
    """A proposal for the active template produces no non-active warning."""
    seed_default_options(se_club)
    barbarian = CharacterClass.objects.for_club(se_club).get(name="Barbarian")
    item = _item(se_club, "Longsword", 1500)
    active = StartingEquipmentTemplate.objects.create(club=se_club, name="Live", is_active=True)
    StartingEquipmentClassEntry.objects.create(
        template=active, class_option=barbarian, min_level=1, max_level=5, coins_cp=100
    )

    result = validate_proposal(
        se_connection,
        "starting_class_entry",
        {
            "template": "Live",
            "class_name": "Barbarian",
            "min_level": 1,
            "max_level": 5,
            "coins_cp": 100,
            "lines": [{"item_id": item.pk, "quantity": 1}],
        },
    )

    assert result["valid"] is True, result["errors"]
    assert not any("not the active template" in w for w in result["warnings"]), result["warnings"]


# --- demo seed ---


@pytest.fixture
def se_demo_club(se_club):
    """A club ready for agent_access.demo.seed: GM, template with entries,
    characters, items and the Rusty Lantern shop."""
    club = se_club
    gm = User.objects.create_user("gm@example.com", password="pw", display_name="GM")
    Membership.objects.create(user=gm, club=club, is_game_master=True)

    template = StartingEquipmentTemplate.objects.create(
        club=club, name="2024 D&D Default", is_active=True
    )
    seed_default_options(club)
    barbarian = CharacterClass.objects.for_club(club).get(name="Barbarian")
    wizard = CharacterClass.objects.for_club(club).get(name="Wizard")
    acolyte = Background.objects.for_club(club).get(name="Acolyte")
    sage = Background.objects.for_club(club).get(name="Sage")

    _item(club, "Torch", 1)
    _item(club, "Healing potion", 500)
    _item(club, "Wolf pelt", 200)
    purse = _item(club, "Coin purse", 0, coin_bag=True)

    StartingEquipmentClassEntry.objects.create(
        template=template, class_option=barbarian, min_level=1, max_level=20, coins_cp=200
    )
    StartingEquipmentClassEntry.objects.create(
        template=template, class_option=wizard, min_level=1, max_level=20, coins_cp=200
    )
    StartingEquipmentBackgroundEntry.objects.create(
        template=template, background_option=acolyte, coins_cp=1500
    )
    StartingEquipmentBackgroundEntry.objects.create(
        template=template, background_option=sage, coins_cp=1000
    )
    for level in range(2, 21):
        StartingEquipmentLevelCoins.objects.create(
            template=template, level=level, coins_cp=0, coin_bag=purse
        )
    MagicEntitlement.objects.create(
        template=template, min_level=5, max_level=10, rarity="common", count=2
    )
    MagicEntitlement.objects.create(
        template=template, min_level=5, max_level=10, rarity="uncommon", count=1
    )
    MagicEntitlement.objects.create(
        template=template, min_level=17, max_level=20, rarity="common", count=2
    )

    owner = Membership.objects.get(user__email="gm@example.com", club=club)
    Character.objects.create(club=club, owner=owner, name="Aria Windrunner")
    Character.objects.create(club=club, owner=owner, name="Borin Stonefist")
    Shop.objects.create(club=club, name="The Rusty Lantern")

    return club


def test_demo_seed_creates_eight_starting_proposals(se_demo_club, se_connection):
    """`seed` creates one pending starting proposal per kind; a second run adds
    none; every proposal still passes validate."""
    from agent_access.demo import seed

    club = se_demo_club
    connection = se_connection

    seed(club)
    seed(club)

    kinds = ProposedChange.objects.filter(
        club=club, kind__in=ALL_KINDS, status=ProposedChange.Status.PENDING
    )
    by_kind = {change.kind: change for change in kinds}
    assert set(by_kind) == set(ALL_KINDS), set(by_kind)

    # Idempotent: a second run adds nothing (counts already at one per kind).
    assert kinds.count() == len(ALL_KINDS)

    # Each proposal still passes validate.
    for change in kinds:
        result = validate_proposal(connection, change.kind, change.effective_payload)
        assert result["valid"] is True, f"{change.kind}: {result['errors']}"
        assert result["diff"], f"{change.kind}: expected a non-empty diff"


# --- summaries ---


def test_summary_background_pluralises_lines(se_club, se_template, se_connection):
    """Background summary says '1 line' / '2 lines', never '1 lines'."""
    fx = se_template
    change = ProposedChange.objects.create(
        club=se_club,
        connection=se_connection,
        kind="starting_background_entry",
        payload={
            "template_name": fx["template"].name,
            "background": "Acolyte",
            "coins_cp": 15000,
            "lines": [
                {"item_id": fx["torch"].pk, "quantity": 1},
                {"item_id": fx["healing"].pk, "quantity": 1},
            ],
        },
        before={"name": "Acolyte", "lines": [{"item_id": fx["torch"].pk, "quantity": 1}]},
        status=ProposedChange.Status.PENDING,
    )

    result = change_summary(change)
    assert (
        result
        == 'Starting background entry: Acolyte in "Active Template" (replaces 1 line with 2 lines)'
    )


def test_summary_background_new(se_club, se_template, se_connection):
    """A new background entry summarises as (new)."""
    fx = se_template
    change = ProposedChange.objects.create(
        club=se_club,
        connection=se_connection,
        kind="starting_background_entry",
        payload={
            "template_name": fx["template"].name,
            "background": "Acolyte",
            "coins_cp": 15000,
            "lines": [{"item_id": fx["torch"].pk, "quantity": 1}],
        },
        before={},
        status=ProposedChange.Status.PENDING,
    )

    assert change_summary(change) == 'Starting background entry: Acolyte in "Active Template" (new)'


def test_summary_level_grant_no_query(
    se_club, se_template, se_connection, django_assert_num_queries
):
    """Level grant summary shows '+ coin bag' and runs no database query."""
    fx = se_template
    change = ProposedChange.objects.create(
        club=se_club,
        connection=se_connection,
        kind="starting_level_grant",
        payload={
            "template_name": fx["template"].name,
            "min_level": 2,
            "max_level": 4,
            "coins_cp": 5000,
            "coin_bag_item_id": fx["purse"].pk,
        },
        status=ProposedChange.Status.PENDING,
    )

    with django_assert_num_queries(0):
        result = change_summary(change)

    assert "5,000 cp" in result
    assert "+ coin bag" in result
    assert fx["template"].name in result
