"""Review previews, list summaries and demo proposals for enchantments (story A58)."""

from types import SimpleNamespace

import pytest
from django.template.loader import render_to_string
from django.test import RequestFactory
from django.urls import reverse

from agent_access import demo
from agent_access.change_kinds.bundle import propose_bundle
from agent_access.models import ProposedChange
from agent_access.previews import preview_for
from agent_access.services.changes import approve, propose
from agent_access.summary import change_summary
from items.models import Item
from items.tests.factories import make_enchantment, make_generated_item, make_item_tag
from shops.models import Shop, ShopEnchantment

pytestmark = [pytest.mark.django_db, pytest.mark.story("A58")]

_n = 0


def _key():
    global _n
    _n += 1
    return f"a58-{_n}"


@pytest.fixture
def weapon_tag(club):
    return make_item_tag(club, "weapon")


@pytest.fixture
def sword(club, weapon_tag):
    item = Item.objects.create(club=club, name="Longsword", value_cp=1500)
    item.tags.add(weapon_tag)
    return item


@pytest.fixture
def frost(club, weapon_tag):
    return make_enchantment(
        club, name_pattern="{base} of Frost", flat_cp=600, require_all=[weapon_tag]
    )


def _propose(conn, kind, payload):
    change, _ = propose(conn, kind, payload, idempotency_key=_key())
    return change


def _page(client, club, change):
    response = client.get(reverse("agent_access:change_detail", args=[club.slug, change.pk]))
    assert response.status_code == 200
    return response.content.decode()


def test_create_preview_shows_card_and_example(club, club_admin_client, gm_connection, sword):
    conn, _ = gm_connection
    change = _propose(
        conn,
        "enchantment_create",
        {"name_pattern": "{base} of Fire", "flat_cp": 1000, "require_all": ["weapon"]},
    )
    html = _page(club_admin_client, club, change)
    assert "{base} of Fire" in html
    assert "Longsword of Fire on Longsword" in html
    assert "Eligible base items" in html


def test_create_preview_without_base(club, club_admin_client, gm_connection, weapon_tag):
    conn, _ = gm_connection
    change = _propose(
        conn, "enchantment_create", {"name_pattern": "{base} of Fire", "require_all": ["weapon"]}
    )
    assert "No eligible base item in this club yet." in _page(club_admin_client, club, change)


def test_update_preview_shows_changed_and_resync(
    club, club_admin_client, gm_connection, sword, frost
):
    conn, _ = gm_connection
    make_generated_item(sword, frost)
    change = _propose(
        conn,
        "enchantment_update",
        {"enchantment_id": frost.pk, "name_pattern": "{base} of Ice", "flat_cp": 900},
    )
    html = _page(club_admin_client, club, change)
    assert "Changed in this proposal" in html
    assert "Name pattern" in html
    assert "Longsword of Ice" in html
    assert "Before: Longsword of Frost" in html
    assert "re-synced on approval" in html


def test_retire_preview(club, club_admin_client, gm_connection, sword, frost):
    conn, _ = gm_connection
    change = _propose(conn, "enchantment_retire", {"enchantment_id": frost.pk})
    assert "Will be retired" in _page(club_admin_client, club, change)
    approve(change, change.connection.user)
    change.refresh_from_db()
    html = _page(club_admin_client, club, change)
    assert "Retired" in html


def test_enchanted_item_preview(club, club_admin_client, gm_connection, sword, frost):
    conn, _ = gm_connection
    change = _propose(
        conn, "enchanted_item_create", {"base_item_id": sword.pk, "enchantment_id": frost.pk}
    )
    html = _page(club_admin_client, club, change)
    assert "Longsword of Frost" in html
    assert "Already exists" not in html
    make_generated_item(sword, frost)
    assert "Already exists (approval reuses it)" in _page(club_admin_client, club, change)


def test_bundle_child_preview_uses_refs(club, game_master, gm_connection, sword):
    conn, _ = gm_connection
    batch, children = propose_bundle(
        conn,
        [
            {
                "temp_id": "$e",
                "kind": "enchantment_create",
                "payload": {"name_pattern": "{base} of Sparks", "require_all": ["weapon"]},
            },
            {
                "temp_id": "$i",
                "kind": "enchanted_item_create",
                "payload": {"base_item_id": sword.pk, "enchantment_ref": "$e"},
            },
        ],
        name="b",
        idempotency_key=_key(),
    )
    child = ProposedChange.objects.get(parent=batch, temp_id="$i")
    preview = preview_for(child)
    assert preview is not None
    assert preview[1]["refs"]["enchantment"] == "{base} of Sparks"


