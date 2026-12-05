"""Tests for quest change kinds (create/update/retire) and MCP tools.

Reuses the ProposedChange model, registry, and services from the shops story.
Nothing changes before a club admin approves a proposal.
"""

from datetime import date, timedelta

import pytest
from django.utils import timezone

from agent_access.change_kinds import ChangeInvalid, ChangeNotApplicable, ChangeNotUndoable
from agent_access.models import ProposedChange
from agent_access.services.changes import approve, propose, reject, undo
from items.models import Item
from quests.models import Quest, QuestCompletion, QuestRequirement, QuestReward

pytestmark = [pytest.mark.django_db]


def _today():
    return timezone.localdate()


CREATE_KIND = "quest_create"
UPDATE_KIND = "quest_update"
RETIRE_KIND = "quest_retire"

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


def _make_quest(club, name="Gather herbs", **kw):
    defaults = {
        "name": name,
        "description": "Find wild herbs.",
        "start_date": None,
        "end_date": None,
        "max_completions": None,
        "max_per_character": None,
    }
    defaults.update(kw)
    return Quest.objects.create(club=club, **defaults)


def _propose(conn, kind, payload, key=None):
    return propose(conn, kind, dict(payload), idempotency_key=key)


# =============================================================================
# Validation: create
# =============================================================================


def test_validate_create_valid(gm_connection, item):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_create import validate

    cleaned = validate(
        conn.club,
        {
            "name": "Gather herbs",
            "requirements": [{"item_id": item.pk, "quantity": 1}],
            "rewards": [{"coins": 100}],
        },
    )
    assert cleaned == {
        "name": "Gather herbs",
        "description": "",
        "start_date": None,
        "end_date": None,
        "max_completions": None,
        "max_per_character": None,
        "requirements": [{"item_id": item.pk, "quantity": 1}],
        "rewards": [{"item_id": None, "quantity": 0, "coins": 100}],
    }


def test_validate_create_defaults_filled(gm_connection, item):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_create import validate

    cleaned = validate(
        conn.club,
        {
            "name": "Herbs",
            "description": "Fresh herbs.",
            "start_date": "2026-01-01",
            "end_date": "2026-12-31",
            "max_completions": 10,
            "max_per_character": 2,
            "requirements": [{"item_id": item.pk, "quantity": 5}],
            "rewards": [{"coins": 200}],
        },
    )
    assert cleaned["start_date"] == "2026-01-01"
    assert cleaned["end_date"] == "2026-12-31"
    assert cleaned["max_completions"] == 10
    assert cleaned["max_per_character"] == 2
    assert "club" not in cleaned


def test_validate_create_unknown_key(gm_connection, item):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_create import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(
            conn.club,
            {
                "name": "Herbs",
                "bogus": 1,
                "requirements": [{"item_id": item.pk, "quantity": 1}],
                "rewards": [{"coins": 100}],
            },
        )
    assert "bogus" in str(exc.value)


def test_validate_create_blank_name(gm_connection, item):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_create import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(
            conn.club,
            {
                "name": "   ",
                "requirements": [{"item_id": item.pk, "quantity": 1}],
                "rewards": [{"coins": 100}],
            },
        )
    assert "name" in exc.value.errors


def test_validate_create_name_over_200(gm_connection, item):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_create import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(
            conn.club,
            {
                "name": "x" * 201,
                "requirements": [{"item_id": item.pk, "quantity": 1}],
                "rewards": [{"coins": 100}],
            },
        )
    assert "name" in exc.value.errors


def test_validate_create_description_over_5000(gm_connection, item):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_create import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(
            conn.club,
            {
                "name": "Herbs",
                "description": "x" * 5001,
                "requirements": [{"item_id": item.pk, "quantity": 1}],
                "rewards": [{"coins": 100}],
            },
        )
    assert "description" in exc.value.errors


def test_validate_create_end_before_start(gm_connection, item):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_create import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(
            conn.club,
            {
                "name": "Herbs",
                "start_date": "2026-12-31",
                "end_date": "2026-01-01",
                "requirements": [{"item_id": item.pk, "quantity": 1}],
                "rewards": [{"coins": 100}],
            },
        )
    assert "end_date" in exc.value.errors


def test_validate_create_max_completions_zero(gm_connection, item):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_create import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(
            conn.club,
            {
                "name": "Herbs",
                "max_completions": 0,
                "requirements": [{"item_id": item.pk, "quantity": 1}],
                "rewards": [{"coins": 100}],
            },
        )
    assert "max_completions" in exc.value.errors


def test_validate_create_max_per_character_zero(gm_connection, item):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_create import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(
            conn.club,
            {
                "name": "Herbs",
                "max_per_character": 0,
                "requirements": [{"item_id": item.pk, "quantity": 1}],
                "rewards": [{"coins": 100}],
            },
        )
    assert "max_per_character" in exc.value.errors


def test_validate_create_open_name_clash(gm_connection, club, item):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_create import validate

    _make_quest(club, "Herbs")  # active (no dates)
    with pytest.raises(ChangeInvalid) as exc:
        validate(
            conn.club,
            {
                "name": "HERBS",  # case-insensitive
                "requirements": [{"item_id": item.pk, "quantity": 1}],
                "rewards": [{"coins": 100}],
            },
        )
    assert "already exists" in str(exc.value).lower()
    assert "name" in exc.value.errors


def test_validate_create_ended_name_allowed(gm_connection, club, item):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_create import validate

    _make_quest(club, "Herbs", end_date=_today() - timedelta(days=1))  # ended
    cleaned = validate(
        conn.club,
        {
            "name": "Herbs",
            "requirements": [{"item_id": item.pk, "quantity": 1}],
            "rewards": [{"coins": 100}],
        },
    )
    assert cleaned["name"] == "Herbs"


def test_validate_create_other_club_clash_allowed(gm_connection, club, other_club, item):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_create import validate

    _make_quest(other_club, "Herbs")  # active in the other club
    cleaned = validate(
        conn.club,
        {
            "name": "Herbs",
            "requirements": [{"item_id": item.pk, "quantity": 1}],
            "rewards": [{"coins": 100}],
        },
    )
    assert cleaned["name"] == "Herbs"


# =============================================================================
# Validation: requirements (create)
# =============================================================================


def test_validate_create_requirements_valid(gm_connection, club, item):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_create import validate

    cleaned = validate(
        conn.club,
        {
            "name": "Herbs",
            "requirements": [{"item_id": item.pk, "quantity": 5}],
            "rewards": [{"coins": 100}],
        },
    )
    assert cleaned["requirements"] == [{"item_id": item.pk, "quantity": 5}]


def test_validate_create_requirements_defaults_empty(gm_connection):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_create import validate

    # Requirements empty is caught by the "at least one requirement" check
    with pytest.raises(ChangeInvalid) as exc:
        validate(
            conn.club,
            {"name": "Herbs", "rewards": [{"coins": 100}]},
        )
    assert "requirements" in exc.value.errors


def test_validate_create_requirements_quantity_zero(gm_connection, item):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_create import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(
            conn.club,
            {
                "name": "Herbs",
                "requirements": [{"item_id": item.pk, "quantity": 0}],
                "rewards": [{"coins": 100}],
            },
        )
    assert "requirements[0]" in exc.value.errors


def test_validate_create_requirements_duplicate_item(gm_connection, item):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_create import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(
            conn.club,
            {
                "name": "Herbs",
                "requirements": [
                    {"item_id": item.pk, "quantity": 2},
                    {"item_id": item.pk, "quantity": 3},
                ],
                "rewards": [{"coins": 100}],
            },
        )
    assert "requirements[1]" in exc.value.errors


