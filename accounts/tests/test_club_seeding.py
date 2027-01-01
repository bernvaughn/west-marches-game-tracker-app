"""Tests for new-club seeding via accounts.club_seeding.seed_new_club."""

import pytest
from django.db import transaction
from django.db.models import Count
from django.urls import reverse

from accounts.club_seeding import seed_new_club
from accounts.models import Club, Membership, SiteFeedback, User
from agent_access.models import AgentConnection, ProposedChange
from character_options.defaults import DEFAULT_CLASSES
from character_options.models import (
    Background,
    CharacterClass,
    FeatureOption,
    OptionFeature,
    Species,
)
from downtime.models import DowntimeAction, DowntimePointRequest
from items.models import Item, ItemTag
from items.srd_armor import SRD_ARMOR
from items.tags import SRD_TAG_NAMES
from map.models import HexMap, XPLevel
from map.xp import DEFAULT_XP_TABLE
from player_characters.models import Character, ItemNote
from player_items.models import PlayerNotice
from quests.models import Quest
from shops.models import Shop
from spells.models import FeatureSpell
from spells.srd.feature_grants import FEATURE_GRANTS
from spells.srd_seed import seed_srd_feature_spells
from starting_equipment.magic import DMG_MAGIC_TABLE
from starting_equipment.models import (
    MagicEntitlement,
    MagicItemStartingOption,
    StartingEquipmentBackgroundLine,
    StartingEquipmentClassEntry,
    StartingEquipmentClassLine,
    StartingEquipmentRequest,
    StartingEquipmentTemplate,
)
from starting_equipment.seeding import (
    DEFAULT_TEMPLATE_NAME,
    LEGACY_TEMPLATE_NAME,
    StartingEquipmentSeedError,
)

pytestmark = pytest.mark.django_db

NEW = "site_club_new"


def _post(client, **over):
    data = {
        "name": "Club C",
        "slug": "",
        "admin_email": "Boss@Example.com",
        "admin_display_name": "Boss",
        "timezone": "UTC",
    }
    data.update(over)
    return client.post(reverse(NEW), data)


def test_view_seeds_club(site_admin, login):
    c = login(site_admin)
    r = _post(c)
    assert r.status_code == 200
    club = Club.objects.get(slug="club-c")

    assert Item.objects.filter(club=club).count() > 0

    template = StartingEquipmentTemplate.objects.get(club=club, name=DEFAULT_TEMPLATE_NAME)
    assert template.is_active

    class_names = {
        entry.class_option.name
        for entry in StartingEquipmentClassEntry.objects.filter(template=template)
    }
    assert class_names == set(DEFAULT_CLASSES)

    assert XPLevel.objects.filter(club=club).count() == len(DEFAULT_XP_TABLE)

    assert Species.objects.filter(club=club).exists()
    assert CharacterClass.objects.filter(club=club).exists()
    assert Background.objects.filter(club=club).exists()

    memberships = Membership.objects.filter(club=club)
    assert memberships.count() == 1
    assert memberships.get().is_club_admin

    assert Character.objects.filter(club=club).count() == 0
    assert Shop.objects.filter(club=club).count() == 1
    assert Quest.objects.filter(club=club).count() == 0
    assert HexMap.objects.filter(club=club).count() == 0
    assert DowntimeAction.objects.filter(club=club, is_starter=True).count() == 3
    assert DowntimeAction.objects.filter(club=club).count() == 3

    # Magic entitlements from DMG table
    entitlements = MagicEntitlement.objects.filter(template=template).all()
    assert entitlements.count() == len(DMG_MAGIC_TABLE)
    for min_level, max_level, rarity, count in DMG_MAGIC_TABLE:
        ent = entitlements.get(min_level=min_level, max_level=max_level, rarity=rarity.value)
        assert ent.count == count


def test_seed_failure_rolls_back_club_creation(site_admin, login, monkeypatch):
    def boom(club, **kwargs):
        raise StartingEquipmentSeedError("starting equipment failed")

    monkeypatch.setattr("accounts.club_seeding.seed_default_starting_equipment", boom)
    c = login(site_admin)
    with pytest.raises(StartingEquipmentSeedError):
        _post(c)

    assert not Club.objects.filter(slug="club-c").exists()
    assert not User.objects.filter(email="boss@example.com").exists()
    assert not Membership.objects.filter(user__email="boss@example.com").exists()


def test_general_store_failure_rolls_back_club_via_view(site_admin, login, monkeypatch):
    """A failure in the last seeder (General Store) leaves no Club row after a view post."""

    def boom(club, **kwargs):
        raise StartingEquipmentSeedError("general store failed")

    monkeypatch.setattr("accounts.club_seeding.seed_default_general_store", boom)
    c = login(site_admin)
    with pytest.raises(StartingEquipmentSeedError):
        _post(c)

    assert not Club.objects.filter(slug="club-c").exists()
    assert not Item.objects.filter(club__slug="club-c").exists()
    assert not Membership.objects.filter(user__email="boss@example.com").exists()


