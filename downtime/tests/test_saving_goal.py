"""U1255-U1259: a character saves for one downtime action."""

from datetime import timedelta

import pytest
from django.utils import timezone

from downtime import saving, services
from downtime.models import DowntimeAction, DowntimeEntry, SavingGoal

pytestmark = pytest.mark.django_db

TREE = {
    "text": "Start",
    "choices": [{"label": "Go", "goes_to": {"outcome": {"entries": [{"label": "Prize"}]}}}],
}


@pytest.fixture
def other(club):
    a = DowntimeAction.objects.create(club=club, name="Other")
    DowntimeEntry.objects.create(action=a, label="Pay", weight=1, order=0)
    return a


@pytest.mark.story("U1255")
def test_set_goal_stores_one_goal_and_replaces_it(character, action, entries, other):
    saving.set_goal(character, action)
    saving.set_goal(character, other)
    assert SavingGoal.objects.filter(character=character).count() == 1
    assert saving.current_goal(character).action == other


@pytest.mark.story("U1255")
def test_set_goal_refuses_unusable_actions(character, upcoming_action, other_club_action, action):
    for bad in (upcoming_action, other_club_action, action):  # action has no entries
        with pytest.raises(services.DowntimeError):
            saving.set_goal(character, bad)
    assert not SavingGoal.objects.exists()


@pytest.mark.story("U1255")
def test_adventure_can_be_saved_for(club, character, make_adventure):
    adv = DowntimeAction.objects.create(club=club, name="Quest")
    make_adventure(adv, TREE)
    assert saving.can_save_for(character, adv)


@pytest.mark.story("U1256")
def test_stop_removes_goal(character, action, entries):
    saving.set_goal(character, action)
    saving.stop(character)
    saving.stop(character)
    assert saving.current_goal(character) is None


@pytest.mark.story("U1259")
def test_goal_clears_on_spend_of_that_action_only(character, player, action, entries, other):
    services.award(character, 5)
    saving.set_goal(character, action)
    services.spend(character, other, player)
    assert SavingGoal.objects.filter(character=character).exists()
    services.spend(character, action, player)
    assert not SavingGoal.objects.filter(character=character).exists()


@pytest.mark.story("U1259")
def test_goal_clears_on_start_run(club, character, player, make_adventure):
    adv = DowntimeAction.objects.create(club=club, name="Quest")
    make_adventure(adv, TREE)
    services.award(character, 5)
    saving.set_goal(character, adv)
    services.start_run(character, adv, player)
    assert not SavingGoal.objects.filter(character=character).exists()


@pytest.mark.story("U1259")
@pytest.mark.parametrize("change", ["held", "ended", "not_open"])
def test_current_goal_clears_when_action_not_live(character, action, entries, change):
    saving.set_goal(character, action)
    today = timezone.localdate()
    if change == "held":
        action.held_by_goal = True
    elif change == "ended":
        action.end_date = today - timedelta(days=1)
    else:
        action.start_date = today + timedelta(days=1)
    action.save()
    assert saving.current_goal(character) is None
    assert not SavingGoal.objects.exists()


@pytest.mark.story("U1259")
@pytest.mark.parametrize("change", ["dead", "archived"])
def test_current_goal_clears_when_character_cannot_act(character, action, entries, change):
    saving.set_goal(character, action)
    if change == "dead":
        character.died_on = timezone.localdate()
    else:
        character.archived_at = timezone.now()
    character.save()
    assert saving.current_goal(character) is None
    assert not SavingGoal.objects.exists()


@pytest.mark.story("U1259")
def test_goal_stays_at_per_week_limit(character, player, action, entries):
    action.per_week_limit = 1
    action.save()
    services.award(character, 5)
    saving.set_goal(character, action)
    services.spend(character, action, player)
    saving.set_goal(character, action)
    assert saving.current_goal(character) is not None
