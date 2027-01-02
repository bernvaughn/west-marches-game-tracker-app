"""Rules for the one downtime action a character saves for."""

from django.utils import timezone

from accounts.plan_limits import plan_allows
from downtime import services
from downtime.models import SavingGoal
from play_sessions.core import club_today
from player_characters import life


def can_save_for(character, action, today=None):
    """True when the character may save for this action now."""
    if action.club_id != character.club_id:
        return False
    if not life.can_act(character):
        return False
    today = today or club_today(action.club)
    if not action.is_live_on(today):
        return False
    is_adventure = action.is_adventure
    if not is_adventure and not action.plain_entries().exists():
        return False
    return not is_adventure or plan_allows(action.club, "adventures")


def set_goal(character, action):
    """Save for this action. A new goal replaces the old one."""
    if not can_save_for(character, action):
        raise services.DowntimeError(f"You cannot save for {action.name} now.")
    goal, _ = SavingGoal.objects.update_or_create(
        character=character,
        defaults={"club": character.club, "action": action, "set_at": timezone.now()},
    )
    return goal


def stop(character):
    """Stop saving."""
    SavingGoal.objects.filter(character=character).delete()


def current_goal(character):
    """The character's goal, or None. A goal that no longer applies is deleted."""
    goal = SavingGoal.objects.filter(character=character).select_related("action__club").first()
    if goal is None:
        return None
    if not can_save_for(character, goal.action):
        goal.delete()
        return None
    return goal