def test_seed_failure_rolls_back_xp_and_options(club, monkeypatch):
    def boom(club, **kwargs):
        raise StartingEquipmentSeedError("starting equipment failed")

    monkeypatch.setattr("accounts.club_seeding.seed_default_starting_equipment", boom)

    # The club's post_save signal seeds the XP table on creation;
    # species/classes/backgrounds and items are not seeded yet.
    assert XPLevel.objects.filter(club=club).count() == len(DEFAULT_XP_TABLE)
    assert Species.objects.filter(club=club).count() == 0
    assert CharacterClass.objects.filter(club=club).count() == 0
    assert Background.objects.filter(club=club).count() == 0
    assert Item.objects.filter(club=club).count() == 0

    with pytest.raises(StartingEquipmentSeedError):
        with transaction.atomic():
            seed_new_club(club)

    # Rows created inside the failed block are rolled back with the club.
    assert Species.objects.filter(club=club).count() == 0
    assert CharacterClass.objects.filter(club=club).count() == 0
    assert Background.objects.filter(club=club).count() == 0
    assert Item.objects.filter(club=club).count() == 0


def test_items_isolated_per_club(club, other_club):
    seed_new_club(club)
    seed_new_club(other_club)

    a_items = Item.objects.filter(club=club)
    b_items = Item.objects.filter(club=other_club)
    assert a_items.count() == b_items.count()
    assert a_items.count() > 0
    assert set(a_items.values_list("id", flat=True)).isdisjoint(
        set(b_items.values_list("id", flat=True))
    )

    # Editing an item in club A leaves club B unchanged.
    item_a = a_items.get(name="Greataxe")
    item_a.value_cp = 1
    item_a.save(update_fields=["value_cp"])
    assert Item.objects.filter(club=other_club, name="Greataxe").get().value_cp != 1

    # Every template entry's items belong to its own club.
    for seeded_club in (club, other_club):
        template = StartingEquipmentTemplate.objects.get(
            club=seeded_club, name=DEFAULT_TEMPLATE_NAME
        )
        for entry in template.class_entries.all():
            for line in entry.lines.all():
                assert line.item.club_id == seeded_club.id
        for entry in template.background_entries.all():
            for line in entry.lines.all():
                assert line.item.club_id == seeded_club.id


def test_seed_new_club_is_idempotent(club):
    seed_new_club(club)
    item_count = Item.objects.filter(club=club).count()
    template = StartingEquipmentTemplate.objects.get(club=club, name=DEFAULT_TEMPLATE_NAME)
    entry_count = StartingEquipmentClassEntry.objects.filter(template=template).count()

    result = seed_new_club(club)

    assert Item.objects.filter(club=club).count() == item_count
    assert StartingEquipmentClassEntry.objects.filter(template=template).count() == entry_count
    assert result["starting_equipment"].skipped is True


def test_seed_new_club_return_value(club):
    result = seed_new_club(club)
    assert set(result) == {
        "options",
        "srd_features",
        "srd_spells",
        "srd_feature_spells",
        "starting_equipment",
        "general_store",
        "item_tags",
        "general_store_departments",
        "item_armor",
        "item_weapons",
        "item_common_magic",
    }
    assert result["starting_equipment"].template_created is True
    assert result["general_store"].shop_created is True
    assert set(result["item_tags"]) == {"tags_created", "srd_items", "enchantments"}


def test_new_club_has_item_tags(club):
    """A new club gets exactly the ten SRD item tags plus example enchantment tags."""
    seed_new_club(club)

    tag_names = set(ItemTag.objects.filter(club=club).values_list("name", flat=True))
    assert set(SRD_TAG_NAMES).issubset(tag_names)
    assert {
        "+1",
        "+2",
        "+3",
        "mithral",
        "adamantine",
        "warning",
        "flame tongue",
        "wounding",
        "vicious",
        "giant slayer",
        "dragon slayer",
        "resistance",
        "cursed",
    }.issubset(tag_names)


def test_seed_new_club_item_tags_is_idempotent(club):
    """Seeding twice does not create duplicate tags or duplicate item tags."""
    seed_new_club(club)
    first_tag_count = ItemTag.objects.filter(club=club).count()
    longsword = Item.objects.get(club=club, name="Longsword")
    first_tag_ids = set(longsword.tags.values_list("id", flat=True))

    seed_new_club(club)

    assert ItemTag.objects.filter(club=club).count() == first_tag_count
    assert set(longsword.tags.values_list("id", flat=True)) == first_tag_ids


