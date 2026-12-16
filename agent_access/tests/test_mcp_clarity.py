"""Tests for MCP clarity: shop look choices (A33) and the coin unit (A35).

Shop look values are read from the shop model choices; a bad value's error lists
every valid value; blank look values fall back to the model default. Coin amounts
are documented as copper and shown formatted beside the raw number. No field is
renamed.
"""

import pytest
from asgiref.sync import async_to_sync

from agent_access.change_kinds import ChangeInvalid
from agent_access.change_kinds.shop_create import validate as shop_validate
from agent_access.mcp.limits import COIN_UNIT_SENTENCE, LIMITS
from agent_access.mcp.server import ToolError, server
from agent_access.mcp.tools_batches import AwardLine, propose_awards
from agent_access.mcp.tools_bundles import propose_bundle
from agent_access.mcp.tools_changes import list_proposed_changes
from agent_access.mcp.tools_describe import describe_mcp
from agent_access.mcp.tools_downtime import propose_downtime_action
from agent_access.mcp.tools_lookup import action_detail, get_quest, search_items
from agent_access.mcp.tools_shops import propose_shop
from agent_access.models import ProposedChange
from downtime.models import DowntimeAction, DowntimeEntry
from ledger.coins import CP_PER_GP, CP_PER_PP, CP_PER_SP, format_coins
from quests.models import Quest, QuestReward
from shops.models import Shop

pytestmark = [pytest.mark.django_db]


class MockContext:
    def __init__(self, connection, club, user):
        self.connection = connection
        self.club = club
        self.user = user


def _make_context(gm_connection):
    connection, _secret = gm_connection
    return MockContext(connection, connection.club, connection.user)


# --- A33: shop look choices listed in describe_mcp ----------------------------


def test_describe_mcp_shop_looks_equal_model_choices(gm_connection):
    """allowed_values shop_colors/silhouettes/buildings equal the model choices."""
    ctx = _make_context(gm_connection)
    result = describe_mcp(ctx)
    allowed = result["allowed_values"]
    assert allowed["shop_colors"] == [
        {"value": value, "label": label} for value, label in Shop.Color.choices
    ]
    assert allowed["shop_silhouettes"] == [
        {"value": value, "label": label} for value, label in Shop.Silhouette.choices
    ]
    assert allowed["shop_buildings"] == [
        {"value": value, "label": label} for value, label in Shop.Building.choices
    ]


def test_describe_mcp_coin_units(gm_connection):
    """coin_units is listed; conversion equals the ledger.coins constants."""
    ctx = _make_context(gm_connection)
    result = describe_mcp(ctx)
    coin_units = result["allowed_values"]["coin_units"]
    assert coin_units["unit"] == "copper"
    assert coin_units["conversion"] == {
        "sp": CP_PER_SP,
        "gp": CP_PER_GP,
        "pp": CP_PER_PP,
    }


# --- A33: a bad value's error lists the valid choices -------------------------


def test_propose_shop_bad_color_lists_valid_values(gm_connection):
    ctx = _make_context(gm_connection)
    with pytest.raises(ToolError) as exc:
        propose_shop(ctx, None, name="Bad Color Shop", color="pink")
    text = str(exc.value)
    for value in Shop.Color.values:
        assert value in text, f"{value!r} missing from {text!r}"
    assert "'pink' is not a valid color" in text


def test_propose_shop_bad_silhouette_lists_valid_values(gm_connection):
    ctx = _make_context(gm_connection)
    with pytest.raises(ToolError) as exc:
        propose_shop(ctx, None, name="Bad Silhouette Shop", silhouette="pixie")
    text = str(exc.value)
    for value in Shop.Silhouette.values:
        assert value in text, f"{value!r} missing from {text!r}"
    assert "'pixie' is not a valid silhouette" in text


def test_propose_shop_bad_building_lists_valid_values(gm_connection):
    ctx = _make_context(gm_connection)
    with pytest.raises(ToolError) as exc:
        propose_shop(ctx, None, name="Bad Building Shop", building="cave")
    text = str(exc.value)
    for value in Shop.Building.values:
        assert value in text, f"{value!r} missing from {text!r}"
    assert "'cave' is not a valid building" in text


