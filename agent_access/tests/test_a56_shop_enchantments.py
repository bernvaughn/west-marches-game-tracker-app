"""Shop stock proposals with enchantment lines and pre-enchanted stock (story A56)."""

import pytest

from agent_access import change_kinds
from agent_access.change_kinds import ChangeInvalid, ChangeKind, ChangeNotUndoable
from agent_access.change_kinds.bundle import flat_to_children
from agent_access.change_kinds.bundle import propose_bundle as propose_bundle_svc
from agent_access.change_kinds.shop_stock_update import diff as stock_diff
from agent_access.change_kinds.shop_stock_update import validate as stock_validate
from agent_access.services.changes import approve, propose, undo
from items.models import Enchantment, Item
from items.tests.factories import make_enchantment, make_item_tag
from shops.models import Shop, ShopEnchantment, ShopStock

pytestmark = [pytest.mark.django_db, pytest.mark.story("A56")]

_n = 0


def _key():
    global _n
    _n += 1
    return f"a56-{_n}"


@pytest.fixture
def sword(club):
    return Item.objects.create(club=club, name="Longsword", value_cp=1500)


@pytest.fixture
def plus_one(club):
    return make_enchantment(club)


@pytest.fixture
def shop(club):
    return Shop.objects.create(club=club, name="Enchanter")


def _propose(conn, shop, **extra):
    change, _ = propose(
        conn, "shop_stock_update", {"shop_id": shop.pk, **extra}, idempotency_key=_key()
    )
    return change


def _errors(club, shop, **extra):
    with pytest.raises(ChangeInvalid) as exc:
        stock_validate(club, {"shop_id": shop.pk, **extra})
    return exc.value


def test_validate_cleans_actions(club, shop, plus_one):
    other = make_enchantment(club, name_pattern="{base} +2")
    ShopEnchantment.objects.create(shop=shop, enchantment=other, quantity=3)
    out = stock_validate(
        club,
        {
            "shop_id": shop.pk,
            "enchantment_lines": [
                {"action": "add", "enchantment_id": plus_one.pk, "quantity": None},
                {"action": "change", "enchantment_id": other.pk, "sell_percent": 120},
            ],
        },
    )
    assert out["enchantment_lines"] == [
        {"action": "add", "enchantment_id": plus_one.pk, "quantity": None},
        {"action": "change", "enchantment_id": other.pk, "sell_percent": 120},
    ]


def test_validate_refusals(club, shop, plus_one, other_club):
    retired = make_enchantment(club, name_pattern="{base} Old", retired=True)
    foreign = make_enchantment(other_club, name_pattern="{base} Far")
    ShopEnchantment.objects.create(shop=shop, enchantment=plus_one)

    def msg(action):
        exc = _errors(club, shop, enchantment_lines=[action])
        return exc.errors["enchantment_lines[0]"]

    assert "is retired" in msg({"action": "add", "enchantment_id": retired.pk})
    assert "Unknown enchantment_id" in msg({"action": "add", "enchantment_id": foreign.pk})
    assert "already offers" in msg({"action": "add", "enchantment_id": plus_one.pk})
    missing = make_enchantment(club, name_pattern="{base} +5")
    for action in ("change", "remove"):
        extra = {"quantity": 1} if action == "change" else {}
        assert "does not offer" in msg({"action": action, "enchantment_id": missing.pk, **extra})
    assert "quantity" in msg({"action": "add", "enchantment_id": missing.pk, "quantity": -1})
    assert "0 to 1000" in msg({"action": "add", "enchantment_id": missing.pk, "buy_percent": 2000})
    assert "at least one" in msg({"action": "change", "enchantment_id": plus_one.pk})
    twice = _errors(
        club,
        shop,
        enchantment_lines=[
            {"action": "add", "enchantment_id": missing.pk},
            {"action": "add", "enchantment_id": missing.pk},
        ],
    )
    assert "more than once" in twice.errors["enchantment_lines[1]"]