def test_view_seeds_club_creates_item_tags(site_admin, login):
    """Creating a club through the site-admin view creates the item tags."""
    c = login(site_admin)
    r = _post(c)
    assert r.status_code == 200
    club = Club.objects.get(slug="club-c")

    tag_names = set(ItemTag.objects.filter(club=club).values_list("name", flat=True))
    assert set(SRD_TAG_NAMES).issubset(tag_names)
    assert {
        "+1",
        "mithral",
        "warning",
        "cursed",
    }.issubset(tag_names)

    longsword = Item.objects.get(club=club, name="Longsword")
    tag_names = set(longsword.tags.values_list("name", flat=True))
    assert tag_names == {"weapon", "martial", "sword", "metal"}


def test_seed_new_club_item_count_matches_docs(club):
    """docs/DATA_MODEL.md says "about 190 items". Update it if this fails."""
    seed_new_club(club)
    assert 180 <= Item.objects.filter(club=club).count() <= 210


def test_new_club_has_choice_groups():
    """New club's 2014 template has choice groups for classes and backgrounds."""
    club = Club.objects.create(name="Test Club", slug="test-club")
    seed_new_club(club)
    template = StartingEquipmentTemplate.objects.get(club=club, name=LEGACY_TEMPLATE_NAME)

    # Class choice groups exist
    class_choice_lines = StartingEquipmentClassLine.objects.filter(
        class_entry__template=template, is_choice=True
    )
    assert class_choice_lines.exists()
    # Choice group slugs should be present
    class_choice_slugs = set(class_choice_lines.values_list("choice_group", flat=True))
    expected_class_groups = {
        "weapon",
        "simple_weapon",
        "melee_weapon",
        "armor",
        "ranged",
        "weapons",
        "pack",
        "focus",
        "instrument",
        "shield_or_weapon",
        "melee",
    }
    assert class_choice_slugs == expected_class_groups

    # No 2014 background has choice lines: only Acolyte has items (SRD 5.1).
    assert not StartingEquipmentBackgroundLine.objects.filter(
        background_entry__template=template, is_choice=True
    ).exists()


@pytest.mark.story("U366")
def test_new_club_has_both_edition_templates():
    """A new club has "2024 D&D Default" active and "2014 D&D Default" inactive."""
    club = Club.objects.create(name="Test Club", slug="test-club")
    seed_new_club(club)
    new = StartingEquipmentTemplate.objects.get(club=club, name=DEFAULT_TEMPLATE_NAME)
    old = StartingEquipmentTemplate.objects.get(club=club, name=LEGACY_TEMPLATE_NAME)
    assert (new.is_active, old.is_active) == (True, False)
    groups = set(
        StartingEquipmentClassLine.objects.filter(
            class_entry__template=new, is_choice=True
        ).values_list("choice_group", flat=True)
    )
    assert {"instrument", "tools_or_instrument"} <= groups
    bg_groups = set(
        StartingEquipmentBackgroundLine.objects.filter(
            background_entry__template=new, is_choice=True
        ).values_list("choice_group", flat=True)
    )
    assert bg_groups == {"gaming_set"}


def test_new_club_has_openable_packs():
    """New club's packs are containers with slots."""
    club = Club.objects.create(name="Test Club", slug="test-club")
    seed_new_club(club)

    pack_names = (
        "Explorer's Pack",
        "Priest's Pack",
        "Dungeoneer's Pack",
        "Burglar's Pack",
        "Scholar's Pack",
        "Diplomat's Pack",
        "Entertainer's Pack",
    )
    for name in pack_names:
        pack = Item.objects.get(club=club, name=name)
        assert pack.is_container, name
        assert pack.slots.exists(), name


def test_new_club_has_general_store_with_stock():
    """New club gets the General Store with stock."""
    club = Club.objects.create(name="Test Club", slug="test-club")
    seed_new_club(club)

    store = Shop.objects.get(club=club, name="General Store")
    assert store.keeper_name == "Mabel Packwell"
    assert store.building == Shop.Building.GENERAL_STORE
    assert store.street_position == 0
    assert store.stock.count() > 0


def test_seed_new_club_twice_unchanged_counts(club):
    """Seeding twice leaves shop, stock and pack-slot counts unchanged."""
    seed_new_club(club)

    shop_count = Shop.objects.filter(club=club).count()
    stock_count = Shop.objects.filter(club=club).first().stock.count() if shop_count else 0
    # Count pack slots by summing slot counts per container
    pack_slot_count = sum(
        Item.objects.filter(club=club, is_container=True)
        .annotate(slot_count=Count("slots"))
        .values_list("slot_count", flat=True)
    )

    seed_new_club(club)

    assert Shop.objects.filter(club=club).count() == shop_count
    assert Shop.objects.filter(club=club).first().stock.count() == stock_count
    # Pack slots should not be duplicated
    new_pack_slot_count = sum(
        Item.objects.filter(club=club, is_container=True)
        .annotate(slot_count=Count("slots"))
        .values_list("slot_count", flat=True)
    )
    assert new_pack_slot_count == pack_slot_count


