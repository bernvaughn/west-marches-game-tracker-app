"""Tests for shop_stock_update with a buy mode and buy list (story A72)."""

import pytest

from agent_access.change_kinds import ChangeInvalid, ChangeNotUndoable
from agent_access.change_kinds.shop_stock_update import diff as stock_diff
from agent_access.change_kinds.shop_stock_update import validate as stock_validate
from agent_access.services.changes import approve, propose, undo
from agent_access.services.validate import validate_proposal
from agent_access.summary import change_summary
from items.models import Item, ItemTag
from shops.models import Shop, ShopBuyEntry, ShopBuyTagEntry

pytestmark = [pytest.mark.django_db, pytest.mark.story("A72")]

_n = 0


def _key():
    global _n
    _n += 1
    return f"ss-buy-{_n}"


@pytest.fixture
def ruby(club):
    return Item.objects.create(club=club, name="Ruby")


@pytest.fixture
def opal(club):
    return Item.objects.create(club=club, name="Opal")


@pytest.fixture
def gem(club):
    return ItemTag.objects.create(club=club, name="Gem")


@pytest.fixture
def shop(club, ruby, gem):
    shop = Shop.objects.create(club=club, name="Jeweler", buy_mode="everything")
    ShopBuyEntry.objects.create(shop=shop, item=ruby, buy_percent=100)
    ShopBuyTagEntry.objects.create(shop=shop, tag=gem, buy_percent=None)
    return shop


def _propose(conn, shop, **extra):
    change, _ = propose(
        conn, "shop_stock_update", {"shop_id": shop.pk, **extra}, idempotency_key=_key()
    )
    return change


def test_validate_mode_only_keeps_given_keys(club, shop):
    out = stock_validate(club, {"shop_id": shop.pk, "buy_mode": "whitelist"})
    assert out == {"shop_id": shop.pk, "buy_mode": "whitelist"}


def test_validate_list_cleans_actions(club, shop, ruby, opal):
    out = stock_validate(
        club,
        {
            "shop_id": shop.pk,
            "buy_list": [
                {"action": "add", "item_id": opal.pk},
                {"action": "change", "tag": " gem ", "buy_percent": None},
                {"action": "remove", "item_id": ruby.pk},
            ],
        },
    )
    assert out["buy_list"] == [
        {"action": "add", "item_id": opal.pk, "buy_percent": None},
        {"action": "change", "tag": "Gem", "buy_percent": None},
        {"action": "remove", "item_id": ruby.pk},
    ]
    assert "lines" not in out


@pytest.mark.parametrize("extra", [{}, {"lines": []}, {"buy_list": []}])
def test_validate_requires_one_field(club, shop, extra):
    with pytest.raises(ChangeInvalid, match="lines is required"):
        stock_validate(club, {"shop_id": shop.pk, **extra})


def test_validate_reports_every_problem(club, shop, ruby, opal, gem):
    old = ItemTag.objects.create(club=club, name="Old", retired=True)
    payload = {
        "shop_id": shop.pk,
        "buy_mode": "bogus",
        "buy_list": [
            {"action": "add", "item_id": 99999},
            {"action": "add", "tag": old.name},
            {"action": "add", "item_id": ruby.pk},
            {"action": "change", "item_id": opal.pk, "buy_percent": 10},
            {"action": "remove", "item_id": opal.pk},
            {"action": "change", "tag": "Gem", "buy_percent": 5000},
            {"action": "change", "item_id": ruby.pk},
            {"action": "remove", "item_id": ruby.pk},
            {"action": "remove", "item_id": ruby.pk},
        ],
    }
    with pytest.raises(ChangeInvalid) as exc:
        stock_validate(club, payload)
    errors = exc.value.errors
    assert "buy_mode" in errors
    for idx in range(9):
        assert f"buy_list[{idx}]" in errors


def test_validate_proposal_reports_all(club, gm_connection, shop):
    conn, _ = gm_connection
    result = validate_proposal(
        conn,
        "shop_stock_update",
        {
            "shop_id": shop.pk,
            "buy_mode": "bogus",
            "buy_list": [{"action": "remove", "tag": "Nope"}],
        },
    )
    assert result["valid"] is False
    text = " ".join(result["errors"])
    assert "buy_mode" in text
    assert "buy_list[0]" in text


def test_remove_of_retired_entry_is_allowed(club, shop, gem):
    gem.retired = True
    gem.save()
    out = stock_validate(
        club, {"shop_id": shop.pk, "buy_list": [{"action": "remove", "tag": "Gem"}]}
    )
    assert out["buy_list"] == [{"action": "remove", "tag": "Gem"}]


def test_nothing_written_before_approval(gm_connection, shop, opal):
    conn, _ = gm_connection
    _propose(conn, shop, buy_mode="whitelist", buy_list=[{"action": "add", "item_id": opal.pk}])
    shop.refresh_from_db()
    assert shop.buy_mode == "everything"
    assert shop.buy_entries.count() == 1