def test_remove_allows_retired(club, shop, plus_one):
    ShopEnchantment.objects.create(shop=shop, enchantment=plus_one)
    plus_one.retired = True
    plus_one.save()
    out = stock_validate(
        club,
        {
            "shop_id": shop.pk,
            "enchantment_lines": [{"action": "remove", "enchantment_id": plus_one.pk}],
        },
    )
    assert out["enchantment_lines"][0]["action"] == "remove"


def test_approve_and_undo_lines(gm_connection, game_master, club, shop, plus_one):
    conn, _ = gm_connection
    kept = make_enchantment(club, name_pattern="{base} +2")
    gone = make_enchantment(club, name_pattern="{base} +3")
    ShopEnchantment.objects.create(shop=shop, enchantment=kept, quantity=2)
    ShopEnchantment.objects.create(shop=shop, enchantment=gone, sell_percent=90)
    change = _propose(
        conn,
        shop,
        enchantment_lines=[
            {"action": "add", "enchantment_id": plus_one.pk, "quantity": 4, "buy_percent": 50},
            {"action": "change", "enchantment_id": kept.pk, "quantity": None},
            {"action": "remove", "enchantment_id": gone.pk},
        ],
    )
    approve(change, game_master)
    lines = {r.enchantment_id: r for r in shop.enchantment_lines.all()}
    assert set(lines) == {plus_one.pk, kept.pk}
    assert (lines[plus_one.pk].quantity, lines[plus_one.pk].buy_percent) == (4, 50)
    assert lines[kept.pk].quantity is None

    undo(change, game_master)
    lines = {r.enchantment_id: r for r in shop.enchantment_lines.all()}
    assert set(lines) == {kept.pk, gone.pk}
    assert lines[kept.pk].quantity == 2
    assert lines[gone.pk].sell_percent == 90


def test_stale_apply_and_undo_refused(gm_connection, game_master, club, shop, plus_one):
    conn, _ = gm_connection
    ShopEnchantment.objects.create(shop=shop, enchantment=plus_one, quantity=2)
    change = _propose(
        conn,
        shop,
        enchantment_lines=[{"action": "change", "enchantment_id": plus_one.pk, "quantity": 9}],
    )
    ShopEnchantment.objects.filter(shop=shop).update(quantity=5)
    with pytest.raises(ChangeInvalid, match="enchantment lines changed"):
        approve(change, game_master)
    change.refresh_from_db()
    assert change.status == "pending"

    ShopEnchantment.objects.filter(shop=shop).update(quantity=2)
    approve(change, game_master)
    ShopEnchantment.objects.filter(shop=shop).update(quantity=7)
    with pytest.raises(ChangeNotUndoable, match="enchantment lines changed"):
        undo(change, game_master)


def test_base_line_makes_item_and_stocks_it(
    gm_connection, game_master, club, shop, sword, plus_one
):
    conn, _ = gm_connection
    line = {"action": "add", "base_item_id": sword.pk, "enchantment_id": plus_one.pk, "quantity": 2}
    change = _propose(conn, shop, lines=[line])
    assert not Item.objects.filter(name="Longsword +1").exists()
    assert "Longsword +1" in stock_diff(change)[0].label
    approve(change, game_master)
    item = Item.objects.get(name="Longsword +1")
    assert item.base_item == sword
    assert ShopStock.objects.get(shop=shop).item == item

    undo(change, game_master)
    assert not ShopStock.objects.filter(shop=shop).exists()
    assert Item.objects.filter(pk=item.pk).exists()

    again = _propose(conn, shop, lines=[line])
    approve(again, game_master)
    assert Item.objects.filter(name="Longsword +1").count() == 1
    assert ShopStock.objects.get(shop=shop).item == item
    with pytest.raises(ChangeInvalid, match="already has a bundle"):
        _propose(conn, shop, lines=[line])