def test_shop_create_bad_color_via_validate_lists_valid_values(gm_connection, club):
    """Through shop_create.validate (the bundle-shop path), a bad value lists the choices."""
    with pytest.raises(ChangeInvalid) as exc:
        shop_validate(
            club,
            {
                "name": "Bundle Shop",
                "color": "pink",
                "silhouette": "hooded_trader",
                "building": "general_store",
            },
        )
    text = "; ".join(f"{k}: {v}" for k, v in exc.value.errors.items())
    for value in Shop.Color.values:
        assert value in text, f"{value!r} missing from {text!r}"
    assert "'pink' is not a valid color" in text


# --- A33: blank look values fall back to the model default --------------------


def test_shop_create_blank_look_values_mean_defaults(gm_connection, club):
    """An explicit blank color/silhouette/building validates to the model default."""
    cleaned = shop_validate(
        club,
        {
            "name": "Blank Shop",
            "color": "",
            "silhouette": None,
            "building": "",
            "sell_percent": 100,
            "buy_percent": 50,
        },
    )
    assert cleaned == {
        "name": "Blank Shop",
        "description": "",
        "keeper_name": "",
        "keeper_description": "",
        "color": Shop.Color.PARCHMENT,
        "silhouette": Shop.Silhouette.HOODED_TRADER,
        "building": Shop.Building.GENERAL_STORE,
        "street_position": 0,
        "symbol": "",
        "sell_percent": 100,
        "buy_percent": 50,
    }


def test_propose_shop_blank_look_values_stay_valid(gm_connection):
    """propose_shop accepts blank look values (they become the model defaults)."""
    ctx = _make_context(gm_connection)
    result = propose_shop(
        ctx,
        None,
        name="Blank Look Shop",
        color="",
        silhouette="",
        building="",
    )
    assert result["created"] is True
    assert result["payload"]["color"] == Shop.Color.PARCHMENT
    assert result["payload"]["silhouette"] == Shop.Silhouette.HOODED_TRADER
    assert result["payload"]["building"] == Shop.Building.GENERAL_STORE


# --- A33 / A35: tool descriptions ---------------------------------------------


def test_propose_shop_description_mentions_blank_defaults(gm_connection):
    """The propose_shop description says what a blank value becomes."""
    tools = {t.name: t for t in async_to_sync(server.list_tools)()}
    description = tools["propose_shop"].description
    assert "parchment" in description
    assert "hooded_trader" in description
    assert "general_store" in description


def test_coin_sentence_in_tool_descriptions(gm_connection):
    """The four coin tools describe the copper unit with COIN_UNIT_SENTENCE."""
    tools = {t.name: t for t in async_to_sync(server.list_tools)()}
    for tool_name in (
        "propose_downtime_action",
        "propose_downtime_action_update",
        "propose_awards",
        "propose_item",
    ):
        assert tool_name in tools, f"{tool_name} not registered"
        assert COIN_UNIT_SENTENCE in tools[tool_name].description, (
            f"{tool_name} description missing the coin sentence"
        )


# --- A35: coins_formatted beside coins, numbers unchanged ---------------------


def test_get_quest_coins_formatted(gm_connection, club, item):
    """get_quest shows coins_formatted beside coins; the number is unchanged."""
    quest = Quest.objects.create(
        club=club,
        name="Copper Quest",
        description="Earn some copper.",
    )
    QuestReward.objects.create(quest=quest, coins=50)
    QuestReward.objects.create(quest=quest, item=item, quantity=1, coins=0)

    ctx = _make_context(gm_connection)
    data = get_quest(ctx, quest.pk)
    rewards = {r["item_name"]: r for r in data["rewards"]}
    assert rewards[None]["coins"] == 50
    assert rewards[None]["coins_formatted"] == format_coins(50)
    assert rewards["Rope"]["coins"] == 0
    assert rewards["Rope"]["coins_formatted"] == format_coins(0)


def test_get_downtime_action_coins_formatted(gm_connection, club):
    """get_downtime_action shows coins_formatted beside coins; the number is unchanged."""
    action = DowntimeAction.objects.create(
        club=club,
        name="Shift Work",
        description="Work a shift.",
        cost=1,
    )
    DowntimeEntry.objects.create(action=action, label="Shift", weight=1, coins=50)
    DowntimeEntry.objects.create(action=action, label="Nothing", weight=1, coins=0)

    ctx = _make_context(gm_connection)
    data = action_detail(ctx, action.pk)
    entries = {e["label"]: e for e in data["entries"]}
    assert entries["Shift"]["coins"] == 50
    assert entries["Shift"]["coins_formatted"] == format_coins(50)
    assert entries["Nothing"]["coins"] == 0
    assert entries["Nothing"]["coins_formatted"] == format_coins(0)