def test_new_club_weights_twice_unchanged(club):
    """Seeding a new club twice leaves item weights unchanged."""
    seed_new_club(club)
    first_weights = {
        item.name: item.weight_hundredth_lb
        for item in Item.objects.filter(club=club).exclude(weight_hundredth_lb__isnull=True)
    }

    seed_new_club(club)

    second_weights = {
        item.name: item.weight_hundredth_lb
        for item in Item.objects.filter(club=club).exclude(weight_hundredth_lb__isnull=True)
    }
    assert first_weights == second_weights


def test_seed_failure_rolls_back_via_direct_call(club, monkeypatch):
    """A seeding failure inside seed_new_club rolls back the whole club (direct call)."""

    def boom(club, **kwargs):
        raise StartingEquipmentSeedError("boom")

    monkeypatch.setattr("accounts.club_seeding.seed_default_starting_equipment", boom)

    # XP table already seeded by post_save
    assert XPLevel.objects.filter(club=club).count() == len(DEFAULT_XP_TABLE)

    with pytest.raises(StartingEquipmentSeedError):
        with transaction.atomic():
            seed_new_club(club)

    # All rolled back
    assert Species.objects.filter(club=club).count() == 0
    assert CharacterClass.objects.filter(club=club).count() == 0
    assert Background.objects.filter(club=club).count() == 0
    assert Item.objects.filter(club=club).count() == 0


def test_tag_srd_items_failure_rolls_back_club(club, monkeypatch):
    """A failure in tag_srd_items rolls back the whole club seeding."""

    def boom(club, **kwargs):
        raise StartingEquipmentSeedError("tagging failed")

    monkeypatch.setattr("accounts.club_seeding.tag_srd_items", boom)

    # Nothing seeded yet
    assert Item.objects.filter(club=club).count() == 0
    assert ItemTag.objects.filter(club=club).count() == 0

    with pytest.raises(StartingEquipmentSeedError):
        with transaction.atomic():
            seed_new_club(club)

    # All rolled back: options, items, tags, starting equipment, general store
    assert Species.objects.filter(club=club).count() == 0
    assert CharacterClass.objects.filter(club=club).count() == 0
    assert Background.objects.filter(club=club).count() == 0
    assert Item.objects.filter(club=club).count() == 0
    assert ItemTag.objects.filter(club=club).count() == 0


@pytest.mark.story("U732")
def test_new_club_has_armor_numbers_and_second_run_keeps_them(club):
    """A new club has armor numbers on Chain Mail and Shield. A second run adds no item."""
    seed_new_club(club)
    chain = Item.objects.get(club=club, name="Chain Mail")
    shield = Item.objects.get(club=club, name="Shield")
    assert (chain.armor_base_ac, chain.armor_dex) == (16, "none")
    assert shield.ac_bonus == 2
    count = Item.objects.filter(club=club).count()
    seed_new_club(club)
    chain.refresh_from_db()
    assert chain.armor_base_ac == 16
    assert Item.objects.filter(club=club).count() == count


@pytest.mark.story("U732")
def test_seed_srd_armor_failure_rolls_back_club(club, monkeypatch):
    """A failure in seed_srd_armor rolls back the whole club seeding."""

    def boom(club, **kwargs):
        raise StartingEquipmentSeedError("armor failed")

    monkeypatch.setattr("accounts.club_seeding.seed_srd_armor", boom)
    with pytest.raises(StartingEquipmentSeedError):
        with transaction.atomic():
            seed_new_club(club)
    assert Species.objects.filter(club=club).count() == 0
    assert Item.objects.filter(club=club).count() == 0


def test_new_club_has_srd_spells_weapons_magic_and_award_points(club):
    from play_sessions.models import SessionSettings
    from spells.models import Spell

    seed_new_club(club)
    assert Spell.objects.filter(club=club).count() == 339
    longsword = Item.objects.get(club=club, name="Longsword")
    assert longsword.damage_dice == "1d8"
    assert longsword.mastery
    assert Item.objects.filter(club=club, name="Potion of Healing").exists()
    assert SessionSettings.objects.get(club=club).award_points == 5


def test_second_seed_adds_no_spells(club):
    from spells.models import Spell

    seed_new_club(club)
    count = Spell.objects.filter(club=club).count()
    seed_new_club(club)
    assert Spell.objects.filter(club=club).count() == count


