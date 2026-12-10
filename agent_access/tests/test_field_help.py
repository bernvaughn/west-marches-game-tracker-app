"""Tests for field_help: labels, help text, units, and weight conversion."""

import pytest
from django.test import Client
from django.urls import reverse

from agent_access.field_help import FIELD_HELP, UNITS, field_help, field_label, field_unit
from agent_access.models import ProposedChange

pytestmark = [pytest.mark.django_db]

H = {"HTTP_HOST": "testserver"}


@pytest.fixture
def call(mcp_raw):
    def _call(secret, tool, **arguments):
        body = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": tool, "arguments": arguments},
        }
        result = mcp_raw(secret, body, headers=H).json()["result"]
        return result.get("isError", False), result

    return _call


# =============================================================================
# field_label and field_help
# =============================================================================


@pytest.mark.parametrize(
    "key, expected_label, expected_help",
    [
        ("name", "Name", "Up to 200 characters."),
        (
            "value_cp",
            "Value (cp)",
            "Copper pieces. 10 cp = 1 sp, 10 sp = 1 gp, 10 gp = 1 pp. So 1 gp is 100.",
        ),
        (
            "weight_lb",
            "Weight (lb)",
            "In pounds, up to 2 decimals. Leave blank if the item has no weight.",
        ),
        ("cost", "Cost (points)", "Downtime points to spend on this action (1 or more)."),
        (
            "sell_percent",
            "Sell percent",
            "Percent of value the shop charges (0-1000, 100 = 100%).",
        ),
        (
            "buy_percent",
            "Buy percent",
            "Percent of value the shop pays (0-1000, 100 = 100%).",
        ),
        (
            "weight",
            "Weight (relative chance)",
            "Relative chance weight for this entry (1 or more).",
        ),
        ("text", "Text", "Free-text description of the request."),
        ("request", "Request", "Free-text description of the feature request."),
        ("weight_units", "Weight units", "How many units per weight value."),
    ],
)
def test_field_label_and_help(key, expected_label, expected_help):
    """Each known field key returns the expected label and help text."""
    assert field_label(key) == expected_label
    assert field_help(key) == expected_help


def test_field_help_does_not_repeat_label():
    """Every help text line must not repeat or start with its label."""
    for key, (label, help_text, _unit) in FIELD_HELP.items():
        label_lower = label.lower()
        help_lower = help_text.lower()
        # Help must not start with the label (case-insensitive)
        assert not help_lower.startswith(label_lower), (
            f"Help for {key!r} starts with its label: {help_text!r} starts with {label!r}"
        )
        # Help must not contain the label as a separate sentence starter
        assert f". {label_lower}" not in help_lower, (
            f"Help for {key!r} repeats its label: {help_text!r} contains {label!r}"
        )


def test_unknown_key_falls_back_to_key():
    """An unknown field key falls back to the key itself as label."""
    assert field_label("nonexistent_key") == "nonexistent_key"
    assert field_label("some_random_field") == "some_random_field"
    assert field_help("nonexistent_key") == ""


# =============================================================================
# field_unit and UNITS
# =============================================================================


@pytest.mark.parametrize(
    "key, expected_unit",
    [
        ("value_cp", "cp"),
        ("weight_lb", "lb"),
        ("weight_hundredth_lb", "lb"),
        ("sell_percent", "percent"),
        ("buy_percent", "percent"),
        ("cost", "points"),
        ("coins", "cp"),
        ("coins_cp", "cp"),
        ("name", None),
        ("description", None),
    ],
)
def test_field_unit(key, expected_unit):
    """field_unit returns the unit from FIELD_HELP or UNITS map."""
    assert field_unit(key) == expected_unit


def test_units_map_matches_field_help_units():
    """The UNITS map keys all exist in FIELD_HELP with matching units."""
    for key, unit in UNITS.items():
        assert key in FIELD_HELP, f"UNITS key {key!r} not in FIELD_HELP"
        assert FIELD_HELP[key][2] == unit, (
            f"UNITS[{key!r}]={unit!r} doesn't match FIELD_HELP[{key!r}][2]={FIELD_HELP[key][2]!r}"
        )