def _approved(club_admin, conn, shop, **extra):
    change = _propose(conn, shop, **extra)
    change = approve(change, club_admin)
    change.refresh_from_db()
    return change


_EDIT = {
    "buy_mode": "whitelist",
    "buy_list": [
        {"action": "add", "item_id": None, "buy_percent": 150},
        {"action": "change", "item_id": None, "buy_percent": 80},
        {"action": "remove", "tag": "Gem"},
    ],
}


def _edit(ruby, opal):
    out = dict(_EDIT)
    out["buy_list"] = [
        {"action": "add", "item_id": opal.pk, "buy_percent": 150},
        {"action": "change", "item_id": ruby.pk, "buy_percent": 80},
        {"action": "remove", "tag": "Gem"},
    ]
    return out


def test_apply_sets_mode_and_entries(club_admin, gm_connection, shop, ruby, opal):
    conn, _ = gm_connection
    _approved(club_admin, conn, shop, **_edit(ruby, opal))
    shop.refresh_from_db()
    assert shop.buy_mode == "whitelist"
    assert dict(shop.buy_entries.values_list("item_id", "buy_percent")) == {
        ruby.pk: 80,
        opal.pk: 150,
    }
    assert not shop.buy_tag_entries.exists()


def test_apply_stale_entry_leaves_change_pending(club_admin, gm_connection, shop, ruby, opal):
    conn, _ = gm_connection
    change = _propose(conn, shop, **_edit(ruby, opal))
    ShopBuyEntry.objects.filter(shop=shop, item=ruby).update(buy_percent=55)
    with pytest.raises(ChangeInvalid, match="buy mode or buy list changed"):
        approve(change, club_admin)
    change.refresh_from_db()
    assert change.status == "pending"
    shop.refresh_from_db()
    assert shop.buy_mode == "everything"
    assert shop.buy_entries.count() == 1


def test_apply_stale_mode_leaves_change_pending(club_admin, gm_connection, shop):
    conn, _ = gm_connection
    change = _propose(conn, shop, buy_mode="whitelist")
    Shop.objects.filter(pk=shop.pk).update(buy_mode="stocked")
    with pytest.raises(ChangeInvalid, match="buy mode or buy list changed"):
        approve(change, club_admin)
    change.refresh_from_db()
    assert change.status == "pending"
    shop.refresh_from_db()
    assert shop.buy_mode == "stocked"


def test_undo_restores_mode_and_list(club_admin, gm_connection, shop, ruby, opal):
    conn, _ = gm_connection
    change = _approved(club_admin, conn, shop, **_edit(ruby, opal))
    undo(change, club_admin)
    shop.refresh_from_db()
    assert shop.buy_mode == "everything"
    assert dict(shop.buy_entries.values_list("item_id", "buy_percent")) == {ruby.pk: 100}
    assert list(shop.buy_tag_entries.values_list("tag__name", "buy_percent")) == [("Gem", None)]


@pytest.mark.parametrize("what", ["mode", "entry"])
def test_undo_refuses_after_live_edit(club_admin, gm_connection, shop, ruby, opal, what):
    conn, _ = gm_connection
    change = _approved(club_admin, conn, shop, **_edit(ruby, opal))
    if what == "mode":
        Shop.objects.filter(pk=shop.pk).update(buy_mode="stocked")
    else:
        ShopBuyEntry.objects.filter(shop=shop, item=opal).update(buy_percent=1)
    with pytest.raises(ChangeNotUndoable, match="buy mode or buy list changed"):
        undo(change, club_admin)


def test_apply_with_lines_in_one_change(club_admin, gm_connection, shop, opal):
    conn, _ = gm_connection
    _approved(
        club_admin,
        conn,
        shop,
        lines=[{"action": "add", "item_id": opal.pk}],
        buy_mode="stocked",
    )
    shop.refresh_from_db()
    assert shop.buy_mode == "stocked"
    assert shop.stock.filter(item=opal).exists()


def test_diff_rows_and_summary(gm_connection, shop, ruby, opal):
    conn, _ = gm_connection
    change = _propose(conn, shop, **_edit(ruby, opal))
    rows = {r.label: r for r in stock_diff(change)}
    assert rows["Buy mode"].before == "Everything"
    assert rows["Buy mode"].after == "Whitelist only"
    assert rows["Buy list: add Opal (item)"].before == "—"
    assert rows["Buy list: add Opal (item)"].after == "150%"
    assert rows["Buy list: change Ruby (item)"].before == "100%"
    assert rows["Buy list: change Ruby (item)"].after == "80%"
    assert rows["Buy list: remove Gem (tag)"].before == "shop rate"
    assert rows["Buy list: remove Gem (tag)"].after == "— (removed)"
    text = change_summary(change)
    assert text == "buy mode → Whitelist only, 3 buy list change(s)"
    assert "0 stock" not in text
