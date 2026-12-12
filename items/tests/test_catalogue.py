import re

import pytest
from bs4 import BeautifulSoup
from django.urls import reverse

from items.models import Item
from items.services import item_is_referenced
from items.tests.factories import make_coin_bag
from ledger.services import Line, record

pytestmark = [pytest.mark.story("I1"), pytest.mark.django_db]

VALUE = {"value_pp": "", "value_gp": "", "value_sp": "", "value_cp": ""}


def url(name, club, *args):
    return reverse(f"items:{name}", args=[club.slug, *args])


def form(**kw):
    return {"name": "Lantern", "description": "", "traits": "", "details": "", **VALUE, **kw}


def names_in_item_table(content):
    """Return the names shown in the items table, not text anywhere else on the page.

    The page renders the CSRF token twice (on ``<body hx-headers>`` and in the logout
    form). A random token can contain any short text by chance, so a check that scans
    the whole HTML for an item name is flaky. The table is the only place that proves
    an item is (or is not) offered to the member.
    """
    soup = BeautifulSoup(content, "html.parser")
    return [
        a.get_text(strip=True)
        for a in soup.select("table.wm-items-table td a")
        if a.get_text(strip=True)
    ]


@pytest.fixture
def retired(club):
    return Item.objects.create(club=club, name="Retired Old Rope", retired=True)


@pytest.fixture
def other_item(other_club):
    return Item.objects.create(club=other_club, name="Foreign")


def test_members_see_active_catalogue(login, player, game_master, club, item, retired):
    for u in (player, game_master):
        c = login(u)
        r = c.get(url("index", club))
        assert r.status_code == 200
        names = names_in_item_table(r.content)
        assert "Rope" in names
        assert "Retired Old Rope" not in names
        assert b"New item" not in r.content
        assert c.get(url("detail", club, item.pk)).status_code == 200
        assert c.get(url("detail", club, retired.pk)).status_code == 404
        # Even with ?retired=1, non-admins never see the retired item.
        names_retired_param = names_in_item_table(c.get(url("index", club) + "?retired=1").content)
        assert "Rope" in names_retired_param
        assert "Retired Old Rope" not in names_retired_param


def test_value_uses_coins_filter(login, player, club):
    Item.objects.create(club=club, name="Gem", value_cp=1500)
    assert b"15 gp" in re.sub(rb"<[^>]+>", b"", login(player).get(url("index", club)).content)


@pytest.mark.parametrize("who", ["player", "game_master"])
def test_non_admins_get_403(request, login, club, item, who):
    c = login(request.getfixturevalue(who))
    assert c.get(url("create", club)).status_code == 403
    assert c.post(url("create", club), form()).status_code == 403
    assert c.get(url("edit", club, item.pk)).status_code == 403
    for name in ("edit", "retire", "restore", "delete"):
        assert c.post(url(name, club, item.pk), form(name="X")).status_code == 403
    item.refresh_from_db()
    assert item.name == "Rope" and not item.retired
    assert Item.objects.count() == 1


@pytest.mark.parametrize("who", ["club_admin", "site_admin"])
def test_admin_lifecycle(request, login, club, who):
    c = login(request.getfixturevalue(who))
    r = c.post(url("create", club), form(value_gp="1", value_sp="5", value_cp="3"))
    assert r.status_code == 302
    i = Item.objects.get(name="Lantern")
    assert i.club == club and i.value_cp == 153
    c.post(url("edit", club, i.pk), form(name="Lamp", value_pp="2"))
    i.refresh_from_db()
    assert (i.name, i.value_cp) == ("Lamp", 2000)
    c.post(url("retire", club, i.pk))
    i.refresh_from_db()
    assert i.retired
    assert "Lamp" not in names_in_item_table(c.get(url("index", club)).content)
    assert "Lamp" in names_in_item_table(c.get(url("index", club) + "?retired=1").content)
    c.post(url("restore", club, i.pk))
    i.refresh_from_db()
    assert not i.retired


def test_admin_sees_retired_detail(login, club_admin, club, retired):
    assert login(club_admin).get(url("detail", club, retired.pk)).status_code == 200


def test_duplicate_name_rules(login, club_admin, club, other_club, item):
    c = login(club_admin)
    r = c.post(url("create", club), form(name="rope"))
    assert r.status_code == 200 and "already exists" in r.content.decode()
    assert Item.objects.filter(club=club).count() == 1
    Item.objects.create(club=other_club, name="Lantern")
    assert c.post(url("create", club), form()).status_code == 302
    assert c.post(url("edit", club, item.pk), form(name="Rope")).status_code == 302


def test_cross_club_isolation(login, club_admin, player, club, other_club, other_item):
    c = login(club_admin)
    assert b"Foreign" not in c.get(url("index", club)).content
    pk = other_item.pk
    assert c.get(url("detail", club, pk)).status_code == 404
    assert c.get(url("edit", club, pk)).status_code == 404
    for n in ("retire", "restore", "delete"):
        assert c.post(url(n, club, pk)).status_code == 404
    assert login(player).get(url("detail", other_club, pk)).status_code == 404
    other_item.refresh_from_db()
    assert not other_item.retired