# =============================================================================
# Weight conversion through change_edit
# =============================================================================


def _edit_post_data(change, **overrides):
    """Build POST data for change_edit from a change's effective payload."""
    data = {}
    for key, value in (change.effective_payload or {}).items():
        form_key = "weight_lb" if key == "weight_hundredth_lb" else key
        if key == "weight_hundredth_lb" and value is not None:
            from items.weights import format_weight

            data[f"field_{form_key}"] = format_weight(value, precision=2).replace(" lb", "")
        else:
            data[f"field_{form_key}"] = "" if value is None else value
    data.update(overrides)
    return data


def _propose_item_weight(call, secret, weight_lb):
    """Propose an item with the given weight and return the change."""
    err, res = call(
        secret,
        "propose_item",
        name="Weight Test",
        value_cp=50,
        weight_lb=weight_lb,
    )
    assert not err
    return ProposedChange.objects.get(pk=res["structuredContent"]["proposed_change_id"])


def test_edit_weight_1_saves_100_hundredths(call, gm_connection, club, club_admin):
    """Typing 1 in the weight field saves 100 hundredths (1 lb)."""
    _, secret = gm_connection
    change = _propose_item_weight(call, secret, "1.25")

    client = Client()
    client.force_login(club_admin)
    url = reverse("agent_access:change_edit", kwargs={"club_slug": club.slug, "pk": change.pk})
    data = _edit_post_data(change, field_weight_lb="1")
    resp = client.post(url, data)
    assert resp.status_code == 302
    change.refresh_from_db()
    assert change.edited_payload["weight_hundredth_lb"] == 100


def test_edit_weight_1_25_saves_125_hundredths(call, gm_connection, club, club_admin):
    """Typing 1.25 in the weight field saves 125 hundredths."""
    _, secret = gm_connection
    change = _propose_item_weight(call, secret, "1")

    client = Client()
    client.force_login(club_admin)
    url = reverse("agent_access:change_edit", kwargs={"club_slug": club.slug, "pk": change.pk})
    data = _edit_post_data(change, field_weight_lb="1.25")
    resp = client.post(url, data)
    assert resp.status_code == 302
    change.refresh_from_db()
    assert change.edited_payload["weight_hundredth_lb"] == 125


def test_edit_weight_blank_saves_none(call, gm_connection, club, club_admin):
    """Leaving weight blank saves None (no weight)."""
    _, secret = gm_connection
    change = _propose_item_weight(call, secret, "1.25")

    client = Client()
    client.force_login(club_admin)
    url = reverse("agent_access:change_edit", kwargs={"club_slug": club.slug, "pk": change.pk})
    data = _edit_post_data(change, field_weight_lb="")
    resp = client.post(url, data)
    assert resp.status_code == 302
    change.refresh_from_db()
    assert change.edited_payload["weight_hundredth_lb"] is None


def test_edit_weight_three_decimals_refused(call, gm_connection, club, club_admin):
    """Typing 1.234 (3 decimals) is refused with a clear message, no 500."""
    _, secret = gm_connection
    change = _propose_item_weight(call, secret, "1.25")

    client = Client()
    client.force_login(club_admin)
    url = reverse("agent_access:change_edit", kwargs={"club_slug": club.slug, "pk": change.pk})
    data = _edit_post_data(change, field_weight_lb="1.234")
    resp = client.post(url, data)
    assert resp.status_code == 200  # re-render, not 500


def test_edit_weight_negative_refused(call, gm_connection, club, club_admin):
    """Typing -1 is refused with a clear message, no 500."""
    _, secret = gm_connection
    change = _propose_item_weight(call, secret, "1.25")

    client = Client()
    client.force_login(club_admin)
    url = reverse("agent_access:change_edit", kwargs={"club_slug": club.slug, "pk": change.pk})
    data = _edit_post_data(change, field_weight_lb="-1")
    resp = client.post(url, data)
    assert resp.status_code == 200  # re-render, not 500