def test_validate_create_requirements_unknown_item_id(gm_connection):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_create import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(
            conn.club,
            {
                "name": "Herbs",
                "requirements": [{"item_id": 99999, "quantity": 1}],
                "rewards": [{"coins": 100}],
            },
        )
    assert "requirements[0]" in exc.value.errors
    assert "Unknown item id" in exc.value.errors["requirements[0]"]


def test_validate_create_requirements_other_club_item_id(gm_connection, club, other_club):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_create import validate

    other_item = Item.objects.create(club=other_club, name="Foreign", value_cp=10)
    with pytest.raises(ChangeInvalid) as exc:
        validate(
            conn.club,
            {
                "name": "Herbs",
                "requirements": [{"item_id": other_item.pk, "quantity": 1}],
                "rewards": [{"coins": 100}],
            },
        )
    assert "requirements[0]" in exc.value.errors


def test_validate_create_requirements_retired_item_id(gm_connection, club):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_create import validate

    retired_item = Item.objects.create(club=club, name="Wand", retired=True, value_cp=10)
    with pytest.raises(ChangeInvalid) as exc:
        validate(
            conn.club,
            {
                "name": "Herbs",
                "requirements": [{"item_id": retired_item.pk, "quantity": 1}],
                "rewards": [{"coins": 100}],
            },
        )
    assert "requirements[0]" in exc.value.errors


def test_validate_create_requirements_item_ref_bare(gm_connection, item):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_create import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(
            conn.club,
            {
                "name": "Herbs",
                "requirements": [{"item_ref": "$sword", "quantity": 1}],
                "rewards": [{"coins": 100}],
            },
        )
    assert "requirements[0]" in exc.value.errors
    assert "item_ref only works inside a bundle" in exc.value.errors["requirements[0]"]


def test_validate_create_requirements_both_item_id_and_ref(gm_connection, item):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_create import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(
            conn.club,
            {
                "name": "Herbs",
                "requirements": [{"item_id": item.pk, "item_ref": "$sword", "quantity": 1}],
                "rewards": [{"coins": 100}],
            },
        )
    assert "requirements[0]" in exc.value.errors
    assert "not both" in exc.value.errors["requirements[0]"]


# =============================================================================
# Validation: rewards (create)
# =============================================================================


def test_validate_create_rewards_valid_item_and_coins(gm_connection, club, item):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_create import validate

    cleaned = validate(
        conn.club,
        {
            "name": "Herbs",
            "requirements": [{"item_id": item.pk, "quantity": 1}],
            "rewards": [
                {"item_id": item.pk, "quantity": 2, "coins": 50},
                {"coins": 100},
            ],
        },
    )
    assert cleaned["rewards"] == [
        {"item_id": item.pk, "quantity": 2, "coins": 50},
        {"item_id": None, "quantity": 0, "coins": 100},
    ]


def test_validate_create_rewards_coins_only(gm_connection, item):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_create import validate

    cleaned = validate(
        conn.club,
        {
            "name": "Herbs",
            "requirements": [{"item_id": item.pk, "quantity": 1}],
            "rewards": [{"coins": 100}],
        },
    )
    assert cleaned["rewards"] == [{"item_id": None, "quantity": 0, "coins": 100}]


def test_validate_create_rewards_item_only(gm_connection, item):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_create import validate

    cleaned = validate(
        conn.club,
        {
            "name": "Herbs",
            "requirements": [{"item_id": item.pk, "quantity": 1}],
            "rewards": [{"item_id": item.pk, "quantity": 3}],
        },
    )
    assert cleaned["rewards"] == [{"item_id": item.pk, "quantity": 3, "coins": 0}]


def test_validate_create_rewards_defaults_empty(gm_connection, item):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_create import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(
            conn.club,
            {
                "name": "Herbs",
                "requirements": [{"item_id": item.pk, "quantity": 1}],
                "rewards": [],
            },
        )
    assert "rewards" in exc.value.errors


def test_validate_create_rewards_quantity_zero_with_item(gm_connection, item):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_create import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(
            conn.club,
            {
                "name": "Herbs",
                "requirements": [{"item_id": item.pk, "quantity": 1}],
                "rewards": [{"item_id": item.pk, "quantity": 0}],
            },
        )
    assert "rewards[0]" in exc.value.errors


def test_validate_create_rewards_item_no_quantity_no_coins(gm_connection, item):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_create import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(
            conn.club,
            {
                "name": "Herbs",
                "requirements": [{"item_id": item.pk, "quantity": 1}],
                "rewards": [{"item_id": item.pk}],
            },
        )
    assert "rewards[0]" in exc.value.errors
    assert "quantity must be at least 1" in exc.value.errors["rewards[0]"].lower()


def test_validate_create_rewards_coins_negative(gm_connection, item):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_create import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(
            conn.club,
            {
                "name": "Herbs",
                "requirements": [{"item_id": item.pk, "quantity": 1}],
                "rewards": [{"coins": -1}],
            },
        )
    assert "rewards[0]" in exc.value.errors


def test_validate_create_rewards_item_ref_bare(gm_connection, item):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_create import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(
            conn.club,
            {
                "name": "Herbs",
                "requirements": [{"item_id": item.pk, "quantity": 1}],
                "rewards": [{"item_ref": "$sword", "quantity": 1}],
            },
        )
    assert "rewards[0]" in exc.value.errors
    assert "item_ref only works inside a bundle" in exc.value.errors["rewards[0]"]


def test_validate_create_rewards_both_item_id_and_ref(gm_connection, item):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_create import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(
            conn.club,
            {
                "name": "Herbs",
                "requirements": [{"item_id": item.pk, "quantity": 1}],
                "rewards": [{"item_id": item.pk, "item_ref": "$sword", "quantity": 1}],
            },
        )
    assert "rewards[0]" in exc.value.errors
    assert "not both" in exc.value.errors["rewards[0]"]


# =============================================================================
# Validation: update
# =============================================================================


def test_validate_update_valid(gm_connection, club):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_update import validate

    _make_quest(club, "Herbs", max_completions=5)
    cleaned = validate(
        conn.club, {"name": "herbs", "max_completions": 10, "description": "New text."}
    )
    assert cleaned["name"] == "herbs"
    assert cleaned["max_completions"] == 10
    assert cleaned["description"] == "New text."
    assert "start_date" not in cleaned
    assert "end_date" not in cleaned


def test_validate_update_unknown_key(gm_connection, club):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_update import validate

    _make_quest(club, "Herbs")
    with pytest.raises(ChangeInvalid) as exc:
        validate(conn.club, {"name": "Herbs", "bogus": 1})
    assert "bogus" in str(exc.value)


def test_validate_update_blank_name(gm_connection, club):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_update import validate

    _make_quest(club, "Herbs")
    with pytest.raises(ChangeInvalid) as exc:
        validate(conn.club, {"name": "   "})
    assert "name" in exc.value.errors


def test_validate_update_no_field_to_change(gm_connection, club):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_update import validate

    _make_quest(club, "Herbs")
    with pytest.raises(ChangeInvalid) as exc:
        validate(conn.club, {"name": "Herbs"})
    assert "at least one" in str(exc.value).lower()


def test_validate_update_quest_not_found(gm_connection, club):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_update import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(conn.club, {"name": "Missing", "description": "New."})
    assert "No quest" in str(exc.value)


def test_validate_update_end_before_start_merged(gm_connection, club):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_update import validate

    _make_quest(club, "Herbs", start_date="2026-06-01")
    with pytest.raises(ChangeInvalid) as exc:
        validate(
            conn.club,
            {"name": "Herbs", "start_date": "2026-01-01", "end_date": "2025-12-31"},
        )
    assert "end_date" in exc.value.errors