@pytest.mark.parametrize(
    "name",
    [
        "seed_srd_spells",
        "seed_srd_feature_spells",
        "seed_srd_weapons",
        "seed_srd_common_magic",
    ],
)
def test_srd_seeder_failure_rolls_back_club(club, monkeypatch, name):
    """A failure in each SRD seeder rolls back the whole club seeding."""

    def boom(club, **kwargs):
        raise StartingEquipmentSeedError("seeder failed")

    monkeypatch.setattr(f"accounts.club_seeding.{name}", boom)
    with pytest.raises(StartingEquipmentSeedError):
        with transaction.atomic():
            seed_new_club(club)
    assert Species.objects.filter(club=club).count() == 0
    assert Item.objects.filter(club=club).count() == 0


@pytest.mark.story("U1552")
def test_new_club_has_srd_feature_spells(club):
    """A new club holds every SRD grant; a repeat run adds none."""
    result = seed_new_club(club)
    report = result["srd_feature_spells"]
    total = sum(len(names) for *_, grants in FEATURE_GRANTS for _, names in grants)
    assert report.added == total
    assert report.lines == []
    assert FeatureSpell.objects.filter(feature__club=club).count() == total
    drow = FeatureSpell.objects.filter(option__name="Drow", feature__club=club)
    assert [g.spell.name for g in drow] == ["Dancing Lights", "Faerie Fire", "Darkness"]
    assert all(g.always_prepared for g in FeatureSpell.objects.filter(feature__club=club))
    again = seed_new_club(club)["srd_feature_spells"]
    assert again.added == 0
    assert FeatureSpell.objects.filter(feature__club=club).count() == total


@pytest.mark.story("U1552")
def test_srd_feature_spells_keep_club_edits(club):
    """A slot the club edited or emptied of one grant is not refilled."""
    seed_new_club(club)
    drow = FeatureSpell.objects.filter(option__name="Drow", feature__club=club)
    drow.filter(spell__name="Darkness").delete()
    infernal = FeatureSpell.objects.filter(option__name="Infernal", feature__club=club)
    infernal.update(level=7)
    report = seed_srd_feature_spells(club)
    assert report.added == 0
    assert report.kept_slots == len(FEATURE_GRANTS)
    assert drow.count() == 2
    assert set(infernal.values_list("level", flat=True)) == {7}


@pytest.mark.story("U1552")
def test_srd_feature_spells_dry_run_rolls_back(club):
    seed_new_club(club)
    FeatureSpell.objects.filter(feature__club=club).delete()
    assert seed_srd_feature_spells(club, apply=False).added > 0
    assert not FeatureSpell.objects.filter(feature__club=club).exists()


def test_demo_new_club_parity():
    """Demo club and a new club have the same pack names, choice-group
    slugs, General Store stock names, and weighted items."""
    from django.core.management import call_command

    # Seed demo club
    call_command("seed_demo")
    demo_club = Club.objects.get(slug="demo")

    # Create and seed a fresh club
    new_club = Club.objects.create(name="Parity Club", slug="parity-club")
    seed_new_club(new_club)

    # Pack names (exclude demo-only Coin purse)
    DEMO_ONLY_CONTAINERS = {"Coin purse"}
    demo_packs = set(
        Item.objects.filter(club=demo_club, is_container=True)
        .exclude(name__in=DEMO_ONLY_CONTAINERS)
        .values_list("name", flat=True)
    )
    new_packs = set(
        Item.objects.filter(club=new_club, is_container=True)
        .exclude(name__in=DEMO_ONLY_CONTAINERS)
        .values_list("name", flat=True)
    )
    assert demo_packs == new_packs

    # Choice group slugs (class + background)
    demo_class_groups = set(
        StartingEquipmentClassLine.objects.filter(
            class_entry__template__club=demo_club, is_choice=True
        ).values_list("choice_group", flat=True)
    )
    new_class_groups = set(
        StartingEquipmentClassLine.objects.filter(
            class_entry__template__club=new_club, is_choice=True
        ).values_list("choice_group", flat=True)
    )
    assert demo_class_groups == new_class_groups

    demo_bg_groups = set(
        StartingEquipmentBackgroundLine.objects.filter(
            background_entry__template__club=demo_club, is_choice=True
        ).values_list("choice_group", flat=True)
    )
    new_bg_groups = set(
        StartingEquipmentBackgroundLine.objects.filter(
            background_entry__template__club=new_club, is_choice=True
        ).values_list("choice_group", flat=True)
    )
    assert demo_bg_groups == new_bg_groups

    # General Store stock names
    demo_store = Shop.objects.get(club=demo_club, name="General Store")
    new_store = Shop.objects.get(club=new_club, name="General Store")
    demo_stock = set(demo_store.stock.values_list("item__name", flat=True))
    new_stock = set(new_store.stock.values_list("item__name", flat=True))
    assert demo_stock == new_stock

    # Weighted items: every weighted item on the new club has the same weight on the demo club.
    demo_weights = {
        item.name: item.weight_hundredth_lb
        for item in Item.objects.filter(club=demo_club).exclude(weight_hundredth_lb__isnull=True)
    }
    new_weights = {
        item.name: item.weight_hundredth_lb
        for item in Item.objects.filter(club=new_club).exclude(weight_hundredth_lb__isnull=True)
    }
    for name, weight in new_weights.items():
        assert name in demo_weights, f"{name} weighted on new club but not on demo club"
        assert demo_weights[name] == weight, (
            f"{name} weight differs: demo={demo_weights[name]} new={weight}"
        )

    # Item tags: demo club and new club carry the same tags.
    demo_tag_names = set(ItemTag.objects.filter(club=demo_club).values_list("name", flat=True))
    new_tag_names = set(ItemTag.objects.filter(club=new_club).values_list("name", flat=True))
    assert demo_tag_names == new_tag_names
    assert set(SRD_TAG_NAMES).issubset(demo_tag_names)
    assert {"+1", "mithral", "warning", "cursed"}.issubset(demo_tag_names)

    # SRD armor numbers and SRD marks: the demo club has everything a new club has.
    armor_fields = ("armor_base_ac", "armor_dex", "ac_bonus")
    demo_armor = {
        i.name: tuple(getattr(i, f) for f in armor_fields)
        for i in Item.objects.filter(club=demo_club, name__in=SRD_ARMOR)
    }
    for item in Item.objects.filter(club=new_club, name__in=SRD_ARMOR):
        assert demo_armor[item.name] == tuple(getattr(item, f) for f in armor_fields)
    demo_srd = set(Item.objects.filter(club=demo_club, is_srd=True).values_list("name", flat=True))
    new_srd = set(Item.objects.filter(club=new_club, is_srd=True).values_list("name", flat=True))
    demo_names = set(Item.objects.filter(club=demo_club).values_list("name", flat=True))
    assert (new_srd & demo_names) <= demo_srd

    demo_longsword = Item.objects.get(club=demo_club, name="Longsword")
    new_longsword = Item.objects.get(club=new_club, name="Longsword")
    assert set(demo_longsword.tags.values_list("name", flat=True)) == set(
        new_longsword.tags.values_list("name", flat=True)
    )


