import json

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.dashboard_providers import DowntimeDashboardProvider
from agent_access.change_kinds.downtime_action import entries_snapshot, replace_entries
from downtime import services
from downtime.ev import expected_value_cp
from downtime.models import DowntimeAction, DowntimeEntry, DowntimeResult
from downtime.wheel import wheel_payload
from items.services import item_is_referenced
from items.where_used import item_usage

pytestmark = [pytest.mark.django_db, pytest.mark.story("D12")]


@pytest.fixture
def outcome_entry(action, make_adventure, item):
    root = make_adventure(
        action,
        {
            "text": "Enter the woods",
            "choices": [
                {
                    "label": "Follow",
                    "goes_to": {
                        "outcome": {
                            "entries": [
                                {
                                    "label": "Hidden pelt",
                                    "shown": False,
                                    "items": [{"item": item, "quantity": 1}],
                                }
                            ]
                        }
                    },
                }
            ],
        },
    )
    return root.choices.get().outcome.entries.get()


@pytest.fixture
def plain_action(club):
    """A genuine plain action with no adventure."""
    action = DowntimeAction.objects.create(
        club=club, name="Plain job", start_date=timezone.now().date()
    )
    DowntimeEntry.objects.create(action=action, label="Plain reward", weight=3, coins=10, order=0)
    DowntimeEntry.objects.create(action=action, label="Nothing", weight=1, order=1)
    return action


def test_plain_play_filters_and_rewards(login, player, plain_action):
    """Test that plain actions show D10 table with rewards and chances."""
    response = login(player).get(
        reverse("downtime:play", args=[plain_action.club.slug]),
        {
            "reward": "coins",
        },
    )
    assert response.status_code == 200
    html = response.content.decode()
    assert plain_action.name in html
    assert "Plain reward" in html
    assert "75.0%" in html


def test_adventure_action_shows_awards_summary(login, player, character, action, outcome_entry):
    """Test that adventure actions now appear in the play view with awards summary."""
    response = login(player).get(reverse("downtime:play", args=[action.club.slug]))
    assert response.status_code == 200
    html = response.content.decode()
    # Adventure action should now appear
    assert action.name in html
    # Should show awards summary (visible rewards + secret count)
    assert "other potential items" in html
    # Empty action should not appear
    DowntimeAction.objects.create(club=action.club, name="Empty job")
    assert "Empty job" not in html
    # Dashboard should still not show adventure actions for spend
    provider = DowntimeDashboardProvider()
    assert not provider.should_show(None, action.club, character, None)
    assert provider.get_context(None, action.club, character, None)["actions"] == []
    with pytest.raises(services.DowntimeError, match="has an adventure"):
        services.spend(character, action, player)


def test_plain_spend_and_wheel_use_only_plain_table(
    action, player, character, entries, outcome_entry
):
    class PickFirst:
        def choices(self, population, weights=None, k=1):
            assert list(population) == entries
            return population[:1]

    services.award(character, 2)
    result = services.spend(character, action, player, rng=PickFirst())
    assert result.entry == entries[0]
    assert {row["label"] for row in wheel_payload(result)["slices"]} == {"Bread", "Nothing"}
    assert expected_value_cp(action.plain_rows()) == 7
    adventure_result = DowntimeResult.objects.create(
        action=action, character=character, entry=outcome_entry
    )
    assert [row["label"] for row in wheel_payload(adventure_result)["slices"]] == [
        outcome_entry.label
    ]


def test_admin_counts_and_edits_only_plain_rows(login, club_admin, action, entries, outcome_entry):
    client = login(club_admin)
    listing = client.get(reverse("downtime:actions", args=[action.club.slug]))
    assert listing.context["rows"][0]["count"] == len(entries)
    edit = client.get(reverse("downtime:action_edit", args=[action.club.slug, action.pk]))
    assert edit.status_code == 200
    assert outcome_entry.label not in edit.content.decode()


def test_agenda_still_shows_adventure_only_action(login, club_admin, action, outcome_entry):
    response = login(club_admin).get(reverse("downtime:agenda", args=[action.club.slug]))
    assert response.status_code == 200
    assert action.name in response.content.decode()


@pytest.mark.story("A64")
def test_mcp_plain_table_read_and_replacement_preserve_outcome(
    action, entries, outcome_entry, item, mcp, gm_connection
):
    labels = [entry.label for entry in entries]
    _, secret = gm_connection
    status, result = mcp(secret, "get_downtime_action", action_id=action.pk)
    assert status == 200
    assert not result.get("isError")
    detail = json.loads(result["content"][0]["text"])
    assert [row["label"] for row in detail["entries"]] == labels
    assert [row["label"] for row in entries_snapshot(action)] == labels

    replace_entries(action, [{"label": "New reward", "coins": 0, "weight": 1}])
    assert action.plain_entries().get().label == "New reward"
    outcome_entry.refresh_from_db()
    assert outcome_entry.outcome_id is not None
    report = item_usage(action.club, item, can_see_gm=True)
    assert [row["entry_id"] for row in report["downtime_rewards"]] == [outcome_entry.pk]
    assert item_is_referenced(item)


def test_dashboard_confirmation_uses_plain_table(
    login, player, character, action, entries, outcome_entry
):
    services.award(character, 2)
    provider = DowntimeDashboardProvider()
    assert provider.should_show(None, action.club, character, None)
    actions = provider.get_context(None, action.club, character, None)["actions"]
    assert [row["action"] for row in actions] == [action]
    response = login(player).get(actions[0]["spend_url"], HTTP_HX_REQUEST="true")
    assert response.status_code == 200
    assert entries[0].label in response.content.decode()
    assert outcome_entry.label not in response.content.decode()
