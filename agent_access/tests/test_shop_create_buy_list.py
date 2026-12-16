"""Tests for shop_create with a buy mode and buy list (story A72)."""

import pytest

from agent_access.change_kinds import ChangeInvalid, ChangeNotUndoable
from agent_access.change_kinds.shop_create import diff as shop_diff
from agent_access.change_kinds.shop_create import validate as shop_validate
from agent_access.models import ProposedChange
from agent_access.services.changes import approve, propose, undo
from agent_access.services.validate import validate_proposal
from items.models import Item, ItemTag
from shops.models import Shop, ShopBuyEntry, ShopBuyTagEntry

pytestmark = [pytest.mark.django_db, pytest.mark.story("A72")]

_n = 0


def _key():
    global _n
    _n += 1
    return f"sc-buy-{_n}"


@pytest.fixture
def ruby(club):
    return Item.objects.create(club=club, name="Ruby")


@pytest.fixture
def gem(club):
    return ItemTag.objects.create(club=club, name="gem")


def _payload(**extra):
    return {"name": "Jeweler", **extra}


def test_validate_returns_mode_and_list(club, ruby, gem):
    out = shop_validate(
        club,
        _payload(
            buy_mode="whitelist",
            buy_list=[{"item_id": ruby.pk, "buy_percent": 150}, {"tag": " gem "}],
        ),
    )
    assert out["buy_mode"] == "whitelist"
    assert out["buy_list"] == [
        {"item_id": ruby.pk, "buy_percent": 150},
        {"tag": "gem", "buy_percent": None},
    ]


def test_validate_default_mode_and_no_list(club):
    out = shop_validate(club, _payload())
    assert "buy_mode" not in out
    assert "buy_list" not in out


def test_validate_reports_every_problem(club, ruby, gem):
    retired = ItemTag.objects.create(club=club, name="old", retired=True)
    with pytest.raises(ChangeInvalid) as exc:
        shop_validate(
            club,
            {
                "name": "",
                "buy_mode": "bogus",
                "buy_list": [
                    {"item_id": ruby.pk, "tag": "gem"},
                    {"item_id": 99999},
                    {"tag": "Nope"},
                    {"tag": retired.name},
                    {"tag": "gem", "buy_percent": 1001},
                    {"tag": "gem", "extra": 1},
                    "x",
                    {"item_id": ruby.pk},
                    {"item_id": ruby.pk},
                ],
            },
        )
    errors = exc.value.errors
    assert "name" in errors
    assert "bogus" in errors["buy_mode"]
    for i in range(7):
        assert f"buy_list[{i}]" in errors
    assert "buy_list[7]" not in errors
    assert "buy_list[8]" in errors


def test_validate_refuses_non_list_and_too_long(club):
    with pytest.raises(ChangeInvalid) as exc:
        shop_validate(club, _payload(buy_list="x"))
    assert "buy_list" in exc.value.errors
    with pytest.raises(ChangeInvalid) as exc:
        shop_validate(club, _payload(buy_list=[{"tag": "a"}] * 51))
    assert "at most 50" in exc.value.errors["buy_list"]


def test_validate_proposal_reports_all(club, gm_connection):
    conn, _ = gm_connection
    result = validate_proposal(
        conn, "shop_create", _payload(buy_mode="bogus", buy_list=[{"tag": "Nope"}])
    )
    assert result["valid"] is False
    text = " ".join(result["errors"])
    assert "buy_mode" in text
    assert "buy_list[0]" in text


def test_nothing_written_before_approval(club, club_admin, gm_connection, ruby):
    conn, _ = gm_connection
    propose(
        conn,
        "shop_create",
        _payload(buy_mode="whitelist", buy_list=[{"item_id": ruby.pk}]),
        idempotency_key=_key(),
    )
    assert not Shop.objects.filter(club=club).exists()
    assert not ShopBuyEntry.objects.exists()