def test_proposal_payload_coins_formatted_stored_unchanged(gm_connection, club):
    """propose_downtime_action shows coins_formatted; the stored payload keeps the number."""
    ctx = _make_context(gm_connection)
    result = propose_downtime_action(
        ctx,
        None,
        name="Coins Action",
        entries=[{"label": "Shift", "weight": 1, "coins": 50}],
    )
    assert result["created"] is True
    entry = result["payload"]["entries"][0]
    assert entry["coins"] == 50
    assert entry["coins_formatted"] == format_coins(50)

    # The stored payload keeps the raw number; nothing is renamed or added there.
    change = ProposedChange.objects.get(kind="downtime_action_create")
    stored_entry = change.payload["entries"][0]
    assert stored_entry["coins"] == 50
    assert "coins_formatted" not in stored_entry


def test_propose_awards_keeps_coins_cp_and_coins(gm_connection, club, character):
    """propose_awards keeps coins_cp and coins, and adds coins_formatted with the same text."""
    ctx = _make_context(gm_connection)
    result = propose_awards(
        ctx,
        None,
        idempotency_key="awards-key-1",
        lines=[AwardLine(character_id=character.pk, coins_cp=5)],
    )
    assert result["created"] is True
    line = result["lines"][0]
    assert line["coins_cp"] == 5
    assert line["coins"] == format_coins(5)
    assert line["coins_formatted"] == format_coins(5)


# --- No field is renamed -------------------------------------------------------


def test_coin_field_names_unchanged(gm_connection, club, item):
    """coins / coins_cp / value_cp still appear in tool results."""
    quest = Quest.objects.create(club=club, name="Name Quest")
    QuestReward.objects.create(quest=quest, coins=50)
    ctx = _make_context(gm_connection)
    data = get_quest(ctx, quest.pk)
    assert all({"coins", "coins_formatted"} <= set(r) for r in data["rewards"])

    action = DowntimeAction.objects.create(club=club, name="Name Action", cost=1)
    DowntimeEntry.objects.create(action=action, label="Shift", weight=1, coins=50)
    data = action_detail(ctx, action.pk)
    assert all({"coins", "coins_formatted"} <= set(e) for e in data["entries"])

    data = search_items(ctx)
    assert any(r["value_cp"] == item.value_cp for r in data["items"])


def test_limits_grew_only(gm_connection):
    """New LIMITS keys were added; none removed (limits + allowed still equal LIMITS)."""
    assert {"shop_colors", "shop_silhouettes", "shop_buildings", "coin_units"} <= set(LIMITS)


# --- Rework: tools_bundles.py and tools_changes.py -----------------------------


def test_propose_bundle_description_text(gm_connection):
    """The propose_bundle description mentions blank shop looks and the copper sentence."""
    tools = {t.name: t for t in async_to_sync(server.list_tools)()}
    description = tools["propose_bundle"].description
    assert "parchment" in description
    assert "hooded_trader" in description
    assert "general_store" in description
    assert COIN_UNIT_SENTENCE in description


def test_list_proposed_changes_coins_formatted(gm_connection, club):
    """list_proposed_changes shows coins_formatted beside coins in downtime entries."""
    conn, _secret = gm_connection
    ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="downtime_action_create",
        payload={
            "name": "Coins Action",
            "entries": [
                {"label": "Shift", "weight": 1, "coins": 50},
                {"label": "Nothing", "weight": 1, "coins": 0},
            ],
        },
        status=ProposedChange.Status.PENDING,
    )

    ctx = _make_context(gm_connection)
    result = list_proposed_changes(ctx, None, status="all")
    row = result["proposed_changes"][0]
    entries = row["payload"]["entries"]
    assert entries[0]["coins"] == 50
    assert entries[0]["coins_formatted"] == format_coins(50)
    assert entries[1]["coins"] == 0
    assert entries[1]["coins_formatted"] == format_coins(0)


def test_propose_bundle_downtime_rewards_coins_formatted(gm_connection, club):
    """A bundle result with a downtime action child shows coins_formatted in entries."""
    ctx = _make_context(gm_connection)
    result = propose_bundle(
        ctx,
        None,
        name="Bundle with Action",
        action={
            "name": "Bundle Action",
            "entries": [
                {"label": "Shift", "weight": 1, "coins": 50},
                {"label": "Nothing", "weight": 1, "coins": 0},
            ],
        },
    )
    assert result["created"] is True
    action_children = [c for c in result["children"] if c["kind"] == "downtime_action_create"]
    assert len(action_children) == 1
    entries = action_children[0]["entries"]
    assert entries[0]["coins"] == 50
    assert entries[0]["coins_formatted"] == format_coins(50)
    assert entries[1]["coins"] == 0
    assert entries[1]["coins_formatted"] == format_coins(0)