def test_validate_update_requirements_empty_refused(gm_connection, club, item):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_update import validate

    _make_quest(club, "Herbs")
    with pytest.raises(ChangeInvalid) as exc:
        validate(
            conn.club,
            {"name": "Herbs", "requirements": [], "rewards": [{"coins": 100}]},
        )
    assert "requirements" in exc.value.errors


def test_validate_update_rewards_empty_refused(gm_connection, club, item):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_update import validate

    _make_quest(club, "Herbs")
    with pytest.raises(ChangeInvalid) as exc:
        validate(
            conn.club,
            {"name": "Herbs", "requirements": [{"item_id": item.pk, "quantity": 1}], "rewards": []},
        )
    assert "rewards" in exc.value.errors


def test_validate_update_requirements_unknown_key(gm_connection, club, item):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_update import validate

    _make_quest(club, "Herbs")
    with pytest.raises(ChangeInvalid) as exc:
        validate(
            conn.club,
            {"name": "Herbs", "requirements": [{"item_id": item.pk, "quantity": 1, "bogus": 1}]},
        )
    assert "requirements[0]" in exc.value.errors


# =============================================================================
# Validation: retire
# =============================================================================


def test_validate_retire_valid_defaults_today(gm_connection, club):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_retire import validate

    _make_quest(club, "Herbs")
    cleaned = validate(conn.club, {"name": "Herbs"})
    assert cleaned["end_date"] == _today().isoformat()


def test_validate_retire_with_end_date(gm_connection, club):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_retire import validate

    _make_quest(club, "Herbs")
    cleaned = validate(conn.club, {"name": "Herbs", "end_date": "2026-03-01"})
    assert cleaned["end_date"] == "2026-03-01"


def test_validate_retire_end_before_start(gm_connection, club):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_retire import validate

    _make_quest(club, "Herbs", start_date="2026-06-01")
    with pytest.raises(ChangeInvalid) as exc:
        validate(conn.club, {"name": "Herbs", "end_date": "2026-01-01"})
    assert "end_date" in exc.value.errors


def test_validate_retire_quest_not_found(gm_connection, club):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_retire import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(conn.club, {"name": "Missing"})
    assert "No quest" in str(exc.value)


# =============================================================================
# Services: propose leaves everything unchanged until approval
# =============================================================================


def test_propose_create_creates_no_row(gm_connection, club, item):
    conn, _ = gm_connection
    before = Quest.objects.for_club(club).count()
    _propose(
        conn,
        CREATE_KIND,
        {
            "name": "Herbs",
            "max_completions": 2,
            "requirements": [{"item_id": item.pk, "quantity": 1}],
            "rewards": [{"coins": 100}],
        },
    )
    assert Quest.objects.for_club(club).count() == before


def test_approve_create_makes_quest(club_admin, gm_connection, club, item):
    conn, _ = gm_connection
    change, _ = _propose(
        conn,
        CREATE_KIND,
        {
            "name": "Herbs",
            "description": "Fresh.",
            "max_completions": 3,
            "requirements": [{"item_id": item.pk, "quantity": 1}],
            "rewards": [{"coins": 100}],
        },
    )
    change = approve(change, club_admin)
    change.refresh_from_db()

    assert change.status == ProposedChange.Status.APPROVED
    assert change.approved_by == club_admin
    quest = change.target
    assert isinstance(quest, Quest)
    assert quest.club == conn.club
    assert quest.name == "Herbs"
    assert quest.description == "Fresh."
    assert quest.max_completions == 3
    assert change.applied == {
        "name": "Herbs",
        "description": "Fresh.",
        "start_date": None,
        "end_date": None,
        "max_completions": 3,
        "max_per_character": None,
        "requirements": [{"item_id": item.pk, "quantity": 1}],
        "rewards": [{"item_id": None, "quantity": 0, "coins": 100}],
    }


def test_approve_create_with_requirements_and_rewards(club_admin, gm_connection, club, item):
    conn, _ = gm_connection
    change, _ = _propose(
        conn,
        CREATE_KIND,
        {
            "name": "Herbs",
            "max_completions": 2,
            "requirements": [{"item_id": item.pk, "quantity": 5}],
            "rewards": [
                {"item_id": item.pk, "quantity": 2, "coins": 50},
                {"coins": 100},
            ],
        },
    )
    change = approve(change, club_admin)
    change.refresh_from_db()

    assert change.status == ProposedChange.Status.APPROVED
    quest = change.target
    assert quest.name == "Herbs"
    assert quest.max_completions == 2
    assert change.applied["requirements"] == [{"item_id": item.pk, "quantity": 5}]
    assert change.applied["rewards"] == [
        {"item_id": item.pk, "quantity": 2, "coins": 50},
        {"item_id": None, "quantity": 0, "coins": 100},
    ]
    db_reqs = list(quest.requirements.order_by("id"))
    assert [r.quantity for r in db_reqs] == [5]
    db_rews = list(quest.rewards.order_by("id"))
    assert [(r.item_id, r.quantity, r.coins) for r in db_rews] == [
        (item.pk, 2, 50),
        (None, 0, 100),
    ]