def test_demo_weighted_items_are_not_on_new_club():
    """Demo-only weighted items (Healing potion, Wolf pelt, Moonstone amulet, etc.)
    are not on a new club - they are demo data only."""
    from django.core.management import call_command

    call_command("seed_demo")

    new_club = Club.objects.create(name="Parity Club", slug="parity-club-4")
    seed_new_club(new_club)

    new_weighted = set(
        Item.objects.filter(club=new_club)
        .exclude(weight_hundredth_lb__isnull=True)
        .values_list("name", flat=True)
    )
    # Demo-only weighted items should NOT appear on a new club
    demo_only = {"Healing potion", "Wolf pelt", "Moonstone amulet", "Parchment", "Hempen cord"}
    assert demo_only.isdisjoint(new_weighted), (
        f"Demo-only weights leaked to new club: {demo_only & new_weighted}"
    )


def test_demo_stacked_is_new_club_stacked_plus_demo_extras():
    """Demo stacked gear is the new club's stacked gear plus Parchment and Hempen cord."""
    from django.core.management import call_command

    call_command("seed_demo")
    demo_club = Club.objects.get(slug="demo")

    new_club = Club.objects.create(name="Parity Club", slug="parity-club-3")
    seed_new_club(new_club)

    demo_stacked = {
        item.name for item in Item.objects.filter(club=demo_club, is_stacked=True).order_by("name")
    }
    new_stacked = {
        item.name for item in Item.objects.filter(club=new_club, is_stacked=True).order_by("name")
    }
    # Everything a new club gets stacked, the demo club also gets stacked.
    assert new_stacked <= demo_stacked
    # The demo club's only extra stacked items are its two demo-only supplies.
    assert demo_stacked - new_stacked == {"Parchment", "Hempen cord"}


def test_new_club_bundle_stock_matches_value_units():
    """Each stacked item on the new club's General Store sells in its unit-size bundle."""
    club = Club.objects.create(name="Bundle Club", slug="bundle-club")
    seed_new_club(club)

    store = Shop.objects.get(club=club, name="General Store")
    for stock in store.stock.select_related("item").filter(item__is_stacked=True):
        assert stock.bundle_units == stock.item.value_units, stock.item.name


def test_seed_new_club_twice_adds_no_stacked_items_or_stock():
    """Seeding a new club twice adds no stacked items and no stock rows."""
    club = Club.objects.create(name="Twice Club", slug="twice-club")
    seed_new_club(club)

    first_stacked = Item.objects.filter(club=club, is_stacked=True).count()
    store = Shop.objects.get(club=club, name="General Store")
    first_stock = store.stock.count()

    seed_new_club(club)

    assert Item.objects.filter(club=club, is_stacked=True).count() == first_stacked
    assert store.stock.count() == first_stock