def _approved(club_admin, conn, **extra):
    change, _ = propose(conn, "shop_create", _payload(**extra), idempotency_key=_key())
    change = approve(change, club_admin)
    change.refresh_from_db()
    return change


def test_apply_creates_mode_and_entries(club_admin, gm_connection, ruby, gem):
    conn, _ = gm_connection
    change = _approved(
        club_admin,
        conn,
        buy_mode="whitelist",
        buy_list=[{"item_id": ruby.pk, "buy_percent": 150}, {"tag": "gem"}],
    )
    shop = Shop.objects.get(pk=change.target_id)
    assert shop.buy_mode == "whitelist"
    assert [(e.item_id, e.buy_percent) for e in shop.buy_entries.all()] == [(ruby.pk, 150)]
    assert [(e.tag_id, e.buy_percent) for e in shop.buy_tag_entries.all()] == [(gem.pk, None)]


def test_apply_retired_tag_leaves_change_pending(club, club_admin, gm_connection, gem):
    conn, _ = gm_connection
    change, _ = propose(
        conn, "shop_create", _payload(buy_list=[{"tag": "gem"}]), idempotency_key=_key()
    )
    gem.retired = True
    gem.save()
    with pytest.raises(ChangeInvalid):
        approve(change, club_admin)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING
    assert not Shop.objects.filter(club=club).exists()


def test_undo_removes_shop_and_entries(club_admin, gm_connection, ruby, gem):
    conn, _ = gm_connection
    change = _approved(
        club_admin, conn, buy_mode="whitelist", buy_list=[{"item_id": ruby.pk}, {"tag": "gem"}]
    )
    undo(change, club_admin)
    assert not Shop.objects.exists()
    assert not ShopBuyEntry.objects.exists()
    assert not ShopBuyTagEntry.objects.exists()


@pytest.mark.parametrize("edit", ["mode", "item_percent", "add_tag"])
def test_undo_refuses_after_edit(club_admin, gm_connection, ruby, gem, edit):
    conn, _ = gm_connection
    change = _approved(
        club_admin, conn, buy_mode="whitelist", buy_list=[{"item_id": ruby.pk, "buy_percent": 100}]
    )
    shop = Shop.objects.get(pk=change.target_id)
    if edit == "mode":
        shop.buy_mode = "stocked"
        shop.save()
    elif edit == "item_percent":
        ShopBuyEntry.objects.filter(shop=shop).update(buy_percent=90)
    else:
        ShopBuyTagEntry.objects.create(shop=shop, tag=gem)
    with pytest.raises(ChangeNotUndoable):
        undo(change, club_admin)
    assert Shop.objects.filter(pk=shop.pk).exists()


def test_undo_old_change_without_stored_keys(club_admin, gm_connection):
    conn, _ = gm_connection
    change = _approved(club_admin, conn)
    assert "buy_mode" not in change.applied
    assert "buy_list_state" not in change.applied
    undo(change, club_admin)
    assert not Shop.objects.exists()


def test_diff_rows(club, club_admin, gm_connection, ruby, gem):
    conn, _ = gm_connection
    change, _ = propose(
        conn,
        "shop_create",
        _payload(
            buy_mode="whitelist",
            buy_list=[{"item_id": ruby.pk, "buy_percent": 150}, {"tag": "gem"}],
        ),
        idempotency_key=_key(),
    )
    rows = {r.label: r for r in shop_diff(change)}
    assert rows["Buy mode"].after == "Whitelist only"
    assert rows["Buy list"].after == "Ruby (item) at 150%\ngem (tag) at shop rate"
    assert rows["Buy mode"].before == ""


def test_diff_without_mode_or_list_has_no_rows(club_admin, gm_connection):
    conn, _ = gm_connection
    change, _ = propose(conn, "shop_create", _payload(), idempotency_key=_key())
    labels = [r.label for r in shop_diff(change)]
    assert "Buy mode" not in labels
    assert "Buy list" not in labels