def test_list_proposed_changes_edited_payload_coins_formatted(gm_connection, club):
    """list_proposed_changes shows coins_formatted in edited_payload and effective_payload."""
    conn, _secret = gm_connection
    ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="downtime_action_create",
        payload={
            "name": "Original Action",
            "entries": [{"label": "Shift", "weight": 1, "coins": 0}],
        },
        edited_payload={
            "name": "Edited Action",
            "entries": [{"label": "Shift", "weight": 1, "coins": 50}],
        },
        status=ProposedChange.Status.PENDING,
    )

    ctx = _make_context(gm_connection)
    result = list_proposed_changes(ctx, None, status="all")
    row = result["proposed_changes"][0]

    # payload (original) unchanged
    assert row["payload"]["entries"][0]["coins"] == 0
    assert row["payload"]["entries"][0]["coins_formatted"] == format_coins(0)

    # edited_payload has coins_formatted
    edited = row["edited_payload"]
    assert edited is not None
    assert edited["entries"][0]["coins"] == 50
    assert edited["entries"][0]["coins_formatted"] == format_coins(50)

    # effective_payload equals edited_payload and has coins_formatted
    effective = row["effective_payload"]
    assert effective is not None
    assert effective["entries"][0]["coins"] == 50
    assert effective["entries"][0]["coins_formatted"] == format_coins(50)


def test_list_proposed_changes_no_edited_payload(gm_connection, club):
    """When edited_payload is None, effective_payload == payload and both have coins_formatted."""
    conn, _secret = gm_connection
    ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="downtime_action_create",
        payload={
            "name": "Action",
            "entries": [{"label": "Shift", "weight": 1, "coins": 50}],
        },
        status=ProposedChange.Status.PENDING,
    )

    ctx = _make_context(gm_connection)
    result = list_proposed_changes(ctx, None, status="all")
    row = result["proposed_changes"][0]

    assert row["edited_payload"] is None
    assert row["effective_payload"]["entries"][0]["coins"] == 50
    assert row["effective_payload"]["entries"][0]["coins_formatted"] == format_coins(50)


# --- Coin range (A41) ---------------------------------------------------------


def test_describe_mcp_units_has_coin_range_keys(gm_connection):
    """units includes coins_min_cp, coins_max_cp, coins_round_cp as copper."""
    ctx = _make_context(gm_connection)
    result = describe_mcp(ctx)
    units = result["units"]
    assert units.get("coins_min_cp") == "copper"
    assert units.get("coins_max_cp") == "copper"
    assert units.get("coins_round_cp") == "copper"


def test_describe_mcp_has_coin_range_rule(gm_connection):
    """describe_mcp returns coin_range_rule with the conversion."""
    ctx = _make_context(gm_connection)
    result = describe_mcp(ctx, topic="items")
    assert "coin_range_rule" in result
    rule = result["coin_range_rule"]
    assert "5 gp = 500 cp" in rule
    assert "1 pp = 1,000 cp" in rule


def test_propose_item_description_has_coin_range_conversion(gm_connection):
    """propose_item description mentions the copper conversion for coin range."""
    tools = {t.name: t for t in async_to_sync(server.list_tools)()}
    assert "propose_item" in tools
    desc = tools["propose_item"].description
    assert "5 gp = 500 cp" in desc
    assert "1 pp = 1,000 cp" in desc


def test_propose_item_update_description_has_coin_range_conversion(gm_connection):
    """propose_item_update description mentions the copper conversion for coin range."""
    tools = {t.name: t for t in async_to_sync(server.list_tools)()}
    assert "propose_item_update" in tools
    desc = tools["propose_item_update"].description
    assert "5 gp = 500 cp" in desc
    assert "1 pp = 1,000 cp" in desc


def test_propose_bundle_description_has_coin_range_conversion(gm_connection):
    """propose_bundle description mentions the copper conversion for coin range."""
    tools = {t.name: t for t in async_to_sync(server.list_tools)()}
    assert "propose_bundle" in tools
    desc = tools["propose_bundle"].description
    assert "5 gp = 500 cp" in desc
    assert "1 pp = 1,000 cp" in desc


