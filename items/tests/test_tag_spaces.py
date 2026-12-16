"""U518: item tag names store underscores as single spaces."""

import importlib

import pytest
from django.apps import apps
from django.urls import reverse

from agent_access.change_kinds import get as get_kind
from agent_access.models import ProposedChange
from agent_access.services.changes import approve
from downtime.models import AdventureChoice, AdventurePrompt, DowntimeAction
from items.enchantment_seed import seed_club_enchantments
from items.models import Enchantment, Item, ItemTag
from items.tests.factories import ItemTagFactory, make_enchantment
from shops.models import Shop, ShopBuyTagEntry, ShopDepartment

pytestmark = [pytest.mark.story("U519"), pytest.mark.django_db]


def _force_name(tag, name):
    """Store an old-spelling name, bypassing save() (as pre-migration data has it)."""
    ItemTag.objects.filter(pk=tag.pk).update(name=name)
    tag.refresh_from_db()


def _migrate():
    module = importlib.import_module("items.migrations.0024_item_tag_names_use_spaces")
    module.rename_tag_names_to_spaces(apps, None)


def _pending(club, connection, kind, payload):
    k = get_kind(kind)
    cleaned = k.validate(club, payload)
    return ProposedChange.objects.create(
        club=club,
        connection=connection,
        kind=kind,
        payload=cleaned,
        before=k.snapshot(club, cleaned),
        status="pending",
    )


def test_save_turns_underscores_into_spaces(club):
    tag = ItemTag.objects.create(club=club, name="Giant__Slayer ")
    assert tag.name == "giant slayer"


def test_clean_normalizes_name(club):
    tag = ItemTag.objects.create(club=club, name="dragon  slayer")
    tag.name = "Flame_Tongue"
    tag.full_clean()
    assert tag.name == "flame tongue"


def test_tag_form_create_saves_spaces(client, club_admin, club):
    url = reverse("items:tag_create", args=[club.slug])
    client.force_login(club_admin)
    resp = client.post(url, {"name": "flame_tongue"}, HTTP_HX_REQUEST="true")
    assert resp.status_code == 204
    assert ItemTag.objects.filter(club=club).get().name == "flame tongue"


def test_tag_form_refuses_duplicate_after_normalize(client, club_admin, club):
    ItemTag.objects.create(club=club, name="giant slayer")
    url = reverse("items:tag_create", args=[club.slug])
    client.force_login(club_admin)
    resp = client.post(url, {"name": "giant_slayer"}, HTTP_HX_REQUEST="true")
    assert resp.status_code == 400
    assert ItemTag.objects.filter(club=club).count() == 1
    assert ItemTag.objects.filter(club=club, name="giant slayer").count() == 1


def test_mcp_item_proposal_creates_spaced_tag(club, club_admin, gm_connection):
    change = _pending(
        club, gm_connection[0], "item_create", {"name": "Sword", "tags": ["Dragon_Slayer"]}
    )
    assert change.payload["tags"] == ["dragon slayer"]
    approve(change, club_admin)
    item = Item.objects.get(club=club, name="Sword")
    assert sorted(item.tags.values_list("name", flat=True)) == ["dragon slayer"]
    assert ItemTag.objects.filter(club=club, name="dragon slayer").count() == 1


def _make_shop(club, name="Lantern"):
    return Shop.objects.create(
        club=club,
        name=name,
        keeper_name="Marta",
        sell_percent=100,
        buy_percent=50,
        buy_mode=Shop.BuyMode.WHITELIST,
    )


def test_migration_no_clash_renames_and_keeps_references(club):
    tag = ItemTag.objects.create(club=club, name="giant slayer")
    _force_name(tag, "giant_slayer")
    sword = Item.objects.create(club=club, name="Sword", value_cp=100)
    sword.tags.add(tag)
    ench = make_enchantment(club, name_pattern="{base} of Giant Slaying", require_all=[tag])
    shop = _make_shop(club)
    ShopDepartment.objects.create(shop=shop, tag=tag, position=1)
    ShopBuyTagEntry.objects.create(shop=shop, tag=tag)
    action = DowntimeAction.objects.create(club=club, name="Delve", cost=1)
    prompt = AdventurePrompt.objects.create(action=action, text="Enter?", order=0, is_root=True)
    target = AdventurePrompt.objects.create(action=action, text="Inside", order=1, is_root=False)
    gate = AdventureChoice.objects.create(
        prompt=prompt,
        label="Open",
        hint="",
        order=0,
        gate_kind="tag",
        gate_tag=tag,
        next_prompt=target,
    )
    _migrate()
    tag.refresh_from_db()
    assert tag.name == "giant slayer"
    assert not ItemTag.objects.filter(club=club, name="giant_slayer").exists()
    assert sword.tags.filter(pk=tag.pk).exists()
    assert ench.require_all.filter(pk=tag.pk).exists()
    assert ShopDepartment.objects.get(shop=shop, tag=tag).position == 1
    assert ShopBuyTagEntry.objects.get(shop=shop, tag=tag)
    gate.refresh_from_db()
    assert gate.gate_tag_id == tag.pk


