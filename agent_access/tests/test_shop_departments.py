"""Tests for agents reading and proposing shop departments (story A63).

A shop_create proposal may carry an ordered ``departments`` list of club item
tag names (at most 12). validate matches names case-insensitively and refuses
unknown, retired, repeated or too many names. apply writes the rows with
set_departments, and get_shop returns the saved list.
"""

import pytest
from django.urls import reverse

from agent_access.change_kinds import ChangeInvalid, ChangeNotUndoable
from agent_access.change_kinds import get as get_kind
from agent_access.change_kinds.bundle import propose_bundle as propose_bundle_svc
from agent_access.change_kinds.shop_create import validate as shop_validate
from agent_access.models import ProposedChange
from agent_access.services.changes import approve, propose, undo
from items.models import ItemTag
from shops.models import Shop, ShopDepartment

pytestmark = [pytest.mark.django_db, pytest.mark.story("A63")]

DEFAULT_PAYLOAD = {
    "name": "The Wandering Cart",
    "description": "A dusty shop on the corner.",
    "keeper_name": "Old Man Willow",
    "keeper_description": "Grumpy but fair.",
    "color": "forest",
    "silhouette": "hooded_trader",
    "building": "general_store",
    "street_position": 3,
    "symbol": "☿",
    "sell_percent": 120,
    "buy_percent": 60,
}

_key_counter = 0


def _next_key() -> str:
    global _key_counter
    _key_counter += 1
    return f"sc-depts-{_key_counter}"


def _propose(conn, payload=None, key=None):
    return propose(
        conn, "shop_create", payload or dict(DEFAULT_PAYLOAD), idempotency_key=key or _next_key()
    )


def _approve(club_admin, conn, payload=None):
    change, _ = _propose(conn, payload)
    change = approve(change, club_admin)
    change.refresh_from_db()
    return change, change.target


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def potion_tag(club):
    return ItemTag.objects.create(club=club, name="potion")


@pytest.fixture
def weapon_tag(club):
    return ItemTag.objects.create(club=club, name="weapon")


@pytest.fixture
def retired_tag(club):
    return ItemTag.objects.create(club=club, name="dust", retired=True)


# ---------------------------------------------------------------------------
# shop_create.validate
# ---------------------------------------------------------------------------


def test_validate_case_insensitive_returns_canonical_names(club, potion_tag, weapon_tag):
    """Trimming and case-insensitive match return the stored names in order."""
    cleaned = shop_validate(club, {"name": "The Shop", "departments": ["potion", " WEAPON "]})
    assert cleaned["departments"] == ["potion", "weapon"]


def test_validate_order_kept(club, potion_tag, weapon_tag):
    """The requested order is kept."""
    cleaned = shop_validate(club, {"name": "The Shop", "departments": ["weapon", "potion"]})
    assert cleaned["departments"] == ["weapon", "potion"]


def test_validate_12_names_pass(club):
    """At most 12 names: exactly 12 validates."""
    tags = [ItemTag.objects.create(club=club, name=f"Tag {i}") for i in range(12)]
    cleaned = shop_validate(club, {"name": "The Shop", "departments": [t.name for t in tags]})
    assert cleaned["departments"] == [t.name for t in tags]


def test_validate_13_names_refused(club):
    """More than 12 names is refused with the limit message first."""
    tags = [ItemTag.objects.create(club=club, name=f"Tag {i}") for i in range(13)]
    with pytest.raises(ChangeInvalid) as exc:
        shop_validate(club, {"name": "The Shop", "departments": [t.name for t in tags]})
    assert exc.value.errors["departments"] == "A shop can have at most 12 departments."


def test_validate_unknown_refused(club):
    """An unknown tag name is refused."""
    with pytest.raises(ChangeInvalid) as exc:
        shop_validate(club, {"name": "The Shop", "departments": ["Potion"]})
    assert exc.value.errors["departments"] == (
        'Unknown department tag "Potion". Use a tag name from this club.'
    )


def test_validate_retired_refused(club, retired_tag):
    """A retired tag is refused."""
    with pytest.raises(ChangeInvalid) as exc:
        shop_validate(club, {"name": "The Shop", "departments": ["dust"]})
    assert exc.value.errors["departments"] == 'Department tag "dust" is retired.'


def test_validate_repeated_refused(club, potion_tag):
    """A repeat, including a case variant, is refused."""
    with pytest.raises(ChangeInvalid) as exc:
        shop_validate(club, {"name": "The Shop", "departments": ["Potion", "potion"]})
    assert exc.value.errors["departments"] == '"potion" appears more than once.'


def test_validate_non_list_refused(club):
    """A non-list value is refused."""
    with pytest.raises(ChangeInvalid) as exc:
        shop_validate(club, {"name": "The Shop", "departments": "potion"})
    assert exc.value.errors["departments"] == "departments must be a list of names."


