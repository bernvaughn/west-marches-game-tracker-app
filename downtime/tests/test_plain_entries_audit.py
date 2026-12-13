import json

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.dashboard_providers import DowntimeDashboardProvider
from agent_access.change_kinds.downtime_action import entries_snapshot, replace_entries
from downtime import services
from downtime.ev import expected_value_cp
from downtime.models import DowntimeAction, DowntimeEntry, DowntimeResult
from downtime.wheel import NEUTRAL, wheel_payload
from items.services import item_is_referenced
from items.where_used import item_usage
from ledger.services import Line, record
from tests.html_utils import visible_text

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
    # A secret entry reads "?" on the wheel until it is won and revealed.
    assert [row["label"] for row in wheel_payload(adventure_result)["slices"]] == ["?"]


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


def _make_outcome_action(action, make_adventure, secret_labels):
    """Build an adventure action whose single outcome shows `secret_labels` in secret."""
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
                                {"label": "Shown pelt", "shown": True, "weight": 1},
                                *[
                                    {"label": label, "shown": False, "weight": 1}
                                    for label in secret_labels
                                ],
                            ]
                        }
                    },
                }
            ],
        },
    )
    return root.choices.get().outcome


@pytest.mark.story("D20")
def test_wheel_payload_redacts_secret_slices(character, action, make_adventure):
    outcome = _make_outcome_action(action, make_adventure, ["Secret pelt", "Secret coin"])
    secret = outcome.entries.filter(shown=False).first()
    result = DowntimeResult.objects.create(action=action, character=character, entry=secret)
    payload = wheel_payload(result)
    labels = [row["label"] for row in payload["slices"]]
    assert labels.count("?") == 2
    assert labels.count("Shown pelt") == 1
    assert secret.label not in labels
    assert all(row["colour"] == NEUTRAL for row in payload["slices"] if row["label"] == "?")


@pytest.mark.story("D20")
def test_spinning_response_hides_secret_label(
    login, club, player, character, action, make_adventure
):
    outcome = _make_outcome_action(action, make_adventure, ["Secret pelt"])
    secret = outcome.entries.filter(shown=False).first()
    result = DowntimeResult.objects.create(action=action, character=character, entry=secret)
    body = (
        login(player)
        .get(reverse("downtime:replay", args=[club.slug, result.pk]), HTTP_HX_REQUEST="true")
        .content.decode()
    )
    assert "data-downtime-wheel" in body
    assert result.entry.label not in body
    assert secret.label not in body
    assert "?" in body
    assert reverse("downtime:result", args=[club.slug, result.pk]) in body


@pytest.mark.story("D20")
def test_result_get_reveals_only_saved_winner(
    login, club, player, character, action, make_adventure
):
    outcome = _make_outcome_action(action, make_adventure, ["Secret pelt"])
    secret = outcome.entries.filter(shown=False).first()
    shown = outcome.entries.get(shown=True)
    # A secret winner is revealed on the result page (full page / after the fetch).
    secret_result = DowntimeResult.objects.create(action=action, character=character, entry=secret)
    page = (
        login(player)
        .get(reverse("downtime:result", args=[club.slug, secret_result.pk]))
        .content.decode()
    )
    assert secret.label in page
    assert shown.label not in page
    # A shown winner is revealed too.
    shown_result = DowntimeResult.objects.create(action=action, character=character, entry=shown)
    page = (
        login(player)
        .get(reverse("downtime:result", args=[club.slug, shown_result.pk]))
        .content.decode()
    )
    assert shown.label in page


@pytest.mark.story("D21")
def test_result_modal_lists_path_in_order(login, club, player, character, action, make_adventure):
    root = make_adventure(
        action,
        {
            "text": "At the fork",
            "choices": [
                {
                    "label": "Follow the tracks",
                    "goes_to": {
                        "prompt": {
                            "text": "At the ford",
                            "choices": [
                                {
                                    "label": "Wait at the ford",
                                    "goes_to": {
                                        "outcome": {"entries": [{"label": "Pelts", "shown": True}]}
                                    },
                                }
                            ],
                        }
                    },
                }
            ],
        },
    )
    choice = root.choices.get()
    entry = choice.next_prompt.choices.get().outcome.entries.get()
    result = DowntimeResult.objects.create(
        action=action,
        character=character,
        entry=entry,
        path=[
            {"prompt_text": "At the fork", "choice_label": "Follow the tracks"},
            {"prompt_text": "At the ford", "choice_label": "Wait at the ford"},
        ],
    )
    body = (
        login(player)
        .get(reverse("downtime:replay", args=[club.slug, result.pk]), HTTP_HX_REQUEST="true")
        .content.decode()
    )
    text = visible_text(body)
    assert text.index("At the fork") < text.index("At the ford")
    assert "Follow the tracks" in text
    assert "Wait at the ford" in text
    assert "Pelts" in text
    assert "Your path" in body


@pytest.mark.story("D21")
def test_replay_shows_same_result(login, club, player, character, action, make_adventure):
    outcome = _make_outcome_action(action, make_adventure, ["Secret pelt"])
    secret = outcome.entries.filter(shown=False).first()
    result = DowntimeResult.objects.create(action=action, character=character, entry=secret)
    url = reverse("downtime:replay", args=[club.slug, result.pk])
    bodies = [login(player).get(url, HTTP_HX_REQUEST="true").content.decode() for _ in range(2)]
    assert bodies[0] == bodies[1]
    assert secret.label not in bodies[0]
    # The chosen slice is stable across replays.
    chosen = [b.split('data-chosen="', 1)[1].split('"', 1)[0] for b in bodies]
    assert chosen[0] == chosen[1]


@pytest.mark.story("D21")
def test_ledger_note_shows_saved_path_for_award(
    login, club, game_master, character, action, make_adventure
):
    outcome = _make_outcome_action(action, make_adventure, [])
    shown = outcome.entries.get(shown=True)
    result = DowntimeResult.objects.create(
        action=action,
        character=character,
        entry=shown,
        path=[{"prompt_text": "At the fork", "choice_label": "Follow the tracks"}],
    )
    ledger_entry = record(
        character,
        "award",
        [Line(coins=5)],
        note="Downtime: Hunt the wolves - Follow the tracks, Wait at the ford - Wolf pelts",
        actor=game_master,
    )
    result.ledger_entry = ledger_entry
    result.save(update_fields=["ledger_entry"])
    body = (
        login(game_master)
        .get(reverse("ledger:character_history", args=[club.slug, character.pk]))
        .content.decode()
    )
    assert "Downtime: Hunt the wolves - Follow the tracks, Wait at the ford - Wolf pelts" in body
    assert reverse("downtime:result", args=[club.slug, result.pk]) not in body


@pytest.mark.story("D21")
def test_character_history_pages_path_only_result(
    login, club, player, character, action, make_adventure
):
    outcome = _make_outcome_action(action, make_adventure, [])
    shown = outcome.entries.get(shown=True)
    DowntimeResult.objects.create(
        action=action,
        character=character,
        entry=shown,
        path=[{"prompt_text": "At the fork", "choice_label": "Follow the tracks"}],
    )
    body = (
        login(player)
        .get(reverse("ledger:character_history", args=[club.slug, character.pk]))
        .content.decode()
    )
    text = visible_text(body)
    assert "At the fork" in text
    assert "Follow the tracks" in text
