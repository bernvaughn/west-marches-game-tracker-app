"""Tests for the seeded General Store departments and the catch-up command (U373)."""

from io import StringIO

import pytest
from django.core.management import call_command
from django.urls import reverse

from accounts.club_seeding import seed_new_club
from items.models import Item, ItemTag
from shops import seeding
from shops.department_seed import DEFAULT_DEPARTMENTS, seed_general_store_departments
from shops.gear import GENERAL_STORE_GEAR
from shops.models import MAX_DEPARTMENTS, Shop, ShopDepartment, ShopStock
from shops.shelves import group_rows

pytestmark = pytest.mark.django_db

EXPECTED_ORDER = [name for name, _ in DEFAULT_DEPARTMENTS]


def _store(club):
    return Shop.objects.get(club=club, name=seeding.SHOP_NAME)


def _bare_club(club, monkeypatch):
    """Seed a club the way it was before this story: store and tags, no departments."""
    monkeypatch.setattr(
        "accounts.club_seeding.seed_general_store_departments",
        lambda c: None,
    )
    seed_new_club(club)
    return _store(club)


def _run(club, *args):
    out = StringIO()
    call_command("seed_shop_departments", "--club", club.slug, *args, stdout=out)
    return out.getvalue()


def _state(club):
    return (
        sorted(ItemTag.objects.filter(club=club).values_list("name", "retired")),
        sorted(ShopDepartment.objects.values_list("shop_id", "tag__name", "position")),
        sorted(Item.tags.through.objects.values_list("item_id", "itemtag_id")),
    )


@pytest.mark.story("U373")
def test_map_covers_every_gear_item_once_and_fits_the_limit():
    mapped = [name for _, names in DEFAULT_DEPARTMENTS for name in names]
    assert sorted(mapped) == sorted(g.name for g in GENERAL_STORE_GEAR)
    assert len(mapped) == len(set(mapped))
    assert len(DEFAULT_DEPARTMENTS) == 10 <= MAX_DEPARTMENTS


@pytest.mark.story("U373")
def test_new_club_store_has_ten_departments_and_no_general_section(club):
    seed_new_club(club)
    shop = _store(club)
    assert [d.tag.name for d in shop.ordered_departments()] == EXPECTED_ORDER
    rows = list(
        ShopStock.objects.filter(shop=shop).select_related("item").prefetch_related("item__tags")
    )
    shelves = group_rows(rows, shop.ordered_departments())
    assert [s.tag_name for s in shelves.sections] == EXPECTED_ORDER
    assert sum(len(s.rows) for s in shelves.sections) == len(rows) == 92


@pytest.mark.story("U373")
def test_shelves_view_keeps_search_and_afford_hooks(login, player, club):
    seed_new_club(club)
    shop = _store(club)
    url = reverse("shops:detail", args=[club.slug, shop.id]) + "?view=shelves"
    body = login(player).get(url).content.decode()
    assert body.count('class="wm-shelf-department"') == 10
    assert body.count("data-name=") >= 92
    assert body.count("data-afford=") >= 92


@pytest.mark.story("U373")
def test_dry_run_writes_nothing(club, monkeypatch):
    _bare_club(club, monkeypatch)
    before = _state(club)
    out = _run(club)
    assert "DRY RUN" in out
    assert "Departments added: 10" in out
    assert _state(club) == before


@pytest.mark.story("U373")
def test_apply_then_second_run_changes_nothing(club, monkeypatch):
    shop = _bare_club(club, monkeypatch)
    assert shop.departments.count() == 0
    _run(club, "--apply")
    assert [d.tag.name for d in shop.ordered_departments()] == EXPECTED_ORDER
    rows = list(
        ShopStock.objects.filter(shop=shop).select_related("item").prefetch_related("item__tags")
    )
    shelves = group_rows(rows, shop.ordered_departments())
    assert [s.key for s in shelves.sections if s.key == "general"] == []
    after_first = _state(club)
    out = _run(club, "--apply")
    assert _state(club) == after_first
    assert "Tags created: 0" in out
    assert "Departments added: 0" in out
    assert "Items tagged: 0" in out


@pytest.mark.story("U373")
def test_existing_department_and_its_items_are_left_alone(club, monkeypatch):
    shop = _bare_club(club, monkeypatch)
    mine = ItemTag.objects.create(club=club, name="Camp Gear")
    ShopDepartment.objects.create(shop=shop, tag=mine, position=1)
    rope = Item.objects.get(club=club, name="Rope")
    rope.tags.add(mine)
    _run(club, "--apply")
    rows = list(shop.ordered_departments())
    assert (rows[0].tag.name, rows[0].position) == ("Camp Gear", 1)
    assert [r.tag.name for r in rows[1:]] == EXPECTED_ORDER
    assert [r.position for r in rows] == list(range(1, 12))
    assert [t.name for t in rope.tags.all()] == ["Camp Gear"]


@pytest.mark.story("U373")
def test_item_in_a_department_of_another_shop_is_not_moved(club, monkeypatch):
    _bare_club(club, monkeypatch)
    other = Shop.objects.create(club=club, name="Other", keeper_name="X")
    mine = ItemTag.objects.create(club=club, name="Mine")
    ShopDepartment.objects.create(shop=other, tag=mine, position=1)
    rope = Item.objects.get(club=club, name="Rope")
    rope.tags.add(mine)
    _run(club, "--apply")
    assert [t.name for t in rope.tags.all()] == ["Mine"]


@pytest.mark.story("U373")
def test_retired_tag_is_not_unretired_and_gets_no_department(club, monkeypatch):
    shop = _bare_club(club, monkeypatch)
    tools = ItemTag.objects.create(club=club, name="Tools", retired=True)
    out = _run(club, "--apply")
    tools.refresh_from_db()
    assert tools.retired
    assert not shop.departments.filter(tag=tools).exists()
    assert not Item.objects.filter(tags=tools).exists()
    assert "retired tag" in out
    assert shop.departments.count() == 9


@pytest.mark.story("U373")
def test_full_shop_gets_no_departments(club, monkeypatch):
    shop = _bare_club(club, monkeypatch)
    for position in range(1, MAX_DEPARTMENTS + 1):
        tag = ItemTag.objects.create(club=club, name=f"Own {position}")
        ShopDepartment.objects.create(shop=shop, tag=tag, position=position)
    out = _run(club, "--apply")
    assert shop.departments.count() == MAX_DEPARTMENTS
    assert "no room" in out


@pytest.mark.story("U373")
def test_club_without_general_store_is_skipped(club):
    out = _run(club, "--apply")
    assert "No General Store, skipped" in out
    assert seed_general_store_departments(club).no_shop


@pytest.mark.story("U373")
def test_all_flag_runs_every_club(club, monkeypatch):
    shop = _bare_club(club, monkeypatch)
    out = StringIO()
    call_command("seed_shop_departments", "--all", "--apply", stdout=out)
    assert shop.departments.count() == 10