def test_base_line_refusals(club, shop, sword, plus_one):
    tag = make_item_tag(club, "Blade")
    strict = make_enchantment(club, name_pattern="{base} Bane", require_all=[tag])
    choosy = make_enchantment(club, name_pattern="{base} Ward", choices=["Fire"])
    Item.objects.create(club=club, name="Longsword +1")

    def msg(ench, **extra):
        line = {"action": "add", "base_item_id": sword.pk, "enchantment_id": ench.pk, **extra}
        return str(_errors(club, shop, lines=[line]))

    assert msg(strict)
    assert "needs a" in msg(choosy)
    assert "already exists" in msg(plus_one)
    with pytest.raises(ChangeInvalid, match="together"):
        stock_validate(
            club, {"shop_id": shop.pk, "lines": [{"action": "add", "base_item_id": sword.pk}]}
        )
    with pytest.raises(ChangeInvalid, match="not both"):
        stock_validate(
            club,
            {
                "shop_id": shop.pk,
                "lines": [
                    {
                        "action": "add",
                        "item_id": sword.pk,
                        "base_item_id": sword.pk,
                        "enchantment_id": plus_one.pk,
                    }
                ],
            },
        )


def test_get_shop_and_tool(call, gm_connection, club, shop, plus_one):
    ShopEnchantment.objects.create(shop=shop, enchantment=plus_one, quantity=3, buy_percent=40)
    err, res = call(gm_connection[1], "get_shop", shop_id=shop.pk)
    assert not err
    assert res["structuredContent"]["enchantment_lines"] == [
        {
            "enchantment_id": plus_one.pk,
            "name_pattern": "{base} +1",
            "retired": False,
            "quantity": 3,
            "sell_percent": None,
            "buy_percent": 40,
        }
    ]
    err, res = call(
        gm_connection[1],
        "propose_shop_stock",
        shop_id=shop.pk,
        enchantment_lines=[{"action": "remove", "enchantment_id": plus_one.pk}],
        idempotency_key="a56-tool",
    )
    assert not err


def test_diff_rows_name_enchantment(gm_connection, shop, plus_one):
    change = _propose(
        gm_connection[0],
        shop,
        enchantment_lines=[{"action": "add", "enchantment_id": plus_one.pk, "quantity": 1}],
    )
    row = stock_diff(change)[0]
    assert row.label == "Enchantment line: add {base} +1"
    assert "qty: 1" in row.after


def test_bundle_stock_child_with_enchantment_refs(
    monkeypatch, gm_connection, game_master, club, sword
):
    def create_validate(club, raw):
        return {"name_pattern": raw["name_pattern"]}

    def create_apply(change, actor):
        return Enchantment.objects.create(
            club=change.club, name_pattern=change.payload["name_pattern"]
        )

    monkeypatch.setitem(
        change_kinds._KINDS,
        "enchantment_create",
        ChangeKind(
            key="enchantment_create",
            label="x",
            validate=create_validate,
            snapshot=lambda club, cleaned: {},
            apply=create_apply,
            undo=lambda change, actor: None,
            diff=lambda change: [],
        ),
    )
    shop = Shop.objects.create(club=club, name="Smithy")
    children = flat_to_children(
        {
            "enchantments": [{"temp_id": "$ench", "name_pattern": "{base} +7"}],
            "stock": [
                {
                    "temp_id": "$stock",
                    "shop_id": shop.pk,
                    "lines": [
                        {
                            "action": "add",
                            "base_item_id": sword.pk,
                            "enchantment_ref": "$ench",
                            "quantity": 1,
                        }
                    ],
                    "enchantment_lines": [{"enchantment_ref": "$ench", "quantity": 5}],
                }
            ],
        }
    )
    change, _ = propose_bundle_svc(gm_connection[0], children, name="Magic stock")
    approve(change, game_master)
    ench = Enchantment.objects.get(club=club, name_pattern="{base} +7")
    assert ShopEnchantment.objects.get(shop=shop).enchantment == ench
    assert ShopStock.objects.get(shop=shop).item.name == "Longsword +7"