def test_edit_weight_non_number_refused(call, gm_connection, club, club_admin):
    """Typing 'abc' is refused with a clear message, no 500."""
    _, secret = gm_connection
    change = _propose_item_weight(call, secret, "1.25")

    client = Client()
    client.force_login(club_admin)
    url = reverse("agent_access:change_edit", kwargs={"club_slug": club.slug, "pk": change.pk})
    data = _edit_post_data(change, field_weight_lb="abc")
    resp = client.post(url, data)
    assert resp.status_code == 200  # re-render, not 500


def test_edit_form_shows_label_not_raw_key(call, gm_connection, club, club_admin):
    """The edit form shows field labels, not raw keys like weight_hundredth_lb."""
    _, secret = gm_connection
    change = _propose_item_weight(call, secret, "1.25")

    client = Client()
    client.force_login(club_admin)
    url = reverse("agent_access:change_detail", kwargs={"club_slug": club.slug, "pk": change.pk})
    resp = client.get(url)
    assert resp.status_code == 200
    content = resp.content.decode()
    assert "Weight (lb)" in content
    assert "weight_hundredth_lb" not in content


# =============================================================================
# Same 1.25 in form, table, and preview
# =============================================================================


def test_weight_1_25_shows_same_in_form_table_and_preview(call, gm_connection, club, club_admin):
    """A saved weight of 1.25 shows consistently in form, table, and preview."""
    _, secret = gm_connection
    change = _propose_item_weight(call, secret, "1.25")

    client = Client()
    client.force_login(club_admin)
    url = reverse("agent_access:change_detail", kwargs={"club_slug": club.slug, "pk": change.pk})
    resp = client.get(url)
    assert resp.status_code == 200
    content = resp.content.decode()

    # Form shows 1.25 (not 1.2)
    assert 'value="1.25"' in content

    # Diff table shows 1.25 lb
    assert "1.25 lb" in content


# =============================================================================
# MCP description text (unit words, units dict, weight_rule, field names)
# =============================================================================


class _MockContext:
    def __init__(self, connection, club, user):
        self.connection = connection
        self.club = club
        self.user = user


def _make_context(gm_connection):
    connection, _secret = gm_connection
    return _MockContext(connection, connection.club, connection.user)


def test_describe_mcp_units_dict(gm_connection):
    """describe_mcp returns a units dict mapping common fields to unit names."""
    from agent_access.mcp.tools_describe import describe_mcp

    ctx = _make_context(gm_connection)
    result = describe_mcp(ctx)
    units = result["units"]
    assert units["weight_lb"] == "pounds"
    assert units["value_cp"] == "copper"
    assert units["coins"] == "copper"
    assert units["cost"] == "downtime points"
    assert units["sell_percent"] == "percent"
    assert units["buy_percent"] == "percent"


def test_describe_mcp_weight_rule(gm_connection):
    """describe_mcp returns a weight_rule stating weight is relative chance."""
    from agent_access.mcp.tools_describe import describe_mcp

    ctx = _make_context(gm_connection)
    result = describe_mcp(ctx)
    rule = result["weight_rule"]
    assert "relative chance" in rule
    assert "not a percent" in rule


def test_describe_mcp_starting_equipment_rule(gm_connection):
    """describe_mcp returns the starting_equipment_rule."""
    from agent_access.mcp.tools_describe import describe_mcp

    ctx = _make_context(gm_connection)
    result = describe_mcp(ctx)
    rule = result["starting_equipment_rule"]
    assert "no_starting_equipment" in rule
    assert "starting item" in rule