def test_validate_non_string_element_refused(club, potion_tag):
    """A non-string element is refused."""
    with pytest.raises(ChangeInvalid) as exc:
        shop_validate(club, {"name": "The Shop", "departments": ["potion", 7]})
    assert exc.value.errors["departments"] == "departments[1] must be a name."


def test_validate_empty_list_ok(club):
    """An empty list validates and adds no key."""
    cleaned = shop_validate(club, {"name": "The Shop", "departments": []})
    assert "departments" not in cleaned


def test_validate_departments_absent_unchanged(club):
    """No departments key means no key in the cleaned result."""
    cleaned = shop_validate(club, {"name": "The Shop"})
    assert "departments" not in cleaned


def test_validate_departments_and_other_errors_together(club):
    """Department errors are reported at once with the other field errors."""
    with pytest.raises(ChangeInvalid) as exc:
        shop_validate(club, {"name": "The Shop", "sell_percent": 9999, "departments": ["Nope"]})
    errors = exc.value.errors
    assert "departments" in errors
    assert "sell_percent" in errors


# ---------------------------------------------------------------------------
# propose_shop tool + approve + get_shop
# ---------------------------------------------------------------------------


def test_mcp_propose_shop_with_departments(call, gm_connection, club_admin, potion_tag, weapon_tag):
    """propose_shop accepts departments; approval creates the rows in order."""
    conn, secret = gm_connection
    err, res = call(
        secret,
        "propose_shop",
        name="The Alchemist",
        departments=["potion", "weapon"],
    )
    assert not err
    change = ProposedChange.objects.get(pk=res["structuredContent"]["proposed_change_id"])
    assert change.payload["departments"] == ["potion", "weapon"]

    change = approve(change, club_admin)
    change.refresh_from_db()
    shop = change.target
    deps = list(
        ShopDepartment.objects.filter(shop=shop)
        .order_by("position")
        .values_list("tag__name", flat=True)
    )
    assert deps == ["potion", "weapon"]
    assert change.applied["departments"] == ["potion", "weapon"]
    assert change.applied["department_tag_ids"] == list(
        shop.departments.order_by("position").values_list("tag_id", flat=True)
    )

    err, res = call(secret, "get_shop", shop_id=shop.pk)
    assert not err
    assert res["structuredContent"]["departments"] == ["potion", "weapon"]


def test_get_shop_departments_empty_when_none(call, gm_connection, club_admin):
    """get_shop returns an empty departments list for a shop without departments."""
    conn, secret = gm_connection
    change, shop = _approve(club_admin, conn)
    err, res = call(secret, "get_shop", shop_id=shop.pk)
    assert not err
    assert res["structuredContent"]["departments"] == []


# ---------------------------------------------------------------------------
# Diff row and review page
# ---------------------------------------------------------------------------


def test_diff_shows_departments_row(club_admin, gm_connection, potion_tag, weapon_tag):
    """The diff gains a Departments row after Buy percent."""
    conn, _ = gm_connection
    change, _ = _propose(conn, {**DEFAULT_PAYLOAD, "departments": ["potion", "weapon"]})
    change.refresh_from_db()
    kind = get_kind("shop_create")
    rows = kind.diff(change)
    labels = {row.label: row.after for row in rows}
    assert labels["Buy percent"] == "60"
    assert labels["Departments"] == "1. potion, 2. weapon"


def test_diff_no_departments_key(club_admin, gm_connection):
    """Without the key there is no Departments row."""
    conn, _ = gm_connection
    change, _ = _propose(conn)
    change.refresh_from_db()
    kind = get_kind("shop_create")
    rows = kind.diff(change)
    assert all(row.label != "Departments" for row in rows)


def test_review_page_preview_shows_departments(
    club_admin, gm_connection, club, client, potion_tag, weapon_tag
):
    """The review page (client GET) shows the ordered tags in the shop card."""
    conn, _secret = gm_connection
    change, shop = _approve(
        club_admin, conn, {**DEFAULT_PAYLOAD, "departments": ["potion", "weapon"]}
    )

    client.force_login(club_admin)
    url = reverse("agent_access:change_detail", kwargs={"club_slug": club.slug, "pk": change.pk})
    resp = client.get(url)
    assert resp.status_code == 200
    content = resp.content.decode()
    assert "Departments" in content
    assert "1. potion, 2. weapon" in content
    assert content.find("potion") < content.find("weapon")


# ---------------------------------------------------------------------------
# validate MCP tool returns the Departments diff row
# ---------------------------------------------------------------------------


def test_validate_mcp_tool_returns_departments_diff_row(
    call, gm_connection, potion_tag, weapon_tag
):
    conn, secret = gm_connection
    err, res = call(
        secret,
        "validate",
        kind="shop_create",
        payload={"name": "The Shop", "departments": ["potion", "weapon"]},
    )
    assert not err
    structured = res["structuredContent"]
    assert structured["valid"] is True
    diff = {row["label"]: row["after"] for row in structured["diff"]}
    assert diff["Departments"] == "1. potion, 2. weapon"