def test_unused_item_is_deleted(login, club_admin, club, item):
    r = login(club_admin).post(url("delete", club, item.pk))
    assert r.status_code == 302
    assert not Item.objects.filter(pk=item.pk).exists()


def test_used_item_is_retired_not_deleted(login, club_admin, club, item, character):
    record(character, "award", [Line(item=item, quantity=1)])
    c = login(club_admin)
    r = c.post(url("delete", club, item.pk), follow=True)
    item.refresh_from_db()
    assert item.retired
    assert "retired instead" in r.content.decode()


def test_item_is_referenced_other_models(club, item, character, club_admin):
    from agent_access.models import AgentConnection, ProposedBatch, ProposedLine
    from shops.models import Shop, ShopStock

    assert not item_is_referenced(item)
    shop = Shop.objects.create(club=club, name="S")
    ShopStock.objects.create(shop=shop, item=item)
    assert item_is_referenced(item)
    ShopStock.objects.all().delete()
    assert not item_is_referenced(item)
    conn = AgentConnection.objects.create(user=club_admin, club=club)
    batch = ProposedBatch.objects.create(
        club=club, connection=conn, user=club_admin, date="2026-01-01", idempotency_key="k"
    )
    ProposedLine.objects.create(batch=batch, character=character, item=item, quantity=1)
    assert item_is_referenced(item)


def test_csrf_token_old_ignored(monkeypatch, login, player, game_master, club, item, retired):
    """Regression test for the CI flake in test_members_see_active_catalogue.

    The base template renders the same CSRF token twice (``<body hx-headers>`` and the
    logout form). A random 64-character token contains ``Old`` by chance about once in
    several thousand renders, which made the old whole-HTML ``content.count(b"Old") == 0``
    check fail spuriously in CI. The item-table check only looks at item names, so a
    token that happens to contain ``Old`` must not fail it.
    """
    import django.middleware.csrf as csrf

    monkeypatch.setattr(csrf, "_mask_cipher_secret", lambda secret: "a" * 30 + "Old" + "b" * 31)

    for u in (player, game_master):
        c = login(u)
        # Under this token the old weak check fails: "Old" is rendered twice.
        assert c.get(url("index", club) + "?retired=1").content.count(b"Old") == 2

        names = names_in_item_table(c.get(url("index", club) + "?retired=1").content)
        assert "Rope" in names
        assert "Retired Old Rope" not in names


def test_admin_sees_retired_item_in_catalogue(login, club_admin, club, retired):
    """The item-table check can detect a real leak: an admin with ?retired=1 sees retired items."""
    c = login(club_admin)
    names = names_in_item_table(c.get(url("index", club) + "?retired=1").content)
    assert "Retired Old Rope" in names


def test_catalogue_shows_coin_range_for_coin_bag(login, club_admin, club):
    """Catalogue index shows 'Coins: 5 gp to 50 gp' for a coin bag."""
    make_coin_bag(club, min_cp=500, max_cp=5000)
    c = login(club_admin)
    r = c.get(url("index", club))
    assert r.status_code == 200
    assert b"5 gp to 50 gp" in r.content


def test_catalogue_no_coin_range_for_plain_item(login, club_admin, club, item):
    """Catalogue index shows no coin range for a plain item."""
    c = login(club_admin)
    r = c.get(url("index", club))
    assert r.status_code == 200
    assert b"Coins:" not in r.content


# =============================================================================
# Catalogue weight sort with bundle weights
# =============================================================================


def test_catalogue_sort_by_weight_with_bundle_weights(login, club_admin, club):
    """Catalogue sorts by weight using per-unit weight (weight_hundredth_lb / weight_units)."""
    Item.objects.create(
        club=club, name="Heavy Item", weight_hundredth_lb=1000, weight_units=1
    )  # 10 lb per unit
    Item.objects.create(
        club=club, name="Light Bundle", weight_hundredth_lb=200, weight_units=1000
    )  # 0.002 lb per unit
    Item.objects.create(
        club=club, name="Medium Bundle", weight_hundredth_lb=150, weight_units=20
    )  # 0.075 lb per unit

    c = login(club_admin)
    r = c.get(url("index", club) + "?weight=asc")
    soup = BeautifulSoup(r.content, "html.parser")
    names = [
        a.get_text(strip=True)
        for a in soup.select("table.wm-items-table td a")
        if a.get_text(strip=True)
    ]
    # Order: Light Bundle (0.002 lb), Medium Bundle (0.075 lb), Heavy Item (10 lb)
    assert names.index("Light Bundle") < names.index("Medium Bundle")
    assert names.index("Medium Bundle") < names.index("Heavy Item")