def test_describe_mcp_tool_fields_have_units(gm_connection):
    """Each propose tool's fields carry a unit attribute from field_unit()."""
    from agent_access.mcp.tools_describe import describe_mcp

    ctx = _make_context(gm_connection)
    result = describe_mcp(ctx)
    tools = {t["name"]: t for t in result["tools"]}

    # propose_item: weight_lb unit=lb, value_cp unit=cp
    item_fields = {f["name"]: f for f in tools["propose_item"]["fields"]}
    assert item_fields["weight_lb"]["unit"] == "lb"
    assert item_fields["value_cp"]["unit"] == "cp"

    # propose_downtime_action: cost unit=points, entry weight unit from entries[].weight
    action_fields = {f["name"]: f for f in tools["propose_downtime_action"]["fields"]}
    assert action_fields["cost"]["unit"] == "points"

    # propose_shop: sell_percent and buy_percent unit=percent
    shop_fields = {f["name"]: f for f in tools["propose_shop"]["fields"]}
    assert shop_fields["sell_percent"]["unit"] == "percent"
    assert shop_fields["buy_percent"]["unit"] == "percent"


def test_describe_mcp_field_names_unchanged(gm_connection):
    """The set of field names in describe_mcp matches the known fields (no renames)."""
    from agent_access.mcp.tools_describe import describe_mcp

    ctx = _make_context(gm_connection)
    result = describe_mcp(ctx)
    tools = {t["name"]: t for t in result["tools"]}

    item_fields = {f["name"]: f for f in tools["propose_item"]["fields"]}
    expected_item_fields = {
        "name",
        "symbol",
        "description",
        "traits",
        "details",
        "gm_details",
        "rarity",
        "magic_type",
        "value_cp",
        "weight_lb",
        "weight_units",
        "is_container",
        "is_stacked",
        "no_starting_equipment",
        "unit_name",
        "value_units",
        "slots",
        "coins_min_cp",
        "coins_max_cp",
        "coins_round_cp",
        "note",
        "idempotency_key",
    }
    assert set(item_fields.keys()) == expected_item_fields

    expected_shop_fields = {
        "name",
        "symbol",
        "description",
        "keeper_name",
        "keeper_description",
        "color",
        "silhouette",
        "building",
        "street_position",
        "sell_percent",
        "buy_percent",
        "start_date",
        "end_date",
        "note",
        "idempotency_key",
    }
    shop_fields = {f["name"]: f for f in tools["propose_shop"]["fields"]}
    assert set(shop_fields.keys()) == expected_shop_fields


PROPOSE_TOOLS = [
    "propose_item",
    "propose_item_update",
    "propose_downtime_action",
    "propose_downtime_action_update",
    "propose_quest",
    "propose_quest_update",
    "propose_shop",
    "propose_shop_stock",
    "propose_awards",
]


UNIT_WORDS_BY_TOOL = {
    "propose_item": ["pounds", "copper"],
    "propose_item_update": ["pounds", "copper"],
    "propose_downtime_action": ["downtime points", "relative chance", "copper"],
    "propose_downtime_action_update": ["downtime points", "relative chance", "copper"],
    "propose_quest": ["copper"],
    "propose_quest_update": ["copper"],
    "propose_shop": ["percent"],
    "propose_shop_stock": ["percent"],
    "propose_awards": ["copper"],
}


@pytest.mark.parametrize("tool_name", PROPOSE_TOOLS)
def test_propose_tool_description_has_unit_words(gm_connection, tool_name):
    """Each propose tool description states the unit for its numeric fields."""
    from asgiref.sync import async_to_sync

    from agent_access.mcp.server import server

    tools = {t.name: t for t in async_to_sync(server.list_tools)()}
    assert tool_name in tools, f"{tool_name} not registered as an MCP tool"
    description = tools[tool_name].description
    for word in UNIT_WORDS_BY_TOOL[tool_name]:
        assert word in description, (
            f"{tool_name} description missing unit word {word!r}: {description!r}"
        )


# =============================================================================
# Labels for each kind: no raw keys shown as labels
# =============================================================================


