"""End-to-end enchantment bundles and the player-item guard (A57, A58)."""

import ast
import inspect
from pathlib import Path

import pytest
from asgiref.sync import async_to_sync
from django.urls import reverse

from agent_access import change_kinds
from agent_access.change_kinds import ChangeInvalid
from agent_access.change_kinds.bundle import flat_to_children
from agent_access.change_kinds.bundle import propose_bundle as propose_bundle_svc
from agent_access.mcp.server import server
from agent_access.models import ProposedChange
from items.models import Enchantment, Item
from shops.models import Shop, ShopEnchantment, ShopStock

pytestmark = [pytest.mark.django_db]

AGENT_DIR = Path(__file__).resolve().parent.parent


@pytest.fixture
def call_view(client):
    def _call(user, view_name, club_slug, pk):
        client.force_login(user)
        return client.post(
            reverse(f"agent_access:{view_name}", kwargs={"club_slug": club_slug, "pk": pk}),
            {"revision": ProposedChange.objects.get(pk=pk).revision},
        )

    return _call


@pytest.fixture
def sword(club):
    # Blank rarity: items.enchanting refuses a base with a rarity band.
    return Item.objects.create(club=club, name="Longsword", value_cp=1500)


def _payload(sword):
    return {
        "enchantments": [{"temp_id": "$plus1", "name_pattern": "{base} +1", "flat_cp": 50000}],
        "enchanted_items": [
            {"temp_id": "$sword1", "base_item_id": sword.pk, "enchantment_ref": "$plus1"}
        ],
        "shops": [{"temp_id": "$anvil", "name": "The Glowing Anvil"}],
        "stock": [
            {
                "temp_id": "$stock",
                "shop_ref": "$anvil",
                "lines": [
                    {"action": "add", "item_ref": "$sword1", "bundle_units": 1, "quantity": 2}
                ],
                "enchantment_lines": [
                    {"action": "add", "enchantment_ref": "$plus1", "quantity": 5}
                ],
            }
        ],
    }


@pytest.mark.story("A57")
def test_bundle_creates_enchanter_and_undoes_in_reverse(
    mcp, call_view, gm_connection, club, club_admin, sword
):
    status, result = mcp(gm_connection[1], "propose_bundle", name="Enchanter", **_payload(sword))
    assert status == 200
    assert not result.get("isError"), result
    change = ProposedChange.objects.get(kind="bundle", club=club)

    assert call_view(club_admin, "bundle_approve", club.slug, change.pk).status_code == 302
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED
    assert all(c.status == ProposedChange.Status.APPROVED for c in change.children.all())

    enchantment = Enchantment.objects.get(club=club, name_pattern="{base} +1")
    generated = Item.objects.get(club=club, name="Longsword +1")
    assert generated.base_item == sword
    assert generated.enchantment == enchantment
    shop = Shop.objects.get(club=club, name="The Glowing Anvil")
    assert ShopStock.objects.get(shop=shop, item=generated).quantity == 2
    assert ShopEnchantment.objects.get(shop=shop, enchantment=enchantment).quantity == 5

    assert call_view(club_admin, "bundle_undo", club.slug, change.pk).status_code == 302
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REVERSED
    assert all(c.status == ProposedChange.Status.REVERSED for c in change.children.all())
    assert not ShopStock.objects.filter(shop_id=shop.pk).exists()
    assert not ShopEnchantment.objects.filter(shop_id=shop.pk).exists()
    assert not Shop.objects.filter(pk=shop.pk).exists()
    assert not Item.objects.filter(pk=generated.pk).exists()
    assert not Enchantment.objects.filter(pk=enchantment.pk).exists()
    assert Item.objects.filter(pk=sword.pk).exists()


@pytest.mark.story("A57")
def test_bundle_children_keep_flat_order(sword):
    children = flat_to_children(_payload(sword))
    assert [c["kind"] for c in children] == [
        "enchantment_create",
        "enchanted_item_create",
        "shop_create",
        "shop_stock_update",
    ]


@pytest.mark.story("A57")
def test_forward_enchantment_ref_refused(gm_connection, sword):
    conn, _ = gm_connection
    plus1 = {
        "temp_id": "$plus1",
        "kind": "enchantment_create",
        "payload": {"name_pattern": "{base} +1", "flat_cp": 50000},
    }
    enchanted = {
        "temp_id": "$sword1",
        "kind": "enchanted_item_create",
        "payload": {"base_item_id": sword.pk, "enchantment_ref": "$plus1"},
    }
    with pytest.raises(ChangeInvalid, match="Forward ref"):
        propose_bundle_svc(conn, [enchanted, plus1], name="Bad order")

    shop = {"temp_id": "$anvil", "kind": "shop_create", "payload": {"name": "Anvil"}}
    stock = {
        "temp_id": "$stock",
        "kind": "shop_stock_update",
        "payload": {
            "shop_ref": "$anvil",
            "enchantment_lines": [{"action": "add", "enchantment_ref": "$plus1", "quantity": 1}],
        },
    }
    with pytest.raises(ChangeInvalid, match="Forward ref"):
        propose_bundle_svc(conn, [shop, stock, plus1], name="Bad stock order")
    assert ProposedChange.objects.count() == 0


@pytest.mark.story("A58")
def test_no_agent_code_imports_player_enchanting():
    banned = {"enchant", "disenchant", "remove_enchantment"}
    for path in AGENT_DIR.rglob("*.py"):
        rel = path.relative_to(AGENT_DIR).parts
        if rel[0] in {"tests", "migrations"}:
            continue
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.ImportFrom) and node.module == "shops":
                assert not banned & {a.name for a in node.names}, path
            if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("shops."):
                assert not banned & {a.name for a in node.names}, path
            if isinstance(node, ast.Import):
                assert not any(a.name in {"shops.enchant", "shops.disenchant"} for a in node.names)
            if isinstance(node, ast.Call):
                func = node.func
                name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")
                assert name not in banned, f"{path} calls {name}"
    for kind in change_kinds._KINDS.values():
        source = Path(inspect.getsourcefile(kind.apply)).resolve()
        assert AGENT_DIR in source.parents, kind.key


def _schema_keys(node):
    """Every property name anywhere in a JSON schema."""
    keys = set()
    if isinstance(node, dict):
        keys |= set(node.get("properties", {}))
        for value in node.values():
            keys |= _schema_keys(value)
    elif isinstance(node, list):
        for value in node:
            keys |= _schema_keys(value)
    return keys


@pytest.mark.story("A58")
def test_no_mcp_tool_enchants_an_owned_item():
    tools = async_to_sync(server.list_tools)()
    assert tools
    both = []
    for tool in tools:
        assert not any(w in tool.name for w in ("disenchant", "strip", "remove_enchant"))
        keys = _schema_keys(tool.input_schema or {})
        for key in keys:
            assert not any(w in key for w in ("inventory", "holding", "owned", "ledger")), (
                tool.name,
                key,
            )
        if {"character_id", "enchantment_id"} <= keys:
            both.append(tool.name)
    # propose_awards gives a new item to a character; it never changes a held one.
    assert both == ["propose_awards"]
