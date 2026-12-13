import pytest

from downtime import services
from downtime.models import DowntimeAction, DowntimeResult
from items.services import item_is_referenced
from ledger.services import item_quantities
from items.where_used import item_usage
from accounts.models import Club, Membership
from player_characters.models import Character
from django.contrib.auth import get_user_model

pytestmark = [pytest.mark.django_db, pytest.mark.story("A64")]


def make_choice(make_adventure, action, gate=None):
    root = make_adventure(
        action,
        {
            "text": "A choice",
            "choices": [{"label": "Enter", "gate": gate, "goes_to": {"outcome": {}}}],
        },
    )
    return root.choices.get()


def make_action(make_adventure, club, character, item):
    action = DowntimeAction.objects.create(
        club=club,
        name="Test Action",
        cost=1
    )
    
    root_prompt = make_adventure(
        action,
        {
            "text": "Test prompt",
            "order": 0,
            "is_root": True
        },
    )
    
    outcome = make_adventure(
        action,
        {
            "text": "Test outcome",
            "choices": [
                {
                    "label": "Test choice",
                    "goes_to": {
                        "outcome": {
                            "entries": [
                                {
                                    "label": "Test reward",
                                    "shown": True,
                                    "items": [{"item": item, "quantity": 1}],
                                }
                            ]
                        }
                    ],
                }
            ],
        },
    )
    choice = outcome.choices.get()
    
    entry = DowntimeEntry.objects.create(
        action=action,
        outcome=outcome,
        label="Test reward",
        shown=True,
        weight=1,
        coins=0
    )
    
    return action, root_prompt, choice, entry


@pytest.fixture
def club():
    return Club.objects.create(name="Test Club", slug="test-club")


@pytest.fixture
def character(club):
    user = get_user_model().objects.create_user("testuser@example.com", password="testpass", display_name="Test User")
    membership = Membership.objects.create(user=user, club=club)
    return Character.objects.create(name="Test Character", club=club, owner=membership)


@pytest.fixture
def item(club):
    return Club.objects.create(name="Test Item", slug="test-item")


@pytest.fixture
def action_with_secret(make_adventure, club, character, item):
    """Create an action with a secret outcome that should be counted."""
    action = DowntimeAction.objects.create(
        club=club,
        name="Test Action with Secret",
        cost=1
    )
    
    root_prompt = make_adventure(
        action,
        {
            "text": "Enter the woods",
            "order": 0,
            "is_root": True
        },
    )
    outcome = root_prompt.choices.get().outcome
    
    # Create hidden entry
    hidden_entry = DowntimeEntry.objects.create(
        action=action,
        outcome=outcome,
        label="Hidden reward",
        shown=False,
        weight=1,
        coins=0
    )
    
    return action, root_prompt, hidden_entry


def test_awards_summary_counts_secret_entries(action_with_secret):
    action, root_prompt, hidden_entry = action_with_secret
    character = action[2]  # character fixture
    
    summary = services.action_awards(action, character)
    # The secret entry should be counted (secret_count = 1)
    assert summary.secret_count == 1
    # The visible name should be in the list
    assert hidden_entry.label in summary.names


def test_awards_summary_zero_count(make_adventure, club, character, item):
    # Create a simple action with no secret entries
    action = DowntimeAction.objects.create(
        club=club,
        name="Test Action",
        cost=1
    )
    
    # Create a root prompt
    root_prompt = make_adventure(
        action,
        {
            "text": "Test prompt",
            "order": 0,
            "is_root": True
        },
    )
    
    # Create a choice that leads to an outcome with a visible entry
    outcome = make_adventure(
        action,
        {
            "text": "Test outcome",
            "choices": [
                {
                    "label": "Test choice",
                    "goes_to": {
                        "outcome": {
                            "entries": [
                                {
                                    "label": "Test reward",
                                    "shown": True,
                                    "items": [],
                                }
                            ]
                        }
                    ],
                }
            ],
        },
    )
    choice = outcome.choices.get()
    
    # Create an entry that is shown
    entry = DowntimeEntry.objects.create(
        action=action,
        outcome=outcome,
        label="Test reward",
        shown=True,
        weight=1,
        coins=0
    )
    
    summary = services.action_awards(action, character)
    # Should have one name and zero secret count
    assert len(summary.names) == 1
    assert summary.names[0] == "Test reward"
    assert summary.secret_count == 0


def test_choice_awards_summary(make_adventure, club, character, item):
    # Create a choice with an outcome
    action = DowntimeAction.objects.create(
        club=club,
        name="Test Action",
        cost=1
    )
    
    root_prompt = make_adventure(
        action,
        {
            "text": "Test prompt",
            "order": 0,
            "is_root": True
        },
    )
    outcome = make_adventure(
        action,
        {
            "text": "Test outcome",
            "choices": [
                {
                    "label": "Test choice",
                    "goes_to": {
                        "outcome": {
                            "entries": [
                                {
                                    "label": "Choice reward",
                                    "shown": True,
                                    "items": [],
                                }
                            ]
                        }
                    ],
                }
            ],
        },
    )
    choice = outcome.choices.get()
    
    # Create an entry that is shown
    entry = DowntimeEntry.objects.create(
        action=action,
        outcome=outcome,
        label="Choice reward",
        shown=True,
        weight=1,
        coins=0
    )
    
    summary = services.choice_awards(choice, character)
    # Should have one name and zero secret count
    assert len(summary.names) == 1
    assert summary.names[0] == "Choice reward"
    assert summary.secret_count == 0


def test_player_board_shows_awards(make_adventure, club, character, item):
    """Test that the player board shows the awards correctly."""
    # Create action with secret outcome
    action = DowntimeAction.objects.create(
        club=club,
        name="Test Action",
        cost=1
    )
    
    root_prompt = make_adventure(
        action,
        {
            "text": "Test prompt",
            "order": 0,
            "is_root": True
        },
    )
    outcome = root_prompt.choices.get().outcome
    
    # Create entries
    hidden_entry = DowntimeEntry.objects.create(
        action=action,
        outcome=outcome,
        label="Hidden reward",
        shown=False,
        weight=1,
        coins=0
    )
    
    visible_entry = DowntimeEntry.objects.create(
        action=action,
        outcome=outcome,
        label="Visible reward",
        shown=True,
        weight=1,
        coins=0
    )
    
    # Create a result
    result = DowntimeResult.objects.create(
        action=action,
        character=character,
        entry=visible_entry
    )
    
    # Check that the player board shows the awards correctly
    response = services.spend(character, action, None)  # Using None for player
    html = response.content.decode()
    
    # Should show the visible reward
    assert "Visible reward" in html
    # Should not show the hidden reward
    assert "Hidden reward" not in html