def test_new_club_has_no_demo_only_rows():
    """A new club must not have demo-only rows (ItemNote, requests, feedback,
    sessions, player items, dead/archived characters, mail settings,
    proposed changes, agent connections, player notices, extra quests).
    Stacked ammunition items are now part of standard seeding."""
    new_club = Club.objects.create(name="Parity Club", slug="parity-club-2")
    seed_new_club(new_club)

    # Stacked ammunition items ARE expected (Arrows, Crossbow Bolts, etc.)
    stacked = Item.objects.filter(club=new_club, is_stacked=True)
    stacked_names = {item.name for item in stacked}
    expected_stacked = {
        "Arrows",
        "Crossbow Bolts",
        "Firearm Bullets",
        "Sling Bullets",
        "Needles",
        "Caltrops",
        "Ball Bearings",
        "Spikes, Iron",
    }
    assert stacked_names == expected_stacked

    # No ItemNote
    assert not ItemNote.objects.filter(character__club=new_club).exists()

    # No DowntimePointRequest
    assert not DowntimePointRequest.objects.filter(club=new_club).exists()

    # No StartingEquipmentRequest
    assert not StartingEquipmentRequest.objects.filter(club=new_club).exists()

    # No SiteFeedback
    assert not SiteFeedback.objects.filter(club=new_club).exists()

    # No MagicItemStartingOption (only created in demo)
    assert not MagicItemStartingOption.objects.filter(template__club=new_club).exists()

    # No sessions
    from play_sessions.models import PlaySession

    assert not PlaySession.objects.filter(club=new_club).exists()

    # No player items
    from player_items.models import PlayerItem

    assert not PlayerItem.objects.filter(club=new_club).exists()

    # No dead or archived characters
    from player_characters.models import Character

    assert not Character.objects.filter(club=new_club, died_on__isnull=False).exists()
    assert not Character.objects.filter(club=new_club, archived_at__isnull=False).exists()

    # No club mail settings
    from mail.models import ClubMailSettings

    assert not ClubMailSettings.objects.filter(club=new_club).exists()

    # No proposed changes
    assert not ProposedChange.objects.filter(club=new_club).exists()

    # No agent connections
    assert not AgentConnection.objects.filter(club=new_club).exists()

    # No player notices
    assert not PlayerNotice.objects.filter(club=new_club).exists()

    # No quests (new clubs start with zero quests)
    assert not Quest.objects.filter(club=new_club).exists()


def _circle_feature(club):
    return OptionFeature.objects.for_club(club).get(
        name="Circle of the Land Spells", edition="2024", is_srd=True
    )


def _strip_circle_feature(feature):
    """Put the feature back in the shape an earlier release seeded."""
    FeatureSpell.objects.filter(feature=feature).delete()
    feature.options.all().delete()
    feature.choice_kind = ""
    feature.choice_count = 0
    feature.save()


@pytest.mark.story("U1553")
def test_new_club_circle_of_the_land_has_land_options(club):
    seed_new_club(club)
    feature = _circle_feature(club)
    assert (feature.choice_kind, feature.choice_count) == ("option", 1)
    assert list(feature.options.order_by("sort_order").values_list("name", flat=True)) == [
        "Arid Land",
        "Polar Land",
        "Temperate Land",
        "Tropical Land",
    ]
    for option in feature.options.all():
        assert FeatureSpell.objects.filter(feature=feature, option=option).count() == 6


@pytest.mark.story("U1553")
def test_seed_srd_feature_spells_backfills_circle_of_the_land(club):
    seed_new_club(club)
    feature = _circle_feature(club)
    _strip_circle_feature(feature)
    report = seed_srd_feature_spells(club)
    assert report.filled_choices == 1
    assert report.added == 24
    assert feature.options.count() == 4
    feature.refresh_from_db()
    assert (feature.choice_kind, feature.choice_count) == ("option", 1)
    again = seed_srd_feature_spells(club)
    assert (again.filled_choices, again.added) == (0, 0)
    assert feature.options.count() == 4


@pytest.mark.story("U1553")
def test_seed_srd_feature_spells_leaves_edited_circle_feature(club):
    seed_new_club(club)
    feature = _circle_feature(club)
    _strip_circle_feature(feature)
    feature.srd_edited = True
    feature.save()
    report = seed_srd_feature_spells(club)
    assert report.filled_choices == 0
    assert report.added == 0
    assert feature.options.count() == 0
    assert sum("No matching option" in line for line in report.lines) == 4


def _short_land_names(feature):
    return list(feature.options.order_by("sort_order").values_list("name", flat=True))


