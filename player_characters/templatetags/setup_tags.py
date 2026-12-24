from django import template

from player_characters import levelup, life, setup
from player_characters.access import can_edit_character, owns_character

register = template.Library()


def _in_setup(context, character):
    request = context.get("request")
    return bool(character.setup_open and request and can_edit_character(request.user, character))


def _levelup_progress(context, character, key):
    """Return "Step N of M" for a level-up step, or nothing when no step is open."""
    request = context.get("request")
    if character.setup_open or not (request and life.can_act(character)):
        return {}
    if not can_edit_character(request.user, character):
        return {}
    state = levelup.progress(character, levelup.LEVELUP_KEYS.get(key, key))
    if state is None:
        return {}
    label = state.label + (" (optional)" if key == "spell_swap" else "")
    return {
        "position": state.position,
        "total": state.total,
        "label": label,
        "aria_label": "Level-up progress",
    }


@register.inclusion_tag("components/setup_progress.html", takes_context=True)
def setup_progress(context, character, key):
    if character is None:
        before_creation = {"name": (1, "Name"), "origin": (2, "Class and origin")}
        if key in before_creation:
            position, label = before_creation[key]
            return {"position": position, "label": label}
        return {}
    if not _in_setup(context, character):
        return _levelup_progress(context, character, key)
    state = setup.progress(character, key)
    if state.position is None or state.step is None:
        return {}
    return {
        "position": state.position,
        "total": state.total,
        "label": state.step.label,
        "hub_url": setup.hub_url(character),
    }


@register.inclusion_tag("components/setup_actions.html", takes_context=True)
def setup_actions(context, character, key, submit_label, cancel_url=None):
    sheet = setup.sheet_url(character)
    if not _in_setup(context, character):
        return {"submit_label": submit_label, "cancel_url": cancel_url or sheet}

    following = setup.step_after(character, key)
    return {
        "submit_label": "Save and continue",
        "skip_url": following.url if following else setup.hub_url(character),
        "sheet_url": sheet,
    }


@register.inclusion_tag("components/setup_actions.html", takes_context=True)
def setup_skip(context, character, key):
    """Skip for now and Finish later, with no submit button. Nothing outside set-up."""
    if not _in_setup(context, character):
        return {}
    following = setup.step_after(character, key)
    return {
        "skip_url": following.url if following else setup.hub_url(character),
        "sheet_url": setup.sheet_url(character),
    }


@register.simple_tag(takes_context=True)
def setup_banner(context, character):
    """Setup progress for the owner of a character still in setup, else None."""
    request = context.get("request")
    if not (character.setup_open and request and life.can_act(character)):
        return None
    if not owns_character(request.user, character):
        return None
    return setup.progress(character)