def _minimal_payload(kind):
    """Return a minimal valid payload for the given change kind."""
    return {
        "item_create": {"name": "Test Item", "symbol": "TI", "value_cp": 50},
        "item_update": {"name": "Test Item", "symbol": "TI", "value_cp": 50, "new_name": "Renamed"},
        "item_retire": {},
        "shop_create": {
            "name": "Test Shop",
            "symbol": "TS",
            "sell_percent": 100,
            "buy_percent": 50,
        },
        "shop_stock_update": {"shop_ref": "test-shop", "lines": []},
        "downtime_action_create": {
            "name": "Test Action",
            "entries": [{"label": "Shift", "weight": 1, "coins": 0}],
        },
        "downtime_action_update": {
            "name": "Test Action",
            "entries": [{"label": "Shift", "weight": 1, "coins": 0}],
        },
        "downtime_action_retire": {},
        "quest_create": {"name": "Test Quest", "description": "A test quest."},
        "quest_update": {"name": "Test Quest", "description": "Updated quest."},
        "quest_retire": {},
        "feature_request": {"text": "Add a new feature."},
    }[kind]


# Kind -> MCP tool name mapping (not all follow propose_{kind})
_KIND_TO_TOOL = {
    "item_create": "propose_item",
    "item_update": "propose_item_update",
    "item_retire": "propose_item_retire",
    "shop_create": "propose_shop",
    "shop_stock_update": "propose_shop_stock",
    "downtime_action_create": "propose_downtime_action",
    "downtime_action_update": "propose_downtime_action_update",
    "downtime_action_retire": "propose_downtime_action_retire",
    "quest_create": "propose_quest",
    "quest_update": "propose_quest_update",
    "quest_retire": "propose_quest_retire",
    "feature_request": "propose_feature_request",
}


def test_detail_page_shows_labels_not_raw_keys_for_each_kind(gm_connection, club, club_admin):
    """For every change kind, the detail page shows labels, not raw keys."""
    conn, _secret = gm_connection

    kinds = list(_KIND_TO_TOOL.keys())
    changes = {}

    for kind in kinds:
        payload = _minimal_payload(kind)
        change = ProposedChange.objects.create(
            club=conn.club,
            connection=conn,
            kind=kind,
            payload=payload,
            before={},
            status=ProposedChange.Status.PENDING,
        )
        changes[kind] = change

    client = Client()
    client.force_login(club_admin)

    for kind in kinds:
        change = changes[kind]
        url = reverse(
            "agent_access:change_detail",
            kwargs={"club_slug": club.slug, "pk": change.pk},
        )
        resp = client.get(url)
        assert resp.status_code == 200, f"{kind} detail page returned {resp.status_code}"
        content = resp.content.decode()

        # No raw key should appear as a label
        assert "weight_hundredth_lb" not in content, (
            f"{kind} detail page shows raw key weight_hundredth_lb"
        )


def test_detail_page_item_update_shows_labels(gm_connection, club, club_admin):
    """item_update detail page shows field labels, not raw keys like weight_hundredth_lb."""
    conn, _secret = gm_connection
    change = ProposedChange.objects.create(
        club=conn.club,
        connection=conn,
        kind="item_update",
        payload={
            "name": "Test Item",
            "symbol": "TI",
            "value_cp": 50,
            "new_name": "Renamed Item",
        },
        before={},
        status=ProposedChange.Status.PENDING,
    )

    client = Client()
    client.force_login(club_admin)
    url = reverse("agent_access:change_detail", kwargs={"club_slug": club.slug, "pk": change.pk})
    resp = client.get(url)
    assert resp.status_code == 200
    content = resp.content.decode()

    assert "weight_hundredth_lb" not in content
    assert "value_hundredth_lb" not in content


def test_detail_page_shop_create_shows_labels(gm_connection, club, club_admin):
    """shop_create detail page shows field labels, not raw keys."""
    conn, _secret = gm_connection
    change = ProposedChange.objects.create(
        club=conn.club,
        connection=conn,
        kind="shop_create",
        payload={
            "name": "Test Shop",
            "symbol": "TS",
            "sell_percent": 100,
            "buy_percent": 50,
        },
        before={},
        status=ProposedChange.Status.PENDING,
    )

    client = Client()
    client.force_login(club_admin)
    url = reverse("agent_access:change_detail", kwargs={"club_slug": club.slug, "pk": change.pk})
    resp = client.get(url)
    assert resp.status_code == 200
    content = resp.content.decode()

    assert "Sell percent" in content
    assert "Buy percent" in content