@pytest.mark.story("U1553")
def test_catch_up_keeps_short_land_names_with_grants(club):
    seed_new_club(club)
    feature = _circle_feature(club)
    for option, short in zip(
        feature.options.order_by("sort_order"),
        ["Arid", "Polar", "Temperate", "Tropical"],
        strict=False,
    ):
        option.name = short
        option.save(update_fields=["name"])
    report = seed_srd_feature_spells(club)
    assert not any("No matching option" in line for line in report.lines)
    assert report.lines == []
    assert report.added == 0
    assert report.kept_slots >= 4
    assert FeatureSpell.objects.filter(feature=feature).count() == 24
    assert _short_land_names(feature) == ["Arid", "Polar", "Temperate", "Tropical"]


@pytest.mark.story("U1553")
def test_catch_up_fills_empty_short_land_options(club):
    seed_new_club(club)
    feature = _circle_feature(club)
    for option, short in zip(
        feature.options.order_by("sort_order"),
        ["Arid", "Polar", "Temperate", "Tropical"],
        strict=False,
    ):
        option.name = short
        option.save(update_fields=["name"])
    FeatureSpell.objects.filter(feature=feature).delete()
    report = seed_srd_feature_spells(club)
    assert report.added == 24
    assert not any("No matching option" in line for line in report.lines)
    for option in feature.options.all():
        assert FeatureSpell.objects.filter(feature=feature, option=option).count() == 6
    assert _short_land_names(feature) == ["Arid", "Polar", "Temperate", "Tropical"]


@pytest.mark.story("U1553")
def test_catch_up_reports_a_missing_land_option(club):
    seed_new_club(club)
    feature = _circle_feature(club)
    desert = feature.options.get(name="Arid Land")
    desert.name = "Desert"
    desert.save(update_fields=["name"])
    report = seed_srd_feature_spells(club)
    assert report.lines == [
        "No matching option: Circle of the Land Circle of the Land Spells (Arid Land)"
    ]
    assert feature.options.get(name="Desert") is not None
    assert _short_land_names(feature) == ["Desert", "Polar Land", "Temperate Land", "Tropical Land"]


@pytest.mark.story("U1553")
def test_circle_of_the_land_polar_grants_for_druid_level_5(club, player):
    from character_build.models import CharacterChoice
    from character_options.models import Subclass
    from spells import grants
    from spells.tests import factories

    seed_new_club(club)
    owner = Membership.objects.get(user=player, club=club)
    druid = CharacterClass.objects.for_club(club).filter(name="Druid").first()
    subclass = Subclass.objects.for_club(club).get(
        name="Circle of the Land", character_class=druid, edition="2024"
    )
    slot = OptionFeature.objects.for_club(club).get(
        character_class=druid, choice_kind="subclass", edition="2024"
    )
    feature = _circle_feature(club)
    polar = feature.options.get(name="Polar Land")
    hero = factories.caster(club, owner, [(druid, 5)])
    CharacterChoice.objects.create(character=hero, feature=slot, slot=0, subclass=subclass)
    CharacterChoice.objects.create(character=hero, feature=feature, slot=0, option=polar)
    found = {g.spell.name for g in grants.for_character(hero)}
    assert found == {"Fog Cloud", "Hold Person", "Ray of Frost", "Sleet Storm"}


@pytest.mark.story("U2415")
def test_new_club_has_species_ranges_and_background_prompts(club):
    seed_new_club(club)
    species = Species.objects.filter(club=club)
    assert species.count() == 12
    assert not species.filter(usual_height_min_in__isnull=True).exists()
    assert not species.filter(usual_weight_max_lb__isnull=True).exists()
    backgrounds = Background.objects.filter(club=club)
    assert backgrounds.count() == 16
    assert not backgrounds.filter(ideals_prompts="").exists()
    assert not backgrounds.filter(flaws_prompts="").exists()


@pytest.mark.story("U2423")
def test_second_seed_keeps_edited_range_and_prompt(club):
    seed_new_club(club)
    dwarf = Species.objects.get(club=club, name="Dwarf")
    dwarf.usual_height_max_in = 99
    dwarf.save()
    soldier = Background.objects.get(club=club, name="Soldier")
    soldier.ideals_prompts = "My own prompt"
    soldier.save()
    seed_new_club(club)
    assert Species.objects.get(pk=dwarf.pk).usual_height_max_in == 99
    assert Background.objects.get(pk=soldier.pk).ideals_prompts == "My own prompt"
    assert Species.objects.filter(club=club).count() == 12


def test_new_club_has_srd_marks_and_describe_bonus_points(club):
    from play_sessions.models import SessionSettings

    seed_new_club(club)
    assert FeatureOption.objects.filter(feature__club=club, is_srd=True).exists()
    settings_row = SessionSettings.objects.get(club=club)
    assert settings_row.appearance_bonus_points == 1
    assert settings_row.personality_bonus_points == 1