def test_validate_mcp_tool_refuses_bad_departments(call, gm_connection):
    conn, secret = gm_connection
    err, res = call(
        secret,
        "validate",
        kind="shop_create",
        payload={"name": "The Shop", "departments": ["Nope"]},
    )
    assert not err
    structured = res["structuredContent"]
    assert structured["valid"] is False
    assert any("departments" in error for error in structured["errors"])


# ---------------------------------------------------------------------------
# Apply re-check: tag retired between propose and approve
# ---------------------------------------------------------------------------


def test_apply_refuses_when_tag_retired_after_propose(club_admin, gm_connection, potion_tag):
    """A tag retired after the proposal leaves the change pending, no shop."""
    conn, _ = gm_connection
    change, _ = _propose(conn, {**DEFAULT_PAYLOAD, "departments": ["potion"]})

    potion_tag.retired = True
    potion_tag.save()

    with pytest.raises(ChangeInvalid, match='Department tag "potion" is retired'):
        approve(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING
    assert change.target_id is None
    assert Shop.objects.for_club(conn.club).count() == 0
    assert ShopDepartment.objects.count() == 0


# ---------------------------------------------------------------------------
# Undo
# ---------------------------------------------------------------------------


def test_undo_removes_shop_and_departments(club_admin, gm_connection, potion_tag, weapon_tag):
    """Undo deletes the shop; its department rows cascade-delete."""
    conn, _ = gm_connection
    change, shop = _approve(
        club_admin, conn, {**DEFAULT_PAYLOAD, "departments": ["potion", "weapon"]}
    )
    shop_pk = shop.pk

    undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REVERSED
    assert not Shop.objects.filter(pk=shop_pk).exists()
    assert ShopDepartment.objects.filter(shop=shop_pk).count() == 0


def test_undo_refuses_after_departments_edited(club_admin, gm_connection, potion_tag):
    """Editing the live departments refuses undo, change stays approved."""
    conn, _ = gm_connection
    change, shop = _approve(club_admin, conn, {**DEFAULT_PAYLOAD, "departments": ["potion"]})

    weapon_tag = ItemTag.objects.create(club=conn.club, name="weapon")
    ShopDepartment.objects.create(shop=shop, tag=weapon_tag, position=2)

    with pytest.raises(ChangeNotUndoable, match="The shop was edited after it was created"):
        undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED
    assert Shop.objects.filter(pk=shop.pk).exists()


# ---------------------------------------------------------------------------
# Bundle path
# ---------------------------------------------------------------------------


def test_bundle_shop_with_departments_approve_whole(
    club_admin, gm_connection, potion_tag, weapon_tag
):
    """Bundle: shop with departments, approve whole bundle creates the rows."""
    conn, _ = gm_connection
    children = [
        {
            "temp_id": "$shop1",
            "kind": "shop_create",
            "payload": {"name": "Bundle Shop", "departments": ["potion", "weapon"]},
        }
    ]
    change, _ = propose_bundle_svc(conn, children, name="Dept bundle")
    change = approve(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED
    applied = change.applied["children"]
    shop = Shop.objects.get(pk=applied["$shop1"]["id"])
    deps = list(shop.departments.order_by("position").values_list("tag__name", flat=True))
    assert deps == ["potion", "weapon"]


def test_bundle_dry_run_keeps_departments_and_writes_nothing(club, potion_tag, weapon_tag):
    """bundle.validate keeps departments in the cleaned child and writes nothing."""
    kind = get_kind("bundle")
    cleaned = kind.validate(
        club,
        {
            "name": "Dept bundle",
            "shops": [
                {
                    "temp_id": "$shop1",
                    "name": "Bundle Shop",
                    "departments": ["potion", "weapon"],
                }
            ],
        },
    )
    shop_child = cleaned["children"][0]
    assert shop_child["payload"]["departments"] == ["potion", "weapon"]
    assert Shop.objects.for_club(club).count() == 0
    assert ShopDepartment.objects.count() == 0


# ---------------------------------------------------------------------------
# describe_mcp
# ---------------------------------------------------------------------------


def test_describe_mcp_shop_departments_rule(describe_via_mcp, gm_connection):
    conn, secret = gm_connection
    err, data = describe_via_mcp(secret, topic="shops")
    assert not err
    rule = data["shop_departments_rule"]
    assert rule
    assert "case-insensitive" in rule
    assert "at most 12" in rule
    assert "retired" in rule
    assert "get_shop" in rule


def test_describe_mcp_shop_departments_rule_refused_when_shops_off(
    describe_via_mcp, gm_connection, club, club_features_off
):
    conn, secret = gm_connection
    club_features_off(club, "shops")
    err, res = describe_via_mcp(secret, topic="shops")
    assert err
    assert "Shops is turned off" in res["content"][0]["text"]