def test_approve_create_refuses_retired_item_at_approve(club_admin, gm_connection, club):
    conn, _ = gm_connection
    item = Item.objects.create(club=club, name="Wand", value_cp=10)  # active when proposed
    change, _ = _propose(
        conn,
        CREATE_KIND,
        {
            "name": "Herbs",
            "requirements": [{"item_id": item.pk, "quantity": 1}],
            "rewards": [{"coins": 100}],
        },
    )
    # The item is retired between propose and approve.
    item.retired = True
    item.save()

    with pytest.raises(ChangeInvalid, match="Unknown item id"):
        approve(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING


def test_reject_create_creates_no_quest(club_admin, gm_connection, club, item):
    conn, _ = gm_connection
    _propose(
        conn,
        CREATE_KIND,
        {
            "name": "Herbs",
            "requirements": [{"item_id": item.pk, "quantity": 1}],
            "rewards": [{"coins": 100}],
        },
    )
    change = ProposedChange.objects.get()
    change = reject(change, club_admin)
    assert change.status == ProposedChange.Status.REJECTED
    assert not Quest.objects.for_club(club).exists()


def test_approve_create_stale_refuses(club_admin, gm_connection, club, item):
    """Editing the quest between propose and approve refuses; stays pending."""
    conn, _ = gm_connection
    change, _ = _propose(
        conn,
        CREATE_KIND,
        {
            "name": "Herbs",
            "max_completions": 1,
            "requirements": [{"item_id": item.pk, "quantity": 1}],
            "rewards": [{"coins": 100}],
        },
    )
    quest = _make_quest(club, "Herbs")  # someone else created it with the same name
    quest.max_completions = 99
    quest.save()

    with pytest.raises(ChangeInvalid, match="already exists"):
        approve(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING
    assert Quest.objects.for_club(club).filter(name="Herbs").count() == 1


def test_undo_create_deletes_untouched_quest(club_admin, gm_connection, club, item):
    conn, _ = gm_connection
    change, _ = _propose(
        conn,
        CREATE_KIND,
        {
            "name": "Herbs",
            "max_completions": 2,
            "requirements": [{"item_id": item.pk, "quantity": 1}],
            "rewards": [{"coins": 100}],
        },
    )
    change = approve(change, club_admin)
    quest_pk = change.target_id

    undo(change, club_admin)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REVERSED
    assert not Quest.objects.filter(pk=quest_pk).exists()


def test_undo_create_refuses_edited(club_admin, gm_connection, club, item):
    conn, _ = gm_connection
    change, _ = _propose(
        conn,
        CREATE_KIND,
        {
            "name": "Herbs",
            "max_completions": 2,
            "requirements": [{"item_id": item.pk, "quantity": 1}],
            "rewards": [{"coins": 100}],
        },
    )
    change = approve(change, club_admin)
    quest = change.target
    quest.description = "Edited after approval."
    quest.save()

    with pytest.raises(ChangeNotUndoable, match="edited after it was created"):
        undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED


def test_undo_create_refuses_requirements(club_admin, gm_connection, club, item):
    conn, _ = gm_connection
    item2 = Item.objects.create(club=club, name="Item Two", value_cp=20)
    change, _ = _propose(
        conn,
        CREATE_KIND,
        {
            "name": "Herbs",
            "max_completions": 2,
            "requirements": [{"item_id": item.pk, "quantity": 1}],
            "rewards": [{"coins": 100}],
        },
    )
    change = approve(change, club_admin)
    quest = change.target
    quest.requirements.create(item=item2, quantity=1)

    with pytest.raises(ChangeNotUndoable, match="requirements were changed after it was created"):
        undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED


def test_undo_create_refuses_rewards(club_admin, gm_connection, club, item):
    conn, _ = gm_connection
    change, _ = _propose(
        conn,
        CREATE_KIND,
        {
            "name": "Herbs",
            "max_completions": 2,
            "requirements": [{"item_id": item.pk, "quantity": 1}],
            "rewards": [{"coins": 100}],
        },
    )
    change = approve(change, club_admin)
    quest = change.target
    quest.rewards.create(item=item, quantity=1, coins=50)

    with pytest.raises(ChangeNotUndoable, match="rewards were changed after it was created"):
        undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED


def test_undo_create_refuses_completions(club_admin, gm_connection, club, character, item):
    conn, _ = gm_connection
    change, _ = _propose(
        conn,
        CREATE_KIND,
        {
            "name": "Herbs",
            "max_completions": 2,
            "requirements": [{"item_id": item.pk, "quantity": 1}],
            "rewards": [{"coins": 100}],
        },
    )
    change = approve(change, club_admin)
    quest = change.target
    QuestCompletion.objects.create(quest=quest, character=character, date=_today())

    with pytest.raises(ChangeNotUndoable, match="completed since it was created"):
        undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED


# =============================================================================
# Services: update
# =============================================================================


def test_approve_update_changes_fields(club_admin, gm_connection, club):
    conn, _ = gm_connection
    quest = _make_quest(club, "Herbs", max_completions=2, description="Old.")
    change, _ = _propose(conn, UPDATE_KIND, {"name": "Herbs", "max_completions": 5})
    change = approve(change, club_admin)
    change.refresh_from_db()

    quest.refresh_from_db()
    assert quest.max_completions == 5
    assert quest.description == "Old."
    assert change.applied["max_completions"] == 5
    assert change.target_id == quest.pk


def test_approve_update_replaces_requirements(club_admin, gm_connection, club, item):
    conn, _ = gm_connection
    item2 = Item.objects.create(club=club, name="Item Two", value_cp=20)
    quest = _make_quest(club, "Herbs", max_completions=2)
    quest.requirements.create(item=item, quantity=1)
    change, _ = _propose(
        conn,
        UPDATE_KIND,
        {"name": "Herbs", "requirements": [{"item_id": item2.pk, "quantity": 3}]},
    )
    change = approve(change, club_admin)
    change.refresh_from_db()

    quest.refresh_from_db()
    assert list(quest.requirements.values_list("item_id", "quantity")) == [(item2.pk, 3)]
    assert change.applied["requirements"] == [{"item_id": item2.pk, "quantity": 3}]


def test_approve_update_replaces_rewards(club_admin, gm_connection, club, item):
    conn, _ = gm_connection
    quest = _make_quest(club, "Herbs", max_completions=2)
    quest.rewards.create(item=item, quantity=1, coins=50)
    change, _ = _propose(
        conn,
        UPDATE_KIND,
        {"name": "Herbs", "rewards": [{"coins": 200}]},
    )
    change = approve(change, club_admin)
    change.refresh_from_db()

    quest.refresh_from_db()
    assert list(quest.rewards.values_list("item_id", "quantity", "coins")) == [(None, 0, 200)]
    assert change.applied["rewards"] == [{"item_id": None, "quantity": 0, "coins": 200}]


def test_approve_update_requirements_absent_leaves_unchanged(club_admin, gm_connection, club, item):
    conn, _ = gm_connection
    quest = _make_quest(club, "Herbs", max_completions=2)
    quest.requirements.create(item=item, quantity=1)
    change, _ = _propose(conn, UPDATE_KIND, {"name": "Herbs", "max_completions": 5})
    change = approve(change, club_admin)
    change.refresh_from_db()

    quest.refresh_from_db()
    assert quest.requirements.count() == 1
    assert quest.requirements.get().item_id == item.pk
    assert change.applied["requirements"] == [{"item_id": item.pk, "quantity": 1}]


def test_approve_update_rewards_absent_leaves_unchanged(club_admin, gm_connection, club, item):
    conn, _ = gm_connection
    quest = _make_quest(club, "Herbs", max_completions=2)
    quest.rewards.create(item=item, quantity=1, coins=50)
    change, _ = _propose(conn, UPDATE_KIND, {"name": "Herbs", "max_completions": 5})
    change = approve(change, club_admin)
    change.refresh_from_db()

    quest.refresh_from_db()
    assert quest.rewards.count() == 1
    assert quest.rewards.get().item_id == item.pk
    assert change.applied["rewards"] == [{"item_id": item.pk, "quantity": 1, "coins": 50}]


def test_approve_update_stale_requirements_refuses(club_admin, gm_connection, club, item):
    conn, _ = gm_connection
    quest = _make_quest(club, "Herbs", max_completions=2)
    change, _ = _propose(
        conn,
        UPDATE_KIND,
        {"name": "Herbs", "requirements": [{"item_id": item.pk, "quantity": 2}]},
    )
    # The requirements are edited after the proposal.
    quest.requirements.create(item=item, quantity=5)

    with pytest.raises(ChangeInvalid, match="changed since it was proposed"):
        approve(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING


def test_approve_update_stale_rewards_refuses(club_admin, gm_connection, club, item):
    conn, _ = gm_connection
    quest = _make_quest(club, "Herbs", max_completions=2)
    change, _ = _propose(
        conn,
        UPDATE_KIND,
        {"name": "Herbs", "rewards": [{"coins": 200}]},
    )
    # The rewards are edited after the proposal.
    quest.rewards.create(item=item, quantity=1, coins=50)

    with pytest.raises(ChangeInvalid, match="changed since it was proposed"):
        approve(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING


def test_approve_update_stale_refuses(club_admin, gm_connection, club):
    conn, _ = gm_connection
    quest = _make_quest(club, "Herbs", max_completions=2)
    change, _ = _propose(conn, UPDATE_KIND, {"name": "Herbs", "max_completions": 5})
    # The quest is edited after the proposal.
    quest.max_completions = 99
    quest.save()

    with pytest.raises(ChangeInvalid, match="changed since it was proposed"):
        approve(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING
    quest.refresh_from_db()
    assert quest.max_completions == 99


def test_undo_update_restores_snapshot(club_admin, gm_connection, club, item):
    conn, _ = gm_connection
    quest = _make_quest(club, "Herbs", max_completions=2, description="Old.")
    quest.requirements.create(item=item, quantity=1)
    change, _ = _propose(
        conn,
        UPDATE_KIND,
        {
            "name": "Herbs",
            "max_completions": 5,
            "description": "New.",
            "requirements": [{"item_id": item.pk, "quantity": 3}],
        },
    )
    change = approve(change, club_admin)

    undo(change, club_admin)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REVERSED
    quest.refresh_from_db()
    assert quest.max_completions == 2
    assert quest.description == "Old."
    assert list(quest.requirements.values_list("quantity", flat=True)) == [1]


def test_undo_update_refuses_edited(club_admin, gm_connection, club):
    conn, _ = gm_connection
    quest = _make_quest(club, "Herbs", max_completions=2)
    change, _ = _propose(conn, UPDATE_KIND, {"name": "Herbs", "max_completions": 5})
    change = approve(change, club_admin)
    quest.max_completions = 7
    quest.save()

    with pytest.raises(ChangeNotUndoable, match="edited after it was updated"):
        undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED
    quest.refresh_from_db()
    assert quest.max_completions == 7


def test_undo_update_restores_requirements(club_admin, gm_connection, club, item):
    conn, _ = gm_connection
    item2 = Item.objects.create(club=club, name="Item Two", value_cp=20)
    quest = _make_quest(club, "Herbs", max_completions=2)
    quest.requirements.create(item=item, quantity=1)
    change, _ = _propose(
        conn,
        UPDATE_KIND,
        {"name": "Herbs", "requirements": [{"item_id": item2.pk, "quantity": 3}]},
    )
    change = approve(change, club_admin)

    undo(change, club_admin)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REVERSED
    quest.refresh_from_db()
    assert list(quest.requirements.values_list("item_id", "quantity")) == [(item.pk, 1)]


def test_undo_update_refuses_requirements_edited(club_admin, gm_connection, club, item):
    conn, _ = gm_connection
    quest = _make_quest(club, "Herbs", max_completions=2)
    change, _ = _propose(conn, UPDATE_KIND, {"name": "Herbs", "max_completions": 5})
    change = approve(change, club_admin)
    quest.requirements.create(item=item, quantity=1)

    with pytest.raises(ChangeNotUndoable, match="requirements were changed after it was updated"):
        undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED


def test_undo_update_refuses_rewards_edited(club_admin, gm_connection, club, item):
    conn, _ = gm_connection
    quest = _make_quest(club, "Herbs", max_completions=2)
    change, _ = _propose(conn, UPDATE_KIND, {"name": "Herbs", "max_completions": 5})
    change = approve(change, club_admin)
    quest.rewards.create(item=item, quantity=1, coins=50)

    with pytest.raises(ChangeNotUndoable, match="rewards were changed after it was updated"):
        undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED


def test_undo_update_refuses_completions(club_admin, gm_connection, club, character, item):
    conn, _ = gm_connection
    quest = _make_quest(club, "Herbs", max_completions=2)
    change, _ = _propose(
        conn,
        UPDATE_KIND,
        {"name": "Herbs", "rewards": [{"coins": 200}]},
    )
    change = approve(change, club_admin)
    QuestCompletion.objects.create(quest=quest, character=character, date=_today())

    with pytest.raises(ChangeNotUndoable, match="completed since it was updated"):
        undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED


# =============================================================================
# Services: retire
# =============================================================================


def test_approve_retire_sets_end_date_never_deletes(club_admin, gm_connection, club):
    conn, _ = gm_connection
    quest = _make_quest(club, "Herbs")
    change, _ = _propose(conn, RETIRE_KIND, {"name": "Herbs", "end_date": "2026-01-01"})
    change = approve(change, club_admin)
    change.refresh_from_db()

    quest.refresh_from_db()
    assert quest.end_date == date(2026, 1, 1)
    assert Quest.objects.filter(pk=quest.pk).exists()  # never deleted
    assert change.applied == {"end_date": "2026-01-01"}


def test_approve_retire_defaults_end_date_today(club_admin, gm_connection, club):
    conn, _ = gm_connection
    _make_quest(club, "Herbs")
    change, _ = _propose(conn, RETIRE_KIND, {"name": "Herbs"})
    change = approve(change, club_admin)
    quest = change.target
    quest.refresh_from_db()
    assert quest.end_date == _today()


def test_approve_retire_stale_refuses(club_admin, gm_connection, club):
    conn, _ = gm_connection
    quest = _make_quest(club, "Herbs")
    change, _ = _propose(conn, RETIRE_KIND, {"name": "Herbs", "end_date": "2026-01-01"})
    # The end date is edited after the proposal.
    quest.end_date = date(2026, 2, 1)
    quest.save()

    with pytest.raises(ChangeInvalid, match="changed since it was proposed"):
        approve(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING
    quest.refresh_from_db()
    assert quest.end_date == date(2026, 2, 1)


def test_undo_retire_restores_end_date(club_admin, gm_connection, club):
    conn, _ = gm_connection
    quest = _make_quest(club, "Herbs", end_date=date(2026, 3, 1))
    change, _ = _propose(conn, RETIRE_KIND, {"name": "Herbs", "end_date": "2026-01-01"})
    change = approve(change, club_admin)

    undo(change, club_admin)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REVERSED
    quest.refresh_from_db()
    assert quest.end_date == date(2026, 3, 1)


def test_undo_retire_refuses_edited(club_admin, gm_connection, club):
    conn, _ = gm_connection
    quest = _make_quest(club, "Herbs")
    change, _ = _propose(conn, RETIRE_KIND, {"name": "Herbs", "end_date": "2026-01-01"})
    change = approve(change, club_admin)
    quest.end_date = date(2026, 5, 1)
    quest.save()

    with pytest.raises(ChangeNotUndoable, match="edited after it was retired"):
        undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED


def test_undo_retire_ignores_completions(club_admin, gm_connection, club, character):
    """Retire undo does not care about completions; only end_date matters."""
    conn, _ = gm_connection
    quest = _make_quest(club, "Herbs")
    change, _ = _propose(conn, RETIRE_KIND, {"name": "Herbs", "end_date": "2026-01-01"})
    change = approve(change, club_admin)
    QuestCompletion.objects.create(quest=quest, character=character, date=_today())

    # This should succeed - retire undo only checks end_date
    undo(change, club_admin)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REVERSED
    quest.refresh_from_db()
    assert quest.end_date is None


# =============================================================================
# Undo guards
# =============================================================================


@pytest.mark.parametrize("status", ["pending", "rejected"])
def test_undo_not_approved(club_admin, gm_connection, make_change, status):
    conn, _ = gm_connection
    change = make_change(
        connection=conn,
        kind=UPDATE_KIND,
        payload={"name": "Herbs", "max_completions": 2},
        before={"name": "Herbs", "max_completions": 1},
        applied={"name": "Herbs", "max_completions": 2},
        status=status,
    )
    with pytest.raises(ChangeNotApplicable):
        undo(change, club_admin)
    change.refresh_from_db()
    assert change.status == status


# =============================================================================
# Scoping
# =============================================================================


def test_find_quest_other_club_not_visible(gm_connection, club, other_club):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_update import find_quest

    _make_quest(other_club, "Herbs")
    assert find_quest(conn.club, "Herbs") is None


def test_create_other_club_no_clash(gm_connection, club, other_club, item):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_create import validate

    _make_quest(other_club, "Herbs")  # active in other club
    cleaned = validate(
        conn.club,
        {
            "name": "Herbs",
            "requirements": [{"item_id": item.pk, "quantity": 1}],
            "rewards": [{"coins": 100}],
        },
    )
    assert cleaned["name"] == "Herbs"


# =============================================================================
# Atomic: failing apply leaves no quest and change pending
# =============================================================================


def test_approve_create_atomic_on_failure(club_admin, gm_connection, club, item):
    """If an item is retired between propose and approve, the quest
    is not created and change stays pending."""
    conn, _ = gm_connection
    change, _ = _propose(
        conn,
        CREATE_KIND,
        {
            "name": "Herbs",
            "requirements": [{"item_id": item.pk, "quantity": 1}],
            "rewards": [{"coins": 100}],
        },
    )
    # The item is retired between propose and approve.
    item.retired = True
    item.save()

    with pytest.raises(ChangeInvalid):
        approve(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING
    assert Quest.objects.for_club(club).count() == 0


# =============================================================================
# Audit: PROPOSE, APPROVE, UNDO rows exist in TokenAuditLog
# =============================================================================


def test_audit_propose_approve_undo(club_admin, gm_connection, club, item):
    from agent_access.services.audit import TokenAuditLog

    conn, _ = gm_connection
    change, _ = _propose(
        conn,
        CREATE_KIND,
        {
            "name": "Herbs",
            "requirements": [{"item_id": item.pk, "quantity": 1}],
            "rewards": [{"coins": 100}],
        },
        key="audit-test",
    )
    logs = TokenAuditLog.objects.filter(connection=conn)
    assert logs.filter(action=TokenAuditLog.Action.PROPOSE).exists()

    change = approve(change, club_admin)
    logs = TokenAuditLog.objects.filter(connection=conn)
    assert logs.filter(action=TokenAuditLog.Action.APPROVE).exists()

    undo(change, club_admin)
    logs = TokenAuditLog.objects.filter(connection=conn)
    assert logs.filter(action=TokenAuditLog.Action.UNDO).exists()


# =============================================================================
# Diff rows
# =============================================================================


def test_diff_create_shows_before_dash(gm_connection, item):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_create import diff

    change = ProposedChange(
        club=conn.club,
        connection=conn,
        kind=CREATE_KIND,
        payload={
            "name": "Herbs",
            "max_completions": 2,
            "requirements": [{"item_id": item.pk, "quantity": 5}],
            "rewards": [{"coins": 100}],
        },
        status=ProposedChange.Status.PENDING,
    )
    rows = {r.label: r for r in diff(change)}
    assert rows["Name"].before == "—"
    assert rows["Name"].after == "Herbs"
    assert rows["Max completions"].after == "2"
    assert rows["Start date"].after == "—"
    assert "Requirement 1" in rows
    assert rows["Requirement 1"].before == "—"
    assert "Reward 1" in rows
    assert rows["Reward 1"].before == "—"


def test_diff_update_shows_before_and_after(gm_connection, club, item):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_update import diff

    change = ProposedChange(
        club=conn.club,
        connection=conn,
        kind=UPDATE_KIND,
        payload={"name": "Herbs", "max_completions": 5},
        before={
            "name": "Herbs",
            "max_completions": 2,
            "description": "",
            "start_date": None,
            "end_date": None,
            "max_per_character": None,
            "requirements": [],
            "rewards": [],
        },
        status=ProposedChange.Status.PENDING,
    )
    rows = {r.label: r for r in diff(change)}
    assert rows["Max completions"].before == "2"
    assert rows["Max completions"].after == "5"
    assert rows["Description"].before == "—"
    assert rows["Description"].after == "—"


def test_diff_create_requirement_and_reward_rows(gm_connection, club, item):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_create import diff

    change = ProposedChange(
        club=conn.club,
        connection=conn,
        kind=CREATE_KIND,
        payload={
            "name": "Herbs",
            "requirements": [{"item_id": item.pk, "quantity": 5}],
            "rewards": [{"item_id": item.pk, "quantity": 2, "coins": 50}, {"coins": 100}],
        },
        status=ProposedChange.Status.PENDING,
    )
    rows = {r.label: r for r in diff(change)}
    assert rows["Requirement 1"].before == "—"
    assert f"5 x {item.name}" in rows["Requirement 1"].after
    assert rows["Reward 1"].before == "—"
    assert f"2 x {item.name}" in rows["Reward 1"].after
    assert "50 cp" in rows["Reward 1"].after
    assert rows["Reward 2"].before == "—"
    assert "100 cp" in rows["Reward 2"].after


def test_diff_retire_shows_end_date(gm_connection, club):
    conn, _ = gm_connection
    from agent_access.change_kinds.quest_retire import diff

    change = ProposedChange(
        club=conn.club,
        connection=conn,
        kind=RETIRE_KIND,
        payload={"name": "Herbs", "end_date": "2026-01-01"},
        before={"end_date": None},
        status=ProposedChange.Status.PENDING,
    )
    rows = {r.label: r for r in diff(change)}
    assert rows["End date"].before == "—"
    assert rows["End date"].after == "2026-01-01"


# =============================================================================
# MCP: read tools
# =============================================================================


def test_list_quests_only_this_club(
    call, gm_connection, other_club_gm_connection, club, other_club
):
    _make_quest(club, "Herbs")
    _make_quest(club, "Mushrooms")
    _make_quest(other_club, "Other Club Quest")
    _, res = call(gm_connection[1], "list_quests", status="all")
    assert [q["name"] for q in res["structuredContent"]["quests"]] == ["Herbs", "Mushrooms"]
    _, res = call(other_club_gm_connection[1], "list_quests")
    assert [q["name"] for q in res["structuredContent"]["quests"]] == ["Other Club Quest"]


def test_list_quests_status(call, gm_connection, club):
    import sys

    q1 = _make_quest(club, "Upcoming", start_date=_today() + timedelta(days=2))
    q2 = _make_quest(club, "Ended", end_date=_today() - timedelta(days=1))
    q3 = _make_quest(club, "Live")
    print(f"DEBUG: Created quests: {q1.pk}, {q2.pk}, {q3.pk}", file=sys.stderr)
    print(f"DEBUG: Club quests count: {Quest.objects.for_club(club).count()}", file=sys.stderr)
    for q in Quest.objects.for_club(club):
        print(
            f"DEBUG: Quest {q.pk}: {q.name}, start={q.start_date}, end={q.end_date}",
            file=sys.stderr,
        )
    _, res = call(gm_connection[1], "list_quests", status="all")
    print(f"DEBUG: res = {res}", file=sys.stderr)
    quests = res["structuredContent"]["quests"]
    print(f"DEBUG: quests = {quests}", file=sys.stderr)
    statuses = {q["name"]: q["status"] for q in quests}
    assert statuses["Upcoming"] == "upcoming"
    assert statuses["Ended"] == "ended"
    assert statuses["Live"] == "live"


def test_get_quest_in_club(call, gm_connection, club):
    quest = _make_quest(club, "Herbs", max_completions=4)
    _, res = call(gm_connection[1], "get_quest", quest_id=quest.pk)
    data = res["structuredContent"]
    assert data["id"] == quest.pk
    assert data["name"] == "Herbs"
    assert data["max_completions"] == 4
    assert data["status"] == "live"


def test_get_quest_other_club_error(call, gm_connection, other_club):
    quest = _make_quest(other_club, "Other")
    err, res = call(gm_connection[1], "get_quest", quest_id=quest.pk)
    assert err and f"No quest with id {quest.pk} in this club." in res["content"][0]["text"]


def test_get_quest_unknown_error(call, gm_connection):
    err, res = call(gm_connection[1], "get_quest", quest_id=9999)
    assert err and "No quest with id 9999 in this club." in res["content"][0]["text"]


# =============================================================================
# MCP: propose create
# =============================================================================


def test_mcp_propose_create_ok(call, gm_connection, club, item):
    conn, secret = gm_connection
    before = Quest.objects.for_club(club).count()
    err, res = call(
        secret,
        "propose_quest",
        name="Herbs",
        description="Fresh.",
        max_completions=2,
        requirements=[{"item_id": item.pk, "quantity": 1}],
        rewards=[{"coins": 100}],
        note="please",
    )
    assert not err
    data = res["structuredContent"]
    assert data["created"] is True
    assert data["kind"] == CREATE_KIND
    assert data["status"] == "pending"
    assert data["payload"]["name"] == "Herbs"
    assert data["payload"]["max_completions"] == 2
    assert data["proposed_change_id"] == ProposedChange.objects.get().pk
    assert Quest.objects.for_club(club).count() == before  # no row yet


def test_mcp_propose_create_defaults(call, gm_connection, item):
    _, secret = gm_connection
    _, res = call(
        secret,
        "propose_quest",
        name="Minimal",
        requirements=[{"item_id": item.pk, "quantity": 1}],
        rewards=[{"coins": 100}],
    )
    p = res["structuredContent"]["payload"]
    assert p["name"] == "Minimal"
    assert p["description"] == ""
    assert p["start_date"] is None
    assert p["end_date"] is None
    assert p["max_completions"] is None
    assert p["max_per_character"] is None
    assert p["requirements"] == [{"item_id": item.pk, "quantity": 1}]
    assert p["rewards"] == [{"item_id": None, "quantity": 0, "coins": 100}]


def test_mcp_propose_create_with_requirements_and_rewards(call, gm_connection, club, item):
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_quest",
        name="Herbs",
        requirements=[{"item_id": item.pk, "quantity": 5}],
        rewards=[{"item_id": item.pk, "quantity": 2, "coins": 50}, {"coins": 100}],
    )
    assert not err
    data = res["structuredContent"]
    assert data["created"] is True
    assert data["payload"]["requirements"] == [{"item_id": item.pk, "quantity": 5}]
    assert data["payload"]["rewards"] == [
        {"item_id": item.pk, "quantity": 2, "coins": 50},
        {"item_id": None, "quantity": 0, "coins": 100},
    ]
    assert Quest.objects.for_club(club).count() == 0  # no row yet


def test_mcp_propose_create_bad_item_id(call, gm_connection, item):
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_quest",
        name="Herbs",
        requirements=[{"item_id": 99999, "quantity": 1}],
        rewards=[{"coins": 100}],
    )
    assert err
    assert "Unknown item id" in res["content"][0]["text"]
    assert not ProposedChange.objects.exists()


def test_mcp_propose_create_name_clash(call, gm_connection, club, item):
    _make_quest(club, "Active Herbs")
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_quest",
        name="ACTIVE HERBS",
        requirements=[{"item_id": item.pk, "quantity": 1}],
        rewards=[{"coins": 100}],
    )
    assert err
    assert "already exists" in res["content"][0]["text"].lower()
    assert not ProposedChange.objects.exists()


def test_mcp_propose_create_validation_errors(call, gm_connection, item):
    _, secret = gm_connection
    for args, expected in (
        (
            {
                "name": "  ",
                "requirements": [{"item_id": item.pk, "quantity": 1}],
                "rewards": [{"coins": 100}],
            },
            "name is required",
        ),
        (
            {
                "name": "x" * 201,
                "requirements": [{"item_id": item.pk, "quantity": 1}],
                "rewards": [{"coins": 100}],
            },
            "name must be at most 200",
        ),
        (
            {
                "name": "a",
                "description": "x" * 5001,
                "requirements": [{"item_id": item.pk, "quantity": 1}],
                "rewards": [{"coins": 100}],
            },
            "description must be at most 5000",
        ),
        (
            {
                "name": "a",
                "max_completions": 0,
                "requirements": [{"item_id": item.pk, "quantity": 1}],
                "rewards": [{"coins": 100}],
            },
            "max_completions",
        ),
        (
            {
                "name": "a",
                "max_per_character": 0,
                "requirements": [{"item_id": item.pk, "quantity": 1}],
                "rewards": [{"coins": 100}],
            },
            "max_per_character",
        ),
        (
            {
                "name": "a",
                "start_date": "2026-12-31",
                "end_date": "2026-01-01",
                "requirements": [{"item_id": item.pk, "quantity": 1}],
                "rewards": [{"coins": 100}],
            },
            "end date",
        ),
        (
            {
                "name": "a",
                "requirements": [{"item_id": item.pk, "quantity": 0}],
                "rewards": [{"coins": 100}],
            },
            "quantity",
        ),
        ({"name": "a", "requirements": [], "rewards": [{"coins": 100}]}, "requirement"),
        (
            {"name": "a", "requirements": [{"item_id": item.pk, "quantity": 1}], "rewards": []},
            "reward",
        ),
    ):
        err, res = call(secret, "propose_quest", **args)
        assert err, args
        assert expected.lower() in res["content"][0]["text"].lower()
    assert not ProposedChange.objects.exists()


def test_mcp_propose_create_idempotency(call, gm_connection, item):
    _, secret = gm_connection
    _, a = call(
        secret,
        "propose_quest",
        name="Herbs",
        requirements=[{"item_id": item.pk, "quantity": 1}],
        rewards=[{"coins": 100}],
        idempotency_key="abc123",
    )
    _, b = call(
        secret,
        "propose_quest",
        name="Herbs",
        requirements=[{"item_id": item.pk, "quantity": 1}],
        rewards=[{"coins": 100}],
        idempotency_key="abc123",
    )
    assert b["structuredContent"]["created"] is False
    assert (
        b["structuredContent"]["proposed_change_id"] == a["structuredContent"]["proposed_change_id"]
    )
    assert ProposedChange.objects.count() == 1


def test_mcp_propose_create_repeat_pending_name(call, gm_connection, item):
    _, secret = gm_connection
    _, a = call(
        secret,
        "propose_quest",
        name="Herbs",
        requirements=[{"item_id": item.pk, "quantity": 1}],
        rewards=[{"coins": 100}],
    )
    _, b = call(
        secret,
        "propose_quest",
        name="HERBS",
        description="diff",
        requirements=[{"item_id": item.pk, "quantity": 1}],
        rewards=[{"coins": 100}],
    )
    assert b["structuredContent"]["created"] is False
    assert (
        b["structuredContent"]["proposed_change_id"] == a["structuredContent"]["proposed_change_id"]
    )
    assert ProposedChange.objects.count() == 1


def test_mcp_propose_create_limit_20(call, gm_connection, item):
    _, secret = gm_connection
    for i in range(20):
        _, res = call(
            secret,
            "propose_quest",
            name=f"Herbs {i}",
            requirements=[{"item_id": item.pk, "quantity": 1}],
            rewards=[{"coins": 100}],
        )
        assert res["structuredContent"]["created"] is True
    err, res = call(
        secret,
        "propose_quest",
        name="Herbs 21",
        requirements=[{"item_id": item.pk, "quantity": 1}],
        rewards=[{"coins": 100}],
    )
    assert err
    assert "at most 20 pending" in res["content"][0]["text"].lower()


# =============================================================================
# MCP: propose update
# =============================================================================


def test_mcp_propose_update_ok(call, gm_connection, club):
    conn, secret = gm_connection
    _make_quest(club, "Herbs", max_completions=2)
    err, res = call(secret, "propose_quest_update", name="Herbs", max_completions=5)
    assert not err
    assert res["structuredContent"]["created"] is True
    assert res["structuredContent"]["kind"] == UPDATE_KIND
    assert Quest.objects.get(name="Herbs").max_completions == 2  # unchanged until approval


def test_mcp_propose_update_no_field(call, gm_connection, club):
    _make_quest(club, "Herbs")
    _, secret = gm_connection
    err, res = call(secret, "propose_quest_update", name="Herbs")
    assert err
    assert "at least one" in res["content"][0]["text"].lower()


def test_mcp_propose_update_unknown_quest(call, gm_connection):
    _, secret = gm_connection
    err, res = call(secret, "propose_quest_update", name="Missing", max_completions=2)
    assert err and "No quest" in res["content"][0]["text"]


# =============================================================================
# MCP: propose retire
# =============================================================================


def test_mcp_propose_retire_ok(call, gm_connection, club):
    conn, secret = gm_connection
    _make_quest(club, "Herbs")
    err, res = call(secret, "propose_quest_retire", name="Herbs")
    assert not err
    assert res["structuredContent"]["created"] is True
    assert res["structuredContent"]["kind"] == RETIRE_KIND
    assert res["structuredContent"]["payload"]["end_date"] == _today().isoformat()
    assert Quest.objects.get(name="Herbs").end_date is None  # unchanged until approval


# =============================================================================
# MCP: tool registration and descriptions
# =============================================================================


def test_mcp_tools_list_includes_quest_tools(mcp_raw, gm_connection):
    _, secret = gm_connection
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
    result = mcp_raw(secret, body).json()["result"]
    tool_names = [t["name"] for t in result["tools"]]
    for tool in (
        "list_quests",
        "get_quest",
        "propose_quest",
        "propose_quest_update",
        "propose_quest_retire",
    ):
        assert tool in tool_names
    propose = next(t for t in result["tools"] if t["name"] == "propose_quest")
    props = propose.get("inputSchema", {}).get("properties", {})
    assert "ctx" not in props
    assert "mcp_ctx" not in props


def test_mcp_tool_descriptions_contain_coin_unit(mcp_raw, gm_connection):
    _, secret = gm_connection
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
    result = mcp_raw(secret, body).json()["result"]
    for tool_name in ("propose_quest", "propose_quest_update", "propose_quest_retire"):
        tool = next(t for t in result["tools"] if t["name"] == tool_name)
        assert "Coin amounts are in copper" in tool.get("description", "")
        assert "10 cp = 1 sp" in tool.get("description", "")
        assert "10 sp = 1 gp" in tool.get("description", "")
        assert "10 gp = 1 pp" in tool.get("description", "")


# =============================================================================
# MCP: scoping
# =============================================================================


def test_mcp_propose_create_other_club_invisible(
    call, gm_connection, other_club, other_club_gm_connection, item
):
    """Proposing a quest in one club doesn't affect another club's quest list."""
    conn, secret = gm_connection
    _, res = call(
        secret,
        "propose_quest",
        name="Herbs",
        requirements=[{"item_id": item.pk, "quantity": 1}],
        rewards=[{"coins": 100}],
    )
    assert res["structuredContent"]["created"] is True

    # Check the other club doesn't see it
    _, other_secret = other_club_gm_connection
    _, res = call(other_secret, "list_quests")
    names = [q["name"] for q in res["structuredContent"]["quests"]]
    assert "Herbs" not in names


# =============================================================================
# Review page: GET change detail for each kind shows a table and preview
# =============================================================================


def _login_club_admin(client, club_admin):
    """Log in the client as the club admin user.

    club_admin is a User object (from the club_admin fixture which returns _member -> User).
    """
    client.force_login(club_admin)
    return client


def test_review_page_create_shows_diff_and_preview(gm_connection, club_admin, client, club, item):
    conn, _ = gm_connection
    change, _ = _propose(
        conn,
        CREATE_KIND,
        {
            "name": "Herbs",
            "description": "Find herbs.",
            "requirements": [{"item_id": item.pk, "quantity": 5}],
            "rewards": [{"coins": 100}],
        },
    )
    _login_club_admin(client, club_admin)
    response = client.get(f"/c/{club.slug}/agent/proposed-changes/{change.pk}/")
    assert response.status_code == 200
    content = response.content.decode()
    assert "Herbs" in content
    assert "Find herbs" in content
    assert "Requirements" in content
    assert "Rewards" in content
    assert "100 cp" in content
    assert "coin_unit_sentence" in content.lower() or "copper" in content.lower()


def test_review_page_update_shows_diff_and_preview(gm_connection, club_admin, client, club, item):
    conn, _ = gm_connection
    _make_quest(club, "Herbs", max_completions=2)
    change, _ = _propose(conn, UPDATE_KIND, {"name": "Herbs", "max_completions": 5})
    _login_club_admin(client, club_admin)
    response = client.get(f"/c/{club.slug}/agent/proposed-changes/{change.pk}/")
    assert response.status_code == 200
    content = response.content.decode()
    assert "Herbs" in content
    assert "Max completions" in content
    assert "2" in content and "5" in content


def test_review_page_retire_shows_diff_and_preview(gm_connection, club_admin, client, club):
    conn, _ = gm_connection
    _make_quest(club, "Herbs")
    change, _ = _propose(conn, RETIRE_KIND, {"name": "Herbs", "end_date": "2026-01-01"})
    _login_club_admin(client, club_admin)
    response = client.get(f"/c/{club.slug}/agent/proposed-changes/{change.pk}/")
    assert response.status_code == 200
    content = response.content.decode()
    assert "Herbs" in content
    assert "End date" in content
    assert "2026-01-01" in content


def test_review_page_retire_shows_requirements_and_rewards(
    gm_connection, club_admin, client, club, item
):
    """Retire preview shows the live quest's requirements and rewards."""
    conn, _ = gm_connection
    quest = _make_quest(club, "Herbs", description="Find wild herbs.")
    QuestRequirement.objects.create(quest=quest, item=item, quantity=1)
    QuestReward.objects.create(quest=quest, item=item, quantity=1, coins=50)
    change, _ = _propose(conn, RETIRE_KIND, {"name": "Herbs", "end_date": "2026-01-01"})
    _login_club_admin(client, club_admin)
    response = client.get(f"/c/{club.slug}/agent/proposed-changes/{change.pk}/")
    assert response.status_code == 200
    content = response.content.decode()
    assert "Herbs" in content
    assert item.name in content
    assert "50 cp" in content
    assert "No requirements yet" not in content
    assert "No rewards yet" not in content


def test_review_page_update_empty_description_shows_new_empty(
    gm_connection, club_admin, client, club
):
    """Update with an empty description shows empty, not old text, in the preview card."""
    conn, _ = gm_connection
    _make_quest(club, "Herbs", description="Old desc text")
    change, _ = _propose(conn, UPDATE_KIND, {"name": "Herbs", "description": ""})
    _login_club_admin(client, club_admin)
    response = client.get(f"/c/{club.slug}/agent/proposed-changes/{change.pk}/")
    assert response.status_code == 200
    content = response.content.decode()
    # Isolate the Quest preview card: it starts at <dl class="wm-dl wm-item-detail">
    card_start = content.find('<dl class="wm-dl wm-item-detail">')
    card_end = content.find("</dl>", card_start)
    card = content[card_start:card_end] if card_start >= 0 else content
    # Old description must not appear inside the preview card
    assert "Old desc text" not in card
    # Empty description hides the row entirely
    assert "<dt>Description</dt>" not in card
    # Diff table before column legitimately still shows old text
    assert "Old desc text" in content