def test_migration_clash_moves_everything_to_keeper(club):
    keeper = ItemTag.objects.create(club=club, name="giant slayer")
    old = ItemTagFactory.create(club, name="dragon slayer")
    _force_name(old, "giant_slayer")

    sword = Item.objects.create(club=club, name="Sword", value_cp=100)
    sword.tags.add(old)
    dagger = Item.objects.create(club=club, name="Dagger", value_cp=100)
    dagger.tags.add(keeper)
    ench = make_enchantment(club, name_pattern="{base} of Giant Slaying", tags_added=[old])
    shop = _make_shop(club)
    # Keeper's department at position 2, old tag's at position 1: old row is deleted
    # on the clash and positions renumber 1..n.
    ShopDepartment.objects.create(shop=shop, tag=old, position=1)
    ShopDepartment.objects.create(shop=shop, tag=keeper, position=2)
    other_shop = _make_shop(club, "Other")
    # No clash in the other shop: the entry moves to the keeper.
    ShopBuyTagEntry.objects.create(shop=other_shop, tag=old)
    # Clash in the main shop: the keeper's entry wins.
    ShopBuyTagEntry.objects.create(shop=shop, tag=keeper, buy_percent=90)
    ShopBuyTagEntry.objects.create(shop=shop, tag=old)
    action = DowntimeAction.objects.create(club=club, name="Delve", cost=1)
    prompt = AdventurePrompt.objects.create(action=action, text="Enter?", order=0, is_root=True)
    target = AdventurePrompt.objects.create(action=action, text="Inside", order=1, is_root=False)
    AdventureChoice.objects.create(
        prompt=prompt,
        label="Open",
        hint="",
        order=0,
        gate_kind="tag",
        gate_tag=old,
        next_prompt=target,
    )
    _migrate()
    assert not ItemTag.objects.filter(club=club, name="giant_slayer").exists()
    keeper.refresh_from_db()
    assert keeper.name == "giant slayer"

    assert sword.tags.get() == keeper
    assert dagger.tags.get() == keeper
    assert ench.tags_added.get() == keeper

    depts = list(ShopDepartment.objects.filter(shop=shop).order_by("position"))
    assert [d.tag_id for d in depts] == [keeper.pk]
    assert [d.position for d in depts] == [1]

    assert list(
        ShopBuyTagEntry.objects.filter(shop=other_shop).values_list("tag_id", flat=True)
    ) == [keeper.pk]
    entries = list(ShopBuyTagEntry.objects.filter(shop=shop).order_by("id"))
    assert [e.tag_id for e in entries] == [keeper.pk]
    assert entries[0].buy_percent == 90

    choice = AdventureChoice.objects.get(prompt=prompt)
    assert choice.gate_tag_id == keeper.pk


def test_seed_twice_no_duplicate_tags(club):
    seed_club_enchantments(club)
    count = ItemTag.objects.filter(club=club).count()
    enchantments = Enchantment.objects.filter(club=club).count()
    seed_club_enchantments(club)
    seed_club_enchantments(club)
    assert ItemTag.objects.filter(club=club).count() == count
    assert Enchantment.objects.filter(club=club).count() == enchantments


def test_seed_after_delete_does_not_recreate_or_change(club):
    seed_club_enchantments(club)
    ench = Enchantment.objects.get(club=club, name_pattern="{base} of Giant Slaying")
    assert ench.tags_added.filter(name="giant slayer").exists()
    ItemTag.objects.filter(club=club, name="giant slayer").delete()
    assert not ItemTag.objects.filter(club=club, name="giant slayer").exists()

    before = ench.flat_cp
    seed_club_enchantments(club)
    ench.refresh_from_db()
    assert not ItemTag.objects.filter(club=club, name="giant slayer").exists()
    assert ench.tags_added.count() == 0
    assert ench.flat_cp == before


def test_pending_proposals_with_old_spelling_approve_after_migration(
    club, club_admin, gm_connection
):
    tag = ItemTag.objects.create(club=club, name="giant slayer")
    _force_name(tag, "giant_slayer")
    ench = make_enchantment(club, name_pattern="{base} of Giant Slaying", require_all=[tag])

    item_change = _pending(
        club, gm_connection[0], "item_create", {"name": "Axe", "tags": ["giant_slayer"]}
    )
    ench_change = _pending(
        club,
        gm_connection[0],
        "enchantment_update",
        {"enchantment_id": ench.pk, "require_all": ["giant_slayer"]},
    )

    _migrate()

    approve(item_change, club_admin)
    approve(ench_change, club_admin)

    item = Item.objects.get(club=club, name="Axe")
    assert item.tags.get().name == "giant slayer"
    ench.refresh_from_db()
    assert ench.require_all.get().name == "giant slayer"
    assert ItemTag.objects.filter(club=club, name="giant slayer").count() == 1
