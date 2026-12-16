"""U408: item tag names are stored in lower case, and old mixed-case data keeps working."""

import importlib

import pytest
from django.apps import apps
from django.urls import reverse

from accounts.club_seeding import seed_new_club
from agent_access.change_kinds import get as get_kind
from agent_access.models import ProposedChange
from agent_access.services.changes import approve
from items import enchanting
from items.enchantment_seed import seed_club_enchantments
from items.models import Enchantment, Item, ItemTag
from items.tags import seed_club_tags
from items.tests.factories import ItemTagFactory, make_enchantment
from shops.buy_rules import shop_buys
from shops.department_seed import seed_general_store_departments
from shops.models import Shop, ShopBuyTagEntry, ShopDepartment, ShopStock
from shops.shelves import group_rows

pytestmark = [pytest.mark.story("U408"), pytest.mark.django_db]


def _force_name(tag, name):
    """Store a mixed-case name the way old data had it, bypassing save()."""
    ItemTag.objects.filter(pk=tag.pk).update(name=name)
    tag.refresh_from_db()


def _migrate():
    module = importlib.import_module("items.migrations.0023_lowercase_item_tag_names")
    module.lowercase_tag_names(apps, None)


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


def test_save_lowercases_and_strips(club):
    tag = ItemTag.objects.create(club=club, name="  Magic Weapon ")
    assert tag.name == "magic weapon"


def test_tag_form_create_saves_lower_case(client, club_admin, club):
    url = reverse("items:tag_create", args=[club.slug])
    client.force_login(club_admin)
    resp = client.post(url, {"name": "Magic Weapon"}, HTTP_HX_REQUEST="true")
    assert resp.status_code == 204
    assert ItemTag.objects.filter(club=club).get().name == "magic weapon"


def test_tag_form_rename_saves_lower_case(client, club_admin, club):
    tag = ItemTagFactory.create(club, name="old")
    url = reverse("items:tag_rename", args=[club.slug, tag.pk])
    client.force_login(club_admin)
    resp = client.post(url, {"name": "New Name"}, HTTP_HX_REQUEST="true")
    assert resp.status_code == 204
    tag.refresh_from_db()
    assert tag.name == "new name"


def test_mcp_item_proposal_creates_lower_case_tag(club, club_admin, gm_connection):
    change = _pending(
        club, gm_connection[0], "item_create", {"name": "Sword", "tags": ["Glowing", "Sharp"]}
    )
    assert change.payload["tags"] == ["glowing", "sharp"]
    approve(change, club_admin)
    item = Item.objects.get(club=club, name="Sword")
    assert sorted(item.tags.values_list("name", flat=True)) == ["glowing", "sharp"]


def test_old_pending_item_proposal_with_mixed_case_name_still_approves(
    club, club_admin, gm_connection
):
    tag = ItemTagFactory.create(club, name="weapon")
    change = _pending(club, gm_connection[0], "item_create", {"name": "Axe", "tags": ["weapon"]})
    change.payload["tags"] = ["Weapon", "Brand New"]
    change.save()
    approve(change, club_admin)
    item = Item.objects.get(club=club, name="Axe")
    assert sorted(item.tags.values_list("name", flat=True)) == ["brand new", "weapon"]
    assert ItemTag.objects.filter(club=club, name__iexact="weapon").get() == tag


@pytest.fixture
def mixed(club):
    """Mixed-case tags used by an enchantment rule, a department and a buy list."""
    weapon = ItemTagFactory.create(club, name="weapon")
    gem = ItemTagFactory.create(club, name="gem")
    shelf = ItemTagFactory.create(club, name="armor")
    sword = Item.objects.create(club=club, name="Sword", value_cp=100)
    sword.tags.add(weapon)
    ruby = Item.objects.create(club=club, name="Ruby", value_cp=100)
    ruby.tags.add(gem)
    mail = Item.objects.create(club=club, name="Mail", value_cp=100)
    mail.tags.add(shelf)
    ench = make_enchantment(club, require_all=[weapon])
    shop = Shop.objects.create(
        club=club,
        name="Lantern",
        keeper_name="Marta",
        sell_percent=100,
        buy_percent=50,
        buy_mode=Shop.BuyMode.WHITELIST,
    )
    ShopDepartment.objects.create(shop=shop, tag=shelf, position=1)
    ShopStock.objects.create(shop=shop, item=mail, quantity=1)
    ShopBuyTagEntry.objects.create(shop=shop, tag=gem)
    for tag, name in ((weapon, "Weapon"), (gem, "Gem"), (shelf, "Armor")):
        _force_name(tag, name)
    return {"ench": ench, "sword": sword, "ruby": ruby, "shop": shop, "mail": mail}


def test_migration_lowercases_and_references_keep_working(club, mixed):
    _migrate()
    assert sorted(ItemTag.objects.filter(club=club).values_list("name", flat=True)) == [
        "armor",
        "gem",
        "weapon",
    ]
    assert list(enchanting.eligible_bases(club, mixed["ench"])) == [mixed["sword"]]
    shop = mixed["shop"]
    rows = list(
        ShopStock.objects.filter(shop=shop).select_related("item").prefetch_related("item__tags")
    )
    shelves = group_rows(rows, shop.ordered_departments())
    assert [s.tag_name for s in shelves.sections] == ["armor"]
    assert shop_buys(shop, mixed["ruby"])
    assert not shop_buys(shop, mixed["sword"])


def test_pending_enchantment_proposal_from_before_still_approves(
    club, club_admin, gm_connection, mixed
):
    ench = mixed["ench"]
    change = _pending(
        club, gm_connection[0], "enchantment_update", {"enchantment_id": ench.pk, "flat_cp": 7}
    )
    change.before["require_all"] = ["Weapon"]
    change.save()
    _migrate()
    approve(change, club_admin)
    ench.refresh_from_db()
    assert ench.flat_cp == 7


def test_migration_leaves_a_clashing_group_alone(club):
    a = ItemTag.objects.create(club=club, name="épée")
    b = ItemTag.objects.create(club=club, name="other")
    _force_name(a, "Épée")
    _force_name(b, "épée")
    _migrate()
    a.refresh_from_db()
    b.refresh_from_db()
    assert (a.name, b.name) == ("Épée", "épée")


def test_seeds_twice_create_no_duplicate_tags(club):
    seed_club_tags(club)
    seed_club_enchantments(club)
    seed_new_club(club)
    for tag in ItemTag.objects.filter(club=club):
        _force_name(tag, tag.name.title())
    count = ItemTag.objects.filter(club=club).count()
    enchantments = Enchantment.objects.filter(club=club).count()
    for _ in range(2):
        seed_club_tags(club)
        seed_general_store_departments(club)
        seed_club_enchantments(club)
    assert ItemTag.objects.filter(club=club).count() == count
    assert Enchantment.objects.filter(club=club).count() == enchantments