def test_shop_stock_preview_shows_enchantment_lines(
    club, club_admin_client, gm_connection, sword, frost
):
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Enchanter")
    ShopEnchantment.objects.create(shop=shop, enchantment=frost, quantity=2)
    other = make_enchantment(club, name_pattern="{base} +2")
    change = _propose(
        conn,
        "shop_stock_update",
        {
            "shop_id": shop.pk,
            "enchantment_lines": [
                {"action": "change", "enchantment_id": frost.pk, "quantity": None},
                {"action": "add", "enchantment_id": other.pk, "quantity": 4},
            ],
            "lines": [
                {
                    "action": "add",
                    "base_item_id": sword.pk,
                    "enchantment_id": frost.pk,
                    "quantity": 1,
                }
            ],
        },
    )
    html = _page(club_admin_client, club, change)
    assert "Enchantment lines" in html
    assert "qty: 2" in html
    assert "unlimited" in html
    assert "unchanged" in html
    assert "Longsword of Frost" in html
    assert change_summary(change) == "1 stock line(s), 2 enchantment line(s)"


def _render(template, change, user, club):
    request = RequestFactory().get("/")
    request.user = user
    request.club = club
    preview = preview_for(change)
    assert preview is not None and preview[0].endswith(template)
    return render_to_string(preview[0], {"preview": preview[1], "club": club, "request": request})


def test_gm_only_details_hidden_from_player(club, gm_connection, sword, frost, player, club_admin):
    conn, _ = gm_connection
    change = _propose(
        conn, "enchantment_create", {"name_pattern": "{base} of Fire", "gm_details": "Secret sauce"}
    )
    assert "Secret sauce" not in _render("enchantment.html", change, player, club)
    assert "Secret sauce" in _render("enchantment.html", change, club_admin, club)


def test_gm_only_item_details_hidden_from_player(
    club, gm_connection, weapon_tag, player, club_admin
):
    conn, _ = gm_connection
    base = Item.objects.create(club=club, name="Dagger", value_cp=200, gm_details="Base secret")
    base.tags.add(weapon_tag)
    ench = make_enchantment(club, require_all=[weapon_tag], gm_details="Ench secret")
    change = _propose(
        conn, "enchanted_item_create", {"base_item_id": base.pk, "enchantment_id": ench.pk}
    )
    assert "Ench secret" not in _render("enchanted_item.html", change, player, club)
    assert "Ench secret" in _render("enchanted_item.html", change, club_admin, club)


def test_summaries(club, gm_connection, sword, frost):
    conn, _ = gm_connection
    create = _propose(conn, "enchantment_create", {"name_pattern": "{base} of Fire"})
    assert change_summary(create) == 'Enchantment: "{base} of Fire" (new)'
    update = _propose(conn, "enchantment_update", {"enchantment_id": frost.pk, "flat_cp": 900})
    assert change_summary(update) == 'Enchantment: "{base} of Frost": Flat price → 9 gp'
    retire = _propose(conn, "enchantment_retire", {"enchantment_id": frost.pk})
    assert change_summary(retire) == 'Retire enchantment: "{base} of Frost"'
    item = _propose(
        conn, "enchanted_item_create", {"base_item_id": sword.pk, "enchantment_id": frost.pk}
    )
    assert change_summary(item) == "Enchanted item: Longsword of Frost"
    approve(item, item.connection.user)
    item.refresh_from_db()
    assert change_summary(item) == "Enchanted item: Longsword of Frost"


def test_summary_of_bundle_child_with_refs():
    change = SimpleNamespace(
        kind="enchanted_item_create",
        effective_payload={"base_item_ref": "$b", "enchantment_ref": "$e"},
        applied=None,
        club=None,
        before=None,
    )
    # No ids: no query runs and the refs show.
    from agent_access.summary import _enchanted_item_summary

    assert _enchanted_item_summary(change, change.effective_payload).endswith("$b + $e")


def _count(club, kind):
    return ProposedChange.objects.filter(club=club, kind=kind, status="pending").count()


def test_demo_seeds_one_per_kind_and_is_idempotent(club, game_master, gm_connection):
    from items.enchantment_seed import seed_club_enchantments

    conn, _ = gm_connection
    seed_club_enchantments(club)
    Item.objects.create(club=club, name="Spear", value_cp=100).tags.add(
        *[t for t in club.item_tags.filter(name="weapon")]
    )
    Shop.objects.create(club=club, name="The Rusty Lantern")
    demo._seed_enchantments(conn, club)
    kinds = (
        "enchantment_create",
        "enchantment_update",
        "enchantment_retire",
        "enchanted_item_create",
        "shop_stock_update",
    )
    first = {k: _count(club, k) for k in kinds}
    assert all(v == 1 for v in first.values()), first
    demo._seed_enchantments(conn, club)
    assert {k: _count(club, k) for k in kinds} == first