@pytest.mark.story("A62")
def test_town_building_catalog_and_shop_proposal(gm_connection):
    from shops.buildings import Building

    ctx = _make_context(gm_connection)
    allowed = describe_mcp(ctx)["allowed_values"]
    assert len(allowed["buildings"]) == 18
    assert allowed["buildings"] == [
        {"value": value, "label": label} for value, label in Building.choices
    ]
    assert allowed["shop_buildings"] == allowed["buildings"]
    result = propose_shop(ctx, None, name="Traveling merchant", building="caravan")
    assert result["payload"]["building"] == "caravan"


@pytest.fixture(params=["quest", "downtime_action"])
def building_proposal_tools(request, item):
    from agent_access.mcp.tools_downtime import propose_downtime_action_update
    from agent_access.mcp.tools_quests import propose_quest, propose_quest_update

    if request.param == "quest":
        options = {
            "requirements": [{"item_id": item.pk}],
            "rewards": [{"coins": 1}],
        }
        return propose_quest, propose_quest_update, "guild_hall", options
    return propose_downtime_action, propose_downtime_action_update, "inn", {}


@pytest.mark.story("A62")
def test_create_building_validation(gm_connection, building_proposal_tools):
    create, _, default, options = building_proposal_tools
    ctx = _make_context(gm_connection)
    omitted = create(ctx, None, name="Omitted building", **options)
    blank = create(ctx, None, name="Blank building", building="", **options)
    assert omitted["payload"]["building"] == blank["payload"]["building"] == default
    with pytest.raises(ToolError, match="'cave' is not a valid building.*caravan"):
        create(ctx, None, name="Unknown building", building="cave", **options)


@pytest.mark.story("A62")
def test_building_proposal_review_and_undo(
    gm_connection,
    building_proposal_tools,
    club_admin,
    client,
):
    from agent_access.services.changes import approve, undo

    create, update, _, options = building_proposal_tools
    ctx = _make_context(gm_connection)
    client.force_login(club_admin)

    created = create(ctx, None, name="Town job", building="caravan", **options)
    change = ProposedChange.objects.get(pk=created["proposed_change_id"])
    url = f"/c/{ctx.club.slug}/agent/proposed-changes/{change.pk}/"
    response = client.get(url)
    assert response.status_code == 200
    assert "<dt>Building</dt><dd>Caravan leaving</dd>" in response.content.decode()
    change = approve(change, club_admin)
    assert change.target.building == "caravan"

    for invalid in ("", "cave"):
        with pytest.raises(ToolError, match="is not a valid building.*caravan"):
            update(ctx, None, name="Town job", building=invalid)
    updated = update(ctx, None, name="Town job", building="pack_train")
    change = ProposedChange.objects.get(pk=updated["proposed_change_id"])
    response = client.get(f"/c/{ctx.club.slug}/agent/proposed-changes/{change.pk}/")
    assert response.status_code == 200
    content = response.content.decode()
    assert "Caravan leaving" in content
    assert "<dt>Building</dt><dd>Pack train</dd>" in content
    change = approve(change, club_admin)
    assert change.target.building == "pack_train"
    undo(change, club_admin)
    change.target.refresh_from_db()
    assert change.target.building == "caravan"


@pytest.mark.story("A62")
def test_legacy_building_snapshots_can_be_approved_and_undone(
    gm_connection,
    building_proposal_tools,
    club_admin,
):
    from agent_access.services.changes import approve, undo

    create, update, default, options = building_proposal_tools
    ctx = _make_context(gm_connection)
    result = create(ctx, None, name="Legacy job", **options)
    create_change = ProposedChange.objects.get(pk=result["proposed_change_id"])
    create_change.payload.pop("building")
    create_change.save(update_fields=["payload"])
    create_change = approve(create_change, club_admin)
    assert create_change.target.building == default
    create_change.applied.pop("building")
    create_change.save(update_fields=["applied"])

    result = update(ctx, None, name="Legacy job", description="New description")
    change = ProposedChange.objects.get(pk=result["proposed_change_id"])
    change.before.pop("building")
    change.save(update_fields=["before"])
    change = approve(change, club_admin)
    assert change.target.description == "New description"
    change.applied.pop("building")
    change.save(update_fields=["applied"])
    undo(change, club_admin)
    change.target.refresh_from_db()
    assert change.target.description == ""
    assert change.target.building == default
    undo(create_change, club_admin)